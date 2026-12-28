"""Small reusable widgets and helpers for the settings window."""
from __future__ import annotations

import sys

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import chdata
from ..templates import FIELDS
from .preview import TIMER_GREEN, draw_hourglass
from .theme import C

# ------------------------------------------------------------------ labels

def section(text: str) -> QLabel:
    """A section heading within a page."""
    label = QLabel(text)
    label.setObjectName("Section")
    return label


def hint(text: str) -> QLabel:
    """Small explanatory text under a control. Accepts rich text and links."""
    label = QLabel(text)
    label.setObjectName("Hint")
    label.setWordWrap(True)
    label.setTextFormat(Qt.RichText)
    label.setOpenExternalLinks(True)
    return label


def notice(title: str, text: str) -> QFrame:
    """A caution box: an amber title over a short rich-text explanation."""
    box = QFrame()
    box.setObjectName("Notice")
    lay = QVBoxLayout(box)
    lay.setContentsMargins(16, 12, 16, 12)
    lay.setSpacing(4)
    heading = QLabel(title)
    heading.setObjectName("NoticeTitle")
    body = QLabel(text)
    body.setObjectName("Dim")
    body.setWordWrap(True)
    body.setTextFormat(Qt.RichText)
    body.setOpenExternalLinks(True)
    lay.addWidget(heading)
    lay.addWidget(body)
    return box


class ElidedLabel(QLabel):
    """A one-line label that ends in "…" when it runs out of room, instead of
    pushing its parent wider. The full text is its tooltip."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setToolTip(text)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.drawText(self.rect(), self.alignment(),
                   self.fontMetrics().elidedText(self.text(), Qt.ElideRight, self.width()))
        p.end()


def link(url: str, text: str | None = None) -> str:
    """An accent-coloured HTML link for rich-text labels."""
    return f"<a href='{url}' style='color:{C['accent']}'>{text or url}</a>"


def dark_title_bar(window: QWidget) -> None:
    """Ask Windows for a dark title bar to match the theme (no-op elsewhere)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        value = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            int(window.winId()), DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(value), ctypes.sizeof(value))
    except Exception:       # cosmetic only: an older Windows just keeps its light bar
        pass


# ------------------------------------------------------------------ inputs

class NoWheelComboBox(QComboBox):
    """Ignores the mouse wheel unless it has focus, so scrolling the page past
    a dropdown never changes its value (the wheel goes to the page instead)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)          # the wheel doesn't grab focus

    def wheelEvent(self, event) -> None:
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class NoWheelSpinBox(QSpinBox):
    """The same wheel behaviour as NoWheelComboBox, for number boxes."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, event) -> None:
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


def fill_modifiers(combo: QComboBox, instrument: str, current: str) -> None:
    """Fill `combo` with "No Modifier" plus Clone Hero's modifiers for this
    instrument. Keeps `current` if it applies to the instrument, else falls
    back to none. Signals are blocked: the caller saves once the list settles."""
    combo.blockSignals(True)
    combo.clear()
    combo.addItem("No Modifier", "")
    for modifier in chdata.modifier_choices(instrument or ""):
        combo.addItem(chdata.modifier_name(modifier), modifier)
    combo.setCurrentIndex(max(0, combo.findData(current or "")))
    combo.blockSignals(False)


class FieldButton(QToolButton):
    """The "{ }" button: inserts a template field at the cursor of `target`."""

    def __init__(self, target: QLineEdit, parent=None):
        super().__init__(parent)
        self.setText("{ }")
        self.setToolTip("Insert a Field")
        self.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(self)
        groups: dict[str, QMenu] = {}
        for group, name, description in FIELDS:
            submenu = groups.get(group)
            if submenu is None:
                submenu = groups[group] = menu.addMenu(group)
            action = submenu.addAction(f"{{{name}}}   {description}")
            action.triggered.connect(lambda _=False, n=name: self._insert(target, n))
        menu.addSeparator()
        tip = menu.addAction("[ · {field}] Hides When the Field Is Empty")
        tip.setEnabled(False)
        self.setMenu(menu)

    @staticmethod
    def _insert(edit: QLineEdit, name: str) -> None:
        edit.insert(f"{{{name}}}")
        edit.setFocus()


# ------------------------------------------------------------------ status

class Dot(QWidget):
    """A small coloured status light."""

    def __init__(self, colour: str = C["faint"], parent=None):
        super().__init__(parent)
        self.colour = colour
        self.setFixedSize(12, 12)

    def set(self, colour: str) -> None:
        self.colour = colour
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.colour))
        p.drawEllipse(1, 1, 10, 10)
        p.end()


