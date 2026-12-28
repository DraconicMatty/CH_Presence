"""A painted look-alike of Discord's activity card, fed the exact activity
payload we send (or would send), so what you design is what Discord gets.

Layout matched against real Discord screenshots (desktop client, late 2026):

  Playing / Competing      header: just the verb ("Playing")
                           text:   APP NAME (bold) / details / state /
                                   timer: hourglass + time left when there's an
                                   end timestamp, else gamepad + time elapsed
  Listening / Watching     header: "Listening to <app>"
                           text:   details (bold) / state / progress bar

Every text line is a single line, cut with an ellipsis, as Discord does. The
small image sits on the big image's bottom-right corner. Buttons are drawn
but, as in Discord, only OTHER people see them on your profile.
"""
from __future__ import annotations

import os
import time

from PySide6.QtCore import QObject, QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkDiskCache, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QToolTip, QWidget

from .. import icons
from ..config import state_dir
from .theme import C

VERBS = {0: "Playing", 2: "Listening to", 3: "Watching", 5: "Competing in"}
TIMER_GREEN = QColor("#3BA55D")


class ImageCache(QObject):
    """URL -> QPixmap with a small disk cache; emits `updated` as images land."""
    updated = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.nam = QNetworkAccessManager(self)
        disk = QNetworkDiskCache(self)
        disk.setCacheDirectory(os.path.join(state_dir(), "image_cache"))
        disk.setMaximumCacheSize(32 * 1024 * 1024)
        self.nam.setCache(disk)
        self._pix: dict[str, QPixmap | None] = {}

    def get(self, url: str) -> QPixmap | None:
        if not url:
            return None
        if url in self._pix:
            return self._pix[url]
        self._pix[url] = None
        req = QNetworkRequest(QUrl(url))
        req.setAttribute(QNetworkRequest.CacheLoadControlAttribute, QNetworkRequest.PreferCache)
        req.setHeader(QNetworkRequest.UserAgentHeader, "CHPresence/1.0")
        reply = self.nam.get(req)
        reply.finished.connect(lambda r=reply, u=url: self._done(u, r))
        return None

    def _done(self, url: str, reply: QNetworkReply) -> None:
        if reply.error() == QNetworkReply.NoError:
            pm = QPixmap()
            if pm.loadFromData(reply.readAll()):
                self._pix[url] = pm
                self.updated.emit()
        reply.deleteLater()


def _fmt(sec: float) -> str:
    sec = max(0, int(sec))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _font(px: int, bold: bool = False, mono: bool = False) -> QFont:
    f = QFont("Consolas") if mono else QFont()       # QFont() = the platform UI font
    if mono:
        f.setStyleHint(QFont.Monospace)              # Menlo / DejaVu Sans Mono elsewhere
    f.setPixelSize(px)
    f.setBold(bold)
    return f


def _hourglass(p: QPainter, r: QRectF, colour: QColor) -> None:
    pen = QPen(colour, max(1.2, r.width() / 9))
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    x0, x1, y0, y1 = r.left() + r.width() * 0.2, r.right() - r.width() * 0.2, r.top(), r.bottom()
    path = QPainterPath(QPointF(x0, y0))
    path.lineTo(x1, y0)
    path.lineTo(r.center().x() + r.width() * 0.06, r.center().y())
    path.lineTo(x1, y1)
    path.lineTo(x0, y1)
    path.lineTo(r.center().x() - r.width() * 0.06, r.center().y())
    path.closeSubpath()
    p.drawPath(path)
    p.setPen(Qt.NoPen)
    p.setBrush(colour)
    sand = QPainterPath(QPointF(x0 + r.width() * 0.12, y1 - r.height() * 0.05))
    sand.lineTo(x1 - r.width() * 0.12, y1 - r.height() * 0.05)
    sand.lineTo(r.center().x(), r.center().y() + r.height() * 0.18)
    sand.closeSubpath()
    p.drawPath(sand)


def _gamepad(p: QPainter, r: QRectF, colour: QColor) -> None:
    p.setPen(Qt.NoPen)
    p.setBrush(colour)
    body = QRectF(r.left(), r.top() + r.height() * 0.2, r.width(), r.height() * 0.62)
    p.drawRoundedRect(body, body.height() * 0.45, body.height() * 0.45)
    p.setBrush(QColor(C["dc_card"]))
    cx, cy = body.left() + body.width() * 0.28, body.center().y()
    a = body.height() * 0.16
    p.drawRect(QRectF(cx - a * 1.6, cy - a / 2, a * 3.2, a))          # d-pad
    p.drawRect(QRectF(cx - a / 2, cy - a * 1.6, a, a * 3.2))
    for dx, dy in ((0.72, -0.18), (0.82, 0.12)):                          # buttons
        p.drawEllipse(QPointF(body.left() + body.width() * dx, cy + body.height() * dy), a * 0.6, a * 0.6)


