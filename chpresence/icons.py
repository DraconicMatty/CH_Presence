"""Generated artwork: tray/app icon and the instrument badge pack.

Everything is drawn with QPainter paths at runtime: original vector art, no
image files, no emoji/font glyphs (whose licensing is murky), nothing copied
from Clone Hero. That keeps every asset covered by this project's MIT license.
The badges are what you upload to your Discord application's Rich Presence art
assets; their file names ARE the asset keys the app sends (chdata.INSTRUMENT_ICONS).
"""
from __future__ import annotations

import os

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QRadialGradient, QTransform)

# key: (disc colour, glyph, ribbon label or "")
BADGES: dict[str, tuple[str, str, str]] = {
    "guitar":   ("#F2A03D", "guitar", ""),
    "bass":     ("#3E8EDE", "bass", "BASS"),
    "rhythm":   ("#B27FE6", "guitar", "RHYTHM"),
    "coop":     ("#2EC4B6", "guitar", "CO-OP"),
    "drums":    ("#E5484D", "drum", ""),
    "prodrums": ("#E5484D", "drum", "PRO"),
    "keys":     ("#EAC15C", "keys", ""),
    "vocals":   ("#E85DA8", "mic", ""),
    "ghl":      ("#3A4055", "guitar", "GHL"),
    "ghlbass":  ("#2B4A7A", "bass", "GHL BASS"),
}
ASSET_KEYS = list(BADGES)

WHITE = QColor("#FFFFFF")
BLACK = QColor("#000000")


def _guitar_path(neck: float) -> QPainterPath:
    """Guitar silhouette in a unit box, upright: two bouts + neck + headstock.
    `neck` is the neck length (bass gets a longer one)."""
    body = QPainterPath()
    body.addEllipse(QPointF(0.5, 0.70), 0.21, 0.19)           # lower bout
    upper = QPainterPath()
    upper.addEllipse(QPointF(0.5, 0.50), 0.155, 0.14)         # upper bout
    body = body.united(upper)
    top = 0.70 - neck
    neck_p = QPainterPath()
    neck_p.addRect(QRectF(0.465, top, 0.07, 0.42 - top))
    head = QPainterPath()
    head.addRoundedRect(QRectF(0.44, top - 0.10, 0.12, 0.12), 0.03, 0.03)
    return body.united(neck_p).united(head)


def _draw_guitar(p: QPainter, ink: QColor, detail: QColor, neck: float) -> None:
    p.save()
    p.translate(0.5, 0.5)
    p.rotate(38)                                               # the classic slant
    p.translate(-0.5, -0.5)
    p.setBrush(ink)
    p.drawPath(_guitar_path(neck))
    p.setBrush(detail)
    p.drawEllipse(QPointF(0.5, 0.55), 0.055, 0.055)           # sound hole
    p.drawRoundedRect(QRectF(0.43, 0.73, 0.14, 0.035), 0.015, 0.015)   # bridge
    p.setPen(QPen(detail, 0.012))
    top = 0.70 - neck
    for y in (top + 0.06, top + 0.13, top + 0.20):            # frets
        p.drawLine(QPointF(0.465, y), QPointF(0.535, y))
    p.setPen(Qt.NoPen)
    p.restore()


def _draw_drum(p: QPainter, ink: QColor, detail: QColor) -> None:
    p.setPen(QPen(ink, 0.045, Qt.SolidLine, Qt.RoundCap))      # crossed sticks
    p.drawLine(QPointF(0.26, 0.17), QPointF(0.60, 0.50))
    p.drawLine(QPointF(0.74, 0.17), QPointF(0.40, 0.50))
    p.setPen(Qt.NoPen)
    p.setBrush(ink)
    p.drawEllipse(QPointF(0.26, 0.17), 0.04, 0.04)
    p.drawEllipse(QPointF(0.74, 0.17), 0.04, 0.04)
    shell = QPainterPath()
    shell.addRect(QRectF(0.22, 0.50, 0.56, 0.22))
    bottom = QPainterPath()
    bottom.addEllipse(QRectF(0.22, 0.64, 0.56, 0.16))
    p.drawPath(shell.united(bottom))
    p.setBrush(detail)                                         # tension lugs
    for x in (0.30, 0.43, 0.57, 0.70):
        p.drawRoundedRect(QRectF(x - 0.02, 0.58, 0.04, 0.12), 0.015, 0.015)
    p.setBrush(ink)                                            # batter head
    p.setPen(QPen(detail, 0.022))
    p.drawEllipse(QRectF(0.22, 0.42, 0.56, 0.16))
    p.setPen(Qt.NoPen)


def _draw_keys(p: QPainter, ink: QColor, detail: QColor) -> None:
    body = QRectF(0.18, 0.30, 0.64, 0.42)
    p.setBrush(ink)
    p.drawRoundedRect(body, 0.05, 0.05)
    p.setPen(QPen(detail, 0.014))
    n = 6
    w = body.width() / n
    for i in range(1, n):                                      # white-key gaps
        x = body.left() + i * w
        p.drawLine(QPointF(x, body.top() + 0.02), QPointF(x, body.bottom() - 0.02))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#0F1017") if ink == WHITE else ink)    # black keys
    for i in (1, 2, 4, 5):
        x = body.left() + i * w
        p.drawRoundedRect(QRectF(x - w * 0.30, body.top(), w * 0.60, body.height() * 0.58), 0.012, 0.012)


