"""Screenshot the real settings window (dev helper).

    python tools/shot.py <out_dir> [--mock]

Uses a throwaway settings file (never your real one). With --mock, a fake
Discord pipe is started so the window shows a connected state.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from chpresence import icons  # noqa: E402
from chpresence.config import Config  # noqa: E402
from chpresence.engine import Engine  # noqa: E402
from chpresence.ui import theme  # noqa: E402
from chpresence.ui.settings_window import SettingsWindow  # noqa: E402


def pump(seconds: float) -> None:
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def main() -> int:
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    if "--mock" in sys.argv:
        from mock_discord import MockDiscord
        m = MockDiscord()
        m.start()
        m.ready.wait(5)
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setPalette(theme.palette())
    app.setStyleSheet(theme.stylesheet())
    app.setWindowIcon(icons.app_icon())
    cfg = Config(os.path.join(tempfile.mkdtemp(), "settings.json"))
    cfg.set("discord_client_id", "123456789012345678")
    for k, v in (a.split("=", 1) for a in sys.argv[2:] if "=" in a):
        cfg.set(k, v)
    eng = Engine(cfg)
    eng.start()
    win = SettingsWindow(eng)
    win.resize(1280, 820)
    win.show()
    pump(4.0)                            # let lookups / caches land
    phases = {"song": 0, "results": 1, "menu": 2}
    shots = [("Status", ""), ("Card", "song"), ("Card", "results"), ("Card", "menu"),
             ("Clone Hero", ""), ("Discord", ""), ("General", "")]
    for page, phase in shots:
        win.show_page(page)
        if phase:                        # the Card page's text tab
            win._on_phase_tab(phases[phase])
            win.phase_group.button(phases[phase]).setChecked(True)
        pump(1.2)
        path = os.path.join(out, f"{page.replace(' ', '_').lower()}{'_' + phase if phase else ''}.png")
        win.grab().save(path)
        print("saved", path)
    eng.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
