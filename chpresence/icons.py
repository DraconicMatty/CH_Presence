"""Generated artwork: tray/app icon and the instrument badge pack.

Everything is drawn with QPainter at runtime: no image files, no emoji/font
glyphs (whose licensing is murky), nothing copied from Clone Hero. That keeps
every asset covered by this project's MIT license. The badges are what you
upload to your Discord application's Rich Presence art assets; their file
names ARE the asset keys the app sends (chdata.INSTRUMENT_ICONS).

Badges are TEXT ("PRO DRUMS"): Discord shows the small image at roughly
24-32 px, where a pictogram turns to mush but a big condensed word still reads.
"""
from __future__ import annotations

import math
import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QIcon, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient)

# key: (disc colour, label). Clone Hero has no Pro Guitar part, so there's no
# PRO GUITAR badge; GHL = Guitar Hero Live 6-fret.
BADGES: dict[str, tuple[str, str]] = {
    "guitar":   ("#E8892B", "GUITAR"),
    "bass":     ("#2F7FD6", "BASS"),
    "rhythm":   ("#9A62D9", "RHYTHM"),
    "coop":     ("#1FA89C", "CO-OP"),
    "drums":    ("#D9363C", "DRUMS"),
    "prodrums": ("#B8232A", "PRO DRUMS"),
    "keys":     ("#C9A227", "KEYS"),
    "vocals":   ("#D24C96", "VOCALS"),
    "ghl":      ("#3A4055", "GHL GUITAR"),
    "ghlbass":  ("#2B4A7A", "GHL BASS"),
}
ASSET_KEYS = list(BADGES)


def _badge_font(px: float) -> QFont:
    """Condensed heavy face: Bahnschrift on Windows; elsewhere Qt substitutes
    the system sans, condensed where the font supports it."""
    f = QFont("Bahnschrift")
    f.setStretch(QFont.Condensed)
    f.setWeight(QFont.Bold)
    f.setPixelSize(max(1, int(px)))
    return f


def badge(key: str, size: int = 512) -> QPixmap:
    colour, label = BADGES[key]
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    s = float(size)
    base = QColor(colour)
    grad = QLinearGradient(0, 0, 0, s)
    grad.setColorAt(0, base.lighter(118))
    grad.setColorAt(1, base.darker(125))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawEllipse(QRectF(0, 0, s, s))
    # thin inner ring keeps the edge crisp against Discord's dark card
    p.setPen(QPen(QColor(255, 255, 255, 60), s * 0.02))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QRectF(s * 0.03, s * 0.03, s * 0.94, s * 0.94))

    # Fit the words into the circle's inscribed box as large as they go.
    lines = label.split(" ")
    # widths the circle allows at these heights (chord of a circle), with margin
    box_w = s * (0.86 if len(lines) == 1 else 0.78)
    box_h = s * (0.48 if len(lines) == 1 else 0.70)
    line_h = box_h / len(lines)
    px = line_h * 1.25
    for _ in range(40):                       # shrink until the widest line fits
        fm = QFontMetricsF(_badge_font(px))
        widest = max(fm.horizontalAdvance(w) for w in lines)
        if widest <= box_w and fm.capHeight() <= line_h * 0.82:
            break
        px *= 0.94
    font = _badge_font(px)
    fm = QFontMetricsF(font)
    p.setFont(font)
    cap = fm.capHeight()
    gap = line_h - cap
    total = cap * len(lines) + gap * (len(lines) - 1)
    y = (s - total) / 2 + cap                 # baseline of the first line
    for word in lines:
        x = (s - fm.horizontalAdvance(word)) / 2
        p.setPen(QColor(0, 0, 0, 90))         # soft shadow for small sizes
        p.drawText(QPointF(x + s * 0.012, y + s * 0.016), word)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(QPointF(x, y), word)
        y += cap + gap
    p.end()
    return pm


STATE_COLOURS = {
    "song": "#4ED36A",        # presence live, in a song
    "on": "#5EC8F2",          # connected, idle/menus
    "off": "#666C82",         # Discord not connected / CH closed
    "paused": "#F2A03D",
    "error": "#E5484D",
}

# The icon's palette: the five gem colours, and the dark tile behind them.
GEM_COLOURS = ("#4ED36A", "#E5484D", "#EBC93F", "#5EC8F2", "#F2A03D")
TILE = "#12141C"


def _grey(colour: str | QColor, dim: float = 1.0) -> QColor:
    """The colour's greyscale (luma) value, optionally dimmed."""
    c = QColor(colour)
    y = min(255, round((0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) * dim))
    return QColor(y, y, y, c.alpha())


