"""Settings: one human-readable JSON file that travels with the app.

Settings live in a plain JSON file next to the executable (portable, easy to
back up or hand-edit) rather than the registry. If that folder isn't writable
(e.g. the exe was dropped in Program Files) we fall back to the user's config
folder so saving never silently fails.

Defaults are deep-merged under whatever is on disk, so a setting added in a
later version just appears with its default. Only a CHANGED default needs a
migration: bump SETTINGS_VERSION and move values that still equal the old
default (see _migrate). Text that isn't in a migration table is never rewritten.

The file is hand-editable, so loading trusts nothing: a value of the wrong
type or outside its choices falls back to the default, and a file that can't
be read at all is kept as "<name>.bad" before defaults are saved over it.
"""
from __future__ import annotations

import copy
import functools
import json
import math
import os
import shutil
import sys
import tempfile

from . import APP_ID, chdata
from .presets import GAME_NAME, LAST_PLAYED, PART, RESULTS_HOVER, SONG_HOVER

SETTINGS_NAME = f"{APP_ID}_settings.json"
SETTINGS_VERSION = 13

# Template placeholders are documented in templates.FIELDS; the syntax ("[...]"
# optional groups, " · " lists) is in the templates module docstring.
DEFAULTS: dict = {
    "settings_version": SETTINGS_VERSION,
    "discord_client_id": "",
    # playing | listening. "Playing Clone Hero" shows a timer (time left in
    # the song); "listening" is the type Discord draws a progress bar for.
    "activity_type": "playing",
    # Text defaults, settled on after testing on a real Discord profile. Each
    # is the first preset of its line (presets.py).
    # "name" is the Status Line: what follows "Playing" in the member list and
    # heads the card.
    "song": {
        "name": GAME_NAME,
        "details": "{song} – {artist}",
        "state": PART,
        "large_text": "[{album}][ ({year})]",
        "small_text": SONG_HOVER,
    },
    "menu": {
        "enabled": True,
        "name": GAME_NAME,
        "details": "Choosing Song[ ({session_songs} Plays This Session)]",
        "state": PART,
        "large_text": LAST_PLAYED,
        "show_elapsed": True,
        "show_logo": True,
    },
    "results": {
        "enabled": True,
        "seconds": 30,
        "name": GAME_NAME,
        "details": "{song} – {artist}",
        "state": "Result: [{accuracy} ({difficulty} · {instrument} · {modifiers})]",
        "small_text": RESULTS_HOVER,
    },
    "show_progress": True,          # start+end timestamps (progress bar / time left)
    # Live fields ({time}, {progress}...) are re-sent this often. Discord allows
    # 5 updates per 20 s (one per 4 s, which the worker enforces); the timer and
    # progress bar animate on their own without any updates.
    "live_refresh_seconds": 5,
    # album = online cover (falls back to the source icon, then the CH icon);
    # source = the song's source-game/pack icon; clonehero; custom; none
    "large_image": "album",
    "custom_image_url": "",
    # instrument = one of the badges you upload to your Discord application;
    # source = the song's source-game icon (no upload needed); none
    "small_image": "instrument",
    "use_art_assets": True,
    # Album art from the song's folder, posted to the user's own Discord webhook
    # (localart.py). Off by default: it posts one image per new song.
    "local_art": {"enabled": False, "webhook_url": ""},
    "instrument_ids": {},           # learned scoredata.bin instrument ids (see scoredata.py)
    # Which link buttons show under the card. Switches only: the labels and
    # addresses are fixed in presence.LINK_BUTTONS and are never read from here.
    "buttons": {"youtube": False, "spotify": False},
    # Instrument/difficulty can't be read live (CH only reports them when a song
    # ends), so: "last" = whatever you played last, "fixed" = always the values
    # below, "hide" = leave them out. "last" suits any instrument out of the
    # box; a fixed part would show Pro Drums to a guitarist until changed.
    "part_source": "last",
    "fixed_instrument": "ProDrums",
    "fixed_difficulty": "Expert",
    "fixed_modifier": "",           # one modifier for the fixed part, e.g. "DoubleKick" ("" = none)
    "profile_name": "",             # whose scorestats entry to follow; "" = first local human
    "ch_data_dir": "",              # override; "" = auto-detect
    "last_ch_exe": "",              # remembered so setup checks work while CH is closed
    "start_hidden": False,          # launch to the tray without opening the window (a login launch always does)
    "log_file": True,               # write CHPresence.log next to the settings
    "paused": False,
    # Demo Mode: last choices (Status page). length = full | 60 | 30 (seconds);
    # modifier = one of chdata.modifier_choices(instrument) or "". The preview
    # cards use this song and part too.
    "test": {
        "song": "Saurian King",
        "instrument": "ProDrums",
        "difficulty": "Expert",
        "modifier": "DoubleKick",
        "length": "full",
    },
}

