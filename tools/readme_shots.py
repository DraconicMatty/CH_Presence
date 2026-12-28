"""Render the README screenshots into images/ (Windows).

    python tools/readme_shots.py [out_dir]

Everything on screen is staged, so the images contain no personal data and no
third-party artwork:
  * a fake Clone Hero install (ping.exe copied as "Clone Hero.exe") with
    synthetic songcache.bin / scoredata.bin / scorestats.json (tools/fixtures.py)
    and songs that ship with Clone Hero;
  * the mock Discord pipe (logged in as "Test User");
  * generated cover art in place of every web image (album covers, CH icons);
  * a throwaway settings file.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import fixtures  # noqa: E402
from mock_discord import MockDiscord  # noqa: E402
from PySide6.QtCore import QEventLoop, QPoint, QPointF, QRectF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from chpresence import app as appmod  # noqa: E402
from chpresence import icons, presence, samples, scoredata
from chpresence.config import Config  # noqa: E402
from chpresence.ui import preview as previewmod  # noqa: E402
from chpresence.ui import theme
from chpresence.ui.licenses_dialog import LicensesDialog
from chpresence.ui.preview import PreviewCard  # noqa: E402

SONGS = [  # songs that ship with Clone Hero, as its song cache records them
    dict(song="Saurian King", artist="Shadow of Intent", album="Elegy", genre="Symphonic Death Metal",
         year="2022", charter="Clone Hero Charting Team", playlist="Clone Hero", length_ms=326_368, icon="ch"),
    dict(song="Coalescence & Segmentation", artist="ExileLord", album="Neural Noise", genre="Suffering",
         year="2021", charter="ExileLord", playlist="Clone Hero", length_ms=1_200_000, icon="ch"),
    dict(song="Galaxies in Harmony", artist="Jarod Fedele", album="Galaxies in Harmony", genre="Prog",
         year="2018", charter="Clone Hero Charting Team", playlist="Clone Hero", length_ms=301_000, icon="ch"),
]


def pump(seconds: float) -> None:
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def cover_art(seed: str, size: int = 512) -> QPixmap:
    """Generated abstract 'album cover': deterministic per seed."""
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
        col = QColor.fromHsv((hue + i * 14) % 360, 140, 230, 40)
        rg.setColorAt(0, col)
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


def patched_get(self, url: str):
    """ImageCache.get replacement: generated art instead of web images."""
    if not url:
        return None
    if url not in self._pix:
        if "sources.clonehero.net" in url:
            self._pix[url] = icons.placeholder_art(256)
        else:
            self._pix[url] = cover_art(url)
    return self._pix[url]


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


def icon_sheet() -> QPixmap:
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

    # Fake Clone Hero install: a tidy path for the Status page if it's free.
    # Only ever remove what this script created.
    games_existed = os.path.exists(r"C:\Games")
    ch = os.path.join(tempfile.mkdtemp(), "Clone Hero")
    if sys.platform == "win32" and not os.path.exists(r"C:\Games\Clone Hero"):
        try:
            os.makedirs(r"C:\Games\Clone Hero")
            ch = r"C:\Games\Clone Hero"
        except OSError:
            pass
    tmp = tempfile.mkdtemp(prefix="chp_shots_")
    pdata, gdata, unity = (os.path.join(ch, "PlayerData"), os.path.join(ch, "GameData"),
                           os.path.join(tmp, "unity"))
    for d in (pdata, gdata, unity):
        os.makedirs(d, exist_ok=True)
    exe = os.path.join(ch, "Clone Hero.exe")
    shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "PING.EXE"), exe)
    with open(os.path.join(pdata, "settings.ini"), "w", encoding="utf-8") as f:
        f.write("[streamer]\ncustom_song_export = %s%n%a%n%c\nsong_export = 1\n")
    filler = [dict(song=f"Track {i:04d}", artist=f"Artist {i % 97}", album="LP", genre="Rock", year="2000",
                   charter="Charter", playlist="Set", length_ms=200_000, icon="x") for i in range(2_497)]
    fixtures.write_songcache(os.path.join(gdata, "songcache.bin"), SONGS + filler)
    king = fixtures.checksum_for(SONGS[0]["song"], SONGS[0]["artist"], SONGS[0]["charter"])
    fixtures.write_scoredata(os.path.join(gdata, "scoredata.bin"),
                             {king: (7, [(9, 3, 93, 100, 6, 412_880)])})
    with open(os.path.join(pdata, "scorestats.json"), "w", encoding="utf-8") as f:
        json.dump({"song_name": SONGS[2]["song"], "artist_name": SONGS[2]["artist"],
                   "charter_name": SONGS[2]["charter"], "checksum": "00", "playback_speed": 100,
                   "game_mode": "Quickplay", "score_timestamp": "earlier",
                   "players": [{"instrument": "ProDrums", "difficulty": "Expert", "profile_name": "Player 1",
                                "modifiers": ["DoubleKick"], "score": 389_120, "stars": 6, "notes_hit": 2964,
                                "total_notes": 3080, "is_fc": False, "is_bot": False,
                                "remote_network_player": False}]}, f)
    old = time.time() - 600
    os.utime(os.path.join(pdata, "scorestats.json"), (old, old))
    with open(os.path.join(unity, "sources.txt"), "w", encoding="utf-8") as f:
        f.write("ch '=' Clone Hero\n")
    with open(os.path.join(unity, "icons.json"), "w", encoding="utf-8") as f:
        json.dump([{"name": "ch.png"}], f)

    mock = MockDiscord()
    mock.start()
    mock.ready.wait(5)
    fake = subprocess.Popen([exe, "-n", "600", "127.0.0.1"], stdout=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    previewmod.ImageCache.get = patched_get
    # The fake CH "has been open" for an hour, so a song started 97 s ago is
    # newer than the process (the tracker rightly ignores older files).
    from dataclasses import replace

    from chpresence import chdata
    session_start = time.time() - 3725
    real_find = chdata.find_process
    chdata.find_process = lambda: (lambda p: p and replace(p, started=session_start))(real_find())

    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setPalette(theme.palette())
    app.setStyleSheet(theme.stylesheet())
    cfg = Config(os.path.join(tmp, "settings.json"))
    cfg.set("discord_client_id", "123456789012345678")
    appmod.Config = lambda: cfg
    tray = appmod.TrayApp(app, ["--tray"])
    eng = tray.engine
    eng.sources = scoredata.Sources(unity)
    fake_cover = lambda a, t, *_: f"https://covers.invalid/{a}/{t}.jpg"  # noqa: E731
    eng.art.cached = lambda a, t: (True, fake_cover(a, t))
    eng.art.lookup = fake_cover
    try:
        end = time.time() + 20
        while time.time() < end and not (eng.proc and eng.index and eng.book
                                         and eng.index.source.startswith(gdata)):
            pump(0.25)
        assert eng.proc and eng.index and eng.book, "fake Clone Hero wasn't picked up"
        cur = os.path.join(pdata, "currentsong.txt")
        with open(cur, "w", encoding="utf-8") as f:
            f.write(f"{SONGS[0]['song']}\n{SONGS[0]['artist']}\n{SONGS[0]['charter']}\n")
        started = time.time() - 97                       # 1:37 into the song
        os.utime(cur, (started, started))
        pump(3.0)
        assert eng.tracker.s.phase == "song", eng.tracker.s.phase

        tray.show_settings()
        win = tray.window
        win.resize(1280, 900)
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
        # the Card page scrolled to the per-line presets, with one line on Custom
        win.show_page("Card")
        combo = win.preset_combo("song.small_text")
        combo.setCurrentIndex(combo.count() - 1)
        pump(0.5)
        scroll = win.stack.currentWidget()
        scroll.ensureWidgetVisible(combo, 0, 260)
        pump(0.8)
        win.grab().save(os.path.join(out, "card_text.png"))
        combo.setCurrentIndex(0)
        print("saved card_text")

        # the four card styles, side by side
        now = time.time()
        cards = []
        for title, act in (
            ("Playing Clone Hero", eng.activity),
            ("Listening to Clone Hero (Progress Bar)",
             presence.build_activity(dict(cfg.data, activity_type="listening"), eng.tracker.s, eng.extras, now)),
            ("Results Screen", presence.build_activity(cfg.data, *samples.sample(
                "results", now, art_url=fake_cover("ExileLord", "Coalescence"), library=2_500), now)),
            ("Browsing", presence.build_activity(cfg.data, *samples.sample("menu", now, library=2_500), now)),
        ):
            c = PreviewCard(win.images)
            c.set_activity(act)
            pump(0.2)
            cards.append(caption_card(c, title))
        grid(cards, 2).save(os.path.join(out, "presence_cards.png"))
        print("saved presence_cards")

        tray._refresh()
        tray.menu.popup(QPoint(300, 300))
        pump(0.8)
        tray.menu.grab().save(os.path.join(out, "tray_menu.png"))
        tray.menu.hide()
        print("saved tray_menu")
        icon_sheet().save(os.path.join(out, "icon_pack.png"))
        print("saved icon_pack")
    finally:
        tray.tray.hide()
        eng.shutdown()
        fake.kill()
        fake.wait(5)
        mock.stop()
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(ch, ignore_errors=True)
        if not games_existed:
            try:
                os.rmdir(r"C:\Games")            # we made it; remove it if empty again
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
