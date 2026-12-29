"""Design tokens and the stylesheet. The palette: a dim living-room dark,
star-power cyan as the one accent, and gem colours only where they mean
something (status)."""
from __future__ import annotations

import os
import tempfile

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPalette, QPen, QPixmap

C = {
    "bg": "#0F1017",
    "surface": "#161822",
    "panel": "#1B1E2A",
    "raised": "#232736",
    "hover": "#2A2F41",
    "line": "#282C3B",
    "line_strong": "#3A4055",
    "text": "#E8EAF2",
    "dim": "#9AA0B4",
    "faint": "#666C82",
    "accent": "#5EC8F2",
    "accent_deep": "#1E6A87",
    "ok": "#4ED36A",
    "bad": "#E5484D",
    "warn": "#F2A03D",
    "warn_line": "#6B4C26",        # a muted amber for the border of caution boxes
    # Discord's own dark-theme card colours, for the preview only
    "dc_bg": "#111214",
    "dc_card": "#232428",
    "dc_text": "#F2F3F5",
    "dc_sub": "#B5BAC1",
    "dc_btn": "#4E5058",
}

FONT_DISPLAY = "Bahnschrift"       # headings; other platforms substitute their default


def palette() -> QPalette:
    p = QPalette()
    p.setColor(QPalette.Window, QColor(C["bg"]))
    p.setColor(QPalette.WindowText, QColor(C["text"]))
    p.setColor(QPalette.Base, QColor(C["surface"]))
    p.setColor(QPalette.AlternateBase, QColor(C["panel"]))
    p.setColor(QPalette.Text, QColor(C["text"]))
    p.setColor(QPalette.Button, QColor(C["raised"]))
    p.setColor(QPalette.ButtonText, QColor(C["text"]))
    p.setColor(QPalette.Highlight, QColor(C["accent_deep"]))
    p.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    p.setColor(QPalette.ToolTipBase, QColor(C["raised"]))
    p.setColor(QPalette.ToolTipText, QColor(C["text"]))
    p.setColor(QPalette.PlaceholderText, QColor(C["faint"]))
    p.setColor(QPalette.Link, QColor(C["accent"]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, role, QColor(C["faint"]))
    return p


# No font-family on QWidget: Qt's default is the platform UI font (Segoe UI on
# Windows, San Francisco on macOS, the desktop's font on Linux).
STYLE = f"""
QWidget {{ font-size: 13px; color: {C['text']}; }}
QDialog, #Root {{ background: {C['bg']}; }}
QToolTip {{ background: {C['raised']}; color: {C['text']}; border: 1px solid {C['line_strong']}; padding: 6px; }}

/* navigation column */
#NavColumn {{ background: {C['surface']}; border-right: 1px solid {C['line']}; }}
#Nav {{ background: transparent; border: none; outline: 0; padding-top: 8px; }}
#Nav::item {{ padding: 10px 18px; margin: 2px 8px; border-radius: 6px; color: {C['dim']}; }}
#Nav::item:hover {{ background: {C['hover']}; color: {C['text']}; }}
#Nav::item:selected {{ background: {C['raised']}; color: {C['text']}; border-left: 3px solid {C['accent']}; }}
#BrandBox {{ background: {C['bg']}; border: 1px solid {C['line']}; border-radius: 12px; }}
#Brand {{ font-family: "{FONT_DISPLAY}"; font-size: 18px; font-weight: 600; padding: 10px 0 4px 0; }}
#BrandSub {{ color: {C['faint']}; font-size: 12px; }}
#NavFooter {{ color: {C['faint']}; padding: 12px 18px 14px 18px; font-size: 11px; }}

/* text roles */
#PageTitle {{ font-family: "{FONT_DISPLAY}"; font-size: 22px; font-weight: 600; }}
#Section {{ font-family: "{FONT_DISPLAY}"; font-size: 14px; font-weight: 600; color: {C['accent']};
    padding-top: 14px; }}
#DialogHeading {{ font-family: "{FONT_DISPLAY}"; font-size: 16px; font-weight: 600; }}
#AboutName {{ font-family: "{FONT_DISPLAY}"; font-size: 24px; font-weight: 600; }}
#CardTitle {{ font-weight: 600; }}
#Hint {{ color: {C['faint']}; font-size: 12px; }}
#Dim {{ color: {C['dim']}; }}
QLabel:disabled, QCheckBox:disabled, QRadioButton:disabled, QToolButton:disabled {{ color: {C['faint']}; }}
#Warn {{ color: {C['warn']}; font-size: 12px; }}
#Pill {{ background: {C['raised']}; border: 1px solid {C['line_strong']}; border-radius: 9px;
    padding: 2px 10px; color: {C['dim']}; font-size: 11px; font-weight: 600; }}

/* surfaces */
#Card {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 10px; }}
#Notice {{ background: {C['panel']}; border: 1px solid {C['warn_line']}; border-radius: 10px; }}
#NoticeTitle {{ color: {C['warn']}; font-weight: 600; }}
#Option {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 10px; }}
#Option:hover {{ border-color: {C['line_strong']}; }}
#Option[selected="true"] {{ border: 2px solid {C['accent']}; background: {C['raised']}; }}
QRadioButton#OptionTitle {{ font-weight: 600; font-size: 14px; }}
#PreviewPane {{ background: {C['dc_bg']}; border-left: 1px solid {C['line']}; }}

/* inputs */
QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {{
    background: {C['surface']}; border: 1px solid {C['line_strong']}; border-radius: 6px;
    padding: 5px 8px; selection-background-color: {C['accent_deep']};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {C['accent']}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {C['faint']}; background: {C['panel']}; }}
QComboBox {{ padding-right: 28px; }}
QComboBox:hover, QSpinBox:hover {{ border-color: {C['faint']}; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 28px;
    border: none; background: transparent; }}
QComboBox QAbstractItemView {{ background: {C['raised']}; border: 1px solid {C['line_strong']};
    selection-background-color: {C['hover']}; outline: 0; padding: 4px; }}
QSpinBox {{ padding-right: 24px; }}
QSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: 22px;
    border: none; background: transparent; }}
QSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: 22px;
    border: none; background: transparent; }}
QCheckBox, QRadioButton {{ spacing: 8px; }}

/* buttons */
QPushButton {{ background: {C['raised']}; border: 1px solid {C['line_strong']}; border-radius: 6px;
    padding: 6px 14px; }}
QPushButton:hover {{ background: {C['hover']}; }}
QPushButton:pressed {{ background: {C['line']}; }}
QPushButton:disabled {{ color: {C['faint']}; border-color: {C['line']}; }}
QPushButton#Primary {{ background: {C['accent_deep']}; border-color: {C['accent']}; color: white;
    font-weight: 600; }}
QPushButton#Primary:hover {{ background: #24799A; }}
QPushButton#Primary:disabled {{ background: {C['raised']}; border-color: {C['line']}; color: {C['faint']};
    font-weight: 400; }}
#SegBar {{ background: {C['surface']}; border: 1px solid {C['line_strong']}; border-radius: 10px; }}
QPushButton#Seg {{ background: transparent; border: 1px solid transparent; border-radius: 7px;
    padding: 6px 18px; color: {C['dim']}; font-weight: 600; }}
QPushButton#Seg:hover {{ background: {C['hover']}; color: {C['text']}; }}
QPushButton#Seg:checked {{ background: {C['accent_deep']}; border-color: {C['accent']}; color: #FFFFFF; }}
QToolButton {{ background: {C['raised']}; border: 1px solid {C['line_strong']}; border-radius: 6px;
    padding: 4px 8px; }}
QToolButton:hover {{ background: {C['hover']}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

/* the licenses dialog */
#LicenseList {{ background: {C['surface']}; border: 1px solid {C['line']}; border-radius: 10px;
    outline: 0; padding: 4px; }}
#LicenseList::item {{ border-radius: 6px; margin: 1px 0; }}
#LicenseList::item:hover {{ background: {C['hover']}; }}
#LicenseList::item:selected {{ background: {C['raised']}; border-left: 3px solid {C['accent']}; }}
#LicenseText {{ background: {C['surface']}; border: 1px solid {C['line']}; border-radius: 10px;
    padding: 10px; color: {C['dim']}; }}

/* scrolling and menus */
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 4px 2px 4px 2px; }}
QScrollBar::handle:vertical {{ background: {C['line_strong']}; border-radius: 4px; min-height: 36px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px 4px 2px 4px; }}
QScrollBar::handle:horizontal {{ background: {C['line_strong']}; border-radius: 4px; min-width: 36px; }}
QScrollBar::handle:hover {{ background: {C['faint']}; }}
QScrollBar::handle:pressed {{ background: {C['dim']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
QMenu {{ background: {C['raised']}; border: 1px solid {C['line_strong']}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 14px; border-radius: 4px; }}
QMenu::item:selected {{ background: {C['hover']}; }}
QMenu::item:disabled {{ color: {C['dim']}; }}
QMenu::separator {{ height: 1px; background: {C['line']}; margin: 4px 8px; }}
"""

# Qt stylesheets can only draw arrows, ticks and radio dots from image files,
# so they're rendered once into a temp folder.
_GLYPH_STYLE = """
QComboBox::down-arrow {{ image: url("{down}"); width: 12px; height: 12px; }}
QComboBox::down-arrow:on {{ image: url("{up}"); }}
QComboBox::down-arrow:disabled {{ image: url("{down_off}"); }}
QSpinBox::up-arrow {{ image: url("{up}"); width: 10px; height: 10px; }}
QSpinBox::down-arrow {{ image: url("{down}"); width: 10px; height: 10px; }}
QSpinBox::up-arrow:disabled {{ image: url("{up_off}"); }}
QSpinBox::down-arrow:disabled {{ image: url("{down_off}"); }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; }}
QCheckBox::indicator {{ border: 1px solid {faint}; border-radius: 4px; background: {surface}; }}
QCheckBox::indicator:hover {{ border-color: {dim}; }}
QCheckBox::indicator:checked {{ background: {accent_deep}; border-color: {accent}; image: url("{check}"); }}
QCheckBox::indicator:disabled {{ border-color: {line}; background: {panel}; }}
QRadioButton::indicator {{ border: 1px solid {faint}; border-radius: 8px; background: {surface}; }}
QRadioButton::indicator:hover {{ border-color: {dim}; }}
QRadioButton::indicator:checked {{ border-color: {accent}; image: url("{dot}"); }}
"""

_GLYPH_SIZE = 48        # 4x the drawn size, so glyphs stay crisp at any DPI


def _stroke_pen(colour: str, width: float) -> QPen:
    pen = QPen(QColor(colour), width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def _render_glyph(path: str, paint) -> str:
    """Draw one glyph with `paint(painter)`, save it, and return its QSS url."""
    pm = QPixmap(_GLYPH_SIZE, _GLYPH_SIZE)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    paint(p)
    p.end()
    pm.save(path, "PNG")
    return path.replace("\\", "/")              # QSS url() wants forward slashes


def _glyphs() -> dict[str, str]:
    folder = os.path.join(tempfile.gettempdir(), "chpresence-ui")
    os.makedirs(folder, exist_ok=True)
    out: dict[str, str] = {}

    def chevron(up: bool, colour: str):
        def paint(p: QPainter) -> None:
            p.setPen(_stroke_pen(colour, 6))
            edge, tip = (32.0, 16.0) if up else (16.0, 32.0)
            p.drawPolyline([QPointF(10, edge), QPointF(24, tip), QPointF(38, edge)])
        return paint

    def check(p: QPainter) -> None:
        p.setPen(_stroke_pen("#FFFFFF", 7))
        p.drawPolyline([QPointF(11, 25), QPointF(20, 34), QPointF(37, 14)])

    def dot(p: QPainter) -> None:
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["accent"]))
        p.drawEllipse(QPointF(24, 24), 12, 12)

    for name, paint in (("down", chevron(False, C["dim"])), ("down_off", chevron(False, C["line_strong"])),
                        ("up", chevron(True, C["dim"])), ("up_off", chevron(True, C["line_strong"])),
                        ("check", check), ("dot", dot)):
        out[name] = _render_glyph(os.path.join(folder, f"{name}.png"), paint)
    return out


def stylesheet() -> str:
    """The full stylesheet (needs a QGuiApplication for the generated images)."""
    return STYLE + _GLYPH_STYLE.format(**_glyphs(), **C)
