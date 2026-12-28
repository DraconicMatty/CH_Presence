"""Write synthetic Clone Hero data files in CH 1.1's real binary formats.

Used by tests (parser round-trips that run anywhere, including CI) and by
tools/readme_shots.py (screenshots that contain no personal data). The layouts
mirror the readers in chpresence/songcache.py and chpresence/scoredata.py,
which were verified against real Clone Hero 1.1 files.
"""
from __future__ import annotations

import hashlib
import struct

CACHE_VERSION = 20260219


def _str(s: str) -> bytes:
    raw = s.encode("utf-8")
    n, out = len(raw), bytearray()
    while True:                                  # .NET 7-bit varint length
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            break
    return bytes(out) + raw


def checksum_for(song: str, artist: str, charter: str = "") -> str:
    """Stable fake 16-byte chart checksum (hex) for a fixture song."""
    return hashlib.md5(f"{song}|{artist}|{charter}".encode()).hexdigest()


def write_songcache(path: str, songs: list[dict]) -> None:
    """songs: dicts with song, artist, album, genre, year, charter, playlist,
    length_ms, path, icon, and optional checksum (hex)."""
    keys = ("song", "artist", "album", "genre", "year", "charter", "playlist")
    tables: list[list[str]] = [[] for _ in keys]
    index: list[dict[str, int]] = [{} for _ in keys]

    def idx(t: int, value: str) -> int:
        if value not in index[t]:
            index[t][value] = len(tables[t])
            tables[t].append(value)
        return index[t][value]

    records = []
    for s in songs:
        ids = [idx(t, s.get(k, "")) for t, k in enumerate(keys)]
        records.append((s, ids))
    out = bytearray(struct.pack("<I", CACHE_VERSION) + bytes(16))
    for t, items in enumerate(tables):
        out += struct.pack("<BI", t, len(items))
        for it in items:
            out += _str(it)
    out += struct.pack("<I", len(records))
    for s, ids in records:
        chart_path = s.get("path") or f"c:\\games\\clone hero\\songs\\{s['artist']} - {s['song']}\\notes.chart"
        out += _str(chart_path)
        out += bytes(16)                                         # two timestamps
        out += _str(chart_path.replace("/", "\\").rsplit("\\", 1)[-1])
        out += bytes([1, 0])
        out += struct.pack("<7I", *ids)
        out += b"\xff" * 22                                      # intensities
        out += struct.pack("<i", int(s.get("preview_ms", 30000)))
        out += _str(s.get("icon", ""))
        out += struct.pack("<HH", 16000, 16000)
        out += bytes(5)
        out += struct.pack("<I", int(s.get("length_ms", 0)))
        out += bytes(8)
        cs = s.get("checksum") or checksum_for(s["song"], s["artist"], s.get("charter", ""))
        out += bytes.fromhex(cs)
    with open(path, "wb") as f:
        f.write(out)


def write_scoredata(path: str, songs: dict[str, tuple[int, list[tuple]]]) -> None:
    """songs: {checksum_hex: (plays, [(instrument_id, difficulty_id, accuracy,
    speed, stars, score), ...])}."""
    out = bytearray(bytes(4) + struct.pack("<I", len(songs)))
    for cs, (plays, recs) in songs.items():
        out += bytes.fromhex(cs)
        out += bytes([len(recs)]) + int(plays).to_bytes(3, "little")
        for inst, diff, acc, speed, stars, score in recs:
            out += struct.pack("<HBHHBII", inst, diff, acc, speed, stars, 0, score)
    with open(path, "wb") as f:
        f.write(out)
