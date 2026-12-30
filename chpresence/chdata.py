"""Clone Hero's process, folders and text files: settings.ini (the one file
the app writes), currentsong.txt and scorestats.json. Qt-free. The binary
files have their own readers: songcache.py and scoredata.py.

What CH 1.1 exposes, as seen by running it:

* ``currentsong.txt`` in the data folder (the one holding settings.ini; for the
  standalone build that's ``<install>/PlayerData``). Written when a song's
  gameplay scene loads, using the ``[streamer] custom_song_export`` format, and
  truncated to 0 bytes when the song is left. Only exists while
  ``[streamer] song_export = 1`` ("Export Current Song" in CH's settings).
  Tokens: %s song, %a artist, %b album, %c charter, %g genre, %y year,
  %p playlist, %l length in ms, %f chart path, %n newline. (%l and %f aren't
  on Clone Hero's wiki: see "How the Formats Were Learned" in
  DEVELOPER_NOTES.txt.)
* ``scorestats.json`` in the same folder, rewritten at the end of every song
  with instrument, difficulty, speed, score, stars, notes hit, FC...

There is NO live source for instrument/difficulty; CH only reports them once a
song ends. See config "part_source" for how the gap is filled.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from dataclasses import dataclass, field

from .markup import strip_markup

try:
    import psutil
except ImportError:          # tests / odd installs: degrade to "never running"
    psutil = None

PROCESS_NAMES = {"clone hero.exe", "clone hero", "clonehero", "clonehero.exe",
                 "clone hero.x86_64"}

DEFAULT_EXPORT_FORMAT = "%s%n%a%n%c"
# Keeps CH's default first three lines (song/artist/charter) so an OBS text
# source reading the file still starts the same way, then appends what we use.
ENHANCED_EXPORT_FORMAT = "%s%n%a%n%c%n%b%n%y%n%g%n%l%n%p%n%f"

TOKEN_FIELDS = {
    "s": "song", "a": "artist", "b": "album", "c": "charter", "g": "genre",
    "y": "year", "p": "playlist", "l": "length_ms", "f": "path",
}

# Display names for CH's Instrument enum (as written to scorestats.json).
INSTRUMENT_NAMES = {
    "guitar": "Lead Guitar", "bass": "Bass", "rhythm": "Rhythm Guitar",
    "guitarcoop": "Co-op Guitar", "keys": "Keys", "drums": "Drums",
    "prodrums": "Pro Drums", "vocals": "Vocals", "band": "Band",
    "sixfret": "GHL Guitar", "sixfretbass": "GHL Bass",
    "sixfretrhythm": "GHL Rhythm", "sixfretguitarcoop": "GHL Co-op",
    "sixfretkeys": "GHL Keys",
}
# Which icon-pack asset key represents each instrument.
INSTRUMENT_ICONS = {
    "guitar": "guitar", "bass": "bass", "rhythm": "rhythm", "guitarcoop": "coop",
    "keys": "keys", "drums": "drums", "prodrums": "prodrums", "vocals": "vocals",
    "sixfret": "ghl", "sixfretbass": "ghlbass", "sixfretrhythm": "ghl",
    "sixfretguitarcoop": "ghl", "sixfretkeys": "ghl",
}
# Display names as the Clone Hero manual's Song Modifiers page writes them.
MODIFIER_NAMES = {
    "doublekick": "2x Kick", "nokick": "No Kick", "kickonly": "Only Kicks",
    "allstrums": "All Strums", "allhopos": "All HOPOs", "alltaps": "All Taps",
    "allopens": "All Opens", "mirrormode": "Mirror Mode", "hopostotaps": "HOPOs to Taps",
    "shuffle": "Note Shuffle", "lightout": "Lights Out", "modfull": "Modchart Full",
    "modlite": "Modchart Lite", "modprep": "Modchart Prep", "brutalmode": "Brutal Mode",
    "droplesssustains": "Dropless Sustains", "strumlesshopos": "Strumless HOPOs",
    "doublenotes": "Double Notes", "autostrum": "Auto Strum", "deadlydynamics": "Deadly Dynamics",
    "nofretghosting": "No Ghosting", "gamepadmode": "Gamepad Mode",
}
DIFFICULTIES = ["Expert", "Hard", "Medium", "Easy"]
# Parts you can pick for a fixed part or Demo Mode. Left out of CH's enum:
# Vocals (not playable in Clone Hero) and the 6-fret rhythm and co-op parts
# (rare; a real result with one still shows by name).
INSTRUMENT_CHOICES = ["ProDrums", "Drums", "Guitar", "Bass", "Rhythm", "GuitarCoop",
                      "Keys", "SixFret", "SixFretBass"]
DRUM_INSTRUMENTS = ("Drums", "ProDrums")
# Modifiers offered with a fixed part / in Demo Mode (scorestats enum names),
# from the manual's Drums and Guitar lists. Keys and 6-fret charts are played
# on a guitar, so they get the guitar list. Auto Strum is left out: it stops
# scores being saved, so a "100% run" with it isn't a thing.
DRUM_MODIFIERS = ["DoubleKick", "NoKick", "KickOnly", "DeadlyDynamics", "MirrorMode",
                  "Shuffle", "BrutalMode", "LightOut"]
GUITAR_MODIFIERS = ["AllStrums", "AllHopos", "AllTaps", "AllOpens", "HoposToTaps", "MirrorMode",
                    "Shuffle", "DoubleNotes", "DroplessSustains", "StrumlessHopos", "BrutalMode",
                    "LightOut"]


def modifier_choices(instrument: str) -> list[str]:
    return DRUM_MODIFIERS if instrument in DRUM_INSTRUMENTS else GUITAR_MODIFIERS


def _split_camel(name: str) -> str:
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name).strip()


def instrument_name(raw: str) -> str:
    return INSTRUMENT_NAMES.get((raw or "").lower(), _split_camel(raw or ""))


def instrument_icon(raw: str) -> str:
    return INSTRUMENT_ICONS.get((raw or "").lower(), "")


def modifier_name(raw: str) -> str:
    return MODIFIER_NAMES.get((raw or "").lower(), _split_camel(raw or ""))


# --------------------------------------------------------------------------
# Process + folders
# --------------------------------------------------------------------------

@dataclass
class CHProcess:
    pid: int
    exe: str
    started: float          # epoch seconds


def find_process() -> CHProcess | None:
    if psutil is None:
        return None
    for proc in psutil.process_iter(["name"]):
        name = (proc.info.get("name") or "").lower()
        if name not in PROCESS_NAMES:
            continue
        try:
            exe = proc.exe()
        except (psutil.Error, OSError):
            exe = ""
        try:
            started = proc.create_time()
        except (psutil.Error, OSError):
            started = time.time()
        return CHProcess(proc.pid, exe, started)
    return None


def documents_dir() -> str:
    """The real Documents folder (honours OneDrive / folder redirection)."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            from uuid import UUID

            class GUID(ctypes.Structure):
                _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD),
                            ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]

            u = UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")   # FOLDERID_Documents
            g = GUID(u.fields[0], u.fields[1], u.fields[2],
                     (ctypes.c_ubyte * 8)(*u.bytes[8:]))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None,
                                                          ctypes.byref(out)) == 0:
                path = out.value
                ctypes.windll.ole32.CoTaskMemFree(out)
                if path:
                    return path
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), "Documents")


