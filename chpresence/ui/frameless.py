"""Our own title bar on Windows, without giving up what Windows does for a
normal window: rounded corners, the shadow, snapping, the maximise button's
snap layouts and the minimise/maximise animations.

The window keeps an ordinary frame's styles, so Windows goes on treating it
as an ordinary window. The frame is then given no size (WM_NCCALCSIZE) and
the title bar's jobs are answered by hand (WM_NCHITTEST). This is Microsoft's
"Custom Window Frame Using DWM" recipe.

Other platforms keep their own title bar: a frameless window there loses its
shadow and corners. On those, everything in this module stays hidden.
"""
from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QEvent, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QScrollBar, QWidget

from .theme import C

log = logging.getLogger(__name__)

CUSTOM_CHROME = sys.platform == "win32"
CAPTION_HEIGHT = 32             # the strip the window buttons sit in
RESIZE_MARGIN = 6               # how far inside an edge the window can be resized from
TIGHT_MARGIN = 2                # ...where that edge is a window button or a scrollbar
CLOSE_RED = "#C42B1C"           # Windows' own close-button red

# WM_NCHITTEST answers
HT_CLIENT, HT_CAPTION, HT_MAX_BUTTON = 1, 2, 9
_EDGES = {                      # (top, bottom, left, right) -> the edge or corner
    (True, False, True, False): 13, (True, False, False, True): 14,
    (False, True, True, False): 16, (False, True, False, True): 17,
    (False, False, True, False): 10, (False, False, False, True): 11,
    (True, False, False, False): 12, (False, True, False, False): 15,
}

