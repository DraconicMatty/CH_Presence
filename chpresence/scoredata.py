"""Your saved best scores, for the "previous best" fields. Qt-free, read-only.

scoredata.bin layout:

    4-byte header, u32 song count, then per song:
        16-byte checksum, u8 record count, u24 play count (per SONG),
        records x 16 bytes:
            u16 instrument, u8 difficulty (0 Easy .. 3 Expert),
            u16 accuracy % (whole number, capped at 100),
            u16 playback speed %, u8 stars, u32 reserved, u32 score

The checksum is the same one songcache.bin and scorestats.json carry, so the
song you're playing joins straight to its saved records.

Instrument ids: Pro Drums = 9 is confirmed and Drums = 8 is a best guess.
Rather than guess the rest, `learn()` calibrates from your own plays (and
corrects a wrong guess the same way): when a song ends,
scorestats.json says "ProDrums / Expert scored N" and the matching scoredata
record with score N reveals the id. Learned ids persist in settings.

Note: CH doesn't save No-Fail runs to scoredata.bin, so those never become a
"previous best" (that's CH's rule, not a bug here).
"""
from __future__ import annotations

import json
import os
import struct
from dataclasses import dataclass

DIFFICULTY_IDS = {"easy": 0, "medium": 1, "hard": 2, "expert": 3}
# Confirmed / best-guess ids; learned ids (settings "instrument_ids") win.
DEFAULT_INSTRUMENT_IDS = {"prodrums": 9, "drums": 8}


@dataclass
class Record:
    instrument: int
    difficulty: int
    accuracy: int
    speed: int
    stars: int
    score: int


@dataclass
class SongScores:
    plays: int
    records: list[Record]


def parse(path: str) -> dict[str, SongScores]:
    """{checksum_hex_lower: SongScores}; {} if the layout isn't what we know
    (the records must end at the end of the file, give or take a few bytes of
    padding, or nothing is trusted)."""
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 8:
        return {}
    out: dict[str, SongScores] = {}
    i = 4
    (count,) = struct.unpack_from("<I", data, i)
    i += 4
    if count > 5_000_000:
        return {}
    try:
        for _ in range(count):
            checksum = data[i:i + 16].hex()
            i += 16
            nrec = data[i]
            i += 1
            plays = int.from_bytes(data[i:i + 3], "little")
            i += 3
            recs = []
            for _ in range(nrec):
                inst, diff, acc, speed, stars, _res, score = struct.unpack_from("<HBHHBII", data, i)
                i += 16
                recs.append(Record(inst, diff, min(acc, 100), speed, stars, score))
            out[checksum] = SongScores(plays, recs)
    except (struct.error, IndexError):
        return {}
    if abs(i - len(data)) > 4:
        return {}
    return out


def find(data_dir: str = "", exe: str = "", unity_dir: str = "") -> str:
    """Newest scoredata.bin: the 1.1 standalone keeps it in <install>/GameData,
    installed builds in Unity's data dir."""
    dirs = []
    if exe:
        dirs.append(os.path.join(os.path.dirname(exe), "GameData"))
    if data_dir:
        dirs += [os.path.join(os.path.dirname(data_dir), "GameData"), data_dir]
    if unity_dir:
        dirs.append(unity_dir)
    best, best_m = "", -1.0
    for d in dirs:
        p = os.path.join(d, "scoredata.bin")
        try:
            m = os.path.getmtime(p)
        except OSError:
            continue
        if m > best_m:
            best, best_m = p, m
    return best


class ScoreBook:
    def __init__(self, scores: dict[str, SongScores], learned: dict[str, int] | None = None):
        self.scores = scores
        self.ids = dict(DEFAULT_INSTRUMENT_IDS)
        for name, value in (learned or {}).items():       # from the settings file: trust nothing
            if isinstance(name, str) and isinstance(value, int) and not isinstance(value, bool):
                self.ids[name.lower()] = value

    def song(self, checksum: str) -> SongScores | None:
        return self.scores.get((checksum or "").lower())

    def best(self, checksum: str, instrument: str, difficulty: str) -> Record | None:
        """Best saved record for this song + part. None if never saved, or if
        we don't know the instrument's id yet (better blank than wrong)."""
        song = self.song(checksum)
        return self.best_of(song.records, instrument, difficulty) if song else None

    def best_of(self, records: list[Record], instrument: str, difficulty: str) -> Record | None:
        """The best of `records` for this part (see best())."""
        inst = self.ids.get((instrument or "").lower())
        diff = DIFFICULTY_IDS.get((difficulty or "").lower())
        if inst is None or diff is None:
            return None
        hits = [r for r in records if r.instrument == inst and r.difficulty == diff]
        return max(hits, key=lambda r: r.score) if hits else None

    def learn(self, checksum: str, instrument: str, difficulty: str, score: int) -> int | None:
        """Calibrate an instrument id from a finished song; returns the id if a
        new mapping was learned."""
        song = self.song(checksum)
        diff = DIFFICULTY_IDS.get((difficulty or "").lower())
        if song is None or diff is None or score <= 0 or not instrument:
            return None
        cands = {r.instrument for r in song.records if r.difficulty == diff and r.score == score}
        if len(cands) != 1:
            return None
        inst = cands.pop()
        key = instrument.lower()
        if self.ids.get(key) == inst:
            return None
        self.ids[key] = inst
        return inst


# --------------------------------------------------------------------------
# Source names + icons (sources.txt / icons.json, which CH downloads)
# --------------------------------------------------------------------------

ICON_BASE = "https://sources.clonehero.net/icons/"


class Sources:
    """icon key -> display name ("rb3dlc" -> "Rock Band 3 DLC") and public icon
    URL. Both files sit in CH's Unity data dir; CH refreshes them itself."""

    def __init__(self, unity_dir: str):
        self.names: dict[str, str] = {}
        self.files: dict[str, str] = {}
        try:
            with open(os.path.join(unity_dir, "sources.txt"), "rb") as f:
                for line in f.read().decode("utf-8", "replace").splitlines():
                    if "'='" in line:
                        k, v = line.split("'='", 1)
                        if k.strip():
                            self.names[k.strip().lower()] = v.strip()
        except OSError:
            pass
        try:
            with open(os.path.join(unity_dir, "icons.json"), "rb") as f:
                for item in json.loads(f.read().decode("utf-8", "replace")):
                    name = str(item.get("name") or "")
                    if name:
                        self.files[os.path.splitext(name)[0].lower()] = name
        except (OSError, ValueError, AttributeError, TypeError):
            pass

    def name(self, icon: str) -> str:
        return self.names.get((icon or "").lower(), "")

    def icon_url(self, icon: str) -> str:
        f = self.files.get((icon or "").lower())
        return ICON_BASE + f if f else ""