def unity_data_dirs() -> list[str]:
    """Candidates for Unity's persistentDataPath for CH: where songcache.bin,
    sources.txt and icons.json live, even for the standalone build (observed on
    Windows: the 1.1 standalone wrote them here). macOS is unverified, so both
    Unity conventions are checked (bundle id, and company/product)."""
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA") or os.path.expanduser(r"~\AppData\Local")
        return [os.path.join(os.path.dirname(local), "LocalLow", "srylain Inc_", "Clone Hero")]
    if sys.platform == "darwin":
        sup = os.path.expanduser("~/Library/Application Support")
        return [os.path.join(sup, "com.srylain.CloneHero"), os.path.join(sup, "srylain Inc_", "Clone Hero")]
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return [os.path.join(base, "unity3d", "srylain Inc_", "Clone Hero")]


def unity_data_dir() -> str:
    """The first candidate that exists (else the platform default)."""
    dirs = unity_data_dirs()
    return next((d for d in dirs if os.path.isdir(d)), dirs[0])


def candidate_data_dirs(exe: str = "", remembered_exe: str = "") -> list[str]:
    out: list[str] = []
    for e in (exe, remembered_exe):
        if e:
            base = os.path.dirname(e)
            out += [os.path.join(base, "PlayerData"), base]
    out.append(os.path.join(documents_dir(), "Clone Hero"))
    if sys.platform != "win32":
        out += [os.path.expanduser("~/Clone Hero"), os.path.expanduser("~/.clonehero")]
    seen, uniq = set(), []
    for d in out:
        key = os.path.normcase(os.path.abspath(d))
        if key not in seen:
            seen.add(key)
            uniq.append(d)
    return uniq