# ---------------------------------------------------------------- migrations
# Each table maps OLD default / preset text to its replacement, per setting.

_PART_V3 = "[{difficulty} · {instrument}[ · {modifiers}]]"   # same output as PART, before lists

# v2 -> v3: dotted "Difficulty · Instrument" and the first tested set of defaults.
_V3_UPGRADES: dict[str, dict[str, str]] = {
    "song.details": {"{song}[ · {difficulty} {instrument}]": "{song}[ · {difficulty} · {instrument}]"},
    "song.state": {"{artist}[ · {difficulty} {instrument}]": _PART_V3,
                   "[{difficulty} {instrument}]": "[{difficulty} · {instrument}]",
                   "[{difficulty} {instrument}][ · {modifiers}]": _PART_V3},
    "song.small_text": {"[{difficulty} {instrument}]": "[{difficulty} · {instrument}]"},
    "menu.details": {"Browsing Song Library": "Choosing Song[ (Previous: {last_song})]"},
    "menu.state": {"[Last played: {last_song}][ · {last_accuracy}]": _PART_V3},
    "menu.large_text": {"Clone Hero[ · {library} songs]": "[{session_songs} songs played this session]"},
    "results.state": {
        "[{accuracy}][ · {stars}][ · {fc}][ · {new_best}]":
            "Results: {accuracy}[ ({difficulty} · {instrument}[ · {modifiers}])]",
        "[{difficulty} {instrument}][ · {accuracy}]": "[{difficulty} · {instrument}][ · {accuracy}]"},
    "results.small_text": {"[{instrument} · {difficulty}][ · {score} pts]": "[{accuracy}][ · {stars}]"},
}

# v3 -> v4: revised defaults.
_V4_UPGRADES: dict[str, dict[str, str]] = {
    "song.state": {_PART_V3: PART},
    "menu.state": {_PART_V3: PART},
    "menu.details": {"Choosing Song[ (Previous: {last_song})]":
                     "Choosing Song[ ({session_songs} Plays This Session)]"},
    "results.state": {"Results: {accuracy}[ ({difficulty} · {instrument}[ · {modifiers}])]":
                      "Result: [{accuracy} ({difficulty} · {instrument} · {modifiers})]"},
}

# v4 -> v5: preset text in Title Case, to match its dropdown label.
_TITLE_CASE_V5 = {
    "[Played {plays} times]": "[Played {plays} Times]",
    "[{accuracy}][ · {notes} notes]": "[{accuracy}][ · {notes} Notes]",
    "[{accuracy}][ · {streak} streak]": "[{accuracy}][ · {streak} Streak]",
    "[{notes} notes]": "[{notes} Notes]",
    "[Best streak {streak}]": "[Best Streak {streak}]",
    "In the menus": "In the Menus",
    "Picking a song": "Picking a Song",
    "Browsing [{library} ]songs": "Browsing [{library} ]Songs",
    "In the menus[ · {session_songs} songs played]": "In the Menus[ · {session_songs} Songs Played]",
    "In the menus[ · {session_time}]": "In the Menus[ · {session_time}]",
    "[Last played: {last_song}]": "[Last Played: {last_song}]",
    "[Last played: {last_song}][ · {last_accuracy}]": "[Last Played: {last_song}][ · {last_accuracy}]",
    "[{session_songs} songs this session]": "[{session_songs} Songs This Session]",
    "[{library} songs in the library]": "[{library} Songs in the Library]",
    "[Last score: {last_score}]": "[Last Score: {last_score}]",
    "[{session_songs} songs played this session]": "[{session_songs} Songs Played This Session]",
    "Clone Hero[ · {library} songs]": "Clone Hero[ · {library} Songs]",
    "[{library} songs]": "[{library} Songs]",
}
_V5_UPGRADES: dict[str, dict[str, str]] = dict.fromkeys(
    ("song.large_text", "results.state", "results.small_text", "menu.details", "menu.state", "menu.large_text"),
    _TITLE_CASE_V5)

