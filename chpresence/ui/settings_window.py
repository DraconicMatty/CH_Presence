"""The settings window (tray icon -> right-click -> Settings).

Changes apply immediately: every edit updates the JSON settings (debounced
save), re-pushes the presence to Discord, and redraws the preview.

Layout: a navigation column, the pages (one method each, below), and a preview
pane that shows the live card plus a sample of each phase.
"""
from __future__ import annotations

import copy
import html
import os
import sys
import tempfile
import time
from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import (
    APP_NAME,
    APP_TAGLINE,
    REPO_URL,
    __version__,
    autostart,
    chdata,
    icons,
    licenses,
    localart,
    logfile,
    presence,
    presets,
    samples,
)
from ..config import state_dir
from ..templates import problems, render
from .frameless import CUSTOM_CHROME, FramelessMixin, WindowButtons, caption_bar
from .licenses_dialog import LicensesDialog
from .preview import ImageCache, PreviewCard, status_line
from .theme import C
from .widgets import (
    ElidedLabel,
    FieldButton,
    NoWheelComboBox,
    NoWheelSpinBox,
    OptionCard,
    StatusRow,
    fill_modifiers,
    hint,
    link,
    notice,
    section,
)

DEV_PORTAL = "https://discord.com/developers/applications"
MUSICBRAINZ = "https://musicbrainz.org"
COVER_ART_ARCHIVE = "https://coverartarchive.org"
MODIFIER_TIP = "One of Clone Hero's song modifiers for this instrument"
TYPING_PAUSE_MS = 600           # a typed ID or URL is applied once typing stops this long
PAGE_TOP = 8 if CUSTOM_CHROME else 24   # space above a page's title; our own caption strip adds the rest
LOGO_SIZE = 64

# (label, phase) for the Card page's text tabs and the preview captions.
PHASES = (("Playing a Song", "song"), ("Results Screen", "results"), ("In Menus", "menu"))

# What each card text is called, by where Discord draws it: (on a Playing card,
# on a Listening card). A Playing card's first line is the name the Status
# Line sets; a Listening card puts the name in its header and shows the big
# image's hover text as a third line.
LINE_LABELS = {
    "name": ("Status Line / First Line", "Status Line"),
    "details": ("Second Line", "First Line"),
    "state": ("Third Line", "Second Line"),
    "large_text": ("Big Image Hover", "Third Line / Big Image Hover"),
    "small_text": ("Small Image Hover", "Small Image Hover"),
}


def _steps(items: list[str]) -> QLabel:
    """A numbered how-to list (rich text)."""
    label = QLabel("<ol style='margin-left:-20px; line-height:155%'>"
                   + "".join(f"<li>{item}</li>" for item in items) + "</ol>")
    label.setWordWrap(True)
    label.setOpenExternalLinks(True)
    label.setTextFormat(Qt.RichText)
    return label


def _form(parent: QWidget | None = None) -> QFormLayout:
    form = QFormLayout(parent)
    form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
    form.setHorizontalSpacing(14)
    form.setVerticalSpacing(10)
    return form


def _button_row(*buttons: QWidget) -> QHBoxLayout:
    """Buttons packed to the left, at their natural width."""
    row = QHBoxLayout()
    row.setSpacing(8)
    for button in buttons:
        row.addWidget(button)
    row.addStretch(1)
    return row


def _count(n: int) -> str:
    return f"{n:,} song{'' if n == 1 else 's'}"


