"""The settings window (tray icon -> right-click -> Settings).

Changes apply immediately: every edit updates the JSON settings (debounced
save), re-pushes the presence to Discord, and redraws the preview.
"""
from __future__ import annotations

import copy
import os
import re
import sys
import time

from PySide6.QtCore import QTimer, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
                               QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMenu,
                               QMessageBox, QPlainTextEdit, QPushButton, QRadioButton, QScrollArea,
                               QSpinBox, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from .. import APP_NAME, __version__, autostart, chdata, icons, presence, samples
from ..config import state_dir
from ..templates import FIELDS
from .preview import ImageCache, PreviewCard
from .theme import C

DEV_PORTAL = "https://discord.com/developers/applications"


# ----------------------------------------------------------------- widgets

class Dot(QWidget):
    def __init__(self, colour: str = C["faint"], parent=None):
        super().__init__(parent)
        self.colour = colour
        self.setFixedSize(12, 12)

    def set(self, colour: str) -> None:
        self.colour = colour
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.colour))
        p.drawEllipse(1, 1, 10, 10)
        p.end()


class StatusRow(QFrame):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 10, 10, 10)
        lay.setSpacing(12)
        self.dot = Dot()
        lay.addWidget(self.dot, 0, Qt.AlignTop | Qt.AlignLeft)
        col = QVBoxLayout()
        col.setSpacing(2)
        self.title = QLabel(title)
        self.title.setStyleSheet("font-weight: 600;")
        self.detail = QLabel("")
        self.detail.setObjectName("Dim")
        self.detail.setWordWrap(True)
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        col.addWidget(self.title)
        col.addWidget(self.detail)
        lay.addLayout(col, 1)
        self.button = QPushButton()
        self.button.hide()
        lay.addWidget(self.button, 0, Qt.AlignVCenter)

    def set(self, colour: str, detail: str, button: str = "", tooltip: str = "", enabled: bool = True):
        self.dot.set(colour)
        self.detail.setText(detail)
        self.button.setVisible(bool(button))
        self.button.setText(button)
        self.button.setEnabled(enabled)
        self.button.setToolTip(tooltip)


class FieldButton(QToolButton):
    """'{ }' button that inserts a template field at the cursor."""

    def __init__(self, target: QLineEdit, parent=None):
        super().__init__(parent)
        self.setText("{ }")
        self.setToolTip("Insert a field")
        self.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(self)
        groups: dict[str, QMenu] = {}
        for group, name, desc in FIELDS:
            sub = groups.get(group)
            if sub is None:
                sub = groups[group] = menu.addMenu(group)
            act = sub.addAction(f"{{{name}}}   {desc}")
            act.triggered.connect(lambda _=False, n=name: self._insert(target, n))
        menu.addSeparator()
        tip = menu.addAction("Tip: wrap optional bits in [ ] — e.g. [ · {difficulty}] vanishes when empty")
        tip.setEnabled(False)
        self.setMenu(menu)

    @staticmethod
    def _insert(edit: QLineEdit, name: str) -> None:
        edit.insert(f"{{{name}}}")
        edit.setFocus()


class TypeDemo(QWidget):
    """Miniature of what Discord draws for an activity type: a song timer
    (Playing) or a progress bar (Listening)."""

    def __init__(self, kind: str, parent=None):
        super().__init__(parent)
        self.kind = kind
        self.setFixedHeight(58)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = self.rect().adjusted(0, 0, -1, -1)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["dc_card"]))
        p.drawRoundedRect(r, 8, 8)
        f = self.font()
        f.setPixelSize(11)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(C["dc_text"]))
        verb = "Playing Clone Hero" if self.kind == "playing" else "Listening to Clone Hero"
        p.drawText(12, 19, verb)
        f.setBold(False)
        f.setPixelSize(11)
        p.setFont(f)
        if self.kind == "playing":
            p.setPen(QColor("#23A55A"))
            p.drawText(12, 43, "12:16 left")
        else:
            p.setPen(QColor(C["dc_sub"]))
            p.drawText(12, 43, "7:42")
            p.drawText(r.width() - 40, 43, "20:00")
            bar_l, bar_r = 50, r.width() - 50
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#4E5058"))
            p.drawRoundedRect(bar_l, 37, bar_r - bar_l, 4, 2, 2)
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(bar_l, 37, int((bar_r - bar_l) * 0.385), 4, 2, 2)
        p.end()