# v5 -> v6: "Song – Artist" first lines and the Last Played hover.
_V6_UPGRADES: dict[str, dict[str, str]] = {
    "song.details": {"{song}": "{song} – {artist}"},
    "results.details": {"{song}": "{song} – {artist}"},
    "menu.large_text": {"[{session_songs} Songs Played This Session]": LAST_PLAYED},
}

# v6 -> v7: Demo Mode stopped offering the built-in songs that have no album
# cover at the Cover Art Archive. A saved choice of one moves to the default.
_V7_REMOVED_TEST_SONGS = (
    "Coalescence & Segmentation",
    "Discovery",
    "Embrace",
    "Flamewall",
    "Fool Around",
    "Gone (feat. Rasmus Bom Andersen)",
    "i ws nvr yr grlfrnd",
    "Power On (feat. Charlie N Thompson & Nic Zayas)",
    "Resurrection",
    "The Paranoia",
)

# v7 -> v8: the Last Played hover without its brackets becomes the preset
# (same text; it hides until a song is played).
_V8_UPGRADES: dict[str, dict[str, str]] = {
    "menu.large_text": {
        "Last Played: {last_song} · {last_accuracy} ({difficulty} · {instrument} · {modifiers})": LAST_PLAYED},
}

# v8 -> v9: the small image hovers say how often a song was played and its
# best result, and the full result. Also the same lines without brackets.
_V9_UPGRADES: dict[str, dict[str, str]] = {
    "song.small_text": {
        "[{instrument}][ · {difficulty}][ · {modifiers}][ · Best {best_accuracy}]": SONG_HOVER,
        "Played {plays} times. (Best result: {best_accuracy} · {best_stars} · {best_score})": SONG_HOVER},
    "results.small_text": {
        "[{accuracy}][ · {stars}]": RESULTS_HOVER,
        "Full stats: {accuracy} · {stars} · {score}": RESULTS_HOVER},
}


# v10 -> v11: the song's small image hover without the brackets round its
# best result (see presets.SONG_HOVER).
_V11_UPGRADES: dict[str, dict[str, str]] = {
    "song.small_text": {
        "[Played {plays} times.][ (Best result: {best_accuracy} · {best_stars} · {best_score})]": SONG_HOVER},
}

# v12 -> v13: the Status Line always carries a name. Empty used to mean
# "Discord's application name", which the setup steps had the user make
# "Clone Hero"; they now have it "CH Presence", so empty becomes the game's.
_V13_UPGRADES: dict[str, dict[str, str]] = {
    f"{phase}.name": {"": GAME_NAME} for phase in ("song", "results", "menu")
}


# v11 -> v12: the link buttons became two switches. Until then each was a row
# with a label and an address of the user's own; a row that was switched on
# carries over only if its address was still one of the two searches.
_V11_BUTTON_ADDRESSES = {
    "youtube": "https://www.youtube.com/results?search_query={artist}+{song}",
    "spotify": "https://open.spotify.com/search/{artist}%20{song}",
}


def _button_switches(rows: list) -> dict[str, bool]:
    switches = dict.fromkeys(_V11_BUTTON_ADDRESSES, False)
    for row in rows:
        if isinstance(row, dict) and row.get("enabled") is True:
            for key, address in _V11_BUTTON_ADDRESSES.items():
                if row.get("url") == address:
                    switches[key] = True
    return switches


