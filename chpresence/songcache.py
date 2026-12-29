"""Read Clone Hero's songcache.bin for song metadata. Qt-free.

Why: with CH's default export format, currentsong.txt only gives song / artist
/ charter. The cache CH already built has album, year, genre, length and the
song's folder. Length drives the song timer and the progress bar.

Layout (CH 1.1, cache version 20260219; verified against a 15,213-song cache:
every record parsed and the walk ended exactly at EOF, and fields matched each
song.ini byte for byte). Strings are .NET BinaryWriter strings (7-bit varint
length + UTF-8):

    u32 version, 16-byte hash
    7 string tables: u8 tag, u32 count, strings
        (names, artists, albums, genres, years, charters, playlists)
    u32 song count, then per song:
        string chart path; 8+8 timestamps; string chart file name; u8 u8;
        7 x u32 table indices; 22 bytes intensities; i32 preview start ms;
        string icon; u16 album track; u16 playlist track; 5 bytes;
        u32 song length ms; 8 timestamp; 16 checksum

The walk self-checks: if a record doesn't end where the next path begins, or
the file ends inside one (Clone Hero is still writing it), we stop and keep
what parsed; string tables laid out differently give an empty list. A future
format change therefore degrades to "no metadata" rather than wrong metadata.
"""
from __future__ import annotations

import os
import re
import struct
from dataclasses import dataclass

from .markup import strip_markup

_ABS = re.compile(rb"^([A-Za-z]:[\\/]|/|\\\\)")


@dataclass
class CacheEntry:
    song: str
    artist: str
    album: str
    genre: str
    year: str
    charter: str
    playlist: str
    length_ms: int
    path: str
    icon: str
    checksum: str = ""          # hex; the key scoredata.bin / scorestats.json use


def _read_str(data: bytes, p: int) -> tuple[bytes, int]:
    length = shift = 0
    while True:
        b = data[p]
        p += 1
        length |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80:
            break
        if shift > 28:
            raise ValueError("bad string length")
    end = p + length
    if end > len(data):
        raise ValueError("string past EOF")
    return data[p:end], end


def _read_tables(data: bytes) -> tuple[list[list[str]], int, int]:
    """The string tables, the song count and where the first record starts."""
    p = 20
    tables: list[list[str]] = []
    for _ in range(32):                       # table count safety cap
        s, _end = _read_str(data, p + 4)
        if _ABS.match(s):                     # [u32 song count][first path]
            return tables, struct.unpack_from("<I", data, p)[0], p + 4
        p += 1                                # table tag
        (count,) = struct.unpack_from("<I", data, p)
        p += 4
        if count > 5_000_000:
            raise ValueError("absurd table size")
        items = []
        for _ in range(count):
            raw, p = _read_str(data, p)
            items.append(raw.decode("utf-8", "replace"))
        tables.append(items)
    raise ValueError("no song records found")


def parse(path: str) -> list[CacheEntry]:
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 32:
        return []
    try:
        tables, total, p = _read_tables(data)
    except (ValueError, struct.error, IndexError):
        return []
    if len(tables) < 7:
        return []

    def pick(t: int, i: int) -> str:
        tab = tables[t]
        return strip_markup(tab[i]) if 0 <= i < len(tab) else ""

    out: list[CacheEntry] = []
    try:
        for r in range(total):
            raw_path, q = _read_str(data, p)
            q += 16
            _chart, q = _read_str(data, q)
            q += 2
            idx = struct.unpack_from("<7I", data, q)
            q += 28 + 22
            q += 4                            # preview start
            icon, q = _read_str(data, q)
            q += 4 + 5
            (length,) = struct.unpack_from("<I", data, q)
            q += 4 + 8 + 16
            if q > len(data):                 # cut off inside the last record
                break
            checksum = data[q - 16:q].hex()
            if r + 1 < total:
                nxt, _ = _read_str(data, q)
                if not _ABS.match(nxt):       # misaligned: stop, keep what's good
                    break
            p = q
            year = pick(4, idx[4]).lstrip(",").strip()
            out.append(CacheEntry(
                song=pick(0, idx[0]), artist=pick(1, idx[1]), album=pick(2, idx[2]),
                genre=pick(3, idx[3]), year=year, charter=pick(5, idx[5]),
                playlist=pick(6, idx[6]), length_ms=int(length),
                path=raw_path.decode("utf-8", "replace"),
                icon=icon.decode("utf-8", "replace"),
                checksum=checksum,
            ))
    except (ValueError, struct.error, IndexError):
        pass
    return out


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip().lower())


class SongIndex:
    """Lookup by the chart path CH wrote (if the export format includes %f),
    then by (song, artist, charter), then by (song, artist)."""

    def __init__(self, entries: list[CacheEntry], source: str = "", mtime: float = 0.0):
        self.source = source
        self.mtime = mtime
        self.count = len(entries)
        self._full: dict[tuple, CacheEntry] = {}
        self._pair: dict[tuple, CacheEntry | None] = {}
        self._path: dict[str, CacheEntry] = {}
        for e in entries:
            self._full.setdefault((_norm(e.song), _norm(e.artist), _norm(e.charter)), e)
            k = (_norm(e.song), _norm(e.artist))
            # Ambiguous pairs (two charts of one song) map to None: a charter
            # mismatch shouldn't silently pick the wrong chart's length.
            self._pair[k] = None if k in self._pair else e
            self._path[e.path.replace("\\", "/").lower()] = e

    @classmethod
    def load(cls, path: str) -> SongIndex:
        mtime = os.path.getmtime(path)
        return cls(parse(path), path, mtime)

    def find(self, song: str, artist: str, charter: str = "", path: str = "") -> CacheEntry | None:
        if path:
            hit = self._path.get(path.replace("\\", "/").lower())
            if hit:
                return hit
        hit = self._full.get((_norm(song), _norm(artist), _norm(charter)))
        if hit:
            return hit
        return self._pair.get((_norm(song), _norm(artist)))