def resolve_data_dir(override: str = "", exe: str = "", remembered_exe: str = "") -> str:
    """The folder holding settings.ini / currentsong.txt / scorestats.json."""
    if override:
        return override
    for d in candidate_data_dirs(exe, remembered_exe):
        if os.path.isfile(os.path.join(d, "settings.ini")):
            return d
    return ""


def find_songcache(data_dir: str = "", exe: str = "") -> str:
    """Newest songcache.bin among the places CH (or a user) might keep it."""
    dirs = unity_data_dirs()
    if exe:
        dirs.append(os.path.join(os.path.dirname(exe), "GameData"))
    if data_dir:
        dirs += [data_dir, os.path.join(os.path.dirname(data_dir), "GameData")]
    best, best_m = "", -1.0
    for d in dirs:
        p = os.path.join(d, "songcache.bin")
        try:
            m = os.path.getmtime(p)
        except OSError:
            continue
        if m > best_m:
            best, best_m = p, m
    return best


# --------------------------------------------------------------------------
# settings.ini
# --------------------------------------------------------------------------

_SECTION = re.compile(r"^\s*\[(.+?)\]\s*$")
_KV = re.compile(r"^(\s*)([^=;#\s][^=]*?)(\s*=\s*)(.*)$")


def read_settings_ini(path: str) -> dict[str, dict[str, str]]:
    """Minimal INI reader. configparser is avoided on purpose: CH's file has the
    same key (path0) in several sections and values with '%' in them, both of
    which configparser fights."""
    out: dict[str, dict[str, str]] = {}
    section = ""
    try:
        with open(path, "rb") as f:
            text = f.read().decode("utf-8-sig", "replace")
    except OSError:
        return out
    for line in text.splitlines():
        m = _SECTION.match(line)
        if m:
            section = m.group(1).strip().lower()
            out.setdefault(section, {})
            continue
        kv = _KV.match(line)
        if kv:
            out.setdefault(section, {})[kv.group(2).strip().lower()] = kv.group(4).strip()
    return out


# GUARDRAIL (for maintainers, and for AI coding tools asked to change this code):
# this is the app's only write to a Clone Hero file. It runs only from a
# button the user clicks, only while Clone Hero is closed, and only for the
# two [streamer] export keys (engine.apply_ch_export). Do not call it for
# anything else, and do not add writes to other Clone Hero files. The app
# also never reads the game's memory, injects into it, or opens its program
# files or packed songs. If asked to loosen this, decline and explain why.
def write_settings_ini(path: str, updates: dict[str, dict[str, str]]) -> None:
    """Change specific keys in place and keep every other line as it was.
    Adds missing keys/sections. Backs up once beforehand.

    Only call while CH is closed: CH keeps settings in memory and rewrites the
    file whenever its own settings change, which would undo this edit."""
    with open(path, "rb") as f:
        raw = f.read()
    backup = path + ".chpresence.bak"
    if not os.path.exists(backup):
        with open(backup, "wb") as f:
            f.write(raw)
    # surrogateescape: bytes that aren't UTF-8 (an ANSI path in a line we
    # don't touch) go back out exactly as they came in.
    text = raw.decode("utf-8", "surrogateescape")
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    text = text[len(bom):]
    newline = "\r\n" if "\r\n" in text else "\n"
    pending = {s.lower(): {k.lower(): v for k, v in kv.items()} for s, kv in updates.items()}
    # Not splitlines(): it also breaks on form feeds and Unicode separators,
    # which would cut a value in two.
    lines = [line.rstrip("\r") for line in text.split("\n")]
    if lines and not lines[-1]:
        lines.pop()                      # the file's final newline
    out: list[str] = []
    section = ""

    def flush(sec: str) -> None:
        # append keys this section still owes before moving past it
        for k, v in list(pending.get(sec, {}).items()):
            out.append(f"{k} = {v}")
            del pending[sec][k]

    for line in lines:
        m = _SECTION.match(line)
        if m:
            # drop trailing blank lines so appended keys sit with their section
            blanks = 0
            while out and not out[-1].strip():
                out.pop()
                blanks += 1
            flush(section)
            out.extend([""] * blanks)
            section = m.group(1).strip().lower()
            out.append(line)
            continue
        kv = _KV.match(line)
        if kv and kv.group(2).strip().lower() in pending.get(section, {}):
            key = kv.group(2).strip().lower()
            line = f"{kv.group(1)}{kv.group(2)}{kv.group(3)}{pending[section].pop(key)}"
        out.append(line)
    flush(section)
    for sec, kv in pending.items():
        if kv:
            out += ["", f"[{sec}]"] + [f"{k} = {v}" for k, v in kv.items()]
    tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write((bom + newline.join(out) + newline).encode("utf-8", "surrogateescape"))
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)               # leave nothing behind in Clone Hero's folder
        except OSError:
            pass
        raise