def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _writable(folder: str) -> bool:
    try:
        fd, probe = tempfile.mkstemp(dir=folder, prefix=".probe")
        os.close(fd)
        os.remove(probe)
        return True
    except OSError:
        return False


@functools.lru_cache(maxsize=1)
def state_dir() -> str:
    """Folder for settings, art cache and log: next to the app if writable.
    Decided once per run, so the files can't move mid-session."""
    here = app_dir()
    in_bundle = sys.platform == "darwin" and getattr(sys, "frozen", False)   # replaced on update
    if not in_bundle and _writable(here):
        return here
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = (os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME")
                or os.path.expanduser("~/.config"))
    folder = os.path.join(base, APP_ID)
    os.makedirs(folder, exist_ok=True)
    return folder


def _same_kind(default, value) -> bool:
    """Whether a value read from disk can stand in for this default."""
    if isinstance(default, bool) or isinstance(value, bool):
        return isinstance(default, bool) and isinstance(value, bool)
    if isinstance(default, (int, float)):
        return isinstance(value, (int, float))
    return isinstance(value, type(default))


def _merge(base: dict, over: dict) -> dict:
    """Defaults overlaid with the file's values. A value of the wrong type (a
    hand-edit gone wrong, like text where a number belongs) keeps the default
    rather than breaking the app later. Unknown keys are kept."""
    out = copy.deepcopy(base)
    for key, value in over.items():
        if key not in out:
            out[key] = value
        elif isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _merge(out[key], value)
        elif _same_kind(out[key], value):
            out[key] = value
    return out


# Settings with a fixed set of values, and numbers with a range (the same
# ones the settings window offers). A hand-edit outside them falls back to the
# default or the nearest limit, so the window and the card can't disagree.
_CHOICES: dict[str, tuple[str, ...]] = {
    "activity_type": ("playing", "listening"),
    "large_image": ("album", "source", "clonehero", "custom", "none"),
    "small_image": ("instrument", "source", "none"),
    "part_source": ("last", "fixed", "hide"),
    "fixed_instrument": tuple(chdata.INSTRUMENT_CHOICES),
    "fixed_difficulty": tuple(chdata.DIFFICULTIES),
    "test.instrument": tuple(chdata.INSTRUMENT_CHOICES),
    "test.difficulty": tuple(chdata.DIFFICULTIES),
    "test.length": ("full", "60", "30"),
}
_RANGES: dict[str, tuple[int, int]] = {"live_refresh_seconds": (5, 120), "results.seconds": (5, 600)}


def _default(dotted: str):
    node = DEFAULTS
    for part in dotted.split("."):
        node = node[part]
    return node


