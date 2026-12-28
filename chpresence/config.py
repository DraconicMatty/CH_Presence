"""Settings: one human-readable JSON file that travels with the app.

Settings live in a plain JSON file next to the executable (portable,
easy to back up or hand-edit) rather than the registry. If that folder isn't
writable (e.g. the exe was dropped in Program Files) we fall back to
%APPDATA%\\CHPresence so saving never silently fails.

Defaults are deep-merged under whatever is on disk, so adding a new setting in a
later version just appears with its default; nothing on disk needs migrating.
"""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile

from . import APP_ID

SETTINGS_NAME = f"{APP_ID}_settings.json"

# Template placeholders are documented in templates.FIELDS. "[...]" is an
# optional group: it disappears unless every {field} inside it has a value.
SETTINGS_VERSION = 2

DEFAULTS: dict = {
    "settings_version": SETTINGS_VERSION,
    "discord_client_id": "",
    # playing | listening | watching | competing. "Playing Clone Hero" shows a
    # timer (time left in the song); "listening" reproduces the YouTube-Music
    # style card, which is the type Discord draws a progress bar for.
    "activity_type": "playing",
    # What your member-list status line names: the app ("Playing Clone Hero"),
    # the details line (the song) or the state line (the artist).
    "status_display": "name",
    "song": {
        "details": "{song}",
        "state": "{artist}[ · {difficulty} {instrument}]",
        "large_text": "[{album}][ ({year})]",
        "small_text": "[{instrument}][ · {difficulty}][ · {modifiers}][ · Best {best_accuracy}]",
    },
    "menu": {
        "enabled": True,
        "details": "Browsing Song Library",
        "state": "[Last played: {last_song}][ · {last_accuracy}]",
        "large_text": "Clone Hero[ · {library} songs]",
        "show_elapsed": True,
        "show_logo": True,
    },
    "results": {
        "enabled": True,
        "seconds": 60,
        "details": "{song}",
        "state": "[{accuracy}][ · {stars}][ · {fc}][ · {new_best}]",
        "small_text": "[{instrument} · {difficulty}][ · {score} pts]",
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
    # instrument = badge from the icon pack you upload to your Discord app;
    # source = the song's source-game icon (no upload needed); none
    "small_image": "instrument",
    "use_art_assets": True,
    # Album art from the song's folder, posted to the user's own Discord webhook
    # (localart.py). Off by default: it posts one image per new song.
    "local_art": {"enabled": False, "webhook_url": ""},
    "instrument_ids": {},           # learned scoredata.bin instrument ids (see scoredata.py)
    "buttons": [
        {"enabled": False, "label": "Find on YouTube",
         "url": "https://www.youtube.com/results?search_query={artist}+{song}"},
        {"enabled": False, "label": "", "url": ""},
    ],
    # Instrument/difficulty can't be read live (CH only reports them when a song
    # ends), so: "last" = whatever you played last, "fixed" = always the values
    # below, "hide" = leave them out.
    "part_source": "last",
    "fixed_instrument": "ProDrums",
    "fixed_difficulty": "Expert",
    "profile_name": "",             # whose scorestats entry to follow; "" = first local human
    "ch_data_dir": "",              # override; "" = auto-detect
    "last_ch_exe": "",              # remembered so setup checks work while CH is closed
    "start_hidden": True,           # launch to the tray without opening the window
    "paused": False,
    # Test mode: last choices (Status page). length = full | 60 | 30 (seconds)
    "test": {
        "song": "Coalescence & Segmentation",
        "instrument": "ProDrums",
        "difficulty": "Expert",
        "double_kick": True,
        "length": "60",
    },
}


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


def state_dir() -> str:
    """Folder for settings, art cache and log: next to the app if writable."""
    here = app_dir()
    if _writable(here):
        return here
    base = os.environ.get("APPDATA") or os.path.expanduser("~/.config")
    folder = os.path.join(base, APP_ID)
    os.makedirs(folder, exist_ok=True)
    return folder


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for key, val in over.items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], val)
        else:
            out[key] = val
    return out


class Config:
    """Dict-backed settings with dotted-path access ("song.details")."""

    def __init__(self, path: str | None = None):
        self.path = path or os.path.join(state_dir(), SETTINGS_NAME)
        self.data = copy.deepcopy(DEFAULTS)
        self.load_error = ""
        self.load()

    def load(self) -> None:
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8-sig") as f:
                on_disk = json.load(f)
            if isinstance(on_disk, dict):
                self.data = _merge(DEFAULTS, on_disk)
                self._migrate(on_disk)
                # buttons is a list, so _merge replaced it wholesale; pad it
                # back to two rows if the file had fewer.
                btns = self.data.get("buttons") or []
                while len(btns) < 2:
                    btns.append(copy.deepcopy(DEFAULTS["buttons"][len(btns)]))
                self.data["buttons"] = btns[:2]
        except (OSError, ValueError) as exc:
            # Keep defaults but DON'T overwrite the user's file on the next
            # save until they change something, so a typo isn't destroyed.
            self.load_error = f"Couldn't read {os.path.basename(self.path)}: {exc}"

    def _migrate(self, on_disk: dict) -> None:
        """Move OLD DEFAULTS to new ones; values the user chose stay put."""
        version = on_disk.get("settings_version", 1)
        if version < 2:
            if on_disk.get("live_refresh_seconds") == 15:       # v1 default
                self.data["live_refresh_seconds"] = 5
        self.data["settings_version"] = SETTINGS_VERSION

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
        parts = dotted.split(".")
        node = self.data
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        if node.get(parts[-1]) == value:
            return False
        node[parts[-1]] = value
        return True