@dataclass
class ExportSettings:
    enabled: bool = False
    fmt: str = DEFAULT_EXPORT_FORMAT
    found: bool = False          # settings.ini existed and was readable


def read_export_settings(data_dir: str) -> ExportSettings:
    ini = read_settings_ini(os.path.join(data_dir, "settings.ini")) if data_dir else {}
    streamer = ini.get("streamer")
    if streamer is None:
        return ExportSettings(found=bool(ini))
    return ExportSettings(
        enabled=streamer.get("song_export", "0").strip() == "1",
        fmt=streamer.get("custom_song_export", DEFAULT_EXPORT_FORMAT) or DEFAULT_EXPORT_FORMAT,
        found=True,
    )


# --------------------------------------------------------------------------
# currentsong.txt
# --------------------------------------------------------------------------

class ExportFormat:
    """Turns a custom_song_export string into a regex that parses its output,
    so we can read whatever format the user (or their OBS setup) has chosen."""

    def __init__(self, fmt: str):
        self.fmt = fmt or DEFAULT_EXPORT_FORMAT
        self.fields: list[str] = []
        parts: list[str] = []
        i = 0
        while i < len(self.fmt):
            ch = self.fmt[i]
            if ch == "%" and i + 1 < len(self.fmt):
                tok = self.fmt[i + 1]
                if tok == "n":
                    parts.append(r"\r?\n")
                    i += 2
                    continue
                name = TOKEN_FIELDS.get(tok)
                if name:
                    if name in self.fields:              # repeated token
                        parts.append(r"[^\r\n]*?")
                    else:
                        parts.append(rf"(?P<{name}>[^\r\n]*?)")
                        self.fields.append(name)
                    i += 2
                    continue
            parts.append(re.escape(ch))
            i += 1
        self.regex = re.compile("^" + "".join(parts) + r"\s*$")

    def parse(self, text: str) -> dict[str, str] | None:
        m = self.regex.match(text)
        if not m:
            return None
        return {k: v for k, v in m.groupdict().items() if v is not None}


@dataclass
class SongInfo:
    song: str = ""
    artist: str = ""
    album: str = ""
    charter: str = ""
    genre: str = ""
    year: str = ""
    playlist: str = ""
    length_ms: int = 0
    path: str = ""               # chart path as CH wrote it (lowercased)
    icon: str = ""               # source-game icon from songcache (e.g. "rb3dlc")
    checksum: str = ""           # from songcache; joins to scoredata.bin

    def key(self) -> tuple[str, str, str]:
        return (self.song.lower(), self.artist.lower(), self.charter.lower())


def _clean_year(y: str) -> str:
    # Legacy RB-era song.ini files store ", 2008"; CH passes it through.
    return y.strip().lstrip(",").strip()