class OptionCard(QFrame):
    """A selectable card: radio title, a demo, and pros/cons."""

    def __init__(self, title: str, kind: str, pros: list[str], cons: list[str], parent=None):
        super().__init__(parent)
        self.setObjectName("Option")
        self.setCursor(Qt.PointingHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        self.radio = QRadioButton(title)
        self.radio.setStyleSheet("font-weight: 600; font-size: 14px;")
        lay.addWidget(self.radio)
        lay.addWidget(TypeDemo(kind))
        lines = [f"<span style='color:{C['ok']}'>&#10003;</span>&nbsp; {t}" for t in pros]
        lines += [f"<span style='color:{C['warn']}'>&#8211;</span>&nbsp; {t}" for t in cons]
        bullets = QLabel("<br>".join(lines))
        bullets.setWordWrap(True)
        bullets.setTextFormat(Qt.RichText)
        bullets.setObjectName("Dim")
        lay.addWidget(bullets)
        lay.addStretch(1)
        self.radio.toggled.connect(self._restyle)

    def mousePressEvent(self, e) -> None:
        self.radio.setChecked(True)
        super().mousePressEvent(e)

    def _restyle(self, on: bool) -> None:
        self.setProperty("selected", bool(on))
        self.style().unpolish(self)
        self.style().polish(self)


class LicensesDialog(QDialog):
    """CH Presence's MIT license plus every bundled third-party license."""

    def __init__(self, parent=None):
        super().__init__(parent)
        from .. import licenses
        self.setWindowTitle("Open-source licenses")
        self.resize(860, 600)
        lay = QHBoxLayout(self)
        self.list = QListWidget()
        self.list.setFixedWidth(260)
        self.list.setWordWrap(True)
        right = QVBoxLayout()
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName("Dim")
        self.note.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self.note.setOpenExternalLinks(True)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        mono = QFont("Consolas")
        mono.setStyleHint(QFont.Monospace)               # Menlo / DejaVu Sans Mono elsewhere
        mono.setPixelSize(12)
        self.text.setFont(mono)
        right.addWidget(self.note)
        right.addWidget(self.text, 1)
        lay.addWidget(self.list)
        lay.addLayout(right, 1)
        self._entries = [(f"{APP_NAME} — MIT", licenses.project_license_path(),
                          f"{APP_NAME} is free software under the MIT license.")]
        for name, lic, fname, note in licenses.THIRD_PARTY:
            self._entries.append((f"{name} — {lic}", os.path.join(licenses.licenses_dir(), fname), note))
        for label, _p, _n in self._entries:
            self.list.addItem(label)
        self.list.currentRowChanged.connect(self._show)
        self.list.setCurrentRow(0)

    def _show(self, row: int) -> None:
        if row < 0:
            return
        _label, path, note = self._entries[row]
        self.note.setText(re.sub(r"(https?://\S+?)(\s|$|\.\s)",
                                 lambda m: f"<a href='{m.group(1)}' style='color:{C['accent']}'>"
                                           f"{m.group(1)}</a>{m.group(2)}", note + " "))
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                self.text.setPlainText(f.read())
        except OSError:
            self.text.setPlainText(f"(license text not found at {path})")


def _section(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("Section")
    return lab


def _hint(text: str) -> QLabel:
    lab = QLabel(text)
    lab.setObjectName("Hint")
    lab.setWordWrap(True)
    lab.setTextFormat(Qt.RichText)
    lab.setOpenExternalLinks(True)
    return lab


# ----------------------------------------------------------------- window

class SettingsWindow(QWidget):
    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.cfg = engine.cfg
        self.setObjectName("Root")
        self.setWindowTitle(f"{APP_NAME} Settings")
        self.setWindowIcon(icons.app_icon())
        self.resize(1260, 800)
        self.setMinimumSize(1060, 620)
        self._building = True

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self._save)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # nav
        navcol = QWidget()
        navcol.setObjectName("Nav")
        navcol.setFixedWidth(200)
        nl = QVBoxLayout(navcol)
        nl.setContentsMargins(0, 0, 0, 0)
        nl.setSpacing(0)
        brand = QLabel(APP_NAME)
        brand.setObjectName("Brand")
        sub = QLabel("Discord Rich Presence\nfor Clone Hero")
        sub.setObjectName("BrandSub")
        nl.addWidget(brand)
        nl.addWidget(sub)
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        nl.addWidget(self.nav, 1)
        root.addWidget(navcol)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self._pages: list[str] = []
        self._add_page("Status", self._status_page())
        self._add_page("Card", self._card_page())
        self._add_page("Clone Hero", self._ch_page())
        self._add_page("Discord", self._discord_page())
        self._add_page("General", self._general_page())
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)

        root.addWidget(self._preview_pane())
        self._building = False

        engine.changed.connect(self._on_engine_changed)
        self._refresh_status()
        self._dark_titlebar()

    # pages plumbing --------------------------------------------------------
    def _add_page(self, name: str, widget: QWidget) -> None:
        self._pages.append(name)
        self.nav.addItem(name)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(widget)
        self.stack.addWidget(scroll)

    def show_page(self, name: str) -> None:
        if name in self._pages:
            self.nav.setCurrentRow(self._pages.index(name))

    def _page(self, title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(28, 22, 28, 28)
        lay.setSpacing(10)
        t = QLabel(title)
        t.setObjectName("PageTitle")
        s = QLabel(subtitle)
        s.setObjectName("PageSub")
        s.setWordWrap(True)
        lay.addWidget(t)
        lay.addWidget(s)
        lay.addSpacing(6)
        return w, lay

    # binding helpers -------------------------------------------------------
    def _set(self, key: str, value) -> None:
        if self._building:
            return
        if self.cfg.set(key, value):
            self._changed()

    def _changed(self) -> None:
        self._save_timer.start()
        self.engine.settings_changed()
        self.refresh_preview()

    def _save(self) -> None:
        try:
            self.cfg.save()
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"Couldn't save settings:\n{exc}")

    def _line(self, key: str, placeholder: str = "") -> QLineEdit:
        e = QLineEdit(str(self.cfg.get(key, "") or ""))
        e.setPlaceholderText(placeholder)
        e.textChanged.connect(lambda v, k=key: self._set(k, v))
        return e

    def _check(self, key: str, text: str) -> QCheckBox:
        b = QCheckBox(text)
        b.setChecked(bool(self.cfg.get(key)))
        b.toggled.connect(lambda v, k=key: self._set(k, bool(v)))
        return b

    def _combo(self, key: str, items: list[tuple[str, str]]) -> QComboBox:
        cb = QComboBox()
        # Let long item labels elide instead of forcing the page wider.
        cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        cb.setMinimumContentsLength(12)
        for label, value in items:
            cb.addItem(label, value)
        cur = self.cfg.get(key)
        idx = max(0, cb.findData(cur))
        cb.setCurrentIndex(idx)
        cb.currentIndexChanged.connect(lambda _i, k=key, c=cb: self._set(k, c.currentData()))
        return cb

    def _spin(self, key: str, lo: int, hi: int, suffix: str = "") -> QSpinBox:
        s = QSpinBox()
        s.setRange(lo, hi)
        s.setSuffix(suffix)
        s.setValue(int(self.cfg.get(key, lo) or lo))
        s.valueChanged.connect(lambda v, k=key: self._set(k, int(v)))
        return s

    def _template_row(self, form: QFormLayout, label: str, key: str, placeholder: str = "") -> QLineEdit:
        row = QHBoxLayout()
        e = self._line(key, placeholder)
        row.addWidget(e, 1)
        row.addWidget(FieldButton(e))
        form.addRow(label, row)
        return e

    # ---------------------------------------------------------------- Status
    def _status_page(self) -> QWidget:
        w, lay = self._page("Status", "Everything CH Presence needs, at a glance. "
                                      "While this app is in the tray, your Clone Hero activity is shared to Discord.")
        self.row_discord = StatusRow("Discord")
        self.row_discord.button.clicked.connect(lambda: self.show_page("Discord"))
        self.row_ch = StatusRow("Clone Hero")
        self.row_ch.button.clicked.connect(self._choose_ch_folder)
        self.row_export = StatusRow("Export Current Song")
        self.row_export.button.clicked.connect(self._enable_export)
        self.row_cache = StatusRow("Song details")
        self.row_scores = StatusRow("Saved scores")
        self.row_now = StatusRow("Now sharing")
        self.row_now.button.clicked.connect(self._toggle_pause)
        lay.addWidget(self._test_card())
        for r in (self.row_discord, self.row_ch, self.row_export, self.row_cache, self.row_scores, self.row_now):
            lay.addWidget(r)
        lay.addWidget(_hint(
            "What's live: song, artist, album, art and progress. Clone Hero only reports your instrument, "
            "difficulty, modifiers and score when a song ends, so during a song the card uses your last "
            "part (see Clone Hero → Instrument) and shows your score on the results screen."))
        lay.addStretch(1)
        return w

    def _test_card(self) -> QWidget:
        """Test mode: run a built-in song through the real pipeline, no Clone Hero needed."""
        box = QFrame()
        box.setObjectName("Card")
        v = QVBoxLayout(box)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(8)
        head = QHBoxLayout()
        title = QLabel("Test mode")
        title.setStyleSheet("font-weight: 600;")
        head.addWidget(title)
        head.addStretch(1)
        v.addLayout(head)
        v.addWidget(_hint("Plays a song that ships with Clone Hero through your card, live on your Discord "
                          "profile: a few seconds of browsing, the song, then a 100% full-combo result. "
                          "No Clone Hero needed; it switches itself off at the end."))
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        t = self.cfg.get("test") or {}
        self.test_song = QComboBox()
        self.test_song.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.test_song.setMinimumContentsLength(16)
        for s in samples.BUILTIN_SONGS:
            self.test_song.addItem(f"{s.song} — {s.artist} ({presence.fmt_length(s.length_ms)})", s.song)
        self.test_song.setCurrentIndex(max(0, self.test_song.findData(t.get("song"))))
        self.test_inst = QComboBox()
        for i in chdata.INSTRUMENT_CHOICES:
            self.test_inst.addItem(chdata.instrument_name(i), i)
        self.test_inst.setCurrentIndex(max(0, self.test_inst.findData(t.get("instrument"))))
        self.test_diff = QComboBox()
        for d in chdata.DIFFICULTIES:
            self.test_diff.addItem(d, d)
        self.test_diff.setCurrentIndex(max(0, self.test_diff.findData(t.get("difficulty"))))
        self.test_kick = QCheckBox("2x Kick")
        self.test_kick.setChecked(bool(t.get("double_kick", True)))
        self.test_len = QComboBox()
        for key, label, _ms in samples.TEST_LENGTHS:
            self.test_len.addItem(label, key)
        self.test_len.setCurrentIndex(max(0, self.test_len.findData(t.get("length", "60"))))
        grid.addWidget(QLabel("Song"), 0, 0)
        grid.addWidget(self.test_song, 0, 1, 1, 4)
        grid.addWidget(QLabel("Part"), 1, 0)
        grid.addWidget(self.test_inst, 1, 1)
        grid.addWidget(self.test_diff, 1, 2)
        grid.addWidget(self.test_kick, 1, 3)
        grid.addWidget(QLabel("Length"), 2, 0)
        grid.addWidget(self.test_len, 2, 1)
        grid.setColumnStretch(4, 1)
        v.addLayout(grid)
        row = QHBoxLayout()
        self.test_btn = QPushButton("Start test")
        self.test_btn.setObjectName("Primary")
        self.test_btn.clicked.connect(self._toggle_test)
        self.test_status = QLabel("")
        self.test_status.setObjectName("Dim")
        self.test_status.setWordWrap(True)
        row.addWidget(self.test_btn)
        row.addWidget(self.test_status, 1)
        v.addLayout(row)
        self.test_inst.currentIndexChanged.connect(self._sync_test_controls)
        for w in (self.test_song, self.test_inst, self.test_diff, self.test_len):
            w.currentIndexChanged.connect(self._save_test_choices)
        self.test_kick.toggled.connect(self._save_test_choices)
        self._test_timer = QTimer(self)
        self._test_timer.setInterval(500)
        self._test_timer.timeout.connect(self._update_test_ui)
        self._sync_test_controls()
        return box

    def _sync_test_controls(self) -> None:
        self.test_kick.setVisible(self.test_inst.currentData() in ("Drums", "ProDrums"))

    def _save_test_choices(self) -> None:
        self._set("test", {"song": self.test_song.currentData(), "instrument": self.test_inst.currentData(),
                           "difficulty": self.test_diff.currentData(),
                           "double_kick": self.test_kick.isChecked(), "length": self.test_len.currentData()})

    def _toggle_test(self) -> None:
        e = self.engine
        if e.test is not None:
            e.stop_test()
        else:
            drums = self.test_inst.currentData() in ("Drums", "ProDrums")
            mods = ["DoubleKick"] if drums and self.test_kick.isChecked() else []
            e.start_test(self.test_song.currentData(), self.test_inst.currentData(),
                         self.test_diff.currentData(), mods, self.test_len.currentData())
            self._set_preview("live")       # watch it alongside your real profile
        self._update_test_ui()

    def _update_test_ui(self) -> None:
        e = self.engine
        running = e.test is not None
        self.test_btn.setText("Stop test" if running else "Start test")
        for w in (self.test_song, self.test_inst, self.test_diff, self.test_kick, self.test_len):
            w.setEnabled(not running)
        if running:
            label = e.test.label(time.time())
            msg = label
            if e.discord.get("state") != "connected":
                msg += "  ·  Discord isn't connected, so it's only in the preview."
            self.test_status.setText(msg)
            self.row_now.detail.setText(f"Test mode is running: {label}.")   # tick with it
            if not self._test_timer.isActive():
                self._test_timer.start()
        else:
            self.test_status.setText("")
            self._test_timer.stop()

    # ---------------------------------------------------------------- Card
    def _card_page(self) -> QWidget:
        w, lay = self._page("Card", "How your activity looks on Discord. Every line is a template: "
                                    "type text, insert fields with { }, and wrap optional parts in [ ].")
        lay.addWidget(_section("Activity type"))
        lay.addWidget(_hint("Discord decides how the song's progress is drawn from the activity type, "
                            "so pick the trade-off you prefer. You can switch any time; the preview updates."))
        types = QHBoxLayout()
        types.setSpacing(12)
        self.type_cards = {
            "playing": OptionCard("Playing Clone Hero", "playing",
                                  pros=["Says what you're doing: <b>Playing</b> Clone Hero, on your card "
                                        "and in the member list",
                                        "Song timer counting down the time left"],
                                  cons=["No progress bar (Discord only draws one for Listening)",
                                        "Tip: add {time} or {progress} to a line for progress as text"]),
            "listening": OptionCard("Listening to Clone Hero", "listening",
                                    pros=["Progress bar with elapsed / total time, like Spotify or "
                                          "YouTube Music",
                                          "Easy to see how far into the song you are"],
                                    cons=["Reads as <b>Listening to</b> Clone Hero, as if you're only "
                                          "listening to music, not playing"]),
        }
        type_group = QButtonGroup(self)
        current = self.cfg.get("activity_type", "playing")
        for kind, card in self.type_cards.items():
            type_group.addButton(card.radio)
            card.radio.setChecked(current == kind)
            card._restyle(current == kind)
            card.radio.toggled.connect(lambda on, k=kind: on and self._set_activity_type(k))
            types.addWidget(card, 1)
        lay.addLayout(types)

        lay.addWidget(_section("Style"))
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        self.status_combo = self._combo("status_display", [("", "name"), ("", "details"), ("", "state")])
        self._relabel_status_combo()
        form.addRow("Status line shows", self.status_combo)
        form.addRow("Big image", self._combo("large_image", [
            ("Album art (found online; falls back to the source icon)", "album"),
            ("Song's source icon (e.g. Rock Band 3 DLC)", "source"),
            ("Clone Hero icon", "clonehero"),
            ("Custom image URL", "custom"),
            ("None", "none"),
        ]))
        self.custom_url = self._line("custom_image_url", "https://… (png/jpg/gif, public URL)")
        form.addRow("Custom image URL", self.custom_url)
        form.addRow("Small image", self._combo("small_image", [
            ("Instrument badge (needs the icon pack, see Discord)", "instrument"),
            ("Song's source icon", "source"),
            ("None", "none"),
        ]))
        form.addRow("", self._check("show_progress", "Show song progress (timer / progress bar)"))
        form.addRow("Refresh live fields every", self._spin("live_refresh_seconds", 5, 120, " s"))
        lay.addLayout(form)
        lay.addWidget(_hint("Live fields ({time}, {progress}, {elapsed}, {remaining}) are re-sent on this "
                            "interval (Discord allows 5 updates per 20 s); the timer and progress bar "
                            "animate on their own."))

        lay.addWidget(_section("Text"))
        seg = QHBoxLayout()
        seg.setSpacing(0)
        self.phase_group = QButtonGroup(self)
        self.phase_stack = QStackedWidget()
        for i, (label, phase) in enumerate((("In a song", "song"), ("Results screen", "results"),
                                            ("Browsing", "menu"))):
            b = QPushButton(label)
            b.setObjectName("Seg")
            b.setCheckable(True)
            b.setChecked(i == 0)
            self.phase_group.addButton(b, i)
            seg.addWidget(b)
            self.phase_stack.addWidget(self._phase_form(phase))
        seg.addStretch(1)
        self.phase_group.idClicked.connect(self._on_phase_tab)
        lay.addLayout(seg)
        lay.addWidget(self.phase_stack)

        lay.addWidget(_section("Buttons"))
        lay.addWidget(_hint("Up to two link buttons under your card. Discord only shows them to other "
                            "people, never on your own screen. Fields in the URL are web-encoded for you."))
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(8)
        for i in range(2):
            b = (self.cfg.get("buttons") or [{}, {}])[i]
            en = QCheckBox(f"Button {i + 1}")
            en.setChecked(bool(b.get("enabled")))
            lab = QLineEdit(b.get("label", ""))
            lab.setPlaceholderText("Label (max 32)")
            lab.setMaxLength(32)
            url = QLineEdit(b.get("url", ""))
            url.setPlaceholderText("https://… (fields allowed)")
            en.toggled.connect(lambda v, n=i: self._set_button(n, "enabled", bool(v)))
            lab.textChanged.connect(lambda v, n=i: self._set_button(n, "label", v))
            url.textChanged.connect(lambda v, n=i: self._set_button(n, "url", v))
            grid.addWidget(en, i, 0)
            grid.addWidget(lab, i, 1)
            grid.addWidget(url, i, 2)
            grid.addWidget(FieldButton(url), i, 3)
        grid.setColumnStretch(2, 1)
        lay.addLayout(grid)
        lay.addStretch(1)
        return w

    def _phase_form(self, phase: str) -> QWidget:
        box = QFrame()
        box.setObjectName("Card")
        form = QFormLayout(box)
        form.setContentsMargins(16, 14, 16, 14)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(10)
        if phase == "results":
            form.addRow("", self._check("results.enabled", "Show results after a song"))
            form.addRow("Keep results for", self._spin("results.seconds", 5, 600, " s"))
        if phase == "menu":
            form.addRow("", self._check("menu.enabled", "Show activity while browsing (off = only during songs)"))
            form.addRow("", self._check("menu.show_elapsed", "Show how long Clone Hero has been open"))
            form.addRow("", self._check("menu.show_logo", "Show the Clone Hero icon"))
        self._template_row(form, "Top line", f"{phase}.details")
        self._template_row(form, "Second line", f"{phase}.state")
        if phase in ("song", "menu"):
            self._template_row(form, "Big image hover", f"{phase}.large_text")
        if phase in ("song", "results"):
            self._template_row(form, "Small image hover", f"{phase}.small_text")
        return box

    def _on_phase_tab(self, i: int) -> None:
        self.phase_stack.setCurrentIndex(i)
        self._set_preview(("song", "results", "menu")[i])

    def _set_activity_type(self, kind: str) -> None:
        self._set("activity_type", kind)
        self._relabel_status_combo()

    def _relabel_status_combo(self) -> None:
        verb = "Listening to" if self.cfg.get("activity_type") == "listening" else "Playing"
        labels = (f"App name — \"{verb} Clone Hero\"",
                  f"Top line — e.g. \"{verb} <song>\"",
                  f"Second line — e.g. \"{verb} <artist>\"")
        for i, text in enumerate(labels):
            self.status_combo.setItemText(i, text)

    def _set_button(self, n: int, field: str, value) -> None:
        btns = copy.deepcopy(self.cfg.get("buttons") or [{}, {}])
        while len(btns) < 2:
            btns.append({"enabled": False, "label": "", "url": ""})
        btns[n][field] = value
        self._set("buttons", btns)

    # ---------------------------------------------------------------- Clone Hero
    def _ch_page(self) -> QWidget:
        w, lay = self._page("Clone Hero", "Where Clone Hero keeps its files, and how the card fills "
                                          "the gaps Clone Hero doesn't report live.")
        lay.addWidget(_section("Data folder"))
        row = QHBoxLayout()
        self.ch_dir_label = QLabel()
        self.ch_dir_label.setObjectName("Dim")
        self.ch_dir_label.setWordWrap(True)
        self.ch_dir_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        row.addWidget(self.ch_dir_label, 1)
        pick = QPushButton("Choose…")
        pick.clicked.connect(self._choose_ch_folder)
        auto = QPushButton("Auto-detect")
        auto.clicked.connect(lambda: self._set_ch_dir(""))
        row.addWidget(pick)
        row.addWidget(auto)
        lay.addLayout(row)
        lay.addWidget(_hint("The folder holding Clone Hero's settings.ini. Found automatically while Clone Hero "
                            "is running (for the standalone build it's the PlayerData folder next to "
                            "Clone Hero.exe). You can pick the install folder; PlayerData is used if present."))

        lay.addWidget(_section("Export Current Song"))
        self.export_label = QLabel()
        self.export_label.setWordWrap(True)
        lay.addWidget(self.export_label)
        brow = QHBoxLayout()
        self.btn_export_on = QPushButton("Turn on")
        self.btn_export_on.setObjectName("Primary")
        self.btn_export_on.clicked.connect(self._enable_export)
        self.btn_enhanced = QPushButton("Use enhanced format")
        self.btn_enhanced.clicked.connect(lambda: self._set_format(chdata.ENHANCED_EXPORT_FORMAT))
        self.btn_default_fmt = QPushButton("Restore Clone Hero's default")
        self.btn_default_fmt.clicked.connect(lambda: self._set_format(chdata.DEFAULT_EXPORT_FORMAT))
        for b in (self.btn_export_on, self.btn_enhanced, self.btn_default_fmt):
            brow.addWidget(b)
        brow.addStretch(1)
        lay.addLayout(brow)
        lay.addWidget(_hint("Clone Hero writes the current song to currentsong.txt only while this is on. "
                            "Either format works: the enhanced one adds album, year, length and the song's "
                            "path directly (otherwise they come from Clone Hero's song cache). If you show "
                            "currentsong.txt on stream, keep your own format; it's read as-is. "
                            "These buttons edit settings.ini, so Clone Hero must be closed."))

        lay.addWidget(_section("Instrument & difficulty during a song"))
        lay.addWidget(_hint("Clone Hero only reports your part when a song ends (scorestats.json). "
                            "Choose what the card shows until then:"))
        self.part_group = QButtonGroup(self)
        r_last = QRadioButton("Whatever I played last (updates after every song)")
        r_fixed = QRadioButton("Always:")
        r_hide = QRadioButton("Don't show it during songs")
        for i, (rb, val) in enumerate(((r_last, "last"), (r_fixed, "fixed"), (r_hide, "hide"))):
            self.part_group.addButton(rb, i)
            rb.setChecked(self.cfg.get("part_source") == val)
            rb.toggled.connect(lambda on, v=val: on and self._set("part_source", v))
        lay.addWidget(r_last)
        frow = QHBoxLayout()
        frow.addWidget(r_fixed)
        inst_items = [(chdata.instrument_name(i), i) for i in chdata.INSTRUMENT_CHOICES]
        frow.addWidget(self._combo("fixed_instrument", inst_items))
        frow.addWidget(self._combo("fixed_difficulty", [(d, d) for d in chdata.DIFFICULTIES]))
        frow.addStretch(1)
        lay.addLayout(frow)
        lay.addWidget(r_hide)
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.addRow("Your profile", self._line("profile_name", "First local player (leave blank)"))
        lay.addLayout(form)
        lay.addWidget(_hint("Only matters in local multiplayer: whose results to show."))
        lay.addStretch(1)
        return w

    # ---------------------------------------------------------------- Discord
    def _discord_page(self) -> QWidget:
        w, lay = self._page("Discord", "Rich Presence needs a (free) Discord application: its name is what "
                                       "your profile shows, e.g. \"Playing Clone Hero\".")
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.client_id = self._line("discord_client_id", "e.g. 1234567890123456789")
        form.addRow("Application ID", self.client_id)
        lay.addLayout(form)
        self.discord_label = QLabel()
        self.discord_label.setWordWrap(True)
        lay.addWidget(self.discord_label)

        lay.addWidget(_section("Set up in two minutes"))
        steps = QLabel(
            "<ol style='margin-left:-20px; line-height:150%'>"
            f"<li>Open the <a href='{DEV_PORTAL}' style='color:{C['accent']}'>Discord Developer Portal</a> "
            "and click <b>New Application</b>. Name it <b>Clone Hero</b> (that name appears on your profile).</li>"
            "<li>On <b>General Information</b>, copy the <b>Application ID</b> and paste it above.</li>"
            "<li><i>Optional, for instrument badges:</i> click <b>Save icon pack…</b> below, then in the portal "
            "go to <b>Rich Presence → Art Assets</b> and upload all the images. Keep the file names: they are "
            "the asset keys. New assets can take a few minutes to appear.</li>"
            "<li>Keep the Discord desktop app running. That's it: while CH Presence is in the tray, "
            "your Clone Hero activity shows on your profile.</li></ol>")
        steps.setWordWrap(True)
        steps.setOpenExternalLinks(True)
        steps.setTextFormat(Qt.RichText)
        lay.addWidget(steps)
        brow = QHBoxLayout()
        portal = QPushButton("Open Developer Portal")
        portal.setObjectName("Primary")
        portal.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DEV_PORTAL)))
        pack = QPushButton("Save icon pack…")
        pack.clicked.connect(self._save_icon_pack)
        brow.addWidget(portal)
        brow.addWidget(pack)
        brow.addStretch(1)
        lay.addLayout(brow)
        lay.addWidget(self._check("use_art_assets", "I've uploaded the icon pack (show instrument badges)"))
        lay.addWidget(_hint("Album art and the Clone Hero / source icons are web images and need no upload."))
        lay.addStretch(1)
        return w

    # ---------------------------------------------------------------- General
    def _general_page(self) -> QWidget:
        w, lay = self._page("General", f"{APP_NAME} {__version__}")
        self.autostart = QCheckBox("Start with Windows (in the tray)" if sys.platform == "win32"
                                   else "Open at login (in the menu bar)" if sys.platform == "darwin"
                                   else "Start at login (in the tray)")
        self.autostart.setEnabled(autostart.supported())
        self.autostart.setChecked(autostart.is_enabled())
        self.autostart.toggled.connect(self._toggle_autostart)
        lay.addWidget(self.autostart)
        open_win = QCheckBox("Open this window when the app starts")
        open_win.setChecked(not self.cfg.get("start_hidden", True))
        open_win.toggled.connect(lambda v: self._set("start_hidden", not v))
        lay.addWidget(open_win)
        lay.addWidget(self._check("paused", "Pause sharing (also in the tray menu)"))
        lay.addWidget(_section("Files"))
        row = QHBoxLayout()
        folder = QPushButton("Open settings folder")
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(state_dir())))
        logb = QPushButton("Open log")
        logb.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(os.path.join(state_dir(), "CHPresence.log"))))
        row.addWidget(folder)
        row.addWidget(logb)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addWidget(_hint(f"Settings: {self.cfg.path}"))
        lay.addWidget(_section("About"))
        lay.addWidget(_hint(
            f"{APP_NAME} is free software under the MIT license. "
            "Reads Clone Hero's own files (currentsong.txt, scorestats.json, songcache.bin, scoredata.bin) and "
            "never modifies them, except settings.ini when you press a button on the Clone Hero page. "
            "Album art lookups send only the artist and song title to the iTunes / Deezer search APIs. "
            "Not affiliated with or endorsed by Clone Hero or Discord; both names are trademarks of "
            "their respective owners."))
        lic = QPushButton("Open-source licenses…")
        lic.clicked.connect(lambda: LicensesDialog(self).exec())
        row2 = QHBoxLayout()
        row2.addWidget(lic)
        row2.addStretch(1)
        lay.addLayout(row2)
        lay.addStretch(1)
        return w

    # ---------------------------------------------------------------- preview
    def _preview_pane(self) -> QWidget:
        pane = QWidget()
        pane.setObjectName("PreviewPane")
        pane.setFixedWidth(420)
        lay = QVBoxLayout(pane)
        lay.setContentsMargins(16, 22, 16, 16)
        lay.setSpacing(10)
        t = QLabel("Preview")
        t.setObjectName("PageTitle")
        lay.addWidget(t)
        seg = QHBoxLayout()
        seg.setSpacing(0)
        self.preview_group = QButtonGroup(self)
        self._preview_modes = ["live", "song", "results", "menu"]
        for i, label in enumerate(("Live", "In a song", "Results", "Browsing")):
            b = QPushButton(label)
            b.setObjectName("Seg")
            b.setCheckable(True)
            self.preview_group.addButton(b, i)
            seg.addWidget(b)
        self.preview_group.idClicked.connect(lambda i: self._set_preview(self._preview_modes[i]))
        lay.addLayout(seg)
        self.images = ImageCache(self)
        self.card = PreviewCard(self.images)
        lay.addWidget(self.card)
        self.preview_note = _hint("")
        lay.addWidget(self.preview_note)
        lay.addStretch(1)
        self.preview_mode = "song"
        self.preview_group.button(1).setChecked(True)
        return pane

    def _set_preview(self, mode: str) -> None:
        self.preview_mode = mode
        self.preview_group.button(self._preview_modes.index(mode)).setChecked(True)
        # keep the Card page's text tab on the same phase you're previewing
        phases = ("song", "results", "menu")
        if mode in phases and hasattr(self, "phase_stack"):
            i = phases.index(mode)
            self.phase_stack.setCurrentIndex(i)
            self.phase_group.button(i).setChecked(True)
        self.refresh_preview()

    def refresh_preview(self) -> None:
        if not hasattr(self, "card"):
            return
        e = self.engine
        if self.preview_mode == "live":
            self.card.empty_text = self._live_empty_text()
            self.card.set_activity(e.activity)
            note = "What Discord is showing right now."
        else:
            now = time.time()
            art = e.lookup_art(samples.SAMPLE_SONG.artist, samples.SAMPLE_SONG.song, samples.SAMPLE_SONG.album) \
                if self.cfg.get("large_image") == "album" else ""
            st, ex = samples.sample(self.preview_mode, now, art_url=art or "",
                                    library=e.index.count if e.index else 0,
                                    source_icon_url=e.sources.icon_url("ch") or presence.CH_ICON_URL)
            act = presence.build_activity(dict(self.cfg.data, paused=False), st, ex, now)
            self.card.empty_text = "Nothing would be shown (this part of the card is turned off)."
            self.card.set_activity(act)
            note = ("Sample: one of the songs that ships with Clone Hero, played on Pro Drums. "
                    "Hover the images for their hover text.")
        self.card.updateGeometry()
        self.preview_note.setText(note)

    def _live_empty_text(self) -> str:
        e = self.engine
        if self.cfg.get("paused"):
            return "Sharing is paused."
        if not self.cfg.get("discord_client_id"):
            return "Add your Discord Application ID (Discord page) to start sharing."
        if e.proc is None:
            return "Clone Hero isn't running, so nothing is shown on your profile."
        return "Nothing is shown on your profile right now."

    # ---------------------------------------------------------------- status refresh
    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        self._refresh_status()

    def _on_engine_changed(self) -> None:
        if self.isVisible():                # no work while living in the tray
            self._refresh_status()

    def _refresh_status(self) -> None:
        e = self.engine
        d = e.discord
        st = d.get("state")
        msg = d.get("message", "")
        if st == "connected":
            self.row_discord.set(C["ok"], f"Connected as {d.get('user') or 'you'}." + (f"\n{msg}" if msg else ""))
        elif st == "no_client_id":
            self.row_discord.set(C["warn"], "Add your Discord Application ID to start.", "Set up")
        elif st == "error":
            self.row_discord.set(C["bad"], f"Discord refused the connection: {msg}\nCheck the Application ID.", "Fix")
        else:
            self.row_discord.set(C["faint"], "Waiting for the Discord desktop app… (start Discord and it "
                                             "connects automatically)")
        self.discord_label.setText(self.row_discord.detail.text())

        ch_running = e.proc is not None
        if e.data_dir:
            where = f"Data folder: {e.data_dir}"
            self.row_ch.set(C["ok"] if ch_running else C["faint"],
                            ("Running. " if ch_running else "Not running. ") + where, "Change…")
        else:
            self.row_ch.set(C["warn"], "Not found yet. Start Clone Hero once, or choose its folder.", "Choose…")
        self.ch_dir_label.setText(e.data_dir or "Not found yet. Start Clone Hero once or choose its folder.")

        ex = e.export
        can_edit = e.can_edit_ch_settings()
        busy_tip = "Close Clone Hero first, or turn it on in Clone Hero's settings (Streamer section)."
        if not ex.found:
            self.row_export.set(C["faint"], "Can't check until Clone Hero's folder is found.")
            self.export_label.setText("Can't check until Clone Hero's folder is found.")
        elif ex.enabled:
            kind = ("enhanced" if ex.fmt == chdata.ENHANCED_EXPORT_FORMAT
                    else "default" if ex.fmt == chdata.DEFAULT_EXPORT_FORMAT else "custom")
            self.row_export.set(C["ok"], f"On ({kind} format).")
            self.export_label.setText(f"On, using the {kind} format: <code>{ex.fmt}</code>")
        else:
            self.row_export.set(C["bad"], "Off: Clone Hero won't report what you're playing.",
                                "Turn on", "" if can_edit else busy_tip, can_edit)
            self.export_label.setText("<b>Off</b>: Clone Hero won't report what you're playing until it's on.")
        self.btn_export_on.setEnabled(can_edit and ex.found and not ex.enabled)
        self.btn_enhanced.setEnabled(can_edit and ex.found and ex.fmt != chdata.ENHANCED_EXPORT_FORMAT)
        self.btn_default_fmt.setEnabled(can_edit and ex.found and ex.fmt != chdata.DEFAULT_EXPORT_FORMAT)
        for b in (self.btn_export_on, self.btn_enhanced, self.btn_default_fmt):
            b.setToolTip("" if can_edit else busy_tip)

        def songs(n: int) -> str:
            return f"{n:,} song{'' if n == 1 else 's'}"

        if e.index:
            self.row_cache.set(C["ok"], f"{songs(e.index.count)} in Clone Hero's song cache "
                                        "(album, year, length, source).")
        else:
            self.row_cache.set(C["faint"], "Clone Hero's song cache isn't loaded yet; album and length "
                                           "come from the export format if it includes them.")
        if e.book:
            self.row_scores.set(C["ok"], f"Best scores for {songs(len(e.book.scores))} ({e.scores_path}).")
        else:
            self.row_scores.set(C["faint"], "No scoredata.bin found yet; previous-best fields stay empty.")

        s = e.view_state()
        paused = bool(self.cfg.get("paused"))
        test = "Test: " if e.test is not None else ""
        if e.test is not None:
            self.row_now.set(C["accent"], f"Test mode is running: {e.test.label(time.time())}.", "Stop test")
        elif paused:
            self.row_now.set(C["warn"], "Sharing is paused.", "Resume")
        elif s.phase == "song" and s.song:
            self.row_now.set(C["ok"], f"{test}Playing {s.song.song} by {s.song.artist}.", "Pause")
        elif s.phase == "results" and s.result:
            self.row_now.set(C["ok"], f"{test}Results for {s.result.song}.", "Pause")
        elif s.phase == "menu":
            self.row_now.set(C["accent"], "In Clone Hero's menus.", "Pause")
        else:
            self.row_now.set(C["faint"], "Clone Hero isn't running; nothing is shared.", "Pause")
        self._update_test_ui()
        self.refresh_preview()      # live mode mirrors Discord; samples pick up fetched art

    # ---------------------------------------------------------------- actions
    def _toggle_pause(self) -> None:
        if self.engine.test is not None:       # the button reads "Stop test" meanwhile
            self.engine.stop_test()
            return
        self.engine.set_paused(not self.cfg.get("paused"))
        self.refresh_preview()

    def _enable_export(self) -> None:
        err = self.engine.apply_ch_export(True)
        if err:
            QMessageBox.information(self, APP_NAME, err)

    def _set_format(self, fmt: str) -> None:
        err = self.engine.apply_ch_export(True, fmt)
        if err:
            QMessageBox.information(self, APP_NAME, err)

    def _choose_ch_folder(self) -> None:
        start = self.engine.data_dir or os.path.expanduser("~")
        folder = QFileDialog.getExistingDirectory(self, "Choose Clone Hero's folder", start)
        if not folder:
            return
        for cand in (os.path.join(folder, "PlayerData"), folder, os.path.join(folder, "Clone Hero")):
            if os.path.isfile(os.path.join(cand, "settings.ini")):
                self._set_ch_dir(cand)
                return
        QMessageBox.information(self, APP_NAME, "That folder doesn't contain Clone Hero's settings.ini "
                                                "(or a PlayerData folder with one). Pick the Clone Hero "
                                                "install folder or its data folder.")

    def _set_ch_dir(self, path: str) -> None:
        if self.cfg.set("ch_data_dir", path):
            self._changed()

    def _save_icon_pack(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Save the icon pack into…", os.path.expanduser("~/Desktop"))
        if not folder:
            return
        target = os.path.join(folder, "CH Presence icon pack")
        files = icons.save_badges(target)
        QDesktopServices.openUrl(QUrl.fromLocalFile(target))
        QMessageBox.information(self, APP_NAME, f"Saved {len(files)} images to:\n{target}\n\n"
                                "Upload them all under Rich Presence → Art Assets in the Developer "
                                "Portal, keeping the file names.")

    def _toggle_autostart(self, on: bool) -> None:
        err = autostart.set_enabled(on)
        if err:
            QMessageBox.warning(self, APP_NAME, err)
            self.autostart.blockSignals(True)
            self.autostart.setChecked(autostart.is_enabled())
            self.autostart.blockSignals(False)

    # ---------------------------------------------------------------- window
    def closeEvent(self, e) -> None:
        # Closing the window keeps the app running in the tray. With no tray
        # (e.g. GNOME without the AppIndicator extension) hiding would strand
        # the app invisibly, so minimise instead.
        from PySide6.QtWidgets import QSystemTrayIcon
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._save()
        e.ignore()
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.hide()
        else:
            self.showMinimized()

    def _dark_titlebar(self) -> None:
        if sys.platform != "win32":
            return
        try:
            import ctypes
            hwnd = int(self.winId())
            val = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
        except Exception:
            pass
