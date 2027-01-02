"""Stand-ins for everything around the app, shared by the tools that run it:
a fake Clone Hero install, the mock Discord pipe, generated artwork, and a
sandbox for the files the app writes.

Used by tools/e2e.py, tools/test_ipc.py, tools/readme_shots.py and the UI
tests (tools/ui/), so none of them touches a real Clone Hero install, the real
settings file or log, the Startup folder or the web. Windows only: the fake game is a renamed ping.exe
and the mock Discord is a named pipe.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from urllib.parse import urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import fixtures
from mock_discord import PIPE, MockDiscord
from PySide6.QtCore import QEventLoop, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

from chpresence import icons
from chpresence.scoredata import ICON_BASE

ICON_HOST = urlsplit(ICON_BASE).hostname        # where Clone Hero's icons are served from

# Songs that ship with Clone Hero, as its song cache records them.
SONGS = [
    dict(song="Saurian King", artist="Shadow of Intent", album="Elegy", genre="Symphonic Death Metal",
         year="2022", charter="Clone Hero Charting Team", playlist="Clone Hero", length_ms=326_368, icon="ch"),
    dict(song="Coalescence & Segmentation", artist="ExileLord", album="Neural Noise", genre="Suffering",
         year="2021", charter="ExileLord", playlist="Clone Hero", length_ms=1_200_000, icon="ch"),
    dict(song="Galaxies in Harmony", artist="Jarod Fedele", album="A Collection of Color",
         genre="Progressive Metal", year="2018", charter="Clone Hero Charting Team", playlist="Clone Hero",
         length_ms=553_000, icon="ch"),
]


def pump(seconds: float) -> None:
    """Let Qt run for a while (timers, signals, painting)."""
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


# ---------------------------------------------------------------- Discord

def start_mock_discord(verbose: bool = False) -> MockDiscord:
    """Start the mock Discord pipe, or stop with a clear message if the real
    Discord client already owns the pipe (the tests would then talk to it)."""
    mock = MockDiscord(verbose=verbose)
    mock.start()
    if not mock.ready.wait(5):
        raise SystemExit(f"Couldn't create {PIPE}. Close Discord (and any other test run) first.")
    return mock


# ---------------------------------------------------------------- sandbox

def sandbox(folder: str, unity: str = "") -> str:
    """Point everything the app writes at `folder`: settings, log, caches and
    the Start With Windows shortcut. With `unity`, Clone Hero's own data
    folder (song cache, sources) is looked for only there. Returns the state
    folder the app will use."""
    import chpresence.app as app_mod
    import chpresence.config as config_mod
    import chpresence.engine as engine_mod
    import chpresence.logfile as logfile_mod
    from chpresence import autostart, chdata

    state = os.path.join(folder, "state")
    os.makedirs(state, exist_ok=True)
    for module in (config_mod, engine_mod, app_mod, logfile_mod):
        module.state_dir = lambda: state
    try:        # the window's modules, when Qt widgets are in play
        import chpresence.ui.preview as preview_mod
        import chpresence.ui.settings_window as window_mod
        preview_mod.state_dir = window_mod.state_dir = lambda: state
    except ImportError:
        pass
    startup = os.path.join(folder, "startup")
    os.makedirs(startup, exist_ok=True)
    autostart.entry_path = lambda: os.path.join(startup, "CH Presence.lnk")
    chdata.documents_dir = lambda: folder       # an installed Clone Hero's Documents folder stays out of it
    if unity:
        chdata.unity_data_dir = lambda: unity
        chdata.unity_data_dirs = lambda: [unity]
    return state


# ---------------------------------------------------------------- artwork

def cover_art(seed: str, size: int = 512) -> QPixmap:
    """A generated abstract "album cover", the same for the same seed."""
    h = hashlib.md5(seed.encode()).digest()
    hue = h[0] * 360 // 256
    pm = QPixmap(size, size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, size, size)
    g.setColorAt(0, QColor.fromHsv(hue, 170, 120))
    g.setColorAt(1, QColor.fromHsv((hue + 60) % 360, 200, 35))
    p.fillRect(pm.rect(), g)
    c = QPointF(size * (0.3 + h[1] / 640), size * (0.35 + h[2] / 640))
    for i in range(9, 0, -1):
        rg = QRadialGradient(c, size * 0.08 * i)
        rg.setColorAt(0, QColor.fromHsv((hue + i * 14) % 360, 140, 230, 40))
        rg.setColorAt(1, QColor(0, 0, 0, 0))
        p.setBrush(rg)
        p.setPen(Qt.NoPen)
        p.drawEllipse(c, size * 0.08 * i, size * 0.08 * i)
    p.setPen(QPen(QColor(255, 255, 255, 60), size / 160))
    for i in range(6):
        y = size * (0.62 + i * 0.05)
        path = QPainterPath(QPointF(0, y))
        for x in range(0, size + 1, size // 16):
            path.lineTo(x, y + (h[3 + i] % 30 - 15) * (1 if (x // (size // 16)) % 2 else -1) * size / 512)
        p.drawPath(path)
    p.end()
    return pm


def use_generated_art() -> None:
    """Make the preview draw generated pictures instead of fetching web
    images, so screenshots hold no third-party artwork and need no network."""
    from chpresence.ui import preview

    def get(self, url: str):
        if not url:
            return None
        if url not in self._pix:
            is_icon = urlsplit(url).hostname == ICON_HOST       # the host itself, not text anywhere in the address
            self._pix[url] = icons.placeholder_art(256) if is_icon else cover_art(url)
        return self._pix[url]

    if not hasattr(preview.ImageCache, "real_get"):
        preview.ImageCache.real_get = preview.ImageCache.get        # for tests of the cache itself
    preview.ImageCache.get = get


def fake_cover(artist: str, title: str, *_album) -> str:
    """Stands in for the online album art lookup (see stub_art_lookup)."""
    return f"https://covers.invalid/{artist}/{title}.jpg"


def stub_art_lookup(engine) -> None:
    """Answer album art lookups at once with a made-up URL: no web requests."""
    engine.art.cached = lambda artist, title: (True, fake_cover(artist, title))
    engine.art.lookup = fake_cover


# ---------------------------------------------------------------- Clone Hero

class FakeCloneHero:
    """A standalone-style Clone Hero install the app can find and follow:

        <folder>/Clone Hero.exe            ping.exe, so there is a real process
        <folder>/PlayerData/settings.ini   Export Current Song on (or off)
        <folder>/PlayerData/currentsong.txt, scorestats.json   written by play() / finish()
        <folder>/GameData/songcache.bin, scoredata.bin          SONGS plus filler

    `unity` gets sources.txt and icons.json (Clone Hero's own data folder).
    """

    def __init__(self, folder: str, unity: str, filler: int = 0, song_export: bool = True):
        self.folder = folder
        self.pdata = os.path.join(folder, "PlayerData")
        self.gdata = os.path.join(folder, "GameData")
        self.unity = unity
        for d in (self.pdata, self.gdata, unity):
            os.makedirs(d, exist_ok=True)
        self.exe = os.path.join(folder, "Clone Hero.exe")
        shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "PING.EXE"), self.exe)
        self.ini = os.path.join(self.pdata, "settings.ini")
        with open(self.ini, "w", encoding="utf-8") as f:
            f.write(f"[streamer]\ncustom_song_export = %s%n%a%n%c\nsong_export = {1 if song_export else 0}\n")
        self.cur = os.path.join(self.pdata, "currentsong.txt")
        self.stats = os.path.join(self.pdata, "scorestats.json")
        extra = [dict(song=f"Track {i:04d}", artist=f"Artist {i % 97}", album="LP", genre="Rock", year="2000",
                      charter="Charter", playlist="Set", length_ms=200_000, icon="x") for i in range(filler)]
        fixtures.write_songcache(os.path.join(self.gdata, "songcache.bin"), SONGS + extra)
        first = fixtures.checksum_for(SONGS[0]["song"], SONGS[0]["artist"], SONGS[0]["charter"])
        # one saved best: Pro Drums (id 9), Expert, 93%, 6 stars, on the first song
        fixtures.write_scoredata(os.path.join(self.gdata, "scoredata.bin"),
                                 {first: (7, [(9, 3, 93, 100, 6, 412_880)])})
        with open(os.path.join(unity, "sources.txt"), "w", encoding="utf-8") as f:
            f.write("ch '=' Clone Hero\n")
        with open(os.path.join(unity, "icons.json"), "w", encoding="utf-8") as f:
            json.dump([{"name": "ch.png"}], f)
        self.process: subprocess.Popen | None = None

    def start(self) -> None:
        self.process = subprocess.Popen([self.exe, "-n", "3000", "127.0.0.1"], stdout=subprocess.DEVNULL,
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.kill()
            self.process.wait(5)
        self.process = None

    def play(self, n: int = 0, ago: float = 0.0) -> None:
        """Start SONGS[n], as Clone Hero does when the song loads; `ago`
        back-dates it by that many seconds."""
        song = SONGS[n]
        with open(self.cur, "w", encoding="utf-8") as f:
            f.write(f"{song['song']}\n{song['artist']}\n{song['charter']}\n")
        if ago:
            started = time.time() - ago
            os.utime(self.cur, (started, started))

    def leave_song(self) -> None:
        open(self.cur, "w").close()         # Clone Hero empties the file

    def finish(self, n: int = 0, instrument: str = "ProDrums", difficulty: str = "Expert",
               modifiers: tuple[str, ...] = ("DoubleKick",), score: int = 436_120, hit: int = 2964,
               total: int = 3080, stars: int = 6, fc: bool = False, ago: float = 0.0) -> None:
        """Write the result of SONGS[n], as Clone Hero does when a song ends."""
        song = SONGS[n]
        with open(self.stats, "w", encoding="utf-8") as f:
            json.dump({"song_name": song["song"], "artist_name": song["artist"], "charter_name": song["charter"],
                       "checksum": "00", "playback_speed": 100, "game_mode": "Quickplay",
                       "score_timestamp": str(time.time()),
                       "players": [{"instrument": instrument, "difficulty": difficulty, "profile_name": "Player 1",
                                    "modifiers": list(modifiers), "score": score, "stars": stars,
                                    "notes_hit": hit, "total_notes": total, "is_fc": fc, "is_bot": False,
                                    "remote_network_player": False}]}, f)
        if ago:
            ended = time.time() - ago
            os.utime(self.stats, (ended, ended))
