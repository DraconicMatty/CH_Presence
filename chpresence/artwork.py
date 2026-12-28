"""Album art for the card, found online. Qt-free.

Discord can only show images at public https URLs, and a song's album.png sits
on the user's disk. So, like the YouTube Music app's presence, we look the song
up in a public catalogue and hand Discord that cover URL:

  1. iTunes Search API (no key; reliable for real artists)
  2. Deezer API (no key; good coverage of what iTunes misses)

Matches are scored on artist + title so a common title by a different artist
isn't used. Results, including misses, are cached on disk so each song is
looked up once (misses are retried after a week). Only artist / title / album
are ever sent, and only while the big image is set to Album Art.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.request

from . import APP_ID, APP_TAGLINE, __version__

log = logging.getLogger(__name__)

USER_AGENT = f"{APP_ID}/{__version__} ({APP_TAGLINE})"
TIMEOUT = 6.0
MISS_TTL = 7 * 24 * 3600

# Charter/source decorations common in custom-song titles, e.g.
# "Glitch (Chon) (L)", "Song [Harmonix]", "Song (2023 Redux)".
_DECOR = re.compile(r"\s*[\(\[][^\)\]]*[\)\]]")
_FEAT = re.compile(r"\s+(feat\.?|ft\.?|featuring)\s+.*$", re.I)


def _norm(s: str) -> str:
    """For comparing names: accents, case, punctuation and a leading "The"
    don't count. Names with no Latin letters at all ("ヨルシカ", "Кино") are
    compared as written instead of folding to nothing."""
    folded = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    folded = folded.lower().replace("&", "and")
    folded = re.sub(r"^the\s+", "", folded)
    folded = re.sub(r"[^a-z0-9]+", "", folded)
    if folded:
        return folded
    return "".join(c for c in unicodedata.normalize("NFKC", s or "").casefold() if c.isalnum())


def _clean_title(t: str) -> str:
    return _FEAT.sub("", _DECOR.sub("", t or "")).strip()


def _get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def _score(want_artist: str, want_title: str, got_artist: str, got_title: str) -> float:
    a, t = _norm(want_artist), _norm(_clean_title(want_title))
    ga, gt = _norm(got_artist), _norm(_clean_title(got_title))
    if not a or not ga:
        return 0.0
    if not (a == ga or a in ga or ga in a):
        return 0.0
    if t and gt and (t == gt):
        return 1.0
    if t and gt and (t in gt or gt in t):
        return 0.8
    # Right artist, other track: still their art. Only for an exact artist
    # match, or "X" would borrow a cover from "X Ambassadors".
    return 0.3 if a == ga else 0.0


def _itunes(artist: str, title: str, album: str) -> str | None:
    best, best_score = None, 0.0
    for term in (f"{artist} {_clean_title(title)}", f"{artist} {album}" if album else None):
        if not term:
            continue
        q = urllib.parse.urlencode({"term": term, "media": "music", "entity": "song", "limit": 15})
        data = _get_json(f"https://itunes.apple.com/search?{q}")
        for r in data.get("results") or []:
            sc = _score(artist, title, r.get("artistName", ""), r.get("trackName", ""))
            if album and _norm(album) == _norm(r.get("collectionName", "")):
                sc += 0.15
            url = r.get("artworkUrl100") or ""
            if sc > best_score and url:
                best, best_score = url, sc
        if best_score >= 0.8:
            break
    if best and best_score >= 0.3:
        # The CDN serves any size from the same path; 512 matches Discord's
        # large-image box crisply.
        return re.sub(r"/\d+x\d+(bb)?\.(jpg|png)$", "/512x512bb.jpg", best)
    return None


def _deezer(artist: str, title: str, _album: str) -> str | None:
    q = urllib.parse.urlencode({"q": f'artist:"{artist}" track:"{_clean_title(title)}"', "limit": 10})
    data = _get_json(f"https://api.deezer.com/search?{q}")
    if "error" in data:           # e.g. a quota error, sent with HTTP 200: not a miss
        raise RuntimeError(str(data["error"])[:200])
    best, best_score = None, 0.0
    for r in data.get("data") or []:
        sc = _score(artist, title, (r.get("artist") or {}).get("name", ""), r.get("title", ""))
        cover = (r.get("album") or {}).get("cover_big") or (r.get("album") or {}).get("cover_xl")
        if sc > best_score and cover:
            best, best_score = cover, sc
    return best if best_score >= 0.3 else None


class ArtworkFinder:
    """Thread-safe cached lookups; call `lookup` from a worker thread."""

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
    def key(artist: str, title: str) -> str:
        return f"{_norm(artist)}|{_norm(_clean_title(title))}"

    def cached(self, artist: str, title: str) -> tuple[bool, str | None]:
        """(known, url). known=False means we should look it up."""
        with self._lock:
            hit = self._cache.get(self.key(artist, title))
        if not hit:
            return False, None
        if hit.get("url"):
            return True, hit["url"]
        return (time.time() - hit.get("t", 0) < MISS_TTL), None

    def lookup(self, artist: str, title: str, album: str = "") -> str | None:
        known, url = self.cached(artist, title)
        if known:
            return url
        url = None
        failed = False
        for source in (_itunes, _deezer):
            try:
                url = source(artist, title, album)
            except Exception as exc:          # network down, rate limited...
                log.info("art lookup via %s failed: %s", source.__name__, exc)
                failed = True
                continue
            if url:
                break
        if url or not failed:                 # don't cache a miss caused by an outage
            with self._lock:
                self._cache[self.key(artist, title)] = {"url": url, "t": int(time.time())}
                self._save_locked()
        return url

    def _save_locked(self) -> None:
        try:
            tmp = self.cache_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._cache, f, indent=0)
            os.replace(tmp, self.cache_path)
        except OSError:
            pass
