"""A stand-in for the Discord desktop client's IPC pipe (Windows), for testing.

    python tools/mock_discord.py            # serve until Ctrl+C, print activities

Speaks enough of the protocol to exercise the app: handshake -> READY (or
CLOSE 4000 for client id "bad" or 400000000000000000), SET_ACTIVITY -> echo (or an ERROR when the
activity's large_image is "reject", or it has a `name` while `refuse_name` is
set), PING -> PONG. Every received activity is kept in `MockDiscord.activities`
and printed.
"""
from __future__ import annotations

import ctypes
import json
import struct
import sys
import threading
import time
from ctypes import wintypes

PIPE = r"\\.\pipe\discord-ipc-0"
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.CreateNamedPipeW.restype = wintypes.HANDLE
k32.CreateNamedPipeW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                                 wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
k32.ConnectNamedPipe.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
k32.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                         ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
k32.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
                          ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
k32.DisconnectNamedPipe.argtypes = [wintypes.HANDLE]
k32.FlushFileBuffers.argtypes = [wintypes.HANDLE]
k32.CloseHandle.argtypes = [wintypes.HANDLE]
INVALID = wintypes.HANDLE(-1).value
TEST_USER = {"id": "100000000000000001", "username": "testuser", "global_name": "Test User",
             "discriminator": "0", "avatar": None}


class MockDiscord(threading.Thread):
    def __init__(self, verbose: bool = False):
        super().__init__(daemon=True, name="mock-discord")
        self.activities: list = []
        self.handshakes: list[str] = []
        self.verbose = verbose
        self._handle = None
        self._stop = False
        self.kick_next = False          # drop the client after the next frame
        self.refuse_name = False        # answer an activity that has a `name` with an error
        self.ready = threading.Event()

    # raw pipe I/O --------------------------------------------------------
    def _read(self, n: int) -> bytes:
        buf = ctypes.create_string_buffer(n)
        got = wintypes.DWORD(0)
        out = b""
        while len(out) < n:
            if not k32.ReadFile(self._handle, buf, n - len(out), ctypes.byref(got), None) or got.value == 0:
                raise ConnectionError("client gone")
            out += buf.raw[:got.value]
        return out

    def _write(self, op: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        data = struct.pack("<II", op, len(body)) + body
        n = wintypes.DWORD(0)
        if not k32.WriteFile(self._handle, data, len(data), ctypes.byref(n), None):
            raise ConnectionError("write failed")

    def _serve_client(self) -> None:
        op, ln = struct.unpack("<II", self._read(8))
        hs = json.loads(self._read(ln))
        self.handshakes.append(hs.get("client_id", ""))
        if hs.get("client_id") in ("bad", "400000000000000000"):
            self._write(2, {"code": 4000, "message": "Invalid Client ID"})
            return
        self._write(1, {"cmd": "DISPATCH", "evt": "READY", "data": {"v": 1, "user": TEST_USER}})
        while not self._stop:
            op, ln = struct.unpack("<II", self._read(8))
            msg = json.loads(self._read(ln)) if ln else {}
            if op == 2:
                return
            if op == 3:
                self._write(4, msg)
                continue
            if msg.get("cmd") == "SET_ACTIVITY":
                act = msg["args"].get("activity")
                self.activities.append((time.monotonic(), act))
                if self.verbose:
                    print(json.dumps(act, ensure_ascii=False, indent=2))
                if act and (act.get("assets") or {}).get("large_image") == "reject":
                    self._write(1, {"cmd": "SET_ACTIVITY", "evt": "ERROR", "nonce": msg["nonce"],
                                    "data": {"code": 4000, "message": "child \"assets\" fails"}})
                elif act and "name" in act and self.refuse_name:
                    self._write(1, {"cmd": "SET_ACTIVITY", "evt": "ERROR", "nonce": msg["nonce"],
                                    "data": {"code": 4000, "message": "\"name\" is not allowed"}})
                else:
                    self._write(1, {"cmd": "SET_ACTIVITY", "evt": None, "nonce": msg["nonce"], "data": act})
                if self.kick_next:
                    self.kick_next = False
                    return

    def run(self) -> None:
        while not self._stop:
            self._handle = k32.CreateNamedPipeW(PIPE, 3, 0, 1, 65536, 65536, 0, None)  # duplex, byte, wait
            if self._handle == INVALID:
                raise OSError(ctypes.get_last_error(), "CreateNamedPipe failed (is Discord running?)")
            self.ready.set()
            k32.ConnectNamedPipe(self._handle, None)
            try:
                self._serve_client()
            except (ConnectionError, struct.error, ValueError):
                pass
            finally:
                # Flush first: DisconnectNamedPipe throws away anything the
                # client hasn't read yet (e.g. our CLOSE frame).
                k32.FlushFileBuffers(self._handle)
                k32.DisconnectNamedPipe(self._handle)
                k32.CloseHandle(self._handle)

    def stop(self) -> None:
        self._stop = True
        try:                     # unblock ConnectNamedPipe
            open(PIPE, "r+b", buffering=0).close()
        except OSError:
            pass


if __name__ == "__main__":
    m = MockDiscord(verbose=True)
    m.start()
    print("mock Discord listening on", PIPE, "- Ctrl+C to stop")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        sys.exit(0)
