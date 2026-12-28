"""Shared staging for the UI tests (tools/test_ui.py): a fake Clone Hero
install, the mock Discord pipe, a throwaway settings file, stubbed dialogs and
input helpers. Nothing real is touched: no web requests, no dialogs, no files
outside a temp folder (the Startup shortcut test removes what it creates).

Screenshots of each step go to the folder in CHP_UI_SHOTS, or a temp folder.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import fixtures  # noqa: E402
from mock_discord import MockDiscord  # noqa: E402
from PySide6.QtCore import QEventLoop, QPoint, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QDesktopServices, QWheelEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox  # noqa: E402
from readme_shots import SONGS, patched_get  # noqa: E402

from chpresence import app as appmod  # noqa: E402
from chpresence import chdata, scoredata  # noqa: E402
from chpresence.config import Config  # noqa: E402
from chpresence.ui import preview as previewmod  # noqa: E402
from chpresence.ui import theme  # noqa: E402

OUT = os.environ.get("CHP_UI_SHOTS") or os.path.join(tempfile.gettempdir(), "chpresence_ui_shots")
RESULTS: list[tuple[str, str, str]] = []       # (status, section, text)
SECTION = [""]


def pump(seconds: float) -> None:
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def wait(cond, timeout: float = 8.0, step: float = 0.1) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        pump(step)
    return bool(cond())


def check(ok, text: str, detail: str = "") -> bool:
    status = "ok" if ok else "FAIL"
    RESULTS.append((status, SECTION[0], text + (f"  [{detail}]" if detail and not ok else "")))
    print(f"  {status:4} {text}" + (f"  [{detail}]" if detail and not ok else ""), flush=True)
    return bool(ok)


def eq(got, want, text: str) -> bool:
    return check(got == want, text, f"got {got!r}, want {want!r}")


def note(text: str) -> None:
    RESULTS.append(("note", SECTION[0], text))
    print(f"  note {text}", flush=True)


def section(name: str) -> None:
    SECTION[0] = name
    print(f"\n=== {name}", flush=True)


def shot(widget, name: str) -> str:
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name + ".png")
    widget.grab().save(path)
    return path


def click(widget, pos: QPoint | None = None) -> None:
    QTest.mouseClick(widget, Qt.LeftButton, Qt.NoModifier, pos or widget.rect().center())
    pump(0.05)


def type_into(edit, text: str, clear: bool = True) -> None:
    edit.setFocus()
    if clear:
        edit.selectAll()
        QTest.keyClick(edit, Qt.Key_Delete)
    QTest.keyClicks(edit, text)
    pump(0.05)


def wheel(widget, delta: int = -120) -> None:
    pos = QPointF(widget.rect().center())
    ev = QWheelEvent(pos, QPointF(widget.mapToGlobal(widget.rect().center())), QPoint(0, 0), QPoint(0, delta),
                     Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(widget, ev)
    pump(0.05)


class Stage:
    """Everything the app needs around it, with nothing real touched."""

    def __init__(self, client_id: str = "123456789012345678", start_ch: bool = True, song_export: bool = True):
        self.tmp = tempfile.mkdtemp(prefix="chp_qa_")
        self.ch = os.path.join(self.tmp, "Clone Hero")
        self.pdata = os.path.join(self.ch, "PlayerData")
        self.gdata = os.path.join(self.ch, "GameData")
        self.unity = os.path.join(self.tmp, "unity")
        for d in (self.pdata, self.gdata, self.unity):
            os.makedirs(d)
        self.exe = os.path.join(self.ch, "Clone Hero.exe")
        shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "PING.EXE"), self.exe)
        self.ini = os.path.join(self.pdata, "settings.ini")
        with open(self.ini, "w", encoding="utf-8") as f:
            f.write(f"[streamer]\ncustom_song_export = %s%n%a%n%c\nsong_export = {1 if song_export else 0}\n")
        filler = [dict(song=f"Track {i:04d}", artist=f"Artist {i % 97}", album="LP", genre="Rock", year="2000",
                       charter="Charter", playlist="Set", length_ms=200_000, icon="x") for i in range(497)]
        fixtures.write_songcache(os.path.join(self.gdata, "songcache.bin"), SONGS + filler)
        king = fixtures.checksum_for(SONGS[0]["song"], SONGS[0]["artist"], SONGS[0]["charter"])
        fixtures.write_scoredata(os.path.join(self.gdata, "scoredata.bin"),
                                 {king: (7, [(9, 3, 93, 100, 6, 412_880)])})
        with open(os.path.join(self.unity, "sources.txt"), "w", encoding="utf-8") as f:
            f.write("ch '=' Clone Hero\n")
        with open(os.path.join(self.unity, "icons.json"), "w", encoding="utf-8") as f:
            json.dump([{"name": "ch.png"}], f)
        self.cur = os.path.join(self.pdata, "currentsong.txt")
        self.stats = os.path.join(self.pdata, "scorestats.json")

        self.mock = MockDiscord()
        self.mock.start()
        self.mock.ready.wait(5)
        self.fake = None
        if start_ch:
            self.start_ch()

        # nothing leaves the sandbox: record instead of opening things
        self.opened: list[str] = []
        self.messages: list[tuple[str, str]] = []
        self.dialog_dir = ""
        QDesktopServices.openUrl = staticmethod(lambda url: self.opened.append(url.toString()) or True)
        QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: self.dialog_dir)
        QMessageBox.information = staticmethod(lambda p, t, m, *a, **k: self.messages.append(("info", m)))
        QMessageBox.warning = staticmethod(lambda p, t, m, *a, **k: self.messages.append(("warning", m)))
        previewmod.ImageCache.get = patched_get

        self.app = QApplication.instance() or QApplication(sys.argv[:1])
        self.app.setStyle("Fusion")
        self.app.setPalette(theme.palette())
        self.app.setStyleSheet(theme.stylesheet())
        self.app.setQuitOnLastWindowClosed(False)
        self.cfg_path = os.path.join(self.tmp, "state", "CHPresence_settings.json")
        os.makedirs(os.path.dirname(self.cfg_path))
        self.cfg = Config(self.cfg_path)
        if client_id:
            self.cfg.set("discord_client_id", client_id)
        appmod.Config = lambda: self.cfg
        # keep the engine's caches inside the sandbox too
        import chpresence.config as configmod
        import chpresence.engine as enginemod
        state = os.path.dirname(self.cfg_path)
        configmod.state_dir = lambda: state
        enginemod.state_dir = lambda: state
        chdata.unity_data_dir = lambda *a, **k: self.unity
        self.tray = None

    # Clone Hero ---------------------------------------------------------
    def start_ch(self) -> None:
        self.fake = subprocess.Popen([self.exe, "-n", "3000", "127.0.0.1"], stdout=subprocess.DEVNULL,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def stop_ch(self) -> None:
        if self.fake and self.fake.poll() is None:
            self.fake.kill()
            self.fake.wait(5)
        self.fake = None

    def play(self, n: int = 0, ago: float = 0.0) -> None:
        s = SONGS[n]
        with open(self.cur, "w", encoding="utf-8") as f:
            f.write(f"{s['song']}\n{s['artist']}\n{s['charter']}\n")
        if ago:
            t = time.time() - ago
            os.utime(self.cur, (t, t))

    def leave_song(self) -> None:
        open(self.cur, "w").close()

    def finish(self, n: int = 0, instrument: str = "ProDrums", difficulty: str = "Expert", modifiers=("DoubleKick",),
               score: int = 436_120, hit: int = 2964, total: int = 3080, stars: int = 6, fc: bool = False) -> None:
        s = SONGS[n]
        with open(self.stats, "w", encoding="utf-8") as f:
            json.dump({"song_name": s["song"], "artist_name": s["artist"], "charter_name": s["charter"],
                       "checksum": "00", "playback_speed": 100, "game_mode": "Quickplay",
                       "score_timestamp": str(time.time()),
                       "players": [{"instrument": instrument, "difficulty": difficulty, "profile_name": "Player 1",
                                    "modifiers": list(modifiers), "score": score, "stars": stars, "notes_hit": hit,
                                    "total_notes": total, "is_fc": fc, "is_bot": False,
                                    "remote_network_player": False}]}, f)

    # app ----------------------------------------------------------------
    def launch(self, argv=("--tray",)):
        self.tray = appmod.TrayApp(self.app, list(argv))
        self.tray.engine.sources = scoredata.Sources(self.unity)
        cover = lambda a, t, *_: f"https://covers.invalid/{a}/{t}.jpg"  # noqa: E731
        self.tray.engine.art.cached = lambda a, t: (True, cover(a, t))
        self.tray.engine.art.lookup = cover
        return self.tray

    @property
    def eng(self):
        return self.tray.engine

    @property
    def win(self):
        if self.tray.window is None:
            self.tray.show_settings()
            pump(0.5)
        return self.tray.window

    def last_activity(self):
        return self.mock.activities[-1][1] if self.mock.activities else "nothing sent"

    def sent(self, cond, timeout: float = 12.0) -> bool:
        def ok():
            a = self.last_activity()
            try:
                return a != "nothing sent" and bool(cond(a))
            except Exception:
                return False
        return wait(ok, timeout)

    def close(self) -> None:
        try:
            if self.tray:
                self.tray.engine.shutdown()
        finally:
            self.stop_ch()
            self.mock.stop()
            shutil.rmtree(self.tmp, ignore_errors=True)


def summary() -> int:
    fails = [r for r in RESULTS if r[0] == "FAIL"]
    print(f"\n{sum(r[0] == 'ok' for r in RESULTS)} ok, {len(fails)} FAIL")
    for _status, sec, text in fails:
        print(f"  FAIL [{sec}] {text}")
    return 1 if fails else 0