class PreviewCard(QWidget):
    W = 380
    ART = 80

    def __init__(self, images: ImageCache, parent=None, show_member: bool = False):
        super().__init__(parent)
        self.images = images
        images.updated.connect(self.update)
        self.activity: dict | None = None
        self.app_name = "Clone Hero"
        self.empty_text = "Nothing is shown on your profile right now."
        self.show_member = show_member
        self._set_at = time.time()
        self._large_rect = QRectF()
        self._small_rect = QRectF()
        self.setMouseTracking(True)
        self.setMinimumWidth(self.W)
        self._tick = QTimer(self)
        self._tick.setInterval(1000)
        self._tick.timeout.connect(self.update)
        self._tick.start()

    # data ------------------------------------------------------------------
    def set_activity(self, activity: dict | None, sample_now: float | None = None) -> None:
        if activity != self.activity:
            self._set_at = time.time()          # Discord counts "elapsed" from here w/o timestamps
        self.activity = activity
        self.updateGeometry()
        self.update()

    def _pix(self, key_or_url: str) -> QPixmap | None:
        if not key_or_url:
            return None
        if key_or_url.startswith(("http://", "https://")):
            return self.images.get(key_or_url)
        if key_or_url in icons.BADGES:
            return icons.badge(key_or_url, 128)
        return None                      # unknown asset key: Discord shows nothing

    def sizeHint(self) -> QSize:
        return QSize(self.W, self._height())

    def minimumSizeHint(self) -> QSize:
        return QSize(self.W, self._height())

    def _height(self) -> int:
        member = 76 if self.show_member else 0
        if not self.activity:
            return member + 76
        h = 12 + 20 + 10 + self.ART + 14
        h += len(self.activity.get("buttons") or []) * 40
        return member + h

    # painting --------------------------------------------------------------
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        w = self.width()
        a = self.activity
        y = 0.0
        if self.show_member:
            self._member_row(p, QRectF(0, 0, w, 64), a)
            y = 76.0
        card = QRectF(0, y, w, self.height() - y)
        path = QPainterPath()
        path.addRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        p.fillPath(path, QColor(C["dc_card"]))
        p.setPen(QPen(QColor(255, 255, 255, 14), 1))
        p.setBrush(Qt.NoBrush)               # border only (the member row left a brush set)
        p.drawPath(path)
        if not a:
            p.setPen(QColor(C["dc_sub"]))
            p.setFont(_font(13))
            p.drawText(card.adjusted(16, 0, -16, 0), Qt.AlignCenter | Qt.TextWordWrap, self.empty_text)
            p.end()
            return
        atype = a.get("type", 0)
        playing_style = atype in (0, 5)
        x0, y0 = card.left() + 14, card.top() + 12
        # header + the "..." menu Discord draws at top-right
        verb = VERBS.get(atype, "Playing")
        header = verb if playing_style else f"{verb} {self.app_name}"
        p.setPen(QColor(C["dc_text"]))
        p.setFont(_font(12, bold=True))
        p.drawText(QRectF(x0, y0, card.width() - 60, 18), Qt.AlignLeft | Qt.AlignVCenter, header)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["dc_sub"]))
        for i in range(3):
            p.drawEllipse(QPointF(card.right() - 30 + i * 6, y0 + 9), 1.6, 1.6)
        y0 += 30

        assets = a.get("assets") or {}
        art = QRectF(x0, y0, self.ART, self.ART)
        self._large_rect = QRectF()
        self._small_rect = QRectF()
        has_art = bool(assets.get("large_image"))
        if has_art:
            self._large_rect = art
            large = self._pix(assets["large_image"])
            clip = QPainterPath()
            clip.addRoundedRect(art, 10, 10)
            p.save()
            p.setClipPath(clip)
            if large is not None and not large.isNull():
                p.drawPixmap(art.toRect(), large.scaled(self.ART * 2, self.ART * 2,
                                                        Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
            else:
                p.drawPixmap(art.toRect(), icons.placeholder_art(self.ART * 2))
            p.restore()
            small = self._pix(assets.get("small_image", ""))
            if small is not None and not small.isNull():
                r = QRectF(art.right() - 24, art.bottom() - 24, 30, 30)
                self._small_rect = r
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(C["dc_card"]))
                p.drawEllipse(r.adjusted(-3, -3, 3, 3))
                cp = QPainterPath()
                cp.addEllipse(r)
                p.save()
                p.setClipPath(cp)
                p.drawPixmap(r.toRect(), small.scaled(60, 60, Qt.KeepAspectRatioByExpanding,
                                                      Qt.SmoothTransformation))
                p.restore()

        tx = art.right() + 16 if has_art else x0
        tw = card.right() - 14 - tx
        lines: list[tuple[str, QFont, QColor]] = []
        if playing_style:
            lines.append((self.app_name, _font(15, bold=True), QColor(C["dc_text"])))
            if a.get("details"):
                lines.append((a["details"], _font(13), QColor("#DBDEE1")))
        elif a.get("details"):
            lines.append((a["details"], _font(15, bold=True), QColor(C["dc_text"])))
        if a.get("state"):
            lines.append((a["state"], _font(13), QColor("#DBDEE1") if playing_style else QColor(C["dc_sub"])))

        ts = a.get("timestamps") or {}
        timer_h = 18 if (playing_style or ts.get("start")) else 0
        heights = [QFontMetrics(f).height() for _t, f, _c in lines]
        block = sum(heights) + timer_h
        ty = art.top() + max(0.0, (self.ART - block) / 2) if has_art else y0
        for (text, font, colour), lh in zip(lines, heights):
            p.setFont(font)
            p.setPen(colour)
            p.drawText(QRectF(tx, ty, tw, lh), Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetrics(font).elidedText(text, Qt.ElideRight, int(tw)))
            ty += lh
        now = time.time()
        start = ts.get("start", 0) / 1000.0
        end = ts.get("end", 0) / 1000.0
        if not playing_style and start and end:
            total = max(1.0, end - start)
            el = min(max(0.0, now - start), total)
            by = ty + 4
            p.setFont(_font(12, mono=True))
            p.setPen(QColor(C["dc_sub"]))
            left, right = _fmt(el), _fmt(total)
            fm = QFontMetrics(p.font())
            lw, rw = fm.horizontalAdvance(left), fm.horizontalAdvance(right)
            p.drawText(QRectF(tx, by, lw + 2, 14), Qt.AlignLeft | Qt.AlignVCenter, left)
            p.drawText(QRectF(tx + tw - rw - 2, by, rw + 2, 14), Qt.AlignRight | Qt.AlignVCenter, right)
            bar = QRectF(tx + lw + 8, by + 5, max(10, tw - lw - rw - 16), 4)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#4E5058"))
            p.drawRoundedRect(bar, 2, 2)
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * el / total, bar.height()), 2, 2)
        elif timer_h:
            by = ty + 2
            icon = QRectF(tx, by + 2, 13, 13)
            if end:
                _hourglass(p, icon.adjusted(1.5, 0, -1.5, 0), TIMER_GREEN)
                txt = _fmt(end - now)
            else:
                _gamepad(p, icon, TIMER_GREEN)
                txt = _fmt(now - (start or self._set_at))
            p.setFont(_font(13, mono=True))
            p.setPen(TIMER_GREEN)
            p.drawText(QRectF(tx + 18, by, tw - 18, 17), Qt.AlignLeft | Qt.AlignVCenter, txt)

        by = art.bottom() + 14
        for b in a.get("buttons") or []:
            r = QRectF(x0, by, card.width() - 28, 32)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["dc_btn"]))
            p.drawRoundedRect(r, 6, 6)
            p.setPen(QColor(C["dc_text"]))
            p.setFont(_font(13, bold=True))
            p.drawText(r, Qt.AlignCenter, b.get("label", ""))
            by += 40
        p.end()

    def _member_row(self, p: QPainter, r: QRectF, a: dict | None) -> None:
        """How your name + status line reads in a server's member list."""
        p.setPen(Qt.NoPen)
        path = QPainterPath()
        path.addRoundedRect(r, 8, 8)
        p.fillPath(path, QColor("#1A1B1E"))
        av = QRectF(r.left() + 12, r.top() + 12, 40, 40)
        p.setBrush(QColor("#5865F2"))
        p.drawEllipse(av)
        p.setPen(QColor("white"))
        p.setFont(_font(15, bold=True))
        p.drawText(av, Qt.AlignCenter, "Y")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["dc_bg"]))
        p.drawEllipse(QRectF(av.right() - 12, av.bottom() - 12, 15, 15))
        p.setBrush(QColor("#23A55A"))
        p.drawEllipse(QRectF(av.right() - 9.5, av.bottom() - 9.5, 10, 10))
        p.setPen(QColor(C["dc_text"]))
        p.setFont(_font(14, bold=True))
        p.drawText(QRectF(av.right() + 12, r.top() + 12, r.width() - 80, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   "Your Name")
        p.setPen(QColor(C["dc_sub"]))
        p.setFont(_font(12))
        line = "Online"
        if a:
            verb = VERBS.get(a.get("type", 0), "Playing")
            target = {1: a.get("state"), 2: a.get("details")}.get(a.get("status_display_type", 0)) or self.app_name
            line = f"{verb} {target}"
        fm = QFontMetrics(p.font())
        p.drawText(QRectF(av.right() + 12, r.top() + 32, r.width() - 80, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(line, Qt.ElideRight, int(r.width() - 80)))

    # hover tooltips mirror Discord's image hover text ------------------------
    def mouseMoveEvent(self, e) -> None:
        a = self.activity or {}
        assets = a.get("assets") or {}
        pos = QPointF(e.position())
        tip = ""
        if self._small_rect.contains(pos):
            tip = assets.get("small_text", "")
        elif self._large_rect.contains(pos):
            tip = assets.get("large_text", "")
        if tip:
            QToolTip.showText(e.globalPosition().toPoint(), tip, self)
        else:
            QToolTip.hideText()