class SettingsWindow(FramelessMixin, QWidget):
    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.init_frameless()
        self.engine = engine
        self.cfg = engine.cfg
        self.setObjectName("Root")
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.app_icon())
        # Narrower than 1280 hides part of a page behind the preview (the pages
        # then scroll sideways), but never ask for more than the screen has.
        screen = self.screen().availableGeometry()
        self.setMinimumSize(min(1280, screen.width()), min(620, screen.height()))
        self.resize(min(1380, screen.width() - 40), min(920, screen.height() - 60))
        self._building = True           # suppresses saves while widgets are created
        self._preset_rows: dict[str, tuple[QComboBox, QLineEdit, QLabel, QLabel]] = {}
        self._line_labels: dict[str, QLabel] = {}       # the form label of each card text, by setting
        self._typing: list[tuple[QTimer, Callable[[], None]]] = []     # text boxes waiting for a pause

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self._save)
        self.images = ImageCache(self)          # shared by every card the window draws

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._nav_column())
        self.stack = QStackedWidget()
        centre = QVBoxLayout()
        centre.setSpacing(0)
        centre.addWidget(caption_bar())
        centre.addWidget(self.stack, 1)
        root.addLayout(centre, 1)
        self._pages: list[str] = []
        self._add_page("Status", self._status_page())
        self._add_page("Card", self._card_page())
        self._add_page("Clone Hero", self._clone_hero_page())
        self._add_page("Discord", self._discord_page())
        self._add_page("General", self._general_page())
        self._add_page("About", self._about_page())
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)
        root.addWidget(self._preview_pane())
        self._building = False

        engine.changed.connect(self._on_engine_changed)
        self._refresh_status()

    # ---------------------------------------------------------------- shell
    def _nav_column(self) -> QWidget:
        column = QWidget()
        column.setObjectName("NavColumn")
        column.setAttribute(Qt.WA_StyledBackground, True)
        column.setFixedWidth(200)
        lay = QVBoxLayout(column)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        version = QLabel(f"Version {__version__}")
        version.setObjectName("NavFooter")
        lay.addWidget(self._brand())
        lay.addWidget(self.nav, 1)
        lay.addWidget(version)
        return column

    def _brand(self) -> QWidget:
        """The logo over the app's name, centred. The window can be dragged
        by it."""
        box = QWidget()
        box.setObjectName("BrandHeader")
        box.setProperty("caption", True)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 18, 0, 0)
        lay.setSpacing(0)
        logo = QLabel()
        logo.setPixmap(icons.app_pixmap(LOGO_SIZE * 4))
        logo.setScaledContents(True)
        logo.setFixedSize(LOGO_SIZE, LOGO_SIZE)
        name = QLabel(APP_NAME)
        name.setObjectName("Brand")
        name.setAlignment(Qt.AlignHCenter)
        tagline = QLabel(APP_TAGLINE.replace(" for ", "\nfor "))
        tagline.setObjectName("BrandSub")
        tagline.setAlignment(Qt.AlignHCenter)
        lay.addWidget(logo, 0, Qt.AlignHCenter)
        lay.addWidget(name)
        lay.addWidget(tagline)
        return box

    def _add_page(self, name: str, widget: QWidget) -> None:
        self._pages.append(name)
        self.nav.addItem(name)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(widget)
        self.stack.addWidget(scroll)

    def show_page(self, name: str) -> None:
        if name in self._pages:
            self.nav.setCurrentRow(self._pages.index(name))

    def show_phase(self, phase: str) -> None:
        """Select a text tab on the Card page: "song", "results" or "menu".
        For the tools that drive the window."""
        index = [key for _label, key in PHASES].index(phase)
        self.phase_group.button(index).setChecked(True)
        self.phase_stack.setCurrentIndex(index)

    def _page(self, title: str) -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, PAGE_TOP, 32, 32)
        lay.setSpacing(10)
        heading = QLabel(title)
        heading.setObjectName("PageTitle")
        lay.addWidget(heading)
        lay.addSpacing(8)
        return page, lay

    # ---------------------------------------------------------------- settings binding
    def _set(self, key: str, value) -> None:
        if self._building:
            return
        if self.cfg.set(key, value):
            self._changed()

    def _changed(self) -> None:
        self._save_timer.start()
        self.engine.settings_changed()
        self._refresh_status()          # rows that describe a setting, then the previews

    def _save(self) -> None:
        try:
            self.cfg.save()
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"Couldn't save your settings.\n\n{exc}")

    def _line(self, key: str, placeholder: str = "", wait_for_pause: bool = False) -> QLineEdit:
        """A text box bound to a setting. With wait_for_pause the setting only
        changes once typing stops (or the box loses focus), so a half-typed ID
        or URL is never sent anywhere."""
        edit = QLineEdit(str(self.cfg.get(key, "") or ""))
        edit.setPlaceholderText(placeholder)
        if not wait_for_pause:
            edit.textChanged.connect(lambda value, k=key: self._set(k, value))
            return edit
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.setInterval(TYPING_PAUSE_MS)

        def apply() -> None:
            timer.stop()
            self._set(key, edit.text().strip())

        timer.timeout.connect(apply)
        edit.textChanged.connect(lambda _text: timer.start())
        edit.editingFinished.connect(apply)
        self._typing.append((timer, apply))
        return edit

    def _plain_combo(self, items: list[tuple[str, str]], current, min_chars: int = 0) -> QComboBox:
        """A dropdown of (label, value) with `current` selected (the first
        choice if it isn't one of them)."""
        combo = NoWheelComboBox()
        if min_chars:
            # Let long labels elide instead of forcing the page wider.
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(min_chars)
        for label, value in items:
            combo.addItem(label, value)
        combo.setCurrentIndex(max(0, combo.findData(current)))
        return combo

    def _check(self, key: str, text: str) -> QCheckBox:
        box = QCheckBox(text)
        box.setChecked(bool(self.cfg.get(key)))
        box.toggled.connect(lambda on, k=key: self._set(k, bool(on)))
        return box

    def _combo(self, key: str, items: list[tuple[str, str]], min_chars: int = 12) -> QComboBox:
        """A dropdown bound to a setting."""
        combo = self._plain_combo(items, self.cfg.get(key), min_chars)
        combo.currentIndexChanged.connect(lambda _i, k=key, c=combo: self._set(k, c.currentData()))
        return combo

    def _spin(self, key: str, low: int, high: int, suffix: str = "") -> QSpinBox:
        spin = NoWheelSpinBox()
        spin.setRange(low, high)
        spin.setSuffix(suffix)
        spin.setValue(int(self.cfg.get(key, low) or low))
        spin.valueChanged.connect(lambda value, k=key: self._set(k, int(value)))
        return spin

    # ---------------------------------------------------------------- Status
    def _status_page(self) -> QWidget:
        page, lay = self._page("Status")
        self.row_discord = StatusRow("Discord")
        self.row_discord.button.clicked.connect(lambda: self.show_page("Discord"))
        self.row_ch = StatusRow("Clone Hero")
        self.row_ch.button.clicked.connect(self._choose_ch_folder)
        self.row_export = StatusRow("Export Current Song")
        self.row_export.button.clicked.connect(self._enable_export)
        self.row_enhanced = StatusRow("Enhanced Format")
        self.row_enhanced.button.clicked.connect(lambda: self._apply_export(chdata.ENHANCED_EXPORT_FORMAT))
        self.row_cache = StatusRow("Song Library")
        self.row_scores = StatusRow("Saved Scores")
        self.row_now = StatusRow("Now Sharing")
        self.row_now.button.clicked.connect(self._toggle_pause)
        lay.addWidget(self._test_card())
        lay.addSpacing(6)
        for row in (self.row_discord, self.row_ch, self.row_export, self.row_enhanced, self.row_cache,
                    self.row_scores, self.row_now):
            lay.addWidget(row)
        lay.addStretch(1)
        return page

    def _test_card(self) -> QWidget:
        """Demo Mode: run a built-in song through the real pipeline, no Clone Hero needed."""
        box = QFrame()
        box.setObjectName("Card")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        title = QLabel("Demo Mode")
        title.setObjectName("CardTitle")
        lay.addWidget(title)
        lay.addWidget(hint("Send example rich presence data to Discord without running Clone Hero."))

        saved = self.cfg.get("test") or {}
        songs = [(f"{song.song} · {song.artist} ({presence.fmt_length(song.length_ms)})", song.song)
                 for song in samples.BUILTIN_SONGS]
        self.test_song = self._plain_combo(songs, saved.get("song"), min_chars=16)
        self.test_inst = self._plain_combo(self._instrument_choices(), saved.get("instrument"))
        self.test_diff = self._plain_combo([(d, d) for d in chdata.DIFFICULTIES], saved.get("difficulty"))
        self.test_mod = NoWheelComboBox()
        self.test_mod.setToolTip(MODIFIER_TIP)
        fill_modifiers(self.test_mod, self.test_inst.currentData(), saved.get("modifier", ""))
        self.test_len = self._plain_combo([(label, key) for key, label, _ms in samples.TEST_LENGTHS],
                                      saved.get("length"))

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        grid.addWidget(QLabel("Song"), 0, 0)
        grid.addWidget(self.test_song, 0, 1, 1, 4)
        grid.addWidget(QLabel("Part"), 1, 0)
        grid.addWidget(self.test_inst, 1, 1)
        grid.addWidget(self.test_diff, 1, 2)
        grid.addWidget(self.test_mod, 1, 3)
        grid.addWidget(QLabel("Length"), 2, 0)
        grid.addWidget(self.test_len, 2, 1)
        grid.setColumnStretch(4, 1)
        lay.addLayout(grid)

        self.test_btn = QPushButton("Start Demo")
        self.test_btn.setObjectName("Primary")
        self.test_btn.clicked.connect(self._toggle_test)
        self.test_status = QLabel("")
        self.test_status.setObjectName("Dim")
        self.test_status.setWordWrap(True)
        row = QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(self.test_btn)
        row.addWidget(self.test_status, 1)
        lay.addLayout(row)
        lay.addWidget(hint(f"<span style='color:{C['bad']}'>In demo mode, status line will always show "
                           f"&quot;{samples.DEMO_NAME}&quot; to comply with Discord Terms of Service.</span>"))

        # The modifier list depends on the instrument: refill it first, then save.
        self.test_inst.currentIndexChanged.connect(
            lambda _i: fill_modifiers(self.test_mod, self.test_inst.currentData(), self.test_mod.currentData()))
        for combo in self._test_inputs():
            combo.currentIndexChanged.connect(self._save_test_choices)
        self._test_timer = QTimer(self)
        self._test_timer.setInterval(500)
        self._test_timer.timeout.connect(self._update_test_ui)
        return box

    @staticmethod
    def _instrument_choices() -> list[tuple[str, str]]:
        return [(chdata.instrument_name(i), i) for i in chdata.INSTRUMENT_CHOICES]

    def _test_inputs(self) -> tuple[QComboBox, ...]:
        return self.test_song, self.test_inst, self.test_diff, self.test_mod, self.test_len

    def _save_test_choices(self) -> None:
        self._set("test", {"song": self.test_song.currentData(),
                           "instrument": self.test_inst.currentData(),
                           "difficulty": self.test_diff.currentData(),
                           "modifier": self.test_mod.currentData() or "",
                           "length": self.test_len.currentData()})

    def _toggle_test(self) -> None:
        engine = self.engine
        if engine.test is not None:
            engine.stop_test()
        else:
            modifier = self.test_mod.currentData() or ""
            engine.start_test(self.test_song.currentData(), self.test_inst.currentData(),
                              self.test_diff.currentData(), [modifier] if modifier else [],
                              self.test_len.currentData())

    def _update_test_ui(self) -> None:
        """The Demo Mode card and the Now Sharing row. While a demo runs this
        is called twice a second, so the countdowns tick."""
        engine = self.engine
        running = engine.test is not None
        self.test_btn.setText("Stop Demo" if running else "Start Demo")
        for combo in self._test_inputs():
            combo.setEnabled(not running)
        if not running:
            self.test_status.setText("")
            self._test_timer.stop()
            return
        label = engine.test.label(time.time())
        connected = engine.discord.get("state") == "connected"
        self.test_status.setText(label if connected else f"{label}  ·  Discord isn't connected")
        self._refresh_sharing_row()
        if not self._test_timer.isActive():
            self._test_timer.start()

    # ---------------------------------------------------------------- Card
    def _card_page(self) -> QWidget:
        page, lay = self._page("Card")

        lay.addWidget(section("Activity Type"))
        lay.addLayout(self._activity_type_cards())

        lay.addWidget(section("Style"))
        lay.addLayout(self._style_form())

        lay.addWidget(section("Text"))
        bar = QFrame()
        bar.setObjectName("SegBar")
        segments = QHBoxLayout(bar)
        segments.setContentsMargins(3, 3, 3, 3)
        segments.setSpacing(3)
        self.phase_group = QButtonGroup(self)
        self.phase_stack = QStackedWidget()
        for index, (label, phase) in enumerate(PHASES):
            button = QPushButton(label)
            button.setObjectName("Seg")
            button.setCheckable(True)
            button.setChecked(index == 0)
            button.setCursor(Qt.PointingHandCursor)
            self.phase_group.addButton(button, index)
            segments.addWidget(button)
            self.phase_stack.addWidget(self._phase_form(phase))
        self.phase_group.idClicked.connect(self.phase_stack.setCurrentIndex)
        lay.addLayout(_button_row(bar))
        lay.addWidget(self.phase_stack)

        lay.addWidget(section("Buttons"))
        lay.addWidget(hint("Adds buttons under your card. "
                           f"<span style='color:{C['bad']}'>Only visible to other users viewing your card and not "
                           "yourself.</span>"))
        lay.addLayout(self._link_buttons_grid())
        lay.addStretch(1)
        return page

    def _activity_type_cards(self) -> QHBoxLayout:
        """One card per style, side by side, each showing the sample song as
        Discord would draw it in that style (refresh_preview keeps them current)."""
        row = QHBoxLayout()
        row.setSpacing(12)
        self.type_cards = {
            "playing": OptionCard("Playing Clone Hero", self.images,
                                  pros=["Song Timer"],
                                  cons=["No Progress Bar", "Combined Status / First Line"]),
            "listening": OptionCard("Listening to Clone Hero", self.images,
                                    pros=["Progress Bar", "Separate Status / First Line"],
                                    cons=["Says \u201cListening to\u201d"]),
        }
        group = QButtonGroup(self)
        current = self.cfg.get("activity_type", "playing")
        for kind, card in self.type_cards.items():
            group.addButton(card.radio)
            card.radio.setChecked(current == kind)
            card.set_selected(current == kind)
            card.radio.toggled.connect(lambda on, k=kind: on and self._set("activity_type", k))
            row.addWidget(card, 1)
        return row

    def _style_form(self) -> QFormLayout:
        form = _form()
        large = self._combo("large_image", [
            ("Album Art", "album"),
            ("Source Icon", "source"),
            ("Clone Hero Icon", "clonehero"),
            ("Custom Image", "custom"),
            ("None", "none"),
        ])
        form.addRow("Big Image", large)
        custom_url = self._line("custom_image_url", "https://… (PNG, JPG or GIF)", wait_for_pause=True)
        form.addRow("Image URL", custom_url)
        form.addRow("Small Image", self._combo("small_image", [
            ("Instrument Badge", "instrument"),
            ("Source Icon", "source"),
            ("None", "none"),
        ]))
        form.addRow("", self._check("show_progress", "Show Song Progress"))
        refresh = self._spin("live_refresh_seconds", 5, 120, " Seconds")
        refresh.setToolTip("How often fields like {time} update")
        form.addRow("Live Refresh", refresh)

        def sync_custom_url() -> None:      # the URL only matters for "Custom Image"
            form.setRowVisible(custom_url, large.currentData() == "custom")
        large.currentIndexChanged.connect(lambda _i: sync_custom_url())
        sync_custom_url()
        return form

    def _phase_form(self, phase: str) -> QWidget:
        box = QFrame()
        box.setObjectName("Card")
        form = _form(box)
        form.setContentsMargins(18, 16, 18, 16)
        form.setVerticalSpacing(12)
        switch = None                   # the phase's own on/off box, if it has one
        if phase == "results":
            switch = self._check("results.enabled", "Show Results After a Song")
            form.addRow("", switch)
            form.addRow("Keep Results", self._spin("results.seconds", 5, 600, " Seconds"))
        if phase == "menu":
            switch = self._check("menu.enabled", "Show When In Menus")
            form.addRow("", switch)
            form.addRow("", self._check("menu.show_elapsed", "Show Session Timer"))
            form.addRow("", self._check("menu.show_logo", "Show Clone Hero Icon"))
        self._preset_row(form, f"{phase}.name")
        self._preset_row(form, f"{phase}.details")
        self._preset_row(form, f"{phase}.state")
        if phase in ("song", "menu"):
            self._preset_row(form, f"{phase}.large_text")
        else:
            # The results card keeps the song's big image text.
            borrowed = hint("Set on the Playing a Song tab.")
            form.addRow(self._line_label("results.large_text"), borrowed)
            self._line_labels["results.large_text"] = form.labelForField(borrowed)
        if phase in ("song", "results"):
            self._preset_row(form, f"{phase}.small_text")
        if switch is not None:
            self._gate_rows(form, switch)
        return box

    @staticmethod
    def _gate_rows(form: QFormLayout, switch: QCheckBox) -> None:
        """Grey out the rest of a phase's settings while its switch is off."""
        def apply(on: bool) -> None:
            for row in range(form.rowCount()):
                for role in (QFormLayout.LabelRole, QFormLayout.FieldRole):
                    item = form.itemAt(row, role)
                    widget = item.widget() if item else None
                    if widget is not None and widget is not switch:
                        widget.setEnabled(on)
        switch.toggled.connect(apply)
        apply(switch.isChecked())

    def _preset_row(self, form: QFormLayout, key: str) -> None:
        """One line of the card: nine ready-made choices plus "Custom…", which
        reveals the template editor (pre-filled, so a preset can be tweaked).
        Its label depends on the card style: see _relabel_lines."""
        choices = presets.PRESETS[key]
        current = self.cfg.get(key, "") or ""
        combo = self._plain_combo([*choices, (presets.CUSTOM, None)], None, min_chars=18)

        edit = QLineEdit(current)
        edit.setPlaceholderText("Text, {fields} and [optional parts]")
        editor = QWidget()
        editor_row = QHBoxLayout(editor)
        editor_row.setContentsMargins(0, 0, 0, 0)
        editor_row.addWidget(edit, 1)
        editor_row.addWidget(FieldButton(edit))

        example = QLabel()
        example.setObjectName("Hint")
        example.setWordWrap(True)
        # Typos in a custom line (stray braces, unknown fields). The text still
        # renders as sensibly as it can; this says what was skipped and why.
        warning = QLabel()
        warning.setObjectName("Warn")
        warning.setWordWrap(True)
        warning.hide()

        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        for widget in (combo, editor, example, warning):
            column.addWidget(widget)
        index = presets.index_of(key, current)
        combo.setCurrentIndex(index)
        editor.setVisible(index == len(choices))

        def on_choice(i: int) -> None:
            if i < len(choices):
                editor.hide()
                edit.blockSignals(True)
                edit.setText(choices[i][1])
                edit.blockSignals(False)
                self._set(key, choices[i][1])
            else:
                editor.show()
                edit.setFocus()

        combo.currentIndexChanged.connect(on_choice)
        edit.textChanged.connect(lambda text: self._set(key, text))
        self._preset_rows[key] = (combo, edit, example, warning)
        form.addRow(self._line_label(key), box)
        self._line_labels[key] = form.labelForField(box)

    def _line_label(self, key: str) -> str:
        listening = self.cfg.get("activity_type") == "listening"
        return LINE_LABELS[key.split(".")[1]][1 if listening else 0]

    def _relabel_lines(self) -> None:
        """Name the card texts for the chosen card style (LINE_LABELS)."""
        for key, label in self._line_labels.items():
            text = self._line_label(key)
            if label.text() != text:
                label.setText(text)

    def preset_combo(self, key: str) -> QComboBox:
        """The dropdown for a card line, e.g. "song.state". For the tools
        that drive the window."""
        return self._preset_rows[key][0]

    def _update_examples(self, settings: dict, states: dict, activities: dict, now: float) -> None:
        """The "Shows: …" line under each card line, rendered with the sample
        states (see _sample_states). `activities` are the sample cards: an
        image's text only shows while the card has that image."""
        contexts = {phase: presence.build_context(settings, state, extras, now)
                    for phase, (state, extras) in states.items()}
        listening = self.cfg.get("activity_type") == "listening"
        for key, (_combo, _edit, example, warning) in self._preset_rows.items():
            phase, line = key.split(".")
            template = self.cfg.get(key, "") or ""
            text = render(template, contexts[phase])
            # On a Listening card the big image's hover text is a line too.
            is_hover = line == "small_text" or (line == "large_text" and not listening)
            activity = activities.get(phase)
            image_off = (line in ("small_text", "large_text") and activity is not None
                         and line not in (activity.get("assets") or {}))
            if text and image_off:
                example.setText("Shows nothing while its image is off.")
            elif text:
                example.setText(("Hover shows: " if is_hover else "Shows: ") + text)
            elif key.endswith(".name"):
                example.setText("Shows your Discord application's name.")
            else:
                example.setText("Shows nothing.")
            issues = problems(template)
            warning.setText("\n".join(issues))
            warning.setVisible(bool(issues))

    def _link_buttons_grid(self) -> QGridLayout:
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        for n in range(2):
            saved = (self.cfg.get("buttons") or [{}, {}])[n]
            enabled = QCheckBox(f"Button {n + 1}")
            enabled.setChecked(bool(saved.get("enabled")))
            label = QLineEdit(saved.get("label", ""))
            label.setPlaceholderText("Label")
            label.setMaxLength(32)              # Discord's limit
            url = QLineEdit(saved.get("url", ""))
            url.setPlaceholderText("https://…")
            enabled.toggled.connect(lambda on, i=n: self._set_link_button(i, "enabled", bool(on)))
            label.textChanged.connect(lambda text, i=n: self._set_link_button(i, "label", text))
            url.textChanged.connect(lambda text, i=n: self._set_link_button(i, "url", text))
            grid.addWidget(enabled, n, 0)
            grid.addWidget(label, n, 1)
            grid.addWidget(url, n, 2)
            grid.addWidget(FieldButton(url), n, 3)
        grid.setColumnStretch(2, 1)
        return grid

    def _set_link_button(self, n: int, field: str, value) -> None:
        buttons = copy.deepcopy(self.cfg.get("buttons") or [{}, {}])
        while len(buttons) < 2:
            buttons.append({"enabled": False, "label": "", "url": ""})
        buttons[n][field] = value
        self._set("buttons", buttons)

    # ---------------------------------------------------------------- Clone Hero
    def _clone_hero_page(self) -> QWidget:
        page, lay = self._page("Clone Hero")

        lay.addWidget(section("Clone Hero's Folder"))
        self.ch_dir_label = QLabel()
        self.ch_dir_label.setObjectName("Dim")
        self.ch_dir_label.setWordWrap(True)
        self.ch_dir_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        choose = QPushButton("Choose…")
        choose.clicked.connect(self._choose_ch_folder)
        # Only for a folder chosen by hand: detection is automatic otherwise.
        self.btn_detect = QPushButton("Auto-Detect")
        self.btn_detect.setToolTip("Forget the chosen folder and detect it again")
        self.btn_detect.clicked.connect(lambda: self._set("ch_data_dir", ""))
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.ch_dir_label, 1)
        row.addWidget(choose)
        row.addWidget(self.btn_detect)
        lay.addLayout(row)

        lay.addWidget(section("Export Current Song"))
        self.export_label = QLabel()
        self.export_label.setWordWrap(True)
        lay.addWidget(self.export_label)
        self.btn_export_on = QPushButton("Turn On")
        self.btn_export_on.setObjectName("Primary")
        self.btn_export_on.clicked.connect(self._enable_export)
        self.btn_enhanced = QPushButton("Use Enhanced Format")
        self.btn_enhanced.clicked.connect(lambda: self._apply_export(chdata.ENHANCED_EXPORT_FORMAT))
        self.btn_default_fmt = QPushButton("Restore Default Format")
        self.btn_default_fmt.clicked.connect(lambda: self._apply_export(chdata.DEFAULT_EXPORT_FORMAT))
        lay.addLayout(_button_row(self.btn_export_on, self.btn_enhanced, self.btn_default_fmt))
        lay.addWidget(hint("Needed to detect songs. Enhanced Format adds album, year and length."))

        lay.addWidget(section("Your Part"))
        lay.addWidget(hint("Until Clone Hero reports your part at the end of a song, show:"))
        lay.addLayout(self._part_source_rows())

        lay.addWidget(section("Local Multiplayer"))
        form = _form()
        form.addRow("Your Profile", self._line("profile_name", "First Local Player"))
        lay.addLayout(form)
        lay.addWidget(hint("Specify which profile to watch when playing local co-op."))
        lay.addStretch(1)
        return page

    def _part_source_rows(self) -> QVBoxLayout:
        rows = QVBoxLayout()
        rows.setSpacing(10)
        last = QRadioButton("The Part I Played Last")
        fixed = QRadioButton("Always:")
        hide = QRadioButton("Nothing")
        group = QButtonGroup(self)          # the three sit in different rows
        for radio, value in ((last, "last"), (fixed, "fixed"), (hide, "hide")):
            group.addButton(radio)
            radio.setChecked(self.cfg.get("part_source") == value)
            radio.toggled.connect(lambda on, v=value: on and self._set("part_source", v))

        # Three dropdowns share the row: size each to its longest choice.
        instrument = self._combo("fixed_instrument", self._instrument_choices(), min_chars=9)
        difficulty = self._combo("fixed_difficulty", [(d, d) for d in chdata.DIFFICULTIES], min_chars=5)
        modifier = NoWheelComboBox()
        modifier.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        modifier.setMinimumContentsLength(10)
        modifier.setToolTip(MODIFIER_TIP)
        fill_modifiers(modifier, instrument.currentData(), self.cfg.get("fixed_modifier", ""))

        def save_modifier() -> None:
            self._set("fixed_modifier", modifier.currentData() or "")

        def refill_modifiers() -> None:         # the list depends on the instrument
            fill_modifiers(modifier, instrument.currentData(), modifier.currentData())
            save_modifier()

        modifier.currentIndexChanged.connect(lambda _i: save_modifier())
        instrument.currentIndexChanged.connect(lambda _i: refill_modifiers())

        fixed_row = QHBoxLayout()
        fixed_row.setSpacing(8)
        for widget in (fixed, instrument, difficulty, modifier):
            fixed_row.addWidget(widget)
        fixed_row.addStretch(1)
        rows.addWidget(last)
        rows.addLayout(fixed_row)
        rows.addWidget(hide)
        return rows

    # ---------------------------------------------------------------- Discord
    def _discord_page(self) -> QWidget:
        page, lay = self._page("Discord")
        # README.md carries the same caution under Getting Started.
        lay.addWidget(notice(
            "Before You Start",
            "CH Presence requires you to create a Discord application for it to bind to. A Discord "
            "application belongs to your account, and Discord holds you responsible for how it's used. "
            "Any program you give its ID to can put text, images and links on your profile in its name. "
            "Only do this with software you trust, and never share a Client Secret or Bot Token: those "
            "let others act as your application.<br><br>"
            "Always download software from trusted sources. The GitHub repository linked on the About "
            "tab is the only official source for CH Presence."))
        lay.addSpacing(4)
        form = _form()
        # Waits for a pause in typing, so Discord never sees a half-typed ID.
        self.client_id = self._line("discord_client_id", "e.g. 1234567890123456789", wait_for_pause=True)
        form.addRow("Application ID", self.client_id)
        lay.addLayout(form)
        self.discord_label = QLabel()
        self.discord_label.setObjectName("Dim")
        self.discord_label.setWordWrap(True)
        lay.addWidget(self.discord_label)
        self._application_section(lay)
        self._badges_section(lay)
        self._local_art_section(lay)
        lay.addStretch(1)
        return page

    def _application_section(self, lay: QVBoxLayout) -> None:
        lay.addWidget(section("1. Create Your Discord Application"))
        lay.addWidget(_steps([
            f"Open the {link(DEV_PORTAL, 'Discord Developer Portal')}.",
            "Click <b>New Application</b> and name it <b>Clone Hero</b>.",
            "Copy the <b>Application ID</b> and paste it above.",
            "In Discord, turn on activity sharing under <b>User Settings → Activity Privacy</b>.",
        ]))
        portal = QPushButton("Open Developer Portal")
        portal.setObjectName("Primary")
        portal.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DEV_PORTAL)))
        lay.addLayout(_button_row(portal))

    def _badges_section(self, lay: QVBoxLayout) -> None:
        lay.addWidget(section("2. Use Instrument Badges (Optional)"))
        lay.addWidget(_steps([
            "Click <b>Save Badges…</b> below.",
            "In the Developer Portal, open <b>Rich Presence → Art Assets</b>.",
            "Click <b>Add Image(s)</b> and add all ten. Keep their names.",
            "Click <b>Save Changes</b>. Images can take 15 minutes to appear.",
        ]))
        save = QPushButton("Save Badges…")
        save.clicked.connect(self._save_badges)
        lay.addLayout(_button_row(save))
        lay.addWidget(self._check("use_art_assets", "Show Instrument Badges"))

    def _local_art_section(self, lay: QVBoxLayout) -> None:
        lay.addWidget(section("3. Use Local Album Art Instead of MusicBrainz Lookup (Experimental)"))
        lay.addWidget(hint("Posts each song's cover to a private channel you own, so Discord can show it. "
                           "Songs with no cover in their folder are still looked up."))
        lay.addWidget(_steps([
            "In a server you own, open a channel's settings: <b>Integrations → Webhooks → New Webhook</b>.",
            "Click <b>Copy Webhook URL</b> and paste it below.",
            "Tick <b>Use Local Album Art</b>, then click <b>Send Test Image</b>.",
        ]))
        self.webhook = QLineEdit((self.cfg.get("local_art") or {}).get("webhook_url", ""))
        self.webhook.setPlaceholderText("https://discord.com/api/webhooks/…")
        self.webhook.setEchoMode(QLineEdit.Password)            # it's a secret
        self.webhook.textChanged.connect(self._on_webhook_edited)
        reveal = QCheckBox("Show URL")
        reveal.toggled.connect(
            lambda on: self.webhook.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
        url_row = QHBoxLayout()
        url_row.setSpacing(10)
        url_row.addWidget(QLabel("Webhook URL"))
        url_row.addWidget(self.webhook, 1)
        url_row.addWidget(reveal)
        lay.addLayout(url_row)
        self.webhook_test = QPushButton("Send Test Image")
        self.webhook_test.clicked.connect(self._test_webhook)
        test_row = QHBoxLayout()
        test_row.addWidget(self._check("local_art.enabled", "Use Local Album Art"))
        test_row.addStretch(1)
        test_row.addWidget(self.webhook_test)
        lay.addLayout(test_row)
        self.webhook_status = hint("")
        lay.addWidget(self.webhook_status)
        self.engine.webhookTested.connect(self._on_webhook_tested)
        self._update_webhook_ui()

    def _on_webhook_edited(self, text: str) -> None:
        self._set("local_art.webhook_url", text.strip())
        self._update_webhook_ui()

    def _update_webhook_ui(self) -> None:
        url = self.webhook.text().strip()
        valid = localart.valid_webhook(url)
        self.webhook_test.setEnabled(valid)
        if url and not valid:
            self.webhook_status.setText("Not a Discord webhook URL.")
        else:
            self.webhook_status.setText("Keep the webhook URL private.")

    def _test_webhook(self) -> None:
        path = os.path.join(tempfile.gettempdir(), "chpresence-webhook-test.png")
        icons.placeholder_art(512).save(path, "PNG")
        self.webhook_test.setEnabled(False)
        self.webhook_status.setText("Sending…")
        self.engine.test_webhook(self.webhook.text().strip(), path)

    def _on_webhook_tested(self, url: str) -> None:
        self.webhook_test.setEnabled(localart.valid_webhook(self.webhook.text().strip()))
        if url:
            self.webhook_status.setText(f"<span style='color:{C['ok']}'>Test image posted.</span>")
        else:
            self.webhook_status.setText(f"<span style='color:{C['bad']}'>Couldn't post.</span> "
                                        "Check the URL and your connection.")

    # ---------------------------------------------------------------- General
    def _general_page(self) -> QWidget:
        page, lay = self._page("General")

        lay.addWidget(section("Startup"))
        self.autostart = QCheckBox("Start With Windows" if sys.platform == "win32" else "Open at Login")
        self.autostart.setEnabled(autostart.supported())
        self.autostart.setChecked(autostart.is_enabled())
        self.autostart.toggled.connect(self._toggle_autostart)
        open_window = QCheckBox("Open Settings on Launch")
        open_window.setChecked(not self.cfg.get("start_hidden", False))
        open_window.toggled.connect(lambda on: self._set("start_hidden", not on))
        lay.addWidget(self.autostart)
        lay.addWidget(open_window)

        lay.addWidget(section("Sharing"))
        self.pause_box = self._check("paused", "Pause Sharing")
        lay.addWidget(self.pause_box)

        lay.addWidget(section("Files"))
        folder = QPushButton("Open Settings Folder")
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(state_dir())))
        log_file = QPushButton("Open Log")
        log_file.clicked.connect(self._open_log)
        lay.addWidget(self._check("log_file", "Write Log File"))
        lay.addLayout(_button_row(folder, log_file))
        lay.addWidget(hint(html.escape(self.cfg.path)))
        lay.addStretch(1)
        return page

    # ---------------------------------------------------------------- About
    def _about_page(self) -> QWidget:
        page, lay = self._page("About")

        logo = QLabel()
        logo.setPixmap(icons.app_pixmap(144))
        logo.setScaledContents(True)
        logo.setFixedSize(72, 72)
        name = QLabel(APP_NAME)
        name.setObjectName("AboutName")
        version = QLabel(f"Version {__version__}  ·  {APP_TAGLINE}")
        version.setObjectName("Dim")
        titles = QVBoxLayout()
        titles.setSpacing(4)
        titles.addStretch(1)
        titles.addWidget(name)
        titles.addWidget(version)
        titles.addStretch(1)
        header = QHBoxLayout()
        header.setSpacing(18)
        header.addWidget(logo)
        header.addLayout(titles, 1)
        lay.addLayout(header)
        lay.addSpacing(8)

        repo = QPushButton("View on GitHub")
        repo.setObjectName("Primary")
        repo.setToolTip(REPO_URL)
        repo.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(REPO_URL)))
        third_party = QPushButton("Open-Source Licenses…")
        third_party.clicked.connect(self._show_licenses)
        lay.addLayout(_button_row(repo, third_party))

        lay.addWidget(section("License"))
        license_text = QLabel(licenses.project_license_text())
        license_text.setObjectName("Dim")
        license_text.setWordWrap(True)
        license_text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        license_box = QFrame()
        license_box.setObjectName("Card")
        box_lay = QVBoxLayout(license_box)
        box_lay.setContentsMargins(18, 14, 18, 14)
        box_lay.addWidget(license_text)
        lay.addWidget(license_box)

        lay.addWidget(section("AI Disclosure"))
        lay.addWidget(hint(licenses.AI_DISCLOSURE))

        lay.addWidget(section("Album Art"))
        lay.addWidget(hint(f"Found through {link(MUSICBRAINZ, 'MusicBrainz')}, whose core data is released under "
                           f"CC0, and loaded from the {link(COVER_ART_ARCHIVE, 'Cover Art Archive')}. Covers "
                           "belong to their artists and labels."))

        lay.addWidget(section("Privacy"))
        lay.addWidget(hint("Clone Hero's files are only read; settings.ini changes only when you click a "
                           "button. Album art lookups send the artist, song title and album to "
                           "MusicBrainz. Discord and this window's previews load covers from the Cover Art "
                           "Archive and icons from Clone Hero's server. Local Album Art, off by default, "
                           "posts covers from your song folders to your Discord channel. There are no "
                           "analytics and no update checks."))

        lay.addWidget(section("Trademarks"))
        lay.addWidget(hint("CH Presence and its developers have no affiliation with or endorsement by Clone "
                           "Hero, Discord, MusicBrainz, the Cover Art Archive, YouTube or Spotify. Their names "
                           "and logos belong to their owners."))
        lay.addStretch(1)
        return page

    def _open_log(self) -> None:
        """The log, or its folder while there is no log yet."""
        path = logfile.path()
        QDesktopServices.openUrl(QUrl.fromLocalFile(path if os.path.exists(path) else state_dir()))

    def _show_licenses(self) -> None:
        dialog = LicensesDialog(self)
        dialog.setAttribute(Qt.WA_DeleteOnClose)        # a fresh dialog each time; don't keep the old ones
        dialog.exec()

    # ---------------------------------------------------------------- preview
    def _preview_pane(self) -> QWidget:
        """All four cards stacked: the live one, plus a sample of each phase."""
        pane = QWidget()
        pane.setObjectName("PreviewPane")
        pane.setAttribute(Qt.WA_StyledBackground, True)
        pane.setFixedWidth(446)
        outer = QVBoxLayout(pane)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(caption_bar(WindowButtons()))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(18, PAGE_TOP, 18, 18)
        lay.setSpacing(6)
        heading = QLabel("Preview")
        heading.setObjectName("PageTitle")
        lay.addWidget(heading)
        lay.addWidget(hint("See examples of what Discord will show."))
        self.cards: dict[str, PreviewCard] = {}
        self.status_lines: dict[str, ElidedLabel] = {}
        for caption, key in (("Live on Discord", "live"), *PHASES):
            lay.addSpacing(4)
            heading_row = QHBoxLayout()
            heading_row.setSpacing(12)
            heading_row.addWidget(section(caption))
            if key != "live":           # the live card draws its own member row
                status = ElidedLabel()
                status.setObjectName("Hint")
                status.setAlignment(Qt.AlignRight | Qt.AlignBottom)
                heading_row.addWidget(status, 1)
                self.status_lines[key] = status
            lay.addLayout(heading_row)
            card = PreviewCard(self.images, show_member=(key == "live"))
            lay.addWidget(card)
            self.cards[key] = card
        lay.addStretch(1)
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        return pane

    def refresh_preview(self) -> None:
        if not hasattr(self, "cards"):          # still building the window
            return
        engine = self.engine
        # "Live on Discord" means it: the card shows only what Discord has.
        live = self.cards["live"]
        live.empty_text = self._live_empty_text()
        live.set_activity(engine.activity if engine.discord.get("state") == "connected" else None)
        now = time.time()
        settings = dict(self.cfg.data, paused=False)
        states = self._sample_states(now)
        activities = {}
        for phase, (state, extras) in states.items():
            card = self.cards[phase]
            card.empty_text = {"menu": "Menus aren't shared.",
                               "results": "Results aren't shared."}.get(phase, "Nothing to show.")
            activity = presence.build_activity(settings, state, extras, now)
            if phase == "results" and not self.cfg.get("results.enabled", True):
                activity = None                 # the engine skips the results phase entirely
            activities[phase] = activity
            card.set_activity(activity)
            line = status_line(activity)
            self.status_lines[phase].setText(f"Status Line: {line}" if line else "")
        song_state, song_extras = states["song"]        # the same song, in each card style
        for kind, option in self.type_cards.items():
            option.preview.set_activity(
                presence.build_activity(dict(settings, activity_type=kind), song_state, song_extras, now))
        self._relabel_lines()
        self._update_examples(settings, states, activities, now)

    def _sample_states(self, now: float) -> dict[str, tuple[presence.TrackerState, presence.Extras]]:
        """A sample (state, extras) for each phase, built from the song and
        part picked for Demo Mode."""
        engine = self.engine
        song = self._sample_song()                  # always a built-in song, so its cover is known
        art = samples.builtin_art(song.artist, song.song) if self.cfg.get("large_image") == "album" else ""
        library = engine.index.count if engine.index else 0
        source_icon = engine.sources.icon_url("ch") or presence.CH_ICON_URL
        return {phase: samples.sample(phase, now, art_url=art, library=library, source_icon_url=source_icon,
                                      song=song, part=self._sample_part())
                for _label, phase in PHASES}

    def _sample_song(self) -> chdata.SongInfo:
        """The previews and "Shows:" examples use the song picked for Demo Mode."""
        return samples.builtin_song(self.cfg.get("test.song") or "")

    def _sample_part(self) -> tuple[str, str, list[str]]:
        """...and Demo Mode's part, so a guitarist's previews show guitar."""
        instrument = self.cfg.get("test.instrument") or "ProDrums"
        modifier = self.cfg.get("test.modifier") or ""
        return (instrument, self.cfg.get("test.difficulty") or "Expert",
                [modifier] if modifier in chdata.modifier_choices(instrument) else [])

    def _live_empty_text(self) -> str:
        """Why the live card is empty, most pressing reason first."""
        engine = self.engine
        discord = engine.discord.get("state")
        if discord == "no_client_id":
            return "Add your Application ID to start sharing."
        if discord == "error":
            return "Check your Application ID."
        if discord != "connected":
            return "Waiting for Discord…"
        if engine.test is None and self.cfg.get("paused"):
            return "Sharing is paused."
        if engine.test is None and engine.proc is None:
            return "Clone Hero isn't running."
        return "Nothing is shared right now."

    # ---------------------------------------------------------------- status refresh
    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._refresh_status()          # also restarts the Demo Mode countdown if a demo is running

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._test_timer.stop()         # no work while living in the tray

    def _on_engine_changed(self) -> None:
        if self.isVisible():                # no work while living in the tray
            self._refresh_status()

    def _refresh_status(self) -> None:
        self._refresh_discord_row()
        self._refresh_clone_hero_row()
        self._refresh_export_row()
        self._refresh_data_rows()
        self._refresh_sharing_row()
        self._update_test_ui()
        self.refresh_preview()      # the live card mirrors Discord

    def _refresh_discord_row(self) -> None:
        discord = self.engine.discord
        state = discord.get("state")
        message = discord.get("message", "")
        if state == "connected":
            detail = f"Connected as {discord.get('user') or 'you'}."
            # a message here means Discord turned the last update down
            self.row_discord.set(C["warn"] if message else C["ok"], f"{detail}\n{message}" if message else detail)
        elif state == "no_client_id":
            typed = str(self.cfg.get("discord_client_id") or "").strip()
            detail = "An Application ID is 17 to 20 digits." if typed else "Add your Application ID."
            self.row_discord.set(C["warn"], detail, "Set Up")
        elif state == "error":
            # "Invalid Client ID" is Discord's name for the same thing: no need to repeat it.
            known = not message or message == "Invalid Client ID"
            detail = "Check your Application ID." if known else f"Check your Application ID: {message}"
            self.row_discord.set(C["bad"], detail, "Fix")
        else:
            self.row_discord.set(C["faint"], "Waiting for Discord…")
        colour = {"connected": C["warn"] if message else C["ok"], "error": C["bad"]}.get(state, C["dim"])
        text = html.escape(self.row_discord.detail.text()).replace("\n", "<br>")
        self.discord_label.setText(f"<span style='color:{colour}'>{text}</span>")

    def _refresh_clone_hero_row(self) -> None:
        engine = self.engine
        if engine.data_dir:
            running = engine.proc is not None
            self.row_ch.set(C["ok"] if running else C["faint"],
                            f"{'Running' if running else 'Not running'}  ·  {engine.data_dir}", "Change…")
            self.ch_dir_label.setText(engine.data_dir)
        else:
            not_found = "Start Clone Hero to detect its folder automatically, or choose it manually."
            self.row_ch.set(C["warn"], not_found, "Choose…")
            self.ch_dir_label.setText(not_found)
        self.btn_detect.setVisible(bool(self.cfg.get("ch_data_dir")))

    def _refresh_export_row(self) -> None:
        engine = self.engine
        export = engine.export
        can_edit = engine.can_edit_ch_settings()
        running = engine.proc is not None           # Clone Hero would undo an edit made while it runs
        if not export.found:
            waiting = "Waiting for Clone Hero's folder."
            self.row_export.set(C["faint"], waiting)
            self.export_label.setText(waiting)
        elif export.enabled:
            kind = ("enhanced" if export.fmt == chdata.ENHANCED_EXPORT_FORMAT
                    else "default" if export.fmt == chdata.DEFAULT_EXPORT_FORMAT else "custom")
            self.row_export.set(C["ok"], "On.")
            custom = f": <code>{html.escape(export.fmt)}</code>" if kind == "custom" else "."
            self.export_label.setText(f"On ({kind} format){custom}")
        else:
            consequence = "Songs can't be detected."
            turn_on_tip = "Close Clone Hero first, or turn it on in its Streamer Settings" if running else ""
            self.row_export.set(C["bad"], f"Off. {consequence}", "Turn On", turn_on_tip, can_edit)
            self.export_label.setText(f"<b>Off.</b> {consequence}")
        editable = can_edit and export.found
        self.btn_export_on.setEnabled(editable and not export.enabled)
        self.btn_enhanced.setEnabled(editable and export.fmt != chdata.ENHANCED_EXPORT_FORMAT)
        self.btn_default_fmt.setEnabled(editable and export.fmt != chdata.DEFAULT_EXPORT_FORMAT)
        for button in (self.btn_export_on, self.btn_enhanced, self.btn_default_fmt):
            button.setToolTip("Close Clone Hero first" if running else "")
        self._refresh_enhanced_row(export, can_edit, running)

    def _refresh_enhanced_row(self, export: chdata.ExportSettings, can_edit: bool, running: bool) -> None:
        """Whether Clone Hero's export carries album, year and length itself.
        Without them the app relies on finding the song in the song library."""
        if not export.found:
            self.row_enhanced.set(C["faint"], "Waiting for Clone Hero's folder.")
        elif not export.enabled:
            self.row_enhanced.set(C["faint"], "Export Current Song is off.")
        elif export.fmt == chdata.ENHANCED_EXPORT_FORMAT:
            self.row_enhanced.set(C["ok"], "On.")
        elif all(token in export.fmt for token in ("%b", "%y", "%l")):
            self.row_enhanced.set(C["ok"], "Custom format with album, year and length.")
        else:
            self.row_enhanced.set(C["warn"], "Off. Album, year and length can be missing.", "Turn On",
                                  "Close Clone Hero first" if running else "", can_edit)

    def _refresh_data_rows(self) -> None:
        engine = self.engine
        if engine.index:
            self.row_cache.set(C["ok"], f"{_count(engine.index.count)}.")
        else:
            self.row_cache.set(C["faint"], "Not loaded yet.")
        if engine.book:
            self.row_scores.set(C["ok"], f"{_count(len(engine.book.scores))}.")
            self.row_scores.detail.setToolTip(engine.scores_path)
        else:
            self.row_scores.set(C["faint"], "None found yet.")

    def _refresh_sharing_row(self) -> None:
        engine = self.engine
        state = engine.view_state()
        paused = bool(self.cfg.get("paused"))
        if self.pause_box.isChecked() != paused:        # paused from the tray or the Status page
            self.pause_box.blockSignals(True)
            self.pause_box.setChecked(paused)
            self.pause_box.blockSignals(False)
        if engine.test is not None:
            self.row_now.set(C["accent"], f"Demo Mode: {engine.test.label(time.time())}.", "Stop Demo")
        elif paused:
            self.row_now.set(C["warn"], "Sharing is paused.", "Resume")
        elif state.phase == "song" and state.song:
            self.row_now.set(self._live(C["ok"]), f"Playing {state.song.song} by {state.song.artist}.", "Pause")
        elif state.phase == "results" and state.result:
            self.row_now.set(self._live(C["ok"]), f"Results for {state.result.song}.", "Pause")
        elif state.phase == "menu" and not self.cfg.get("menu.enabled", True):
            self.row_now.set(C["faint"], "Menus aren't shared.", "Pause")
        elif state.phase == "menu":
            self.row_now.set(self._live(C["accent"]), "In menus.", "Pause")
        else:
            self.row_now.set(C["faint"], "Clone Hero isn't running.", "Pause")

    def _live(self, colour: str) -> str:
        """`colour` while Discord is connected; the "off" colour otherwise,
        since nothing reaches Discord then (the Discord row says why)."""
        return colour if self.engine.discord.get("state") == "connected" else C["faint"]

    # ---------------------------------------------------------------- actions
    def _toggle_pause(self) -> None:
        if self.engine.test is not None:       # the button reads "Stop Demo" meanwhile
            self.engine.stop_test()
            return
        self.engine.set_paused(not self.cfg.get("paused"))

    def _enable_export(self) -> None:
        self._apply_export(None)

    def _apply_export(self, fmt: str | None) -> None:
        """Turn Export Current Song on, with `fmt` as its format (None keeps
        the format). A format someone wrote themselves is only replaced after
        asking: another tool may be reading currentsong.txt in that shape."""
        export = self.engine.export
        own_format = export.found and export.fmt not in (chdata.DEFAULT_EXPORT_FORMAT,
                                                        chdata.ENHANCED_EXPORT_FORMAT)
        if fmt is not None and own_format and fmt != export.fmt:
            answer = QMessageBox.question(
                self, APP_NAME,
                f"Clone Hero has a custom export format:\n\n{export.fmt}\n\n"
                "Replace it? Other tools that read currentsong.txt may depend on it.",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if answer != QMessageBox.Yes:
                return
        error = self.engine.apply_ch_export(fmt)
        if error:
            QMessageBox.warning(self, APP_NAME, error)

    def _choose_ch_folder(self) -> None:
        start = self.engine.data_dir or os.path.expanduser("~")
        folder = QFileDialog.getExistingDirectory(self, "Choose Clone Hero's Folder", start)
        if not folder:
            return
        folder = os.path.normpath(folder)       # the dialog answers with "/" on every platform
        for candidate in (os.path.join(folder, "PlayerData"), folder, os.path.join(folder, "Clone Hero")):
            if os.path.isfile(os.path.join(candidate, "settings.ini")):
                self._set("ch_data_dir", candidate)
                return
        QMessageBox.information(self, APP_NAME, "That folder has no settings.ini.\n\n"
                                                "Start Clone Hero once and its folder is found automatically.")

    def _save_badges(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Save Badges To…", os.path.expanduser("~/Desktop"))
        if not folder:
            return
        target = os.path.join(os.path.normpath(folder), f"{APP_NAME} Badges")
        try:
            saved = icons.save_badges(target)
        except OSError:
            saved = []
        if len(saved) < len(icons.ASSET_KEYS):
            QMessageBox.warning(self, APP_NAME, f"Couldn't save the badges to:\n{target}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(target))
        QMessageBox.information(self, APP_NAME, f"Saved {len(saved)} images to:\n{target}")

    def _toggle_autostart(self, on: bool) -> None:
        error = autostart.set_enabled(on)
        if error:
            QMessageBox.warning(self, APP_NAME, error)
            self.autostart.blockSignals(True)
            self.autostart.setChecked(autostart.is_enabled())
            self.autostart.blockSignals(False)

    # ---------------------------------------------------------------- window
    def closeEvent(self, event) -> None:
        for timer, apply in self._typing:       # text still waiting for a pause in typing
            if timer.isActive():
                apply()
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._save()
        if QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()                      # closing keeps the app running in the tray
            self.hide()
        else:
            # No tray (e.g. GNOME without the AppIndicator extension): the
            # window is the whole app, so closing it quits.
            event.accept()
            QApplication.quit()
