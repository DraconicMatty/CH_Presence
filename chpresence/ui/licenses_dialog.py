"""The Open-Source Licenses dialog (About page): CH Presence's own MIT license,
the license of every component bundled in the standalone builds, and the
notices for other projects' code inside Qt and Python."""
from __future__ import annotations

import os
import re

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, licenses
from .frameless import CUSTOM_CHROME, FramelessMixin, WindowButtons, caption_bar
from .widgets import link

_URL = re.compile(r"https?://[^\s]+[^\s.,)]")


def _linkify(text: str) -> str:
    return _URL.sub(lambda m: link(m.group(0)), text)


def _short_id(license_id: str) -> str:
    """A license identifier without SPDX's "LicenseRef-" prefix for licenses
    it has no name for."""
    return license_id.replace("LicenseRef-", "")


class _Entry(QWidget):
    """A list row: the component's name over its license identifier."""

    def __init__(self, name: str, license_id: str, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 8, 12, 8)
        lay.setSpacing(2)
        title = QLabel(name)
        title.setObjectName("CardTitle")
        title.setWordWrap(True)
        kind = QLabel(license_id)
        kind.setObjectName("Hint")
        kind.setWordWrap(True)
        lay.addWidget(title)
        lay.addWidget(kind)


class _GroupHeading(QLabel):
    """A list row that only names the entries under it."""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setObjectName("Section")
        self.setContentsMargins(12, 6, 12, 6)


class LicensesDialog(FramelessMixin, QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_frameless(can_maximize=False)
        self.setWindowTitle("Open-Source Licenses")
        screen = self.screen().availableGeometry()      # never taller or wider than the screen
        self.setMinimumSize(min(720, screen.width()), min(460, screen.height()))
        self.resize(min(940, screen.width() - 40), min(640, screen.height() - 60))

        # One per list row: (name, license id, path to the text, note), or a
        # group's name for a heading row.
        self._entries: list[tuple[str, str, str, str] | str] = [
            (APP_NAME, "MIT", licenses.project_license_path(), "This app.")]
        for name, license_id, filename, note in licenses.THIRD_PARTY:
            self._entries.append((name, license_id, os.path.join(licenses.licenses_dir(), filename), note))
        group = ""
        for notice in licenses.bundled_notices():
            if notice.group != group:
                group = notice.group
                self._entries.append(group)
            self._entries.append((notice.name, notice.license_id, notice.path, notice.note))

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(caption_bar(WindowButtons(("close",))))
        root = QVBoxLayout()
        root.setContentsMargins(24, 0 if CUSTOM_CHROME else 20, 24, 20)
        root.setSpacing(14)
        outer.addLayout(root, 1)
        heading = QLabel("Open-Source Licenses")
        heading.setObjectName("PageTitle")
        root.addWidget(heading)

        body = QHBoxLayout()
        body.setSpacing(16)
        self.list = QListWidget()
        self.list.setObjectName("LicenseList")
        self.list.setFixedWidth(280)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        row_width = self.list.width() - 10          # inside the list's border and padding
        for entry in self._entries:
            item = QListWidgetItem(self.list)
            if isinstance(entry, str):
                row = _GroupHeading(entry)
                item.setFlags(Qt.NoItemFlags)           # not selectable: arrow keys step over it
                item.setSizeHint(QSize(row_width, row.sizeHint().height() + 8))
            else:
                row = _Entry(entry[0], _short_id(entry[1]))
                # Wrapped labels only report their true height for a known width.
                item.setSizeHint(QSize(row_width, row.layout().heightForWidth(row_width)))
            self.list.setItemWidget(item, row)
        body.addWidget(self.list)

        detail = QVBoxLayout()
        detail.setSpacing(8)
        head = QHBoxLayout()
        self.name = QLabel()
        self.name.setObjectName("DialogHeading")
        self.name.setWordWrap(True)
        self.pill = QLabel()
        self.pill.setObjectName("Pill")
        head.addWidget(self.name, 1)
        head.addWidget(self.pill, 0, Qt.AlignTop)
        self.note = QLabel()
        self.note.setObjectName("Dim")
        self.note.setWordWrap(True)
        self.note.setTextFormat(Qt.RichText)
        self.note.setOpenExternalLinks(True)
        self.note.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self.text = QPlainTextEdit()
        self.text.setObjectName("LicenseText")
        self.text.setReadOnly(True)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.Monospace)               # Menlo / DejaVu Sans Mono elsewhere
        mono.setPixelSize(12)
        self.text.setFont(mono)
        detail.addLayout(head)
        detail.addWidget(self.note)
        detail.addWidget(self.text, 1)
        body.addLayout(detail, 1)
        root.addLayout(body, 1)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close = QPushButton("Close")
        close.setDefault(True)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        root.addLayout(buttons)

        self.list.currentRowChanged.connect(self._show)
        self.list.setCurrentRow(0)

    def _show(self, row: int) -> None:
        if row < 0 or isinstance(self._entries[row], str):
            return
        name, license_id, path, note = self._entries[row]
        self.name.setText(name)
        self.pill.setText(_short_id(license_id))
        self.note.setText(_linkify(note))
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                self.text.setPlainText(f.read())
        except OSError:
            self.text.setPlainText(f"The license text wasn't found at:\n{path}")
