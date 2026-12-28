"""A painted look-alike of Discord's activity card, fed the exact activity
payload we send (or would send), so what you design is what Discord gets.

Approximation notes: Discord's layout shifts between client versions; this
follows the 2025-26 profile card (header verb + app name, 1:1 art with the
small image on its corner, details/state, then a progress bar for Listening /
Watching or an elapsed timer for Playing / Competing). Buttons are drawn but,
as in Discord, only OTHER people see them on your profile.
"""
from __future__ import annotations

import os
import time

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, QUrl, Signal, QObject, QPointF
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPixmap
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkDiskCache, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import QToolTip, QWidget

from .. import icons
from ..config import state_dir
from .theme import C

VERBS = {0: "Playing", 2: "Listening to", 3: "Watching", 5: "Competing in"}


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


class PreviewCard(QWidget):
    W = 380

    def __init__(self, images: ImageCache, parent=None):
        super().__init__(parent)
        self.images = images
        images.updated.connect(self.update)
        self.activity: dict | None = None
        self.app_name = "Clone Hero"
        self.empty_text = "Nothing is shown on your profile right now."
        self.now_offset = 0.0           # sample previews pin "now" to a fixed moment
        self._sample_now: float | None = None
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
        self.activity = activity
        # For samples, freeze the clock offset so the bar sits mid-song but
        # still ticks forward.
        self._sample_now = (sample_now - time.time()) if sample_now is not None else None
        self.updateGeometry()
        self.update()

    def _now(self) -> float:
        return time.time() + (self._sample_now or 0.0)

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

    def _height(self) -> int:
        if not self.activity:
            return 150
        h = 16 + 22 + 104 + 16
        btns = self.activity.get("buttons") or []
        h += len(btns) * 40
        return h + 92                    # member-list strip above the card

    # painting --------------------------------------------------------------
    def paintEvent(self, _e) -> None:
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
        w = self.width()
        a = self.activity
        y = 8.0
        # member-list row: how your name + status line reads in a server
        self._member_row(p, QRectF(12, y, w - 24, 64), a)
        y += 84
        card = QRectF(12, y, w - 24, self.height() - y - 8)
        path = QPainterPath()
        path.addRoundedRect(card, 10, 10)
        p.fillPath(path, QColor(C["dc_card"]))
        if not a:
            p.setPen(QColor(C["dc_sub"]))
            p.setFont(self._font(13))
            p.drawText(card.adjusted(16, 0, -16, 0), Qt.AlignCenter | Qt.TextWordWrap, self.empty_text)
            p.end()
            return
        x0, y0 = card.left() + 14, card.top() + 12
        verb = VERBS.get(a.get("type", 0), "Playing")
        p.setPen(QColor(C["dc_text"]))
        p.setFont(self._font(12, bold=True))
        p.drawText(QRectF(x0, y0, card.width() - 28, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   f"{verb} {self.app_name}")
        y0 += 26
        assets = a.get("assets") or {}
        art = QRectF(x0, y0, 96, 96)
        self._large_rect = art
        large = self._pix(assets.get("large_image", ""))
        clip = QPainterPath()
        clip.addRoundedRect(art, 8, 8)
        if large is not None and not large.isNull():
            p.save()
            p.setClipPath(clip)
            p.drawPixmap(art.toRect(), large.scaled(96 * 2, 96 * 2, Qt.KeepAspectRatioByExpanding,
                                                    Qt.SmoothTransformation))
            p.restore()
        elif assets.get("large_image"):
            p.fillPath(clip, QColor("#2B2D31"))
            p.drawPixmap(art.toRect(), icons.placeholder_art(192))
        small = self._pix(assets.get("small_image", "")) if assets.get("small_image") else None
        self._small_rect = QRectF()
        if large is not None or assets.get("large_image"):
            if small is not None and not small.isNull():
                r = QRectF(art.right() - 26, art.bottom() - 26, 32, 32)
                self._small_rect = r
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(C["dc_card"]))
                p.drawEllipse(r.adjusted(-3, -3, 3, 3))
                cp = QPainterPath()
                cp.addEllipse(r)
                p.save()
                p.setClipPath(cp)
                p.drawPixmap(r.toRect(), small.scaled(64, 64, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
                p.restore()
        # text column clears the small image, which overhangs the art's corner
        tx = art.right() + (18 if self._small_rect.isValid() else 14) if assets.get("large_image") else x0
        tw = card.right() - 14 - tx
        ty = y0 + 4
        if a.get("details"):
            p.setPen(QColor(C["dc_text"]))
            p.setFont(self._font(14, bold=True))
            ty = self._text(p, a["details"], tx, ty, tw, 2) + 2
        if a.get("state"):
            p.setPen(QColor(C["dc_sub"]))
            p.setFont(self._font(13))
            ty = self._text(p, a["state"], tx, ty, tw, 2) + 4
        ts = a.get("timestamps") or {}
        now = self._now()
        if ts.get("start"):
            start = ts["start"] / 1000.0
            end = ts.get("end", 0) / 1000.0
            if end and a.get("type") in (2, 3):
                total = max(1.0, end - start)
                el = min(max(0.0, now - start), total)
                by = max(ty + 4, art.bottom() - 18)
                p.setFont(self._font(12, mono=True))
                p.setPen(QColor(C["dc_sub"]))
                left, right = _fmt(el), _fmt(total)
                fm = QFontMetrics(p.font())
                lw, rw = fm.horizontalAdvance(left), fm.horizontalAdvance(right)
                p.drawText(QRectF(tx, by, lw + 2, 16), Qt.AlignLeft | Qt.AlignVCenter, left)
                p.drawText(QRectF(tx + tw - rw - 2, by, rw + 2, 16), Qt.AlignRight | Qt.AlignVCenter, right)
                bar = QRectF(tx + lw + 10, by + 6, max(10, tw - lw - rw - 20), 4)
                p.setPen(Qt.NoPen)
                p.setBrush(QColor("#4E5058"))
                p.drawRoundedRect(bar, 2, 2)
                p.setBrush(QColor("#FFFFFF"))
                p.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * el / total, bar.height()), 2, 2)
            else:
                p.setFont(self._font(12))
                p.setPen(QColor("#23A55A"))
                txt = f"{_fmt(end - now)} left" if end else f"{_fmt(now - start)} elapsed"
                by = max(ty + 2, art.bottom() - 18)
                p.drawText(QRectF(tx, by, tw, 16), Qt.AlignLeft | Qt.AlignVCenter, txt)
        by = art.bottom() + 14
        for b in a.get("buttons") or []:
            r = QRectF(x0, by, card.width() - 28, 32)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["dc_btn"]))
            p.drawRoundedRect(r, 6, 6)
            p.setPen(QColor(C["dc_text"]))
            p.setFont(self._font(13, bold=True))
            p.drawText(r, Qt.AlignCenter, b.get("label", ""))
            by += 40
        p.end()

    def _member_row(self, p: QPainter, r: QRectF, a: dict | None) -> None:
        p.setPen(Qt.NoPen)
        path = QPainterPath()
        path.addRoundedRect(r, 8, 8)
        p.fillPath(path, QColor("#1A1B1E"))
        av = QRectF(r.left() + 12, r.top() + 12, 40, 40)
        p.setBrush(QColor("#5865F2"))
        p.drawEllipse(av)
        p.setPen(QColor("white"))
        p.setFont(self._font(15, bold=True))
        p.drawText(av, Qt.AlignCenter, "Y")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["dc_bg"]))
        p.drawEllipse(QRectF(av.right() - 12, av.bottom() - 12, 15, 15))
        p.setBrush(QColor("#23A55A"))
        p.drawEllipse(QRectF(av.right() - 9.5, av.bottom() - 9.5, 10, 10))
        p.setPen(QColor(C["dc_text"]))
        p.setFont(self._font(14, bold=True))
        p.drawText(QRectF(av.right() + 12, r.top() + 12, r.width() - 80, 20), Qt.AlignLeft | Qt.AlignVCenter, "Your Name")
        p.setPen(QColor(C["dc_sub"]))
        p.setFont(self._font(12))
        line = ""
        if a:
            verb = VERBS.get(a.get("type", 0), "Playing")
            target = {1: a.get("state"), 2: a.get("details")}.get(a.get("status_display_type", 0)) or self.app_name
            line = f"{verb} {target}"
        fm = QFontMetrics(p.font())
        p.drawText(QRectF(av.right() + 12, r.top() + 32, r.width() - 80, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(line or "Online", Qt.ElideRight, int(r.width() - 80)))

    def _text(self, p: QPainter, text: str, x: float, y: float, w: float, max_lines: int) -> float:
        fm = QFontMetrics(p.font())
        words, lines, cur = text.split(" "), [], ""
        for word in words:
            trial = (cur + " " + word).strip()
            if fm.horizontalAdvance(trial) <= w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = fm.elidedText(lines[-1] + " …", Qt.ElideRight, int(w))
        for ln in lines:
            p.drawText(QRectF(x, y, w, fm.height()), Qt.AlignLeft | Qt.AlignVCenter,
                       fm.elidedText(ln, Qt.ElideRight, int(w)))
            y += fm.height()
        return y

    @staticmethod
    def _font(px: int, bold: bool = False, mono: bool = False) -> QFont:
        f = QFont("Consolas") if mono else QFont()       # QFont() = the platform UI font
        if mono:
            f.setStyleHint(QFont.Monospace)              # Menlo / DejaVu Sans Mono elsewhere
        f.setPixelSize(px)
        f.setBold(bold)
        return f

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
