"""What each UI test part (tools/test_ui.py) starts from: the app running
against the stand-ins in tools/staging.py, with dialogs stubbed and helpers
for clicking, typing and checking.

Nothing real is touched: no web requests, no dialogs, and every file the app
writes (settings, caches, the Startup shortcut) lands in a temp folder.

Screenshots of each step go to the folder in CHP_UI_SHOTS, or a temp folder.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(TOOLS))
sys.path.insert(0, TOOLS)

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QDesktopServices, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox
from staging import SONGS, FakeCloneHero, pump, sandbox, start_mock_discord, stub_art_lookup, use_generated_art

from chpresence import app as appmod
from chpresence import scoredata
from chpresence.config import Config
from chpresence.ui import theme

OUT = os.environ.get("CHP_UI_SHOTS") or os.path.join(tempfile.gettempdir(), "chpresence_ui_shots")
RESULTS: list[tuple[str, str, str]] = []       # (status, section, text)
SECTION = [""]

__all__ = ["SONGS", "Stage", "check", "click", "eq", "note", "pump", "section", "shot", "summary",
           "type_into", "wait", "wheel"]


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
    event = QWheelEvent(pos, QPointF(widget.mapToGlobal(widget.rect().center())), QPoint(0, 0), QPoint(0, delta),
                        Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
    QApplication.sendEvent(widget, event)
    pump(0.05)


class Stage:
    """The app, a fake Clone Hero and the mock Discord, ready to drive."""

    def __init__(self, client_id: str = "123456789012345678", start_ch: bool = True, song_export: bool = True):
        self.tmp = tempfile.mkdtemp(prefix="chp_ui_")
        self.unity = os.path.join(self.tmp, "unity")
        self.game = FakeCloneHero(os.path.join(self.tmp, "Clone Hero"), self.unity, filler=497,
                                  song_export=song_export)
        self.ch, self.pdata, self.ini = self.game.folder, self.game.pdata, self.game.ini
        self.cur, self.stats = self.game.cur, self.game.stats
        self.mock = start_mock_discord()
        if start_ch:
            self.game.start()

        # nothing leaves the sandbox: record instead of opening things
        self.opened: list[str] = []
        self.messages: list[tuple[str, str]] = []
        self.dialog_dir = ""
        self.answer = QMessageBox.Yes               # what a yes/no question is answered with
        QDesktopServices.openUrl = staticmethod(lambda url: self.opened.append(url.toString()) or True)
        QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: self.dialog_dir)
        QMessageBox.information = staticmethod(lambda p, t, m, *a, **k: self.messages.append(("info", m)))
        QMessageBox.warning = staticmethod(lambda p, t, m, *a, **k: self.messages.append(("warning", m)))
        QMessageBox.question = staticmethod(
            lambda p, t, m, *a, **k: self.messages.append(("question", m)) or self.answer)
        use_generated_art()

        self.app = QApplication.instance() or QApplication(sys.argv[:1])
        self.app.setStyle("Fusion")
        self.app.setPalette(theme.palette())
        self.app.setStyleSheet(theme.stylesheet())
        self.app.setQuitOnLastWindowClosed(False)
        state = sandbox(self.tmp, self.unity)
        self.cfg_path = os.path.join(state, "CHPresence_settings.json")
        self.cfg = Config(self.cfg_path)
        if client_id:
            self.cfg.set("discord_client_id", client_id)
        appmod.Config = lambda: self.cfg
        self.tray = None

    # Clone Hero ---------------------------------------------------------
    def start_ch(self) -> None:
        self.game.start()

    def stop_ch(self) -> None:
        self.game.stop()

    def play(self, n: int = 0, ago: float = 0.0) -> None:
        self.game.play(n, ago)

    def leave_song(self) -> None:
        self.game.leave_song()

    def finish(self, n: int = 0, **result) -> None:
        self.game.finish(n, **result)

    # app ----------------------------------------------------------------
    def launch(self, argv=("--tray",)):
        self.tray = appmod.TrayApp(self.app, list(argv))
        self.tray.engine.sources = scoredata.Sources(self.unity)
        stub_art_lookup(self.tray.engine)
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
            activity = self.last_activity()
            try:
                return activity != "nothing sent" and bool(cond(activity))
            except Exception:
                return False
        return wait(ok, timeout)

    def close(self) -> None:
        try:
            if self.tray:
                self.tray.engine.shutdown()
        finally:
            self.game.stop()
            self.mock.stop()
            shutil.rmtree(self.tmp, ignore_errors=True)


def summary() -> int:
    fails = [r for r in RESULTS if r[0] == "FAIL"]
    print(f"\n{sum(r[0] == 'ok' for r in RESULTS)} ok, {len(fails)} FAIL")
    for _status, sec, text in fails:
        print(f"  FAIL [{sec}] {text}")
    return 1 if fails else 0
