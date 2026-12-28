"""Design tokens + stylesheet. The palette: a dim
living-room dark, star-power cyan as the one accent, gem colours only where
they mean something (status)."""
from __future__ import annotations

from PySide6.QtGui import QColor, QPalette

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
QMainWindow, QDialog, #Root {{ background: {C['bg']}; }}
QToolTip {{ background: {C['raised']}; color: {C['text']}; border: 1px solid {C['line_strong']}; padding: 6px; }}

#Nav {{ background: {C['surface']}; border: none; border-right: 1px solid {C['line']}; outline: 0; padding-top: 8px; }}
#Nav::item {{ padding: 10px 18px; margin: 2px 8px; border-radius: 6px; color: {C['dim']}; }}
#Nav::item:hover {{ background: {C['hover']}; color: {C['text']}; }}
#Nav::item:selected {{ background: {C['raised']}; color: {C['text']}; border-left: 3px solid {C['accent']}; }}

#Brand {{ font-family: "{FONT_DISPLAY}"; font-size: 18px; font-weight: 600; color: {C['text']}; padding: 16px 18px 4px 18px; }}
#BrandSub {{ color: {C['faint']}; padding: 0 18px 10px 18px; font-size: 12px; }}
#PageTitle {{ font-family: "{FONT_DISPLAY}"; font-size: 22px; font-weight: 600; }}
#PageSub {{ color: {C['dim']}; }}
#Section {{ font-family: "{FONT_DISPLAY}"; font-size: 14px; font-weight: 600; color: {C['accent']}; padding-top: 6px; }}
#Hint {{ color: {C['faint']}; font-size: 12px; }}
#Dim {{ color: {C['dim']}; }}

#Card {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 10px; }}
#Option {{ background: {C['panel']}; border: 1px solid {C['line']}; border-radius: 10px; }}
#Option:hover {{ border-color: {C['line_strong']}; }}
#Option[selected="true"] {{ border: 2px solid {C['accent']}; background: {C['raised']}; }}
#PreviewPane {{ background: {C['dc_bg']}; border-left: 1px solid {C['line']}; }}

QLineEdit, QSpinBox, QComboBox, QPlainTextEdit {{
    background: {C['surface']}; border: 1px solid {C['line_strong']}; border-radius: 6px;
    padding: 5px 8px; selection-background-color: {C['accent_deep']};
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border-color: {C['accent']}; }}
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{ color: {C['faint']}; background: {C['panel']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {C['raised']}; border: 1px solid {C['line_strong']};
    selection-background-color: {C['hover']}; outline: 0; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 16px; border: none; background: transparent; }}

QPushButton {{ background: {C['raised']}; border: 1px solid {C['line_strong']}; border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ background: {C['hover']}; }}
QPushButton:pressed {{ background: {C['line']}; }}
QPushButton:disabled {{ color: {C['faint']}; border-color: {C['line']}; }}
QPushButton#Primary {{ background: {C['accent_deep']}; border-color: {C['accent']}; color: white; font-weight: 600; }}
QPushButton#Primary:hover {{ background: #24799A; }}
QPushButton#Primary:disabled {{ background: {C['raised']}; border-color: {C['line']}; color: {C['faint']}; font-weight: 400; }}
QPushButton#Seg {{ border-radius: 0; padding: 5px 12px; background: {C['surface']}; color: {C['dim']}; }}
QPushButton#Seg:checked {{ background: {C['raised']}; color: {C['text']}; border-color: {C['accent']}; }}
QToolButton {{ background: {C['raised']}; border: 1px solid {C['line_strong']}; border-radius: 6px; padding: 4px 8px; }}
QToolButton:hover {{ background: {C['hover']}; }}
QToolButton::menu-indicator {{ image: none; width: 0; }}

QCheckBox, QRadioButton {{ spacing: 8px; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {C['line_strong']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QMenu {{ background: {C['raised']}; border: 1px solid {C['line_strong']}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px 6px 14px; border-radius: 4px; }}
QMenu::item:selected {{ background: {C['hover']}; }}
QMenu::item:disabled {{ color: {C['dim']}; }}
QMenu::separator {{ height: 1px; background: {C['line']}; margin: 4px 8px; }}
"""