class StatusRow(QFrame):
    """One line of the Status page: a light, a title, a detail and an optional
    action button."""

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 12, 12, 12)
        row.setSpacing(12)
        self.dot = Dot()
        row.addWidget(self.dot, 0, Qt.AlignTop | Qt.AlignLeft)
        text = QVBoxLayout()
        text.setSpacing(3)
        self.title = QLabel(title)
        self.title.setObjectName("CardTitle")
        self.detail = QLabel("")
        self.detail.setObjectName("Dim")
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        text.addWidget(self.title)
        text.addWidget(self.detail)
        row.addLayout(text, 1)
        self.button = QPushButton()
        self.button.hide()
        row.addWidget(self.button, 0, Qt.AlignVCenter)

    def set(self, colour: str, detail: str, button: str = "", tooltip: str = "",
            enabled: bool = True) -> None:
        self.dot.set(colour)
        self.detail.setText(detail)
        self.button.setVisible(bool(button))
        self.button.setText(button)
        self.button.setEnabled(enabled)
        self.button.setToolTip(tooltip)


# ------------------------------------------------------------------ activity type

class TypeDemo(QWidget):
    """A miniature of what Discord draws for an activity type: a song timer
    (Playing) or a progress bar (Listening)."""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setFixedHeight(64)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(0, 0, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["dc_card"]))
        p.drawRoundedRect(r, 8, 8)
        font = self.font()
        font.setPixelSize(11)
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor(C["dc_text"]))
        p.drawText(12, 18, "Playing" if self.kind == "playing" else "Listening to Clone Hero")
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#3A3C42"))                 # album art placeholder
        p.drawRoundedRect(12, 26, 30, 30, 6, 6)
        if self.kind == "playing":
            self._paint_timer(p, font)
        else:
            self._paint_progress_bar(p, font, r.width())
        p.end()

    @staticmethod
    def _paint_timer(p: QPainter, font) -> None:
        font.setPixelSize(12)
        p.setFont(font)
        p.setPen(QColor(C["dc_text"]))
        p.drawText(52, 38, "Clone Hero")
        draw_hourglass(p, QRectF(52, 43, 10, 11), TIMER_GREEN)
        font.setBold(False)
        font.setPixelSize(11)
        p.setFont(font)
        p.setPen(TIMER_GREEN)
        p.drawText(66, 53, "3:43")

    @staticmethod
    def _paint_progress_bar(p: QPainter, font, width: int) -> None:
        font.setBold(False)
        font.setPixelSize(10)
        p.setFont(font)
        p.setPen(QColor(C["dc_sub"]))
        p.drawText(52, 52, "1:46")
        p.drawText(width - 34, 52, "5:26")
        left, right = 78, width - 40
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#4E5058"))
        p.drawRoundedRect(left, 47, right - left, 4, 2, 2)
        p.setBrush(QColor("#FFFFFF"))
        p.drawRoundedRect(left, 47, int((right - left) * 0.33), 4, 2, 2)
        font.setBold(True)
        font.setPixelSize(12)
        p.setFont(font)
        p.setPen(QColor(C["dc_text"]))
        p.drawText(52, 36, "Saurian King")


class OptionCard(QFrame):
    """A selectable card: a radio title, a demo, and its pros and cons."""

    def __init__(self, title: str, kind: str, pros: list[str], cons: list[str], parent=None):
        super().__init__(parent)
        self.setObjectName("Option")
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        self.radio = QRadioButton(title)
        self.radio.setObjectName("OptionTitle")
        lay.addWidget(self.radio)
        lay.addWidget(TypeDemo(kind))
        lines = [f"<span style='color:{C['ok']}'>&#10003;</span>&nbsp; {text}" for text in pros]
        lines += [f"<span style='color:{C['warn']}'>&#8211;</span>&nbsp; {text}" for text in cons]
        bullets = QLabel("<br>".join(lines))
        bullets.setWordWrap(True)
        bullets.setTextFormat(Qt.RichText)
        bullets.setObjectName("Dim")
        lay.addWidget(bullets)
        lay.addStretch(1)
        self.radio.toggled.connect(self.set_selected)

    def mousePressEvent(self, event) -> None:
        self.radio.setChecked(True)
        super().mousePressEvent(event)

    def set_selected(self, selected: bool) -> None:
        """Restyle the frame (the stylesheet keys off the `selected` property)."""
        self.setProperty("selected", bool(selected))
        self.style().unpolish(self)
        self.style().polish(self)