if CUSTOM_CHROME:
    import ctypes
    from ctypes import wintypes

    _GWL_STYLE = -16
    _WS_POPUP = 0x80000000
    _WS_CAPTION = 0x00C00000
    _WS_SYSMENU = 0x00080000
    _WS_THICKFRAME = 0x00040000
    _WS_MINIMIZEBOX = 0x00020000
    _WS_MAXIMIZEBOX = 0x00010000
    _SWP_FRAME_ONLY = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020    # no size, move, z-order or activation
    _SW_MAXIMIZE, _SW_RESTORE = 3, 9
    _WM_SIZE = 0x0005
    _WM_NCCALCSIZE = 0x0083
    _WM_NCHITTEST = 0x0084
    _WM_NCMOUSEMOVE = 0x00A0
    _WM_NCLBUTTONDOWN = 0x00A1
    _WM_NCLBUTTONUP = 0x00A2
    _WM_NCLBUTTONDBLCLK = 0x00A3
    _WM_NCRBUTTONUP = 0x00A5
    _WM_SYSCOMMAND = 0x0112
    _WM_MOUSEMOVE = 0x0200
    _WM_NCMOUSELEAVE = 0x02A2
    _SIZE_RESTORED, _SIZE_MAXIMIZED = 0, 2
    _TME_LEAVE, _TME_NONCLIENT = 0x0002, 0x0010
    _MONITOR_DEFAULTTONEAREST = 2
    _DWMWA_WINDOW_CORNER_PREFERENCE, _DWMWCP_ROUND = 33, 2
    _DWMWA_BORDER_COLOR = 34
    _ABM_GETSTATE, _ABM_GETAUTOHIDEBAREX, _ABS_AUTOHIDE = 0x04, 0x0B, 0x01
    _SC_SIZE, _SC_MOVE, _SC_MINIMIZE, _SC_MAXIMIZE, _SC_RESTORE = 0xF000, 0xF010, 0xF020, 0xF030, 0xF120
    _MF_GRAYED = 0x0001
    _TPM_RIGHTBUTTON, _TPM_RETURNCMD = 0x0002, 0x0100
    _TASKBAR_SLIVER = 2

    class _Margins(ctypes.Structure):
        _fields_ = [("left", ctypes.c_int), ("right", ctypes.c_int),
                    ("top", ctypes.c_int), ("bottom", ctypes.c_int)]

    class _NcCalcSizeParams(ctypes.Structure):
        _fields_ = [("rects", wintypes.RECT * 3), ("pos", ctypes.c_void_p)]

    class _MonitorInfo(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT),
                    ("work", wintypes.RECT), ("flags", wintypes.DWORD)]

    class _AppBarData(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("hwnd", wintypes.HWND), ("message", wintypes.UINT),
                    ("edge", wintypes.UINT), ("rect", wintypes.RECT), ("param", wintypes.LPARAM)]

    class _TrackMouseEvent(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD),
                    ("hwnd", wintypes.HWND), ("hover_time", wintypes.DWORD)]

    # Private handles with full prototypes: a 64-bit window handle passed as a
    # plain int would otherwise be cut to 32 bits.
    _user32 = ctypes.WinDLL("user32")
    _dwmapi = ctypes.WinDLL("dwmapi")
    _shell32 = ctypes.WinDLL("shell32")
    _user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.GetWindowLongW.restype = wintypes.DWORD
    _user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.DWORD]
    _user32.SetWindowLongW.restype = wintypes.DWORD
    _user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_int, wintypes.UINT]
    _user32.SetWindowPos.restype = wintypes.BOOL
    _user32.IsZoomed.argtypes = [wintypes.HWND]
    _user32.IsZoomed.restype = wintypes.BOOL
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.ShowWindow.restype = wintypes.BOOL
    _user32.MonitorFromRect.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD]
    _user32.MonitorFromRect.restype = wintypes.HANDLE
    _user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_MonitorInfo)]
    _user32.GetMonitorInfoW.restype = wintypes.BOOL
    _user32.TrackMouseEvent.argtypes = [ctypes.POINTER(_TrackMouseEvent)]
    _user32.TrackMouseEvent.restype = wintypes.BOOL
    _user32.GetSystemMenu.argtypes = [wintypes.HWND, wintypes.BOOL]
    _user32.GetSystemMenu.restype = wintypes.HANDLE
    _user32.EnableMenuItem.argtypes = [wintypes.HANDLE, wintypes.UINT, wintypes.UINT]
    _user32.EnableMenuItem.restype = wintypes.BOOL
    _user32.TrackPopupMenu.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                       wintypes.HWND, ctypes.c_void_p]
    _user32.TrackPopupMenu.restype = wintypes.UINT
    _user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    _user32.PostMessageW.restype = wintypes.BOOL
    _dwmapi.DwmExtendFrameIntoClientArea.argtypes = [wintypes.HWND, ctypes.POINTER(_Margins)]
    _dwmapi.DwmExtendFrameIntoClientArea.restype = ctypes.c_long
    _dwmapi.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    _dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long
    _shell32.SHAppBarMessage.argtypes = [wintypes.DWORD, ctypes.POINTER(_AppBarData)]
    _shell32.SHAppBarMessage.restype = ctypes.c_size_t

    def _colorref(colour: str) -> int:
        c = QColor(colour)
        return c.red() | (c.green() << 8) | (c.blue() << 16)

    def _fit_maximized(rect: wintypes.RECT) -> None:
        """Windows makes a maximised window a border's width bigger than the
        screen and lets the hidden frame hang over the edge. With no frame,
        that would be our content, so trim the window to the monitor's work
        area instead."""
        info = _MonitorInfo()
        info.size = ctypes.sizeof(info)
        monitor = _user32.MonitorFromRect(ctypes.byref(rect), _MONITOR_DEFAULTTONEAREST)
        if not _user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return
        rect.left, rect.top = max(rect.left, info.work.left), max(rect.top, info.work.top)
        rect.right, rect.bottom = min(rect.right, info.work.right), min(rect.bottom, info.work.bottom)
        _leave_room_for_hidden_taskbar(rect, info.monitor)

    def _show_window_menu(hwnd: int, x: int, y: int) -> None:
        """Windows' own window menu (Restore, Move, Size... Close) at a screen
        position, with the choices that don't apply greyed out."""
        menu = _user32.GetSystemMenu(hwnd, False)
        style = _user32.GetWindowLongW(hwnd, _GWL_STYLE)
        maximized = bool(_user32.IsZoomed(hwnd))
        for command, applies in ((_SC_RESTORE, maximized), (_SC_MOVE, not maximized), (_SC_SIZE, not maximized),
                                 (_SC_MINIMIZE, bool(style & _WS_MINIMIZEBOX)),
                                 (_SC_MAXIMIZE, bool(style & _WS_MAXIMIZEBOX) and not maximized)):
            _user32.EnableMenuItem(menu, command, 0 if applies else _MF_GRAYED)
        command = _user32.TrackPopupMenu(menu, _TPM_RIGHTBUTTON | _TPM_RETURNCMD, x, y, 0, hwnd, None)
        if command:
            _user32.PostMessageW(hwnd, _WM_SYSCOMMAND, command, 0)

    def _leave_room_for_hidden_taskbar(rect: wintypes.RECT, monitor: wintypes.RECT) -> None:
        """An auto-hide taskbar can't slide out from under a window that
        covers its edge of the screen, so leave it a sliver."""
        bar = _AppBarData()
        bar.size = ctypes.sizeof(bar)
        if not _shell32.SHAppBarMessage(_ABM_GETSTATE, ctypes.byref(bar)) & _ABS_AUTOHIDE:
            return
        for edge, side, inward in ((0, "left", 1), (1, "top", 1), (2, "right", -1), (3, "bottom", -1)):
            bar.edge, bar.rect = edge, monitor
            if _shell32.SHAppBarMessage(_ABM_GETAUTOHIDEBAREX, ctypes.byref(bar)):
                setattr(rect, side, getattr(rect, side) + inward * _TASKBAR_SLIVER)


