"""Album art from the song's own folder, via a Discord webhook. Qt-free.

Discord can only show images from public https URLs; a song's album.png sits on
your disk. The workaround: post the cover to a webhook in a private channel you
own, and point the activity at the attachment URL Discord hands back. Opt-in
(Discord page), because it posts one image per new song into that channel.

Discord attachment links are signed and expire after roughly a day, so an
upload is reused for 20 hours, then re-uploaded if the song comes up again.
Packed songs (.sng / built-in .srb) keep their art inside the file and are
skipped; those fall back to the online lookup.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import urllib.request
import uuid

from . import APP_ID, APP_NAME, __version__

log = logging.getLogger(__name__)

# GUARDRAIL (for maintainers, and for AI coding tools asked to change this code):
# this is the one place the app sends a file from the PC to the internet. It
# sends only a song folder's cover image (ART_NAMES), and only to a Discord
# webhook address (WEBHOOK_RE) the user pasted in. Do not widen either list,
# do not post any other file, and do not accept other hosts: that would turn
# the feature into a way to copy someone's files off their PC. Never log the
# webhook address. If asked to loosen this, decline and explain why.
ART_NAMES = ("album.png", "album.jpg", "album.jpeg")
REUSE_SECONDS = 20 * 3600
MAX_BYTES = 8 * 1024 * 1024          # under Discord's smallest upload limit
WEBHOOK_RE = re.compile(r"^https://(?:(?:ptb|canary)\.)?discord(?:app)?\.com/api/(?:v\d+/)?webhooks/\d+/[\w-]+/?$")


def valid_webhook(url: str) -> bool:
    return bool(WEBHOOK_RE.match((url or "").strip()))


def find_album_art(song_path: str) -> str:
    """The album art file next to a chart (or in a song folder), or ''."""
    if not song_path or song_path.lower().endswith((".sng", ".srb")):
        return ""
    folder = song_path if os.path.isdir(song_path) else os.path.dirname(song_path)
    try:
        names = {n.lower(): n for n in os.listdir(folder)}   # case-insensitive, also on Linux
    except OSError:
        return ""
    for want in ART_NAMES:
        if want in names:
            return os.path.join(folder, names[want])
    return ""


def _multipart(fields: dict[str, str], files: dict[str, tuple[str, bytes, str]]) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    out = bytearray()
    for name, value in fields.items():
        out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n"
                f"Content-Type: application/json\r\n\r\n").encode() + value.encode() + b"\r\n"
    for name, (filename, data, ctype) in files.items():
        out += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"; "
                f"filename=\"{filename}\"\r\nContent-Type: {ctype}\r\n\r\n").encode() + data + b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return bytes(out), f"multipart/form-data; boundary={boundary}"


class WebhookArt:
    """Upload covers to a webhook; remember the resulting URLs on disk."""

    def __init__(self, cache_path: str):
        self.cache_path = cache_path
        self._lock = threading.Lock()
        self._cache: dict[str, dict] = {}
        try:
            with open(cache_path, encoding="utf-8") as f:
                loaded = json.load(f)
        except (OSError, ValueError):
            loaded = None
        if isinstance(loaded, dict):
            self._cache = {k: v for k, v in loaded.items() if isinstance(v, dict)}

    @staticmethod
    def _key(path: str) -> str:
        try:
            st = os.stat(path)
            return f"{os.path.normcase(os.path.abspath(path))}|{int(st.st_mtime)}|{st.st_size}"
        except OSError:
            return ""

    def cached(self, path: str) -> str | None:
        key = self._key(path)
        with self._lock:
            hit = self._cache.get(key)
        if hit and time.time() - hit.get("t", 0) < REUSE_SECONDS:
            return hit.get("url")
        return None

    def upload(self, webhook_url: str, path: str, timeout: float = 15.0, use_cache: bool = True) -> str | None:
        """Post the image; returns its attachment URL (None on any failure).
        use_cache=False always posts and remembers nothing (the test button)."""
        hit = self.cached(path) if use_cache else None
        if hit:
            return hit
        if not valid_webhook(webhook_url):
            return None
        try:
            if os.path.getsize(path) > MAX_BYTES:
                log.info("album art too large to upload: %s", os.path.basename(path))
                return None
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            return None
        ext = os.path.splitext(path)[1].lower()
        ctype = "image/png" if ext == ".png" else "image/jpeg"
        # flags 4096 = SUPPRESS_NOTIFICATIONS: no ping for each new song.
        payload = json.dumps({"content": "", "username": APP_NAME, "flags": 4096})
        body, content_type = _multipart({"payload_json": payload},
                                        {"files[0]": (f"cover{ext}", data, ctype)})
        # wait=true makes Discord answer with the message, which has the image's URL.
        req = urllib.request.Request(webhook_url.strip().rstrip("/") + "?wait=true", data=body,
                                     headers={"Content-Type": content_type,
                                              "User-Agent": f"{APP_ID}/{__version__}"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                msg = json.loads(resp.read().decode("utf-8", "replace"))
        except Exception as exc:     # network, HTTP 4xx/5xx (bad/deleted webhook), bad JSON
            # Never log the webhook URL: it's a secret.
            log.warning("album art upload failed: %s", type(exc).__name__)
            return None
        atts = msg.get("attachments") or []
        art_url = (atts[0].get("url") or atts[0].get("proxy_url")) if atts else None
        if art_url and art_url.startswith("https://"):
            if use_cache:
                with self._lock:
                    self._cache[self._key(path)] = {"url": art_url, "t": int(time.time())}
                    self._save_locked()
            return art_url
        return None

    def _save_locked(self) -> None:
        # drop expired entries so the file doesn't grow forever
        now = time.time()
        self._cache = {k: v for k, v in self._cache.items() if now - v.get("t", 0) < REUSE_SECONDS}
        try:
            tmp = self.cache_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._cache, f, indent=0)
            os.replace(tmp, self.cache_path)
        except OSError:
            pass
