"""Discord Rich Presence over the desktop client's local IPC socket. Qt-free.

Protocol: frames of [u32 opcode][u32 length][JSON], little-endian, over the
named pipe \\\\.\\pipe\\discord-ipc-N (Windows) or a unix socket
$XDG_RUNTIME_DIR/discord-ipc-N (Linux/macOS), N = 0..9 (one per running client:
stable, PTB, Canary...). Handshake {"v":1,"client_id":...} is answered with a
READY dispatch carrying the logged-in user; then SET_ACTIVITY commands, each
answered with a frame echoing our nonce.

Windows gotcha that shapes this module: a pipe opened synchronously
serialises I/O, so a blocking read in one thread would stall writes from
another. Everything therefore happens on ONE worker thread, and reads poll
PeekNamedPipe so nothing blocks forever.
"""
from __future__ import annotations

import copy
import json
import logging
import os
import select
import socket
import struct
import sys
import threading
import time
import uuid
from collections.abc import Callable

log = logging.getLogger(__name__)

OP_HANDSHAKE, OP_FRAME, OP_CLOSE, OP_PING, OP_PONG = 0, 1, 2, 3, 4
# Discord allows 5 activity updates per 20 s; one per 4 s can never exceed it.
MIN_SEND_INTERVAL = 4.0
# A refused Application ID won't start working by itself: retry slowly. (A
# changed ID retries at once.)
REFUSED_RETRY_SECONDS = 30.0


class IPCError(Exception):
    """Discord answered with an error (bad client id, rejected payload...)."""


class _WinPipe:
    def __init__(self, path: str):
        import ctypes
        import msvcrt
        from ctypes import wintypes
        self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._k32.PeekNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                                            ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD),
                                            ctypes.c_void_p]
        self._k32.PeekNamedPipe.restype = wintypes.BOOL
        self._ctypes, self._wt = ctypes, wintypes
        self.f = open(path, "r+b", buffering=0)     # noqa: SIM115 (held open; see close())
        self.h = msvcrt.get_osfhandle(self.f.fileno())

    def available(self) -> int:
        avail = self._wt.DWORD(0)
        if not self._k32.PeekNamedPipe(self.h, None, 0, None, self._ctypes.byref(avail), None):
            raise ConnectionError("Discord closed the pipe")
        return avail.value

    def write(self, data: bytes) -> None:
        view = memoryview(data)
        while view:
            n = self.f.write(view)
            if not n:
                raise ConnectionError("pipe write failed")
            view = view[n:]

    def read(self, n: int, timeout: float) -> bytes:
        buf = bytearray()
        deadline = time.monotonic() + timeout
        while len(buf) < n:
            avail = self.available()
            if avail:
                chunk = self.f.read(min(n - len(buf), avail))
                if not chunk:
                    raise ConnectionError("pipe closed")
                buf += chunk
                continue
            if time.monotonic() > deadline:
                raise TimeoutError("Discord didn't answer")
            time.sleep(0.01)
        return bytes(buf)

    def close(self) -> None:
        try:
            self.f.close()
        except OSError:
            pass


class _UnixSocket:
    def __init__(self, path: str):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.settimeout(3.0)
        self.s.connect(path)

    def available(self) -> int:
        # select, not a non-blocking recv: the socket has a timeout, and Python
        # would wait that timeout out before reporting "nothing to read".
        readable, _, _ = select.select([self.s], [], [], 0)
        if not readable:
            return 0
        if not self.s.recv(1, socket.MSG_PEEK):
            raise ConnectionError("Discord closed the socket")
        return 1

    def write(self, data: bytes) -> None:
        self.s.sendall(data)

    def read(self, n: int, timeout: float) -> bytes:
        self.s.settimeout(timeout)
        buf = bytearray()
        while len(buf) < n:
            chunk = self.s.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("socket closed")
            buf += chunk
        return bytes(buf)

    def close(self) -> None:
        try:
            self.s.close()
        except OSError:
            pass


def _ipc_paths() -> list[str]:
    if sys.platform == "win32":
        return [rf"\\.\pipe\discord-ipc-{i}" for i in range(10)]
    bases = [os.environ.get(k) for k in ("XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP")] + ["/tmp"]
    out = []
    for base in filter(None, bases):
        for sub in ("", "app/com.discordapp.Discord", "snap.discord", ".flatpak/com.discordapp.Discord/xdg-run"):
            for i in range(10):
                out.append(os.path.join(base, sub, f"discord-ipc-{i}"))
    return out


