"""Render the README screenshots into images/ (Windows).

    python tools/readme_shots.py [out_dir]

Everything on screen is staged (tools/staging.py), so the images contain no
personal data and no third-party artwork:
  * a fake Clone Hero install with a synthetic song cache and scores, playing
    songs that ship with Clone Hero;
  * the mock Discord pipe (logged in as "Test User");
  * generated cover art in place of every web image (album covers, icons);
  * a throwaway settings file.
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import time
from dataclasses import replace

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPixmap
from PySide6.QtWidgets import QApplication
from staging import FakeCloneHero, pump, sandbox, start_mock_discord, stub_art_lookup, use_generated_art

from chpresence import app as appmod
from chpresence import chdata, icons, presence, samples, scoredata
from chpresence.config import Config
from chpresence.ui import theme
from chpresence.ui.licenses_dialog import LicensesDialog
from chpresence.ui.preview import PreviewCard

DPR = 2.0      # render composites at 2x so text stays crisp on GitHub


def _canvas(w: float, h: float) -> QPixmap:
    pm = QPixmap(int(w * DPR), int(h * DPR))
    pm.setDevicePixelRatio(DPR)
    pm.fill(QColor(theme.C["dc_bg"]))
    return pm


def _lsize(pm: QPixmap) -> tuple[float, float]:
    return pm.width() / pm.devicePixelRatio(), pm.height() / pm.devicePixelRatio()


def caption_card(card: PreviewCard, title: str) -> QPixmap:
    card.setFixedWidth(400)
    card.resize(400, card.sizeHint().height())
    body = _canvas(card.width(), card.height())
    card.render(body)
    w, h = _lsize(body)
    out = _canvas(w, h + 36)
    p = QPainter(out)
    p.setRenderHint(QPainter.TextAntialiasing)
    f = QFont(theme.FONT_DISPLAY)
    f.setPixelSize(17)
    f.setBold(True)
    p.setFont(f)
    p.setPen(QColor(theme.C["accent"]))
    p.drawText(QRectF(16, 6, w - 32, 28), Qt.AlignLeft | Qt.AlignVCenter, title)
    p.drawPixmap(QPointF(0, 36), body)
    p.end()
    return out


def grid(pixmaps: list[QPixmap], cols: int, gap: int = 14) -> QPixmap:
    rows = (len(pixmaps) + cols - 1) // cols
    sizes = [_lsize(pm) for pm in pixmaps]
    cw = max(s[0] for s in sizes)
    rh = [max(s[1] for s in sizes[r * cols:(r + 1) * cols]) for r in range(rows)]
    out = _canvas(cols * cw + (cols + 1) * gap, sum(rh) + (rows + 1) * gap)
    p = QPainter(out)
    y = gap
    for r in range(rows):
        for c in range(cols):
            i = r * cols + c
            if i < len(pixmaps):
                p.drawPixmap(QPointF(gap + c * (cw + gap), y), pixmaps[i])
        y += rh[r] + gap
    p.end()
    return out


def badge_sheet() -> QPixmap:
    keys = icons.ASSET_KEYS
    cell = 150
    out = _canvas(cell * 5, cell * 2 + 10)
    p = QPainter(out)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    f = QFont("Consolas")
    f.setPixelSize(13)
    p.setFont(f)
    for i, k in enumerate(keys):
        x, y = (i % 5) * cell, (i // 5) * cell + 5
        b = icons.badge(k, int(100 * DPR))
        b.setDevicePixelRatio(DPR)
        p.drawPixmap(QPointF(x + 25, y + 5), b)
        p.setPen(QColor(theme.C["dim"]))
        p.drawText(QRectF(x, y + 110, cell, 24), Qt.AlignCenter, f"{k}.png")
    p.end()
    return out


def main() -> int:
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "images")
    os.makedirs(out, exist_ok=True)

    # The fake install goes in C:\\Games\\Clone Hero if that is free, so the path
    # on the Status page looks ordinary. Only what this script made is removed.
    tmp = tempfile.mkdtemp(prefix="chp_shots_")
    games_existed = os.path.exists(r"C:\Games")
    folder = os.path.join(tmp, "Clone Hero")
    if not os.path.exists(r"C:\Games\Clone Hero"):
        try:
            os.makedirs(r"C:\Games\Clone Hero")
            folder = r"C:\Games\Clone Hero"
        except OSError:
            pass
    unity = os.path.join(tmp, "unity")
    game = mock = tray = None           # whatever got started is stopped in the finally below
    try:
        game = FakeCloneHero(folder, unity, filler=2_497)
        game.finish(2, score=389_120, ago=600)              # an earlier song this session: gives the part
        mock = start_mock_discord()
        game.start()
        # The fake game "has been open" for an hour, so a song started 97 s ago is
        # newer than the process (the tracker rightly ignores older files).
        session_start = time.time() - 3725
        real_find = chdata.find_process
        chdata.find_process = lambda: (lambda p: p and replace(p, started=session_start))(real_find())

        app = QApplication(sys.argv[:1])
        app.setStyle("Fusion")
        app.setPalette(theme.palette())
        app.setStyleSheet(theme.stylesheet())
        use_generated_art()
        state = sandbox(tmp, unity)
        cfg = Config(os.path.join(state, "settings.json"))
        cfg.set("discord_client_id", "123456789012345678")
        appmod.Config = lambda: cfg
        tray = appmod.TrayApp(app, ["--tray"])
        eng = tray.engine
        eng.sources = scoredata.Sources(unity)
        stub_art_lookup(eng)
        end = time.time() + 20
        while time.time() < end and not (eng.proc and eng.index and eng.book):
            pump(0.25)
        assert eng.proc and eng.index and eng.book, "the fake Clone Hero wasn't picked up"
        game.play(0, ago=97)                             # 1:37 into the song
        pump(3.0)
        assert eng.tracker.s.phase == "song", eng.tracker.s.phase

        tray.show_settings()
        win = tray.window
        pump(1.5)
        for page, name in (("Status", "status"), ("Card", "card"), ("Clone Hero", "clone_hero"),
                           ("Discord", "discord"), ("About", "about")):
            win.show_page(page)
            pump(1.0)
            win.grab().save(os.path.join(out, f"{name}.png"))
            print("saved", name)
        licenses = LicensesDialog(win)
        licenses.show()
        licenses.list.setCurrentRow(1)                   # Qt: the entry with the longest note
        pump(0.8)
        licenses.grab().save(os.path.join(out, "licenses.png"))
        licenses.close()
        print("saved licenses")
        # the Card page scrolled down to the text lines, with one line on Custom
        win.show_page("Card")
        combo = win.preset_combo("song.small_text")
        combo.setCurrentIndex(combo.count() - 1)
        pump(0.5)
        bar = win.stack.currentWidget().verticalScrollBar()
        bar.setValue(bar.maximum())
        pump(0.8)
        win.grab().save(os.path.join(out, "card_text.png"))
        bar.setValue(0)
        combo.setCurrentIndex(0)
        print("saved card_text")

        # four example cards, side by side
        now = time.time()
        cards = []
        for title, act in (
            ("Playing Clone Hero", eng.activity),
            ("Listening to Clone Hero (Progress Bar)",
             presence.build_activity(dict(cfg.data, activity_type="listening"), eng.tracker.s, eng.extras, now)),
            ("Results Screen", presence.build_activity(cfg.data, *samples.sample(
                "results", now, art_url=samples.BUILTIN_ART["Saurian King"], library=2_500), now)),
            ("In Menus", presence.build_activity(cfg.data, *samples.sample("menu", now, library=2_500), now)),
        ):
            c = PreviewCard(win.images)
            c.set_activity(act)
            pump(0.2)
            cards.append(caption_card(c, title))
        grid(cards, 2).save(os.path.join(out, "presence_cards.png"))
        print("saved presence_cards")

        tray.menu.popup(QPoint(300, 300))
        pump(0.8)
        tray.menu.grab().save(os.path.join(out, "tray_menu.png"))
        tray.menu.hide()
        print("saved tray_menu")
        badge_sheet().save(os.path.join(out, "badges.png"))
        print("saved badges")
    finally:
        if tray:
            tray.tray.hide()
            tray.engine.shutdown()
        if game:
            game.stop()
        if mock:
            mock.stop()
        shutil.rmtree(tmp, ignore_errors=True)
        if folder.startswith(r"C:\Games"):
            shutil.rmtree(folder, ignore_errors=True)
            if not games_existed:
                try:
                    os.rmdir(r"C:\Games")           # we made it; remove it if empty again
                except OSError:
                    pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