class Config:
    """Dict-backed settings with dotted-path access ("song.details")."""

    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(state_dir(), SETTINGS_NAME)
        self.data = copy.deepcopy(DEFAULTS)
        self.load_error = ""        # set when the file existed but couldn't be read
        self.load()

    def load(self) -> None:
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, encoding="utf-8-sig") as f:
                on_disk = json.load(f)
            if not isinstance(on_disk, dict):
                raise ValueError("it isn't a settings file")
        except (OSError, ValueError) as exc:
            # Defaults are in use and the next save replaces the file, so keep
            # a copy first: one typo shouldn't cost someone their settings.
            name = os.path.basename(self.path)
            kept = self._keep_unreadable()
            self.load_error = f"{name} couldn't be read, so default settings are in use.\n\n{exc}"
            if kept:
                self.load_error += f"\n\nThe old file was kept as {os.path.basename(kept)}."
            return
        if isinstance(on_disk.get("discord_client_id"), int):      # pasted without quotes
            on_disk["discord_client_id"] = str(on_disk["discord_client_id"])
        if isinstance(on_disk.get("buttons"), list):                # the rows of v11 and earlier
            on_disk["buttons"] = _button_switches(on_disk["buttons"])
        self.data = _merge(DEFAULTS, on_disk)
        version = on_disk.get("settings_version", 1)
        self._migrate(version if isinstance(version, int) and not isinstance(version, bool) else 1)
        self._sanitize()

    def _keep_unreadable(self) -> str:
        bad = self.path + ".bad"
        try:
            shutil.copy2(self.path, bad)
            return bad
        except OSError:
            return ""

    def _sanitize(self) -> None:
        """Bring hand-edited values back inside what the app offers."""
        for key, allowed in _CHOICES.items():
            if self.get(key) not in allowed:
                self.set(key, _default(key))
        for key, (low, high) in _RANGES.items():
            value = self.get(key)
            if not math.isfinite(value):         # NaN and Infinity are valid in a JSON file
                value = _default(key)
            self.set(key, int(min(max(value, low), high)))

    def _migrate(self, version: int) -> None:
        """Move OLD DEFAULTS to new ones; values the user chose stay put."""
        if version < 2 and self.data.get("live_refresh_seconds") == 15:      # the v1 default
            self.data["live_refresh_seconds"] = 5
        for introduced, upgrades in ((3, _V3_UPGRADES), (4, _V4_UPGRADES), (5, _V5_UPGRADES),
                                    (6, _V6_UPGRADES), (8, _V8_UPGRADES), (9, _V9_UPGRADES),
                                    (11, _V11_UPGRADES)):
            if version < introduced:
                self._upgrade_text(upgrades)
        if version < 4:
            self._migrate_modifier_ticks()
        if version < 7 and self.get("test.song") in _V7_REMOVED_TEST_SONGS:
            self.set("test.song", DEFAULTS["test"]["song"])
        if version < 8:
            self._migrate_v8_defaults()
        if version < 10:
            self._migrate_status_line()
        if version < 13:                    # after v10, which can leave a name empty
            self._upgrade_text(_V13_UPGRADES)
        self.data["settings_version"] = SETTINGS_VERSION

    def _upgrade_text(self, upgrades: dict[str, dict[str, str]]) -> None:
        for key, table in upgrades.items():
            replacement = table.get(self.get(key))
            if replacement is not None:
                self.set(key, replacement)

    def _migrate_status_line(self) -> None:
        """v10: the Status Line became a line of its own (<phase>.name). It
        used to be a choice of the app's name or one of the card's two lines;
        a file that chose a line gets that line's text, so the status reads
        as it did."""
        followed = self.data.pop("status_display", "name")
        if followed not in ("details", "state"):
            return
        for phase in ("song", "results", "menu"):
            if self.get(f"{phase}.name") in ("", GAME_NAME):        # unset: a v9 file has no name
                self.set(f"{phase}.name", self.get(f"{phase}.{followed}") or "")

    def _migrate_v8_defaults(self) -> None:
        """v8: results stay up 30 seconds and the window opens on launch.
        Only values still at the old default move."""
        if self.get("results.seconds") == 60:
            self.set("results.seconds", 30)
        if self.data.get("start_hidden") is True:
            self.data["start_hidden"] = False

    def _migrate_modifier_ticks(self) -> None:
        """v4: the drums-only "2x Kick" ticks became a modifier choice per part."""
        if self.data.pop("fixed_double_kick", False):
            self.data["fixed_modifier"] = "DoubleKick"
        test = self.data.get("test")
        if isinstance(test, dict) and "double_kick" in test:
            kick = test.pop("double_kick")
            drums = test.get("instrument") in ("Drums", "ProDrums")
            test["modifier"] = "DoubleKick" if kick and drums else ""

    def save(self) -> None:
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2, ensure_ascii=False)
            f.write("\n")
        os.replace(tmp, self.path)     # atomic: a crash never leaves half a file

    def get(self, dotted: str, default=None):
        node = self.data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, dotted: str, value) -> bool:
        """Set a value; returns True if it actually changed."""
        *parents, leaf = dotted.split(".")
        node = self.data
        for part in parents:
            node = node.setdefault(part, {})
        if node.get(leaf) == value:
            return False
        node[leaf] = value
        return True