# ------------------------------------------------------------------ widgets

class WindowButton(QAbstractButton):
    """Minimise, maximise/restore or close, drawn like Windows 11's own."""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind                # "min", "max" or "close"
        self.restores = False           # a maximise button shows "restore" while maximised
        # Windows itself tracks the mouse over the maximise button (that's how
        # it offers snap layouts), so its hover and press arrive from there.
        self.native_hover = False
        self.native_down = False
        self.setFixedSize(46, CAPTION_HEIGHT)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover, True)            # repaint on enter and leave
        self.setToolTip({"min": "Minimize", "max": "Maximize", "close": "Close"}[kind])

    def set_restores(self, restores: bool) -> None:
        if restores != self.restores:
            self.restores = restores
            self.setToolTip("Restore" if restores else "Maximize")
            self.update()

    def set_native_state(self, hover: bool, down: bool = False) -> None:
        if (hover, down) != (self.native_hover, self.native_down):
            self.native_hover, self.native_down = hover, down
            self.update()

    def paintEvent(self, _event) -> None:
        hover = self.native_hover or self.underMouse()
        down = self.native_down or self.isDown()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if hover or down:
            fill = QColor(CLOSE_RED if self.kind == "close" else C["hover"])
            if down:
                fill = fill.darker(115) if self.kind == "close" else QColor(C["line_strong"])
            p.fillRect(self.rect(), fill)
        if hover and self.kind == "close":
            colour = "#FFFFFF"
        elif hover or self.window().isActiveWindow():
            colour = C["text"]
        else:
            colour = C["faint"]             # like Windows, the buttons dim with the window
        p.setPen(QPen(QColor(colour), 1.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        self._draw_glyph(p, self.width() / 2, self.height() / 2)
        p.end()

    def _draw_glyph(self, p: QPainter, cx: float, cy: float) -> None:
        if self.kind == "min":
            p.drawLine(QPointF(cx - 5, cy), QPointF(cx + 5, cy))
        elif self.kind == "close":
            p.drawLine(QPointF(cx - 5, cy - 5), QPointF(cx + 5, cy + 5))
            p.drawLine(QPointF(cx + 5, cy - 5), QPointF(cx - 5, cy + 5))
        elif not self.restores:
            p.drawRoundedRect(QRectF(cx - 5, cy - 5, 10, 10), 1.5, 1.5)
        else:                               # one square in front of another
            p.drawRoundedRect(QRectF(cx - 5, cy - 3, 8, 8), 1.5, 1.5)
            behind = QPainterPath(QPointF(cx - 3, cy - 5))
            behind.lineTo(cx + 3.5, cy - 5)
            behind.quadTo(cx + 5, cy - 5, cx + 5, cy - 3.5)
            behind.lineTo(cx + 5, cy + 3)
            p.drawPath(behind)


class WindowButtons(QWidget):
    """The window's buttons in a row. They act on whichever window they're in."""

    def __init__(self, kinds: tuple[str, ...] = ("min", "max", "close"), parent=None):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        for kind in kinds:
            button = WindowButton(kind)
            button.clicked.connect(lambda _=False, k=kind: self._act(k))
            row.addWidget(button)

    def _act(self, kind: str) -> None:
        window = self.window()
        if kind == "min":
            window.showMinimized()
        elif kind == "max":
            window.toggle_maximized()
        else:
            window.close()


def caption_bar(buttons: WindowButtons | None = None) -> QWidget:
    """A blank strip the window is dragged by, with `buttons` at its right
    end. Hidden where the platform draws its own title bar."""
    bar = QWidget()
    bar.setProperty("caption", True)
    bar.setFixedHeight(CAPTION_HEIGHT)
    row = QHBoxLayout(bar)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(0)
    row.addStretch(1)
    if buttons is not None:
        row.addWidget(buttons)
    if not CUSTOM_CHROME:
        bar.hide()
    return bar


# ------------------------------------------------------------------ the window

class FramelessMixin:
    """Mix into a top-level widget, ahead of the Qt class, and call
    init_frameless() from __init__. The window is then dragged by any child
    whose "caption" property is true, and WindowButton children are its
    buttons. Does nothing off Windows."""

    def init_frameless(self, can_maximize: bool = True) -> None:
        self._can_maximize = can_maximize
        self._hwnd = 0
        self._hot_button: WindowButton | None = None    # the maximise button, while the mouse is on it
        self._native_error_logged = False
        if CUSTOM_CHROME:
            self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint)

    # -- state -----------------------------------------------------------
    def is_maximized(self) -> bool:
        if CUSTOM_CHROME and self._hwnd:
            return bool(_user32.IsZoomed(self._hwnd))
        return self.isMaximized()

    def toggle_maximized(self) -> None:
        """Maximise or restore the way Windows does it, so the animation plays
        and the size is Windows' own idea of maximised (see _fit_maximized)."""
        if CUSTOM_CHROME and self._hwnd:
            _user32.ShowWindow(self._hwnd, _SW_RESTORE if self.is_maximized() else _SW_MAXIMIZE)
        elif self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def hit_test(self, pos: QPoint) -> int:
        """What the window is at `pos` (in its own coordinates), as a
        WM_NCHITTEST answer: an edge to resize by, the caption to drag by,
        the maximise button, or plain content."""
        widget = self.childAt(pos)
        button, caption, tight = None, False, False
        while widget is not None and widget is not self:
            if isinstance(widget, WindowButton):
                button = widget
                break
            if isinstance(widget, QScrollBar):
                tight = True
                break
            if widget.property("caption"):
                caption = True
                break
            widget = widget.parentWidget()

        if not self.is_maximized():
            margin = TIGHT_MARGIN if (button or tight) else RESIZE_MARGIN
            edge = _EDGES.get((pos.y() < margin, pos.y() >= self.height() - margin,
                               pos.x() < margin, pos.x() >= self.width() - margin))
            if edge:
                return edge
        if button is not None and button.kind == "max" and self._can_maximize:
            return HT_MAX_BUTTON
        return HT_CAPTION if caption else HT_CLIENT

    # -- Qt events ---------------------------------------------------------
    def showEvent(self, event) -> None:
        super().showEvent(event)
        if CUSTOM_CHROME:
            # Now, not in __init__: the native window has to exist, and this
            # still runs before it first appears on screen.
            self._adopt_native_frame()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.ActivationChange:
            for button in self.findChildren(WindowButton):
                button.update()

    def nativeEvent(self, event_type, message):
        if CUSTOM_CHROME and self._hwnd and bytes(event_type) == b"windows_generic_MSG":
            try:
                answer = self._native_message(wintypes.MSG.from_address(int(message)))
            except Exception:           # never let an exception out into Windows' message loop
                answer = None
                if not self._native_error_logged:
                    self._native_error_logged = True
                    log.exception("custom window frame: a native message failed")
            if answer is not None:
                return True, answer
        return super().nativeEvent(event_type, message)

    # -- Windows -------------------------------------------------------------
    def _adopt_native_frame(self) -> None:
        hwnd = self._hwnd = int(self.winId())
        # A frameless Qt window is a bare popup. Give it a normal window's
        # styles back: those are what earn the shadow, corners and animations.
        style = (_user32.GetWindowLongW(hwnd, _GWL_STYLE) & ~_WS_POPUP) | _WS_CAPTION | _WS_SYSMENU | _WS_THICKFRAME
        if self._can_maximize:
            style |= _WS_MINIMIZEBOX | _WS_MAXIMIZEBOX
        _user32.SetWindowLongW(hwnd, _GWL_STYLE, style)
        margins = _Margins(1, 1, 1, 1)
        _dwmapi.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
        for attribute, value in ((_DWMWA_WINDOW_CORNER_PREFERENCE, _DWMWCP_ROUND),
                                 (_DWMWA_BORDER_COLOR, _colorref(C["line_strong"]))):
            number = ctypes.c_int(value)                # Windows 11 only; ignored before it
            _dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(number), ctypes.sizeof(number))
        _user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, _SWP_FRAME_ONLY)      # recalculate the frame now

    def _native_message(self, msg) -> int | None:
        """Answer one Windows message, or return None to leave it to Qt."""
        if msg.hWnd != self._hwnd:
            return None
        kind = msg.message
        if kind == _WM_NCCALCSIZE:
            # Leaving the proposed rectangle alone makes the whole window
            # client area: no frame is drawn, but its styles stay.
            if msg.wParam and self.is_maximized():
                _fit_maximized(_NcCalcSizeParams.from_address(msg.lParam).rects[0])
            return 0
        if kind == _WM_NCHITTEST:
            return self.hit_test(self.mapFromGlobal(QCursor.pos()))
        if kind == _WM_NCMOUSEMOVE:
            # The maximise button is Windows' to track (that's how it offers
            # snap layouts), so the mouse over it is news from the frame.
            self._set_hot_button(self._button_under_mouse() if msg.wParam == HT_MAX_BUTTON else None)
            return None
        if kind in (_WM_MOUSEMOVE, _WM_NCMOUSELEAVE):
            self._set_hot_button(None)
            return None
        if kind == _WM_NCRBUTTONUP and msg.wParam == HT_CAPTION:
            # A right-click on a title bar opens Windows' window menu. Ours
            # has no size as far as Windows knows, so show the menu by hand.
            x, y = ctypes.c_short(msg.lParam & 0xFFFF).value, ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
            _show_window_menu(msg.hWnd, x, y)
            return 0
        if kind == _WM_SIZE:
            if msg.wParam in (_SIZE_RESTORED, _SIZE_MAXIMIZED):
                for button in self.findChildren(WindowButton):
                    if button.kind == "max":
                        button.set_restores(msg.wParam == _SIZE_MAXIMIZED)
            return None
        # The maximise button's clicks arrive as frame clicks too. Always
        # swallow them: left alone, Windows draws its own decades-old button
        # on top of ours.
        if msg.wParam == HT_MAX_BUTTON and kind in (_WM_NCLBUTTONDOWN, _WM_NCLBUTTONDBLCLK):
            self._set_hot_button(self._button_under_mouse())
            if self._hot_button is not None:
                self._hot_button.set_native_state(True, down=True)
            return 0
        if msg.wParam == HT_MAX_BUTTON and kind == _WM_NCLBUTTONUP:
            if self._hot_button is not None and self._hot_button.native_down:
                self._hot_button.set_native_state(True)
                self.toggle_maximized()
            return 0
        return None

    def _button_under_mouse(self) -> WindowButton | None:
        widget = self.childAt(self.mapFromGlobal(QCursor.pos()))
        return widget if isinstance(widget, WindowButton) else None

    def _set_hot_button(self, button: WindowButton | None) -> None:
        if button is self._hot_button:
            return
        if self._hot_button is not None:
            self._hot_button.set_native_state(False)
        self._hot_button = button
        if button is not None:
            button.set_native_state(True)
            # Ask to be told when the mouse leaves the window from here.
            track = _TrackMouseEvent(ctypes.sizeof(_TrackMouseEvent), _TME_LEAVE | _TME_NONCLIENT, self._hwnd, 0)
            _user32.TrackMouseEvent(ctypes.byref(track))