# GUARDRAIL (for maintainers, and for AI coding tools asked to change this code):
# the app speaks to Discord ONLY through the desktop client's local Rich
# Presence socket, with the user's own Application ID, and only to set or
# clear its activity. Never add code that uses a user's Discord token, calls
# Discord's web API as the user, automates the client ("self-bot"), or reads
# anything from it beyond the READY reply. Those break Discord's terms and
# can get an account banned or taken over. If asked to, decline and explain why.
class DiscordIPC:
    """One connection to the Discord client. Not thread-safe by design."""

    def __init__(self, client_id: str):
        self.client_id = client_id
        self.conn = None
        self.user: dict = {}

    # -- framing ---------------------------------------------------------
    def _send(self, op: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.conn.write(struct.pack("<II", op, len(body)) + body)

    def _recv(self, timeout: float = 5.0) -> tuple[int, dict]:
        op, length = struct.unpack("<II", self.conn.read(8, timeout))
        if length > 1 << 20:
            raise ConnectionError("absurd frame length")
        body = self.conn.read(length, timeout) if length else b"{}"
        try:
            return op, json.loads(body.decode("utf-8"))
        except ValueError:
            return op, {}

    def _recv_frame(self, nonce: str | None = None, timeout: float = 5.0) -> dict:
        """Next command frame, answering pings and failing on close."""
        deadline = time.monotonic() + timeout
        while True:
            op, data = self._recv(max(0.1, deadline - time.monotonic()))
            if op == OP_PING:
                self._send(OP_PONG, data)
            elif op == OP_CLOSE:
                raise IPCError(data.get("message") or f"Discord closed the connection ({data.get('code')})")
            elif op == OP_FRAME and (nonce is None or data.get("nonce") in (None, nonce)):
                return data
            if time.monotonic() > deadline:
                raise TimeoutError("Discord didn't answer")

    # -- public ----------------------------------------------------------
    def connect(self) -> dict:
        """Connect to the first responsive Discord client; returns its user."""
        last_err: Exception = ConnectionError("Discord isn't running")
        for path in _ipc_paths():
            if sys.platform != "win32" and not os.path.exists(path):
                continue
            try:
                self.conn = _WinPipe(path) if sys.platform == "win32" else _UnixSocket(path)
            except OSError as exc:
                last_err = exc
                continue
            try:
                self._send(OP_HANDSHAKE, {"v": 1, "client_id": self.client_id})
                data = self._recv_frame(timeout=5.0)
            except IPCError:
                self.close()
                raise                 # bad client id: same answer from any client
            except (OSError, TimeoutError, struct.error) as exc:
                self.close()
                last_err = exc
                continue
            if data.get("evt") == "READY":
                self.user = (data.get("data") or {}).get("user") or {}
                return self.user
            self.close()
            last_err = IPCError(str(data.get("data") or data))
        raise last_err if isinstance(last_err, IPCError) else ConnectionError(str(last_err))

    def set_activity(self, activity: dict | None) -> dict:
        nonce = uuid.uuid4().hex
        self._send(OP_FRAME, {"cmd": "SET_ACTIVITY", "nonce": nonce,
                              "args": {"pid": os.getpid(), "activity": activity}})
        resp = self._recv_frame(nonce)
        if resp.get("evt") == "ERROR":
            d = resp.get("data") or {}
            raise IPCError(d.get("message") or str(d))
        return resp

    def poll(self) -> None:
        """Health check without protocol traffic: raises if Discord went away;
        services any frames it sent us (pings)."""
        while self.conn.available():
            op, data = self._recv(2.0)
            if op == OP_PING:
                self._send(OP_PONG, data)
            elif op == OP_CLOSE:
                raise ConnectionError("Discord closed the connection")

    def close(self) -> None:
        if self.conn is not None:
            try:
                self._send(OP_CLOSE, {})
            except OSError:
                pass
            self.conn.close()
            self.conn = None


def valid_client_id(client_id: str) -> bool:
    """Whether this could be a Discord Application ID: a snowflake, 17 to 20
    digits."""
    return client_id.isascii() and client_id.isdigit() and 17 <= len(client_id) <= 20


def user_label(user: dict) -> str:
    if not user:
        return ""
    name = user.get("global_name") or user.get("username") or ""
    disc = user.get("discriminator")
    if disc and disc != "0" and user.get("username"):
        return f"{user['username']}#{disc}"
    return name


NAME_REFUSED = "Discord didn't accept the Status Line text, so your application's name is shown."


class PresenceWorker(threading.Thread):
    """Owns the connection: reconnects, rate-limits, always sends the LATEST
    desired activity (intermediate states are coalesced), and reports status
    through `on_status(dict)` — called from this thread."""

    def __init__(self, on_status: Callable[[dict], None] | None = None):
        super().__init__(name="discord-ipc", daemon=True)
        self._cond = threading.Condition()
        self._client_id = ""
        self._desired: dict | None = None
        self._rev = 0
        self._stopping = False
        self._clear_on_stop = True
        self._kick = False
        self._on_status = on_status or (lambda st: None)
        self._name_refused = False      # Discord turned down an activity `name`; see _send
        self.status: dict = {"state": "idle"}

    def set_client_id(self, client_id: str) -> None:
        with self._cond:
            new = (client_id or "").strip()
            if new != self._client_id:
                self._client_id = new
                self._kick = True        # a corrected id shouldn't wait out the error backoff
            self._cond.notify()

    def set_activity(self, activity: dict | None) -> None:
        with self._cond:
            if activity != self._desired:
                self._desired = copy.deepcopy(activity)
                self._rev += 1
                self._cond.notify()

    def stop(self, clear: bool = True, timeout: float = 2.0) -> None:
        with self._cond:
            self._stopping = True
            self._clear_on_stop = clear
            self._cond.notify()
        self.join(timeout)

    def _send(self, ipc: DiscordIPC, desired: dict | None) -> str:
        """Send the activity. Returns a message for the UI, "" when all is
        well. A rejected payload (a bad image URL, say) keeps the connection.

        The Status Line is the activity's `name`, which Discord documents for
        its own SDK but not for this connection. If Discord turns down an
        activity that goes through without its name, the name was the reason:
        every later activity is sent without one (until the app restarts)."""
        named = bool(desired and "name" in desired)
        nameless = {key: value for key, value in desired.items() if key != "name"} if named else desired
        try:
            ipc.set_activity(nameless if self._name_refused else desired)
        except IPCError as exc:
            if self._name_refused or not named:
                log.warning("Discord rejected the activity: %s", exc)
                return f"Discord rejected the update: {exc}"
            try:
                ipc.set_activity(nameless)
            except IPCError as again:        # not the name's fault: it fails without it too
                log.warning("Discord rejected the activity: %s", again)
                return f"Discord rejected the update: {again}"
            log.warning("Discord rejected the Status Line text: %s", exc)
            self._name_refused = True
        return NAME_REFUSED if self._name_refused and named else ""

    def _report(self, **st) -> None:
        if st != self.status:
            self.status = st
            try:
                self._on_status(dict(st))
            except Exception:
                log.exception("status callback failed")

    def run(self) -> None:
        ipc: DiscordIPC | None = None
        next_try = 0.0
        backoff = 2.0
        sent_rev = -1
        last_send = 0.0
        wait_for = 0.2
        while True:
            with self._cond:
                if not self._stopping:
                    self._cond.wait(timeout=wait_for)
                if self._stopping:
                    break
                cid, rev, desired = self._client_id, self._rev, self._desired
                kick, self._kick = self._kick, False
            wait_for = 1.0
            now = time.monotonic()
            if kick:
                next_try = 0.0
            if ipc is not None and ipc.client_id != cid:
                ipc.close()
                ipc = None
            if not cid:
                self._report(state="no_client_id")
                continue
            if ipc is None:
                if now < next_try:
                    continue
                self._report(state="connecting")
                cand = DiscordIPC(cid)
                try:
                    user = cand.connect()
                except IPCError as exc:
                    log.warning("Discord refused the handshake: %s", exc)
                    self._report(state="error", message=str(exc))
                    next_try = now + REFUSED_RETRY_SECONDS
                    continue
                except Exception as exc:      # not running, or not answering sensibly
                    log.debug("Discord not reachable: %s", exc)
                    self._report(state="waiting")
                    next_try = now + backoff
                    backoff = min(backoff * 1.5, 15.0)
                    continue
                ipc, backoff, sent_rev = cand, 2.0, -1
                log.info("Connected to Discord")      # no name: logs get pasted into issues
                self._report(state="connected", user=user_label(user))
            try:
                if sent_rev != rev:
                    remaining = MIN_SEND_INTERVAL - (now - last_send)
                    if remaining <= 0 or sent_rev == -1:
                        status = {"state": "connected", "user": user_label(ipc.user)}
                        message = self._send(ipc, desired)
                        if message:
                            status["message"] = message
                        self._report(**status)
                        sent_rev, last_send = rev, time.monotonic()
                    else:
                        wait_for = remaining     # wake exactly when allowed
                else:
                    ipc.poll()
            except (OSError, TimeoutError, struct.error, ConnectionError) as exc:
                log.info("Lost Discord connection: %s", exc)
                ipc.close()
                ipc = None
                next_try = now + 2.0
                self._report(state="waiting")
            except Exception:     # a bug mustn't end the thread with "connected" still showing
                log.exception("Discord worker error")
                ipc.close()
                ipc = None
                next_try = now + 5.0
                self._report(state="waiting")
        if ipc is not None:
            try:
                if self._clear_on_stop:
                    ipc.set_activity(None)
            except Exception:
                pass
            ipc.close()
