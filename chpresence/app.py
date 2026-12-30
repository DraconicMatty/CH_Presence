"""Tray application entry point.

If it's running (in the tray), it's active: your Clone Hero activity goes to
the Discord client. Right-click the tray icon for Settings / Pause / Quit;
clicking it opens Settings. Launching a second copy just opens the first
one's Settings window.
"""
from __future__ import annotations

import logging
import os
import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QGuiApplication
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from . import APP_ID, APP_NAME, __version__, certs, icons, logfile
from .config import Config
from .engine import Engine
from .ui import theme

log = logging.getLogger("chpresence")


def _setup_logging() -> None:
    """The level, and the console when run from source. The log file is
    switched on once the settings are read (logfile.enable)."""
    root = logging.getLogger()
    root.setLevel(logging.INFO)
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
        logfile.enable(bool(self.cfg.get("log_file", True)))
        log.info("%s %s starting", APP_NAME, __version__)
        bundle = certs.use_system_bundle()
        if bundle:
            log.info("HTTPS certificates: %s", bundle)
        self.engine = Engine(self.cfg)
        self.window = None

        self.tray = QSystemTrayIcon(icons.app_icon("off"))
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        self.act_status = QAction("", menu)
        self.act_status.setEnabled(False)
        self.act_now = QAction("", menu)
        self.act_now.setEnabled(False)
        self.act_pause = QAction("Pause Sharing", menu, checkable=True)
        self.act_pause.setChecked(bool(self.cfg.get("paused")))
        self.act_pause.toggled.connect(self.engine.set_paused)
        self.act_stop_test = QAction("Stop Demo", menu)
        self.act_stop_test.triggered.connect(self.engine.stop_test)
        self.act_stop_test.setVisible(False)
        act_settings = QAction("Settings…", menu)
        act_settings.triggered.connect(self.show_settings)
        act_quit = QAction("Quit", menu)
        act_quit.triggered.connect(self.quit)
        for action in (self.act_status, self.act_now):
            menu.addAction(action)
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
        self._closed = False
        app.aboutToQuit.connect(self._close_down)      # however the app ends, Discord is cleared

        self.engine.changed.connect(self._refresh)
        self.engine.start()
        self._refresh()

        if self.cfg.load_error:
            log.warning(self.cfg.load_error.replace("\n", " "))
            QMessageBox.warning(None, APP_NAME, self.cfg.load_error)
        first_run = not self.cfg.get("discord_client_id")
        show_window = "--show" in argv or ("--tray" not in argv and not self.cfg.get("start_hidden", False))
        if show_window or first_run or not QSystemTrayIcon.isSystemTrayAvailable():
            self.show_settings("Discord" if first_run else None)

    def _on_activated(self, reason) -> None:
        # On macOS a click opens the menu, and Qt reports it as Trigger too.
        if reason == QSystemTrayIcon.DoubleClick or (reason == QSystemTrayIcon.Trigger
                                                      and sys.platform != "darwin"):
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
        """Bring the tray menu, icon and tooltip in line with the engine."""
        engine = self.engine
        state = engine.view_state()
        testing = engine.test is not None
        pause_set = bool(self.cfg.get("paused"))
        paused = pause_set and not testing                         # a demo ignores Pause
        discord = engine.discord.get("state")

        self.act_stop_test.setVisible(testing)
        self.act_pause.setEnabled(not testing)      # it would only take effect after the demo
        if self.act_pause.isChecked() != pause_set:
            self.act_pause.blockSignals(True)
            self.act_pause.setChecked(pause_set)
            self.act_pause.blockSignals(False)
        status = self._discord_text(discord)
        sharing = self._sharing_text(state, paused, testing)
        # In menu text "&" marks a shortcut key; names like "Coalescence &
        # Segmentation" need it doubled to show.
        self.act_status.setText(status.replace("&", "&&"))
        self.act_now.setText(sharing.replace("&", "&&"))
        self.tray.setToolTip(f"{APP_NAME}\n{status}\n{sharing}"[:127])     # Windows' tooltip limit

        icon_state = self._icon_state_for(discord, state.phase, paused)
        if icon_state != self._icon_state:
            self._icon_state = icon_state
            self.tray.setIcon(icons.app_icon(icon_state))

    def _discord_text(self, discord: str | None) -> str:
        if discord == "connected":
            return f"Discord: Connected as {self.engine.discord.get('user') or 'you'}"
        if discord == "no_client_id":
            return "Discord: Setup Needed"
        if discord == "error":
            return "Discord: Check Your Application ID"
        return "Discord: Waiting"

    @staticmethod
    def _sharing_text(state, paused: bool, testing: bool) -> str:
        if paused:
            return "Sharing Paused"
        if state.phase == "song" and state.song:
            text = f"{state.song.song} – {state.song.artist}"
            return f"Demo Mode: {text}" if testing else text
        if state.phase == "results" and state.result:
            text = f"Results: {state.result.song}"
            return f"Demo Mode: {text}" if testing else text
        if testing:
            return "Demo Mode: In Menus"
        return "Clone Hero: In Menus" if state.phase == "menu" else "Clone Hero Isn't Running"

    @staticmethod
    def _icon_state_for(discord: str | None, phase: str, paused: bool) -> str:
        """The tray icon's dot: red needs attention, green in a song, cyan
        connected, grey otherwise. Paused turns the whole icon greyscale."""
        if paused:
            return "paused"
        if discord in ("error", "no_client_id"):
            return "error"
        if discord == "connected" and phase in ("song", "results"):
            return "song"
        if discord == "connected" and phase != "closed":
            return "on"
        return "off"

    def quit(self) -> None:
        self._close_down()
        self.app.quit()

    def _close_down(self) -> None:
        """Clear the Discord activity and save. Runs once, whether the app
        ends from the tray's Quit, the window (no tray) or the system."""
        if self._closed:
            return
        self._closed = True
        self.tray.hide()
        self.engine.shutdown()          # clears your Discord activity
        try:
            self.cfg.save()
        except OSError as exc:
            log.error("couldn't save settings: %s", exc)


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
            c.disconnected.connect(c.deleteLater)
    server.newConnection.connect(_on_new_connection)
    return app.exec()
