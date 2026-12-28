"""Tray application entry point.

If it's running (in the tray), it's active: your Clone Hero activity goes to
the Discord client. Right-click the tray icon for Settings / Pause / Quit;
double-click opens Settings. Launching a second copy just opens the first
one's Settings window.
"""
from __future__ import annotations

import logging
import logging.handlers
import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import APP_ID, APP_NAME, __version__, icons
from .config import Config, state_dir
from .engine import Engine
from .ui import theme

log = logging.getLogger("chpresence")


def _setup_logging() -> None:
    handler = logging.handlers.RotatingFileHandler(
        os.path.join(state_dir(), "CHPresence.log"), maxBytes=512 * 1024, backupCount=1, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.addHandler(handler)
    if not getattr(sys, "frozen", False):
        root.addHandler(logging.StreamHandler())


def _instance_key() -> str:
    """Per-user name for the single-instance socket (each Windows user gets
    their own tray app)."""
    user = os.environ.get("USERNAME") or os.environ.get("USER") or "user"
    return f"{APP_ID}-" + "".join(ch for ch in user.lower() if ch.isalnum())


class TrayApp:
    def __init__(self, app: QApplication, argv: list[str]):
        self.app = app
        self.cfg = Config()
        self.engine = Engine(self.cfg)
        self.window = None

        self.tray = QSystemTrayIcon(icons.app_icon("off"))
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        self.act_status = QAction("Starting…", menu)
        self.act_status.setEnabled(False)
        self.act_now = QAction("", menu)
        self.act_now.setEnabled(False)
        self.act_pause = QAction("Pause sharing", menu, checkable=True)
        self.act_pause.setChecked(bool(self.cfg.get("paused")))
        self.act_pause.toggled.connect(self.engine.set_paused)
        self.act_stop_test = QAction("Stop test", menu)
        self.act_stop_test.triggered.connect(self.engine.stop_test)
        self.act_stop_test.setVisible(False)
        act_settings = QAction("Settings…", menu)
        act_settings.triggered.connect(self.show_settings)
        act_quit = QAction("Quit", menu)
        act_quit.triggered.connect(self.quit)
        for a in (self.act_status, self.act_now):
            menu.addAction(a)
        menu.addSeparator()
        menu.addAction(self.act_stop_test)
        menu.addAction(self.act_pause)
        menu.addAction(act_settings)
        menu.addSeparator()
        menu.addAction(act_quit)
        self.menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_activated)
        self.tray.show()
        self._icon_state = None

        self.engine.changed.connect(self._refresh)
        self.engine.start()
        self._refresh()

        if self.cfg.load_error:
            log.warning(self.cfg.load_error)
        first_run = not self.cfg.get("discord_client_id")
        show_window = "--show" in argv or ("--tray" not in argv and not self.cfg.get("start_hidden", True))
        if show_window or first_run or not QSystemTrayIcon.isSystemTrayAvailable():
            self.show_settings("Discord" if first_run else None)

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.DoubleClick, QSystemTrayIcon.Trigger):
            self.show_settings()

    def show_settings(self, page: str | None = None) -> None:
        if self.window is None:
            from .ui.settings_window import SettingsWindow
            self.window = SettingsWindow(self.engine)
        if page:
            self.window.show_page(page)
        self.window.show()
        self.window.setWindowState((self.window.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
        self.window.raise_()
        self.window.activateWindow()

    def _refresh(self) -> None:
        e = self.engine
        s = e.view_state()
        testing = e.test is not None
        self.act_stop_test.setVisible(testing)
        d = e.discord.get("state")
        paused = bool(self.cfg.get("paused")) and not testing
        if self.act_pause.isChecked() != paused:
            self.act_pause.blockSignals(True)
            self.act_pause.setChecked(paused)
            self.act_pause.blockSignals(False)
        if d == "connected":
            status = f"Discord: connected as {e.discord.get('user') or 'you'}"
        elif d == "no_client_id":
            status = "Discord: set up needed (open Settings)"
        elif d == "error":
            status = "Discord: check your Application ID"
        else:
            status = "Discord: waiting for the Discord app"
        if s.phase == "song" and s.song:
            now = f"♪ {s.song.song} — {s.song.artist}"
        elif s.phase == "results" and s.result:
            now = f"★ Results: {s.result.song}"
        elif s.phase == "menu":
            now = "Clone Hero: browsing songs"
        else:
            now = "Clone Hero isn't running"
        if paused:
            now = "Sharing paused"
        if testing:
            now = "Test mode: " + now.lstrip("♪★ ")
        self.act_status.setText(status)
        self.act_now.setText(now)
        # tray icon dot: red needs attention, green in a song, cyan connected,
        # grey otherwise; paused turns the whole icon greyscale
        if paused:
            st = "paused"
        elif d in ("error", "no_client_id"):
            st = "error"
        elif d == "connected" and s.phase in ("song", "results"):
            st = "song"
        elif d == "connected" and s.phase != "closed":
            st = "on"
        else:
            st = "off"
        if st != self._icon_state:
            self._icon_state = st
            self.tray.setIcon(icons.app_icon(st))
        self.tray.setToolTip(f"{APP_NAME}\n{status}\n{now}"[:127])

    def quit(self) -> None:
        self.tray.hide()
        self.engine.shutdown()          # clears your Discord activity
        try:
            self.cfg.save()
        except OSError:
            pass
        self.app.quit()


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv if argv is None else argv
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setPalette(theme.palette())
    app.setStyleSheet(theme.stylesheet())
    app.setWindowIcon(icons.app_icon())

    # single instance: a second launch asks the first to show its window
    key = _instance_key()
    sock = QLocalSocket()
    sock.connectToServer(key)
    if sock.waitForConnected(300):
        sock.write(b"show")
        sock.flush()
        sock.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(key)
    server = QLocalServer()
    server.listen(key)

    _setup_logging()
    log.info("%s %s starting", APP_NAME, __version__)
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass
    try:
        tray = TrayApp(app, argv)
    except Exception as exc:          # fatal: tell the user instead of vanishing
        log.exception("startup failed")
        QMessageBox.critical(None, APP_NAME, f"{APP_NAME} couldn't start:\n{exc}")
        return 1

    def _on_new_connection():
        c = server.nextPendingConnection()
        if c is not None:
            c.readyRead.connect(lambda: (c.readAll(), tray.show_settings()))
    server.newConnection.connect(_on_new_connection)
    app.aboutToQuit.connect(lambda: tray.engine.timer.stop())
    return app.exec()