def _draw_mic(p: QPainter, ink: QColor, detail: QColor) -> None:
    p.save()
    p.translate(0.5, 0.5)
    p.rotate(-30)
    p.translate(-0.5, -0.5)
    handle = QPainterPath()
    handle.moveTo(0.455, 0.44)
    handle.lineTo(0.545, 0.44)
    handle.lineTo(0.525, 0.86)
    handle.quadTo(0.5, 0.89, 0.475, 0.86)
    handle.closeSubpath()
    p.setBrush(ink)
    p.drawPath(handle)
    p.drawEllipse(QRectF(0.37, 0.12, 0.26, 0.30))             # grille
    p.setPen(QPen(detail, 0.014))
    p.setBrush(Qt.NoBrush)
    for dx in (-0.06, 0.0, 0.06):                              # mesh
        p.drawLine(QPointF(0.5 + dx, 0.15), QPointF(0.5 + dx, 0.39))
    p.drawLine(QPointF(0.39, 0.27), QPointF(0.61, 0.27))
    p.setPen(Qt.NoPen)
    p.setBrush(detail)
    p.drawRoundedRect(QRectF(0.445, 0.44, 0.11, 0.04), 0.01, 0.01)   # collar
    p.restore()


def _draw_glyph(p: QPainter, kind: str, disc: QColor, box: QRectF) -> None:
    """Draw `kind` into `box`: a soft black silhouette offset as a drop shadow
    (keeps the glyph readable at Discord's 24 px), then the white glyph with
    details cut out in the disc colour."""
    for shadow in (True, False):
        p.save()
        dx, dy = (box.width() * 0.018, box.height() * 0.025) if shadow else (0.0, 0.0)
        p.translate(box.left() + dx, box.top() + dy)
        p.scale(box.width(), box.height())
        p.setPen(Qt.NoPen)
        if shadow:
            p.setOpacity(0.28)
        ink, detail = (BLACK, BLACK) if shadow else (WHITE, disc)
        if kind == "guitar":
            _draw_guitar(p, ink, detail, 0.40)
        elif kind == "bass":
            _draw_guitar(p, ink, detail, 0.50)
        elif kind == "drum":
            _draw_drum(p, ink, detail)
        elif kind == "keys":
            _draw_keys(p, ink, detail)
        elif kind == "mic":
            _draw_mic(p, ink, detail)
        p.restore()


STATE_COLOURS = {
    "song": "#4ED36A",        # presence live, in a song
    "on": "#5EC8F2",          # connected, idle/menus
    "off": "#666C82",         # Discord not connected / CH closed
    "paused": "#F2A03D",
    "error": "#E5484D",
}


def badge(key: str, size: int = 512) -> QPixmap:
    colour, glyph, label = BADGES[key]
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    s = float(size)
    # disc with a soft top highlight; Discord crops small images to a circle
    base = QColor(colour)
    grad = QLinearGradient(0, 0, 0, s)
    grad.setColorAt(0, base.lighter(125))
    grad.setColorAt(1, base.darker(130))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawEllipse(QRectF(0, 0, s, s))
    p.setBrush(QColor(255, 255, 255, 34))
    p.drawEllipse(QRectF(s * 0.12, s * 0.05, s * 0.76, s * 0.42))
    # glyph (a little smaller and higher when a ribbon sits under it)
    g = s * (0.74 if label else 0.84)
    top = s * (0.02 if label else 0.08)
    _draw_glyph(p, glyph, base, QRectF((s - g) / 2, top, g, g))
    if label:
        f = QFont("Bahnschrift")
        f.setWeight(QFont.Black)
        f.setPixelSize(int(s * (0.15 if len(label) <= 4 else 0.105)))
        p.setFont(f)
        rib = QRectF(s * 0.14, s * 0.64, s * 0.72, s * 0.19)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(15, 16, 23, 230))
        p.drawRoundedRect(rib, rib.height() / 2, rib.height() / 2)
        p.setPen(QColor("#FFFFFF"))
        p.drawText(rib, Qt.AlignCenter, label)
    p.end()
    return pm


def save_badges(folder: str, size: int = 512) -> list[str]:
    os.makedirs(folder, exist_ok=True)
    out = []
    for key in ASSET_KEYS:
        path = os.path.join(folder, f"{key}.png")
        badge(key, size).save(path, "PNG")
        out.append(path)
    return out


def app_pixmap(size: int = 256, state: str | None = None) -> QPixmap:
    """A note gem: dark puck, white rim, star-power-cyan core. An optional
    state dot (bottom-right) shows status in the tray."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = float(size)
    c = QPointF(s / 2, s / 2)
    # puck
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#0F1017"))
    p.drawEllipse(c, s * 0.48, s * 0.48)
    # rim
    p.setBrush(QColor("#E8EAF2"))
    p.drawEllipse(c, s * 0.42, s * 0.42)
    # core
    core = QRadialGradient(QPointF(s * 0.44, s * 0.4), s * 0.42)
    core.setColorAt(0.0, QColor("#B8ECFF"))
    core.setColorAt(0.55, QColor("#5EC8F2"))
    core.setColorAt(1.0, QColor("#1E6A87"))
    p.setBrush(QBrush(core))
    p.drawEllipse(c, s * 0.33, s * 0.33)
    # glint
    path = QPainterPath()
    path.addEllipse(QRectF(s * 0.30, s * 0.24, s * 0.26, s * 0.13))
    p.setBrush(QColor(255, 255, 255, 120))
    p.drawPath(path)
    if state:
        r = s * 0.17
        dc = QPointF(s - r - s * 0.02, s - r - s * 0.02)
        p.setBrush(QColor("#0F1017"))
        p.drawEllipse(dc, r + s * 0.045, r + s * 0.045)
        p.setBrush(QColor(STATE_COLOURS.get(state, "#666C82")))
        p.drawEllipse(dc, r, r)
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