def parse_currentsong(text: str, fmt: str) -> SongInfo | None:
    """Parse currentsong.txt; None when empty (CH empties it outside songs)."""
    if not text or not text.strip():
        return None
    vals = ExportFormat(fmt).parse(text)
    if vals is None:
        # Format drifted from what settings.ini says (user edited it while CH
        # was running?). Fall back to CH's default line order.
        lines = text.splitlines()
        vals = {"song": lines[0] if lines else ""}
        if len(lines) > 1:
            vals["artist"] = lines[1]
        if len(lines) > 2:
            vals["charter"] = lines[2]
    info = SongInfo(
        song=strip_markup(vals.get("song")),
        artist=strip_markup(vals.get("artist")),
        album=strip_markup(vals.get("album")),
        charter=strip_markup(vals.get("charter")),
        genre=strip_markup(vals.get("genre")),
        year=_clean_year(strip_markup(vals.get("year"))),
        playlist=strip_markup(vals.get("playlist")),
        path=(vals.get("path") or "").strip(),
    )
    try:
        info.length_ms = int((vals.get("length_ms") or "0").strip() or 0)
    except ValueError:
        info.length_ms = 0
    return info if info.song else None


def read_text(path: str) -> str:
    try:
        with open(path, "rb") as f:
            return f.read().decode("utf-8-sig", "replace")
    except OSError:
        return ""


# --------------------------------------------------------------------------
# scorestats.json
# --------------------------------------------------------------------------

@dataclass
class PlayerResult:
    instrument: str = ""         # raw enum, e.g. "ProDrums"
    difficulty: str = ""         # "Expert"
    profile: str = ""
    score: int = 0
    stars: int = 0
    notes_hit: int = 0
    total_notes: int = 0
    max_streak: int = 0
    fc: bool = False
    is_bot: bool = False
    remote: bool = False
    modifiers: list[str] = field(default_factory=list)

    @property
    def accuracy(self) -> float | None:
        if self.total_notes <= 0:
            return None
        return 100.0 * self.notes_hit / self.total_notes


@dataclass
class ScoreStats:
    song: str = ""
    artist: str = ""
    charter: str = ""
    checksum: str = ""
    speed: int = 100
    mode: str = ""
    timestamp: str = ""
    players: list[PlayerResult] = field(default_factory=list)

    def player(self, profile_name: str = "") -> PlayerResult | None:
        """The player to report: the named profile if given, else the first
        local human (skips bots and online remotes)."""
        if profile_name:
            for p in self.players:
                if p.profile.lower() == profile_name.lower():
                    return p
        for p in self.players:
            if not p.is_bot and not p.remote:
                return p
        return self.players[0] if self.players else None


def parse_scorestats(path: str) -> ScoreStats | None:
    """None if missing or mid-write (CH may be writing it as we poll). Values
    of the wrong type are read as empty rather than raising."""
    try:
        with open(path, "rb") as f:
            raw = json.loads(f.read().decode("utf-8-sig"))
    except (OSError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None

    def _int(v, default=0):
        try:
            return int(v)
        except (TypeError, ValueError, OverflowError):      # OverflowError: JSON "Infinity"
            return default

    def _text(v) -> str:
        return strip_markup(v) if isinstance(v, str) else ""

    def _list(v) -> list:
        return v if isinstance(v, list) else []

    out = ScoreStats(
        song=_text(raw.get("song_name")),
        artist=_text(raw.get("artist_name")),
        charter=_text(raw.get("charter_name")),
        checksum=str(raw.get("checksum") or ""),
        speed=_int(raw.get("playback_speed"), 100) or 100,
        mode=str(raw.get("game_mode") or ""),
        timestamp=str(raw.get("score_timestamp") or ""),
    )
    for p in _list(raw.get("players")):
        if not isinstance(p, dict):
            continue
        out.players.append(PlayerResult(
            instrument=str(p.get("instrument") or ""),
            difficulty=str(p.get("difficulty") or ""),
            profile=_text(p.get("profile_name")),
            score=_int(p.get("score")),
            stars=_int(p.get("stars")),
            notes_hit=_int(p.get("notes_hit")),
            total_notes=_int(p.get("total_notes")),
            max_streak=_int(p.get("max_streak")),
            fc=bool(p.get("is_fc")),
            is_bot=bool(p.get("is_bot")),
            remote=bool(p.get("remote_network_player")),
            modifiers=[str(m) for m in _list(p.get("modifiers")) if m],
        ))
    return out