def save_badges(folder: str, size: int = 512) -> list[str]:
    os.makedirs(folder, exist_ok=True)
    out = []
    for key in ASSET_KEYS:
        path = os.path.join(folder, f"{key}.png")
        badge(key, size).save(path, "PNG")
        out.append(path)
    return out


def app_pixmap(size: int = 256, state: str | None = None) -> QPixmap:
    """A rounded tile with the five gem colours as a ring: a note
    "broadcasting" round the dial. In the tray a Discord-style status dot sits
    bottom-right. When sharing is paused the whole icon goes greyscale (each
    gem keeps its own shade, dimmed) and the dot becomes a pause badge, so it
    reads as switched off even at 16 px."""
    paused = state == "paused"

    def tone(colour: str, dim: float = 1.0) -> QColor:
        return _grey(colour, dim) if paused else QColor(colour)

    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = float(size)
    p.setPen(Qt.NoPen)
    p.setBrush(tone(TILE))
    p.drawRoundedRect(QRectF(0, 0, s, s), s * 0.22, s * 0.22)

    small = size <= 24
    c = QPointF(s / 2, s / 2)
    radius = s * (0.30 if small else 0.27)
    width = s * (0.15 if small else 0.11)
    seg = 360.0 / len(GEM_COLOURS)
    ring = QRectF(c.x() - radius, c.y() - radius, radius * 2, radius * 2)
    # Big sizes: five separate rounded gems (lozenges bent round the
    # dial). A round cap overhangs the arc by (width/2)/radius, so subtract it.
    cap = 0.0 if small else math.degrees(width / 2 / radius)
    sweep = seg if small else seg - 2 * cap - 9.0
    for i, colour in enumerate(GEM_COLOURS):
        col = tone(colour, 0.72)
        mid = 90 - i * seg                    # green on top, then clockwise
        start = mid + sweep / 2
        if not small:                          # a soft glow behind each gem
            glow = QColor(col)
            glow.setAlpha(55)
            gp = QPen(glow, width * 1.9)
            gp.setCapStyle(Qt.RoundCap)
            p.setPen(gp)
            p.drawArc(ring, int(start * 16), int(-sweep * 16))
        pen = QPen(col, width)
        pen.setCapStyle(Qt.FlatCap if small else Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(ring, int(start * 16), int(-sweep * 16))
    # the note's white centre
    p.setPen(Qt.NoPen)
    p.setBrush(tone("#E8EAF2", 0.72))
    p.drawEllipse(c, s * (0.11 if small else 0.09), s * (0.11 if small else 0.09))

    if state:
        r = s * (0.22 if small else 0.19 if size <= 40 else 0.15)
        dc = QPointF(s - r - (0 if size <= 40 else s * 0.03), s - r - (0 if size <= 40 else s * 0.03))
        p.setBrush(tone(TILE))
        p.drawEllipse(dc, r + s * 0.05, r + s * 0.05)     # cut-out, like Discord's status dot
        # paused: a light grey badge, the brightest thing on the dimmed icon
        p.setBrush(QColor("#C8C8C8") if paused else QColor(STATE_COLOURS.get(state, "#666C82")))
        p.drawEllipse(dc, r, r)
        if paused and size >= 20:                          # pause bars
            p.setBrush(tone(TILE))
            bw, bh = r * 0.30, r * 1.0
            p.drawRect(QRectF(dc.x() - bw * 1.45, dc.y() - bh / 2, bw, bh))
            p.drawRect(QRectF(dc.x() + bw * 0.45, dc.y() - bh / 2, bw, bh))
    p.end()
    return pm


def app_icon(state: str | None = None) -> QIcon:
    icon = QIcon()
    for sz in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        icon.addPixmap(app_pixmap(sz, state))
    return icon


def placeholder_art(size: int = 256) -> QPixmap:
    """Stand-in cover for the preview when an image can't be fetched."""
    pm = QPixmap(size, size)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, size, size)
    g.setColorAt(0, QColor("#1E3A48"))
    g.setColorAt(1, QColor("#161822"))
    p.fillRect(pm.rect(), g)
    gem = app_pixmap(int(size * 0.6))
    p.drawPixmap(int(size * 0.2), int(size * 0.2), gem)
    p.setPen(QPen(QColor(255, 255, 255, 30), max(1, size // 64)))
    p.end()
    return pm


def save_ico(path: str) -> None:
    """Multi-size .ico for the PyInstaller build."""
    app_pixmap(256).save(path, "ICO")
