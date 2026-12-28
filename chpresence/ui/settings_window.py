"""The settings window (tray icon -> right-click -> Settings).

Changes apply immediately: every edit updates the JSON settings (debounced
save), re-pushes the presence to Discord, and redraws the preview.

Layout: a navigation column, the pages (one method each, below), and a preview
pane that shows the live card plus a sample of each phase.
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import time

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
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
    presence,
    presets,
    samples,
)
from ..config import state_dir
from ..templates import problems, render
from .licenses_dialog import LicensesDialog
from .preview import ImageCache, PreviewCard
from .theme import C
from .widgets import (
    FieldButton,
    NoWheelComboBox,
    NoWheelSpinBox,
    OptionCard,
    StatusRow,
    dark_title_bar,
    fill_modifiers,
    hint,
    link,
    section,
)

DEV_PORTAL = "https://discord.com/developers/applications"
MODIFIER_TIP = "One of Clone Hero's song modifiers for this instrument"

# (label, phase) for the Card page's text tabs and the preview captions.
PHASES = (("In a Song", "song"), ("Results Screen", "results"), ("Browsing", "menu"))


def _steps(items: list[str]) -> QLabel:
    """A numbered how-to list (rich text)."""
    label = QLabel("<ol style='margin-left:-20px; line-height:155%'>"
                   + "".join(f"<li>{item}</li>" for item in items) + "</ol>")
    label.setWordWrap(True)
    label.setOpenExternalLinks(True)
    label.setTextFormat(Qt.RichText)
    return label


def _form() -> QFormLayout:
    form = QFormLayout()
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


def _count(n: int, noun: str = "song") -> str:
    return f"{n:,} {noun}{'' if n == 1 else 's'}"


class SettingsWindow(QWidget):
    def __init__(self, engine, parent=None):
        super().__init__(parent)
        self.engine = engine
        self.cfg = engine.cfg
        self.setObjectName("Root")
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.app_icon())
        self.resize(1280, 820)
        self.setMinimumSize(1080, 620)
        self._building = True           # suppresses saves while widgets are created
        self._preset_rows: dict[str, tuple[QComboBox, QLineEdit, QLabel, QLabel]] = {}

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self._save)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._nav_column())
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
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
        dark_title_bar(self)

    # ---------------------------------------------------------------- shell
    def _nav_column(self) -> QWidget:
        column = QWidget()
        column.setObjectName("NavColumn")
        column.setAttribute(Qt.WA_StyledBackground, True)
        column.setFixedWidth(200)
        lay = QVBoxLayout(column)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        brand = QLabel(APP_NAME)
        brand.setObjectName("Brand")
        tagline = QLabel(APP_TAGLINE.replace(" for ", "\nfor "))
        tagline.setObjectName("BrandSub")
        self.nav = QListWidget()
        self.nav.setObjectName("Nav")
        version = QLabel(f"Version {__version__}")
        version.setObjectName("NavFooter")
        lay.addWidget(brand)
        lay.addWidget(tagline)
        lay.addWidget(self.nav, 1)
        lay.addWidget(version)
        return column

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

    def show_phase(self, phase: str) -> None:
        """Select a text tab on the Card page: "song", "results" or "menu"."""
        index = [key for _label, key in PHASES].index(phase)
        self.phase_group.button(index).setChecked(True)
        self.phase_stack.setCurrentIndex(index)

    def _page(self, title: str, subtitle: str = "") -> tuple[QWidget, QVBoxLayout]:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(32, 24, 32, 32)
        lay.setSpacing(10)
        heading = QLabel(title)
        heading.setObjectName("PageTitle")
        lay.addWidget(heading)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setObjectName("PageSub")
            sub.setWordWrap(True)
            lay.addWidget(sub)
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
        self.refresh_preview()

    def _save(self) -> None:
        try:
            self.cfg.save()
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"Couldn't save your settings.\n\n{exc}")

    def _line(self, key: str, placeholder: str = "") -> QLineEdit:
        edit = QLineEdit(str(self.cfg.get(key, "") or ""))
        edit.setPlaceholderText(placeholder)
        edit.textChanged.connect(lambda value, k=key: self._set(k, value))
        return edit

    def _check(self, key: str, text: str) -> QCheckBox:
        box = QCheckBox(text)
        box.setChecked(bool(self.cfg.get(key)))
        box.toggled.connect(lambda on, k=key: self._set(k, bool(on)))
        return box

    def _combo(self, key: str, items: list[tuple[str, str]], min_chars: int = 12) -> QComboBox:
        combo = NoWheelComboBox()
        # Let long item labels elide instead of forcing the page wider.
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(min_chars)
        for label, value in items:
            combo.addItem(label, value)
        combo.setCurrentIndex(max(0, combo.findData(self.cfg.get(key))))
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
        page, lay = self._page("Status", f"While {APP_NAME} is running, your Clone Hero activity "
                                         "is shared to Discord.")
        self.row_discord = StatusRow("Discord")
        self.row_discord.button.clicked.connect(lambda: self.show_page("Discord"))
        self.row_ch = StatusRow("Clone Hero")
        self.row_ch.button.clicked.connect(self._choose_ch_folder)
        self.row_export = StatusRow("Export Current Song")
        self.row_export.button.clicked.connect(self._enable_export)
        self.row_cache = StatusRow("Song Details")
        self.row_scores = StatusRow("Saved Scores")
        self.row_now = StatusRow("Now Sharing")
        self.row_now.button.clicked.connect(self._toggle_pause)
        lay.addWidget(self._test_card())
        lay.addSpacing(6)
        for row in (self.row_discord, self.row_ch, self.row_export, self.row_cache, self.row_scores,
                    self.row_now):
            lay.addWidget(row)
        lay.addSpacing(4)
        lay.addWidget(hint("Clone Hero reports your instrument, difficulty, modifiers and score only when "
                           "a song ends. Until then, the card shows your last part."))
        lay.addStretch(1)
        return page

    def _test_card(self) -> QWidget:
        """Test Mode: run a built-in song through the real pipeline, no Clone Hero needed."""
        box = QFrame()
        box.setObjectName("Card")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(10)
        title = QLabel("Test Mode")
        title.setObjectName("CardTitle")
        lay.addWidget(title)
        lay.addWidget(hint("Plays a built-in song through your card on Discord: browsing, the song, then a "
                           "100% result. Clone Hero isn't needed, and it stops by itself."))

        saved = self.cfg.get("test") or {}
        self.test_song = NoWheelComboBox()
        self.test_song.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.test_song.setMinimumContentsLength(16)
        for song in samples.BUILTIN_SONGS:
            note = "" if song.song in samples.BUILTIN_ART else "  ·  No Album Art"
            length = presence.fmt_length(song.length_ms)
            self.test_song.addItem(f"{song.song} · {song.artist} ({length}){note}", song.song)
        self.test_song.setCurrentIndex(max(0, self.test_song.findData(saved.get("song"))))
        self.test_inst = NoWheelComboBox()
        for instrument in chdata.INSTRUMENT_CHOICES:
            self.test_inst.addItem(chdata.instrument_name(instrument), instrument)
        self.test_inst.setCurrentIndex(max(0, self.test_inst.findData(saved.get("instrument"))))
        self.test_diff = NoWheelComboBox()
        for difficulty in chdata.DIFFICULTIES:
            self.test_diff.addItem(difficulty, difficulty)
        self.test_diff.setCurrentIndex(max(0, self.test_diff.findData(saved.get("difficulty"))))
        self.test_mod = NoWheelComboBox()
        self.test_mod.setToolTip(MODIFIER_TIP)
        fill_modifiers(self.test_mod, self.test_inst.currentData(), saved.get("modifier", ""))
        self.test_len = NoWheelComboBox()
        for key, label, _ms in samples.TEST_LENGTHS:
            self.test_len.addItem(label, key)
        self.test_len.setCurrentIndex(max(0, self.test_len.findData(saved.get("length", "60"))))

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

        self.test_btn = QPushButton("Start Test")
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

        # The modifier list depends on the instrument: refill it first, then save.
        self.test_inst.currentIndexChanged.connect(
            lambda _i: fill_modifiers(self.test_mod, self.test_inst.currentData(), self.test_mod.currentData()))
        for combo in self._test_inputs():
            combo.currentIndexChanged.connect(self._save_test_choices)
        self._test_timer = QTimer(self)
        self._test_timer.setInterval(500)
        self._test_timer.timeout.connect(self._update_test_ui)
        return box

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
        self._update_test_ui()

    def _update_test_ui(self) -> None:
        engine = self.engine
        running = engine.test is not None
        self.test_btn.setText("Stop Test" if running else "Start Test")
        for combo in self._test_inputs():
            combo.setEnabled(not running)
        if not running:
            self.test_status.setText("")
            self._test_timer.stop()
            return
        label = engine.test.label(time.time())
        if engine.discord.get("state") == "connected":
            self.test_status.setText(label)
        else:
            self.test_status.setText(f"{label}  ·  Preview only: Discord isn't connected.")
        self.row_now.detail.setText(f"Test Mode: {label}.")       # ticks along with the run
        if not self._test_timer.isActive():
            self._test_timer.start()

    # ---------------------------------------------------------------- Card
    def _card_page(self) -> QWidget:
        page, lay = self._page("Card", "Choose how your activity looks on Discord.")

        lay.addWidget(section("Activity Type"))
        lay.addWidget(hint("Discord draws song progress differently for each type."))
        lay.addLayout(self._activity_type_cards())

        lay.addWidget(section("Style"))
        lay.addLayout(self._style_form())
        lay.addWidget(hint("Live fields such as {time} and {progress} are re-sent on this interval. "
                           "Discord's own timer and progress bar always run smoothly."))

        lay.addWidget(section("Text"))
        lay.addWidget(hint("Each moment in Clone Hero has its own card. Pick one to edit its lines."))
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
        lay.addWidget(hint("Up to two link buttons under your card. Discord shows them to other people only."))
        lay.addLayout(self._link_buttons_grid())
        lay.addStretch(1)
        return page

    def _activity_type_cards(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        self.type_cards = {
            "playing": OptionCard("Playing Clone Hero", "playing",
                                  pros=["Reads as <b>Playing</b> Clone Hero",
                                        "A timer counts down the song"],
                                  cons=["No progress bar. Add {time} or {progress} to a line instead"]),
            "listening": OptionCard("Listening to Clone Hero", "listening",
                                    pros=["A progress bar with the song's times"],
                                    cons=["Reads as <b>Listening to</b> Clone Hero"]),
        }
        group = QButtonGroup(self)
        current = self.cfg.get("activity_type", "playing")
        for kind, card in self.type_cards.items():
            group.addButton(card.radio)
            card.radio.setChecked(current == kind)
            card.set_selected(current == kind)
            card.radio.toggled.connect(lambda on, k=kind: on and self._set_activity_type(k))
            row.addWidget(card, 1)
        return row

    def _style_form(self) -> QFormLayout:
        form = _form()
        self.status_combo = self._combo("status_display", [("", "name"), ("", "details"), ("", "state")])
        self._relabel_status_combo()
        form.addRow("Status Line", self.status_combo)
        large = self._combo("large_image", [
            ("Album Art (Found Online)", "album"),
            ("Source Icon (Game or Pack)", "source"),
            ("Clone Hero Icon", "clonehero"),
            ("Custom Image", "custom"),
            ("None", "none"),
        ])
        form.addRow("Big Image", large)
        custom_url = self._line("custom_image_url", "https://… (a public PNG, JPG or GIF)")
        form.addRow("Image URL", custom_url)
        form.addRow("Small Image", self._combo("small_image", [
            ("Instrument Badge (Needs the Icon Pack)", "instrument"),
            ("Source Icon (Game or Pack)", "source"),
            ("None", "none"),
        ]))
        form.addRow("", self._check("show_progress", "Show Song Progress"))
        form.addRow("Live Refresh", self._spin("live_refresh_seconds", 5, 120, " seconds"))

        def sync_custom_url() -> None:      # the URL only matters for "Custom Image"
            form.setRowVisible(custom_url, large.currentData() == "custom")
        large.currentIndexChanged.connect(lambda _i: sync_custom_url())
        sync_custom_url()
        return form

    def _phase_form(self, phase: str) -> QWidget:
        box = QFrame()
        box.setObjectName("Card")
        form = QFormLayout(box)
        form.setContentsMargins(18, 16, 18, 16)
        form.setLabelAlignment(Qt.AlignRight | Qt.AlignVCenter)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(12)
        if phase == "results":
            form.addRow("", self._check("results.enabled", "Show Results After a Song"))
            form.addRow("Keep Results", self._spin("results.seconds", 5, 600, " seconds"))
        if phase == "menu":
            form.addRow("", self._check("menu.enabled", "Show Activity While Browsing"))
            form.addRow("", self._check("menu.show_elapsed", "Show Session Timer"))
            form.addRow("", self._check("menu.show_logo", "Show Clone Hero Icon"))
        self._preset_row(form, "Top Line", f"{phase}.details")
        self._preset_row(form, "Second Line", f"{phase}.state")
        if phase in ("song", "menu"):
            self._preset_row(form, "Big Image Hover", f"{phase}.large_text")
        if phase in ("song", "results"):
            self._preset_row(form, "Small Image Hover", f"{phase}.small_text")
        return box

    def _preset_row(self, form: QFormLayout, label: str, key: str) -> None:
        """One line of the card: nine ready-made choices plus "Custom…", which
        reveals the template editor (pre-filled, so a preset can be tweaked)."""
        choices = presets.PRESETS[key]
        current = self.cfg.get(key, "") or ""
        combo = NoWheelComboBox()
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(18)
        for text, template in choices:
            combo.addItem(text, template)
        combo.addItem(presets.CUSTOM, None)

        edit = QLineEdit(current)
        edit.setPlaceholderText("Text and {fields}. [Optional parts] hide when empty")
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
            self._update_examples()

        def on_text(text: str) -> None:
            self._set(key, text)
            self._update_examples()

        combo.currentIndexChanged.connect(on_choice)
        edit.textChanged.connect(on_text)
        self._preset_rows[key] = (combo, edit, example, warning)
        form.addRow(label, box)

    def preset_combo(self, key: str) -> QComboBox:
        """The dropdown for a card line, e.g. "song.state"."""
        return self._preset_rows[key][0]

    def _update_examples(self) -> None:
        """The "Shows: …" line under each card line, rendered with the sample song."""
        if not self._preset_rows:
            return
        now = time.time()
        settings = dict(self.cfg.data, paused=False)
        library = self.engine.index.count if self.engine.index else 0
        contexts = {}
        for _label, phase in PHASES:
            state, extras = samples.sample(phase, now, library=library, song=self._sample_song(),
                                           part=self._sample_part())
            contexts[phase] = presence.build_context(settings, state, extras, now)
        for key, (_combo, _edit, example, warning) in self._preset_rows.items():
            template = self.cfg.get(key, "") or ""
            text = render(template, contexts[key.split(".")[0]])
            is_hover = key.endswith(("large_text", "small_text"))
            if text:
                example.setText(("Hover shows: " if is_hover else "Shows: ") + text)
            else:
                example.setText("Shows nothing, so this line is left out.")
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
            url.setPlaceholderText("https://… ({fields} allowed)")
            enabled.toggled.connect(lambda on, i=n: self._set_link_button(i, "enabled", bool(on)))
            label.textChanged.connect(lambda text, i=n: self._set_link_button(i, "label", text))
            url.textChanged.connect(lambda text, i=n: self._set_link_button(i, "url", text))
            grid.addWidget(enabled, n, 0)
            grid.addWidget(label, n, 1)
            grid.addWidget(url, n, 2)
            grid.addWidget(FieldButton(url), n, 3)
        grid.setColumnStretch(2, 1)
        return grid

    def _set_activity_type(self, kind: str) -> None:
        self._set("activity_type", kind)
        self._relabel_status_combo()

    def _relabel_status_combo(self) -> None:
        verb = "Listening to" if self.cfg.get("activity_type") == "listening" else "Playing"
        labels = (f"App Name: \u201c{verb} Clone Hero\u201d",
                  f"Top Line: \u201c{verb} <song>\u201d",
                  f"Second Line: \u201c{verb} <artist>\u201d")
        for index, text in enumerate(labels):
            self.status_combo.setItemText(index, text)

    def _set_link_button(self, n: int, field: str, value) -> None:
        buttons = copy.deepcopy(self.cfg.get("buttons") or [{}, {}])
        while len(buttons) < 2:
            buttons.append({"enabled": False, "label": "", "url": ""})
        buttons[n][field] = value
        self._set("buttons", buttons)

    # ---------------------------------------------------------------- Clone Hero
    def _clone_hero_page(self) -> QWidget:
        page, lay = self._page("Clone Hero", "Where Clone Hero keeps its files, and what the card shows "
                                             "between results.")

        lay.addWidget(section("Data Folder"))
        self.ch_dir_label = QLabel()
        self.ch_dir_label.setObjectName("Dim")
        self.ch_dir_label.setWordWrap(True)
        self.ch_dir_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        choose = QPushButton("Choose…")
        choose.clicked.connect(self._choose_ch_folder)
        detect = QPushButton("Auto-Detect")
        detect.clicked.connect(lambda: self._set_ch_dir(""))
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.ch_dir_label, 1)
        row.addWidget(choose)
        row.addWidget(detect)
        lay.addLayout(row)
        lay.addWidget(hint("The folder with Clone Hero's settings.ini. It's found automatically while "
                           "Clone Hero is running."))

        lay.addWidget(section("Export Current Song"))
        self.export_label = QLabel()
        self.export_label.setWordWrap(True)
        lay.addWidget(self.export_label)
        self.btn_export_on = QPushButton("Turn On")
        self.btn_export_on.setObjectName("Primary")
        self.btn_export_on.clicked.connect(self._enable_export)
        self.btn_enhanced = QPushButton("Use Enhanced Format")
        self.btn_enhanced.clicked.connect(lambda: self._set_format(chdata.ENHANCED_EXPORT_FORMAT))
        self.btn_default_fmt = QPushButton("Restore Default Format")
        self.btn_default_fmt.clicked.connect(lambda: self._set_format(chdata.DEFAULT_EXPORT_FORMAT))
        lay.addLayout(_button_row(self.btn_export_on, self.btn_enhanced, self.btn_default_fmt))
        lay.addWidget(hint("Clone Hero writes the current song to currentsong.txt only while this is on. "
                           "The enhanced format adds album, year and length. These buttons edit "
                           "settings.ini, so close Clone Hero first."))

        lay.addWidget(section("Instrument and Difficulty"))
        lay.addWidget(hint("Clone Hero reports your part only when a song ends. Until then, show:"))
        lay.addLayout(self._part_source_rows())

        lay.addWidget(section("Local Multiplayer"))
        form = _form()
        form.addRow("Your Profile", self._line("profile_name", "First Local Player"))
        lay.addLayout(form)
        lay.addWidget(hint("Whose results to show when several people play."))
        lay.addStretch(1)
        return page

    def _part_source_rows(self) -> QVBoxLayout:
        rows = QVBoxLayout()
        rows.setSpacing(10)
        last = QRadioButton("The Part I Played Last")
        fixed = QRadioButton("Always:")
        hide = QRadioButton("Nothing")
        self.part_group = QButtonGroup(self)
        for index, (radio, value) in enumerate(((last, "last"), (fixed, "fixed"), (hide, "hide"))):
            self.part_group.addButton(radio, index)
            radio.setChecked(self.cfg.get("part_source") == value)
            radio.toggled.connect(lambda on, v=value: on and self._set("part_source", v))

        instruments = [(chdata.instrument_name(i), i) for i in chdata.INSTRUMENT_CHOICES]
        # Three dropdowns share the row: size each to its longest choice.
        instrument = self._combo("fixed_instrument", instruments, min_chars=9)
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
        page, lay = self._page("Discord", "Rich Presence needs a free Discord application. Its name is "
                                          "what your profile shows.")
        form = _form()
        self.client_id = self._line("discord_client_id", "e.g. 1234567890123456789")
        form.addRow("Application ID", self.client_id)
        lay.addLayout(form)
        self.discord_label = QLabel()
        self.discord_label.setObjectName("Dim")
        self.discord_label.setWordWrap(True)
        lay.addWidget(self.discord_label)

        lay.addWidget(section("1. Create Your Discord Application"))
        lay.addWidget(_steps([
            f"Open the {link(DEV_PORTAL, 'Discord Developer Portal')} and log in.",
            "Click <b>New Application</b>, name it <b>Clone Hero</b>, and click <b>Create</b>. "
            "The name is what your profile shows.",
            "On <b>General Information</b>, copy the <b>Application ID</b> and paste it above.",
            "In the Discord desktop app, make sure <b>User Settings → Activity Privacy → "
            "Share my activity</b> is on.",
        ]))
        portal = QPushButton("Open Developer Portal")
        portal.setObjectName("Primary")
        portal.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DEV_PORTAL)))
        lay.addLayout(_button_row(portal))

        lay.addWidget(section("2. Instrument Badges (Optional)"))
        lay.addWidget(hint("The small image on your card comes from pictures stored in your Discord "
                           "application."))
        lay.addWidget(_steps([
            "Click <b>Save Icon Pack…</b> below and choose a folder.",
            "In the Developer Portal, open your application and go to <b>Rich Presence → Art Assets</b>.",
            "Click <b>Add Image(s)</b>, select all ten PNGs, and keep their names as they are.",
            "Click <b>Save Changes</b>. New images can take up to 15 minutes to appear.",
        ]))
        pack = QPushButton("Save Icon Pack…")
        pack.clicked.connect(self._save_icon_pack)
        lay.addLayout(_button_row(pack))
        lay.addWidget(self._check("use_art_assets", "Show Instrument Badges"))

        lay.addWidget(section("3. Album Art From Your Song Folders (Experimental)"))
        lay.addWidget(hint("Discord can only show images from the web. CH Presence can post a song's "
                           "album.png to a private channel you own and show it from there, one image per "
                           "new song. Other songs use the online lookup."))
        lay.addWidget(_steps([
            "In a server you own, open a text channel's settings and go to <b>Integrations → Webhooks → "
            "New Webhook</b>.",
            "Click <b>Copy Webhook URL</b> and paste it below.",
            "Tick <b>Use Album Art From Song Folders</b>, then press <b>Send Test Image</b>.",
        ]))
        self.webhook = QLineEdit((self.cfg.get("local_art") or {}).get("webhook_url", ""))
        self.webhook.setPlaceholderText("https://discord.com/api/webhooks/…")
        self.webhook.setEchoMode(QLineEdit.Password)            # it's a secret
        self.webhook.textChanged.connect(self._on_webhook_edited)
        reveal = QCheckBox("Show")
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
        test_row.addWidget(self._check("local_art.enabled", "Use Album Art From Song Folders"))
        test_row.addStretch(1)
        test_row.addWidget(self.webhook_test)
        lay.addLayout(test_row)
        self.webhook_status = hint("")
        lay.addWidget(self.webhook_status)
        lay.addWidget(hint("Keep the webhook URL private: anyone who has it can post in that channel."))
        self.engine.webhookTested.connect(self._on_webhook_tested)
        self._update_webhook_ui()
        lay.addStretch(1)
        return page

    def _on_webhook_edited(self, text: str) -> None:
        self._set("local_art.webhook_url", text.strip())
        self._update_webhook_ui()

    def _update_webhook_ui(self) -> None:
        url = self.webhook.text().strip()
        valid = localart.valid_webhook(url)
        self.webhook_test.setEnabled(valid)
        if url and not valid:
            self.webhook_status.setText("That doesn't look like a Discord webhook URL.")
        elif not url:
            self.webhook_status.setText("")

    def _test_webhook(self) -> None:
        path = os.path.join(tempfile.gettempdir(), "chpresence-webhook-test.png")
        icons.placeholder_art(512).save(path, "PNG")
        self.webhook_test.setEnabled(False)
        self.webhook_status.setText("Sending…")
        self.engine.test_webhook(self.webhook.text().strip(), path)

    def _on_webhook_tested(self, url: str) -> None:
        self.webhook_test.setEnabled(localart.valid_webhook(self.webhook.text().strip()))
        if url:
            self.webhook_status.setText(f"<span style='color:{C['ok']}'>Test image posted.</span> "
                                        "Check the channel to see it.")
        else:
            self.webhook_status.setText(f"<span style='color:{C['bad']}'>The test image couldn't be "
                                        "posted.</span> Check the URL and your internet connection.")

    # ---------------------------------------------------------------- General
    def _general_page(self) -> QWidget:
        page, lay = self._page("General", "Startup and files.")

        lay.addWidget(section("Startup"))
        self.autostart = QCheckBox("Start With Windows" if sys.platform == "win32" else "Open at Login")
        self.autostart.setEnabled(autostart.supported())
        self.autostart.setChecked(autostart.is_enabled())
        self.autostart.toggled.connect(self._toggle_autostart)
        open_window = QCheckBox("Open Settings on Launch")
        open_window.setChecked(not self.cfg.get("start_hidden", True))
        open_window.toggled.connect(lambda on: self._set("start_hidden", not on))
        lay.addWidget(self.autostart)
        lay.addWidget(open_window)
        lay.addWidget(self._check("paused", "Pause Sharing"))

        lay.addWidget(section("Files"))
        folder = QPushButton("Open Settings Folder")
        folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(state_dir())))
        log_file = QPushButton("Open Log")
        log_file.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl.fromLocalFile(os.path.join(state_dir(), "CHPresence.log"))))
        lay.addLayout(_button_row(folder, log_file))
        lay.addWidget(hint(f"Settings are saved to {self.cfg.path}"))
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
        third_party.clicked.connect(lambda: LicensesDialog(self).exec())
        lay.addLayout(_button_row(repo, third_party))

        lay.addWidget(section("License"))
        lay.addWidget(hint(f"{APP_NAME} is free, open-source software released under the MIT License."))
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

        lay.addWidget(section("Privacy"))
        lay.addWidget(hint(f"{APP_NAME} only reads Clone Hero's files. The one exception is settings.ini, and "
                           "only when you press a button on the Clone Hero page. Album art lookups send "
                           "just the artist and song title to iTunes and Deezer."))

        lay.addWidget(section("Trademarks"))
        lay.addWidget(hint("Not affiliated with or endorsed by Clone Hero or Discord. Both names are "
                           "trademarks of their respective owners."))
        lay.addStretch(1)
        return page

    # ---------------------------------------------------------------- preview
    def _preview_pane(self) -> QWidget:
        """All four cards stacked: the live one, plus a sample of each phase."""
        pane = QWidget()
        pane.setObjectName("PreviewPane")
        pane.setAttribute(Qt.WA_StyledBackground, True)
        pane.setFixedWidth(446)
        outer = QVBoxLayout(pane)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(18, 24, 18, 18)
        lay.setSpacing(6)
        heading = QLabel("Preview")
        heading.setObjectName("PageTitle")
        lay.addWidget(heading)
        lay.addWidget(hint("Samples use your Test Mode song. Hover an image for its text."))
        self.images = ImageCache(self)
        self.cards: dict[str, PreviewCard] = {}
        for caption, key in (("Live on Discord", "live"), *PHASES):
            lay.addSpacing(4)
            lay.addWidget(section(caption))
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
        live = self.cards["live"]
        live.empty_text = self._live_empty_text()
        live.set_activity(engine.activity)
        now = time.time()
        song = self._sample_song()
        art = ""
        if self.cfg.get("large_image") == "album":
            art = engine.lookup_art(song.artist, song.song, song.album) or ""
        settings = dict(self.cfg.data, paused=False)
        library = engine.index.count if engine.index else 0
        source_icon = engine.sources.icon_url("ch") or presence.CH_ICON_URL
        for _label, phase in PHASES:
            state, extras = samples.sample(phase, now, art_url=art, library=library,
                                           source_icon_url=source_icon, song=song, part=self._sample_part())
            card = self.cards[phase]
            card.empty_text = ("Browsing isn't shared (turned off on the Card page)." if phase == "menu"
                               else "Nothing would be shown.")
            card.set_activity(presence.build_activity(settings, state, extras, now))
            card.updateGeometry()
        live.updateGeometry()
        self._update_examples()

    def _sample_song(self) -> chdata.SongInfo:
        """The previews and "Shows:" examples use the song picked for Test Mode."""
        return samples.builtin_song(self.cfg.get("test.song") or "")

    def _sample_part(self) -> tuple[str, str, list[str]]:
        """...and Test Mode's part, so a guitarist's previews show guitar."""
        instrument = self.cfg.get("test.instrument") or "ProDrums"
        modifier = self.cfg.get("test.modifier") or ""
        return (instrument, self.cfg.get("test.difficulty") or "Expert",
                [modifier] if modifier in chdata.modifier_choices(instrument) else [])

    def _live_empty_text(self) -> str:
        if self.cfg.get("paused"):
            return "Sharing is paused."
        if not self.cfg.get("discord_client_id"):
            return "Add your Application ID on the Discord page to start sharing."
        if self.engine.proc is None:
            return "Clone Hero isn't running, so nothing is shared."
        return "Nothing is shared right now."

    # ---------------------------------------------------------------- status refresh
    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._refresh_status()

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
        self.refresh_preview()      # the live card mirrors Discord; samples pick up fetched art

    def _refresh_discord_row(self) -> None:
        discord = self.engine.discord
        state = discord.get("state")
        message = discord.get("message", "")
        if state == "connected":
            detail = f"Connected as {discord.get('user') or 'you'}."
            self.row_discord.set(C["ok"], f"{detail}\n{message}" if message else detail)
        elif state == "no_client_id":
            self.row_discord.set(C["warn"], "Add your Application ID to get started.", "Set Up")
        elif state == "error":
            self.row_discord.set(C["bad"], f"Discord refused the connection: {message}\n"
                                           "Check your Application ID.", "Fix")
        else:
            self.row_discord.set(C["faint"], "Waiting for the Discord desktop app…")
        self.discord_label.setText(self.row_discord.detail.text())

    def _refresh_clone_hero_row(self) -> None:
        engine = self.engine
        if engine.data_dir:
            running = engine.proc is not None
            self.row_ch.set(C["ok"] if running else C["faint"],
                            f"{'Running' if running else 'Not running'}  ·  {engine.data_dir}", "Change…")
            self.ch_dir_label.setText(engine.data_dir)
        else:
            not_found = "Not found yet. Start Clone Hero once, or choose its folder."
            self.row_ch.set(C["warn"], not_found, "Choose…")
            self.ch_dir_label.setText(not_found)

    def _refresh_export_row(self) -> None:
        engine = self.engine
        export = engine.export
        can_edit = engine.can_edit_ch_settings()
        busy_tip = "" if can_edit else ("Close Clone Hero first, or turn it on in Clone Hero's "
                                        "settings (Streamer section).")
        if not export.found:
            waiting = "Waiting for Clone Hero's folder."
            self.row_export.set(C["faint"], waiting)
            self.export_label.setText(waiting)
        elif export.enabled:
            kind = ("enhanced" if export.fmt == chdata.ENHANCED_EXPORT_FORMAT
                    else "default" if export.fmt == chdata.DEFAULT_EXPORT_FORMAT else "custom")
            self.row_export.set(C["ok"], f"On, using the {kind} format.")
            self.export_label.setText(f"On, using the {kind} format: <code>{export.fmt}</code>")
        else:
            consequence = "Clone Hero can't report what you're playing."
            self.row_export.set(C["bad"], f"Off. {consequence}", "Turn On", busy_tip, can_edit)
            self.export_label.setText(f"<b>Off.</b> {consequence}")
        editable = can_edit and export.found
        self.btn_export_on.setEnabled(editable and not export.enabled)
        self.btn_enhanced.setEnabled(editable and export.fmt != chdata.ENHANCED_EXPORT_FORMAT)
        self.btn_default_fmt.setEnabled(editable and export.fmt != chdata.DEFAULT_EXPORT_FORMAT)
        for button in (self.btn_export_on, self.btn_enhanced, self.btn_default_fmt):
            button.setToolTip(busy_tip)

    def _refresh_data_rows(self) -> None:
        engine = self.engine
        if engine.index:
            self.row_cache.set(C["ok"], f"{_count(engine.index.count)} in Clone Hero's song cache.")
        else:
            self.row_cache.set(C["faint"], "Clone Hero's song cache isn't loaded yet.")
        if engine.book:
            self.row_scores.set(C["ok"], f"Best scores for {_count(len(engine.book.scores))}.")
            self.row_scores.detail.setToolTip(engine.scores_path)
        else:
            self.row_scores.set(C["faint"], "No saved scores found yet.")

    def _refresh_sharing_row(self) -> None:
        engine = self.engine
        state = engine.view_state()
        if engine.test is not None:
            self.row_now.set(C["accent"], f"Test Mode: {engine.test.label(time.time())}.", "Stop Test")
        elif self.cfg.get("paused"):
            self.row_now.set(C["warn"], "Sharing is paused.", "Resume")
        elif state.phase == "song" and state.song:
            self.row_now.set(C["ok"], f"Playing {state.song.song} by {state.song.artist}.", "Pause")
        elif state.phase == "results" and state.result:
            self.row_now.set(C["ok"], f"Results for {state.result.song}.", "Pause")
        elif state.phase == "menu":
            self.row_now.set(C["accent"], "Browsing Clone Hero's menus.", "Pause")
        else:
            self.row_now.set(C["faint"], "Clone Hero isn't running, so nothing is shared.", "Pause")

    # ---------------------------------------------------------------- actions
    def _toggle_pause(self) -> None:
        if self.engine.test is not None:       # the button reads "Stop Test" meanwhile
            self.engine.stop_test()
            return
        self.engine.set_paused(not self.cfg.get("paused"))
        self.refresh_preview()

    def _enable_export(self) -> None:
        self._set_format(None)

    def _set_format(self, fmt: str | None) -> None:
        error = self.engine.apply_ch_export(True, fmt)
        if error:
            QMessageBox.information(self, APP_NAME, error)

    def _choose_ch_folder(self) -> None:
        start = self.engine.data_dir or os.path.expanduser("~")
        folder = QFileDialog.getExistingDirectory(self, "Choose Clone Hero's Folder", start)
        if not folder:
            return
        for candidate in (os.path.join(folder, "PlayerData"), folder, os.path.join(folder, "Clone Hero")):
            if os.path.isfile(os.path.join(candidate, "settings.ini")):
                self._set_ch_dir(candidate)
                return
        QMessageBox.information(self, APP_NAME, "That folder doesn't have Clone Hero's settings.ini.\n\n"
                                                "Pick Clone Hero's install folder or its data folder.")

    def _set_ch_dir(self, path: str) -> None:
        if self.cfg.set("ch_data_dir", path):
            self._changed()

    def _save_icon_pack(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Save the Icon Pack To…",
                                                  os.path.expanduser("~/Desktop"))
        if not folder:
            return
        target = os.path.join(folder, "CH Presence Icon Pack")
        files = icons.save_badges(target)
        QDesktopServices.openUrl(QUrl.fromLocalFile(target))
        QMessageBox.information(self, APP_NAME, f"Saved {len(files)} images to:\n{target}\n\n"
                                "Upload them all under Rich Presence → Art Assets, keeping their names.")

    def _toggle_autostart(self, on: bool) -> None:
        error = autostart.set_enabled(on)
        if error:
            QMessageBox.warning(self, APP_NAME, error)
            self.autostart.blockSignals(True)
            self.autostart.setChecked(autostart.is_enabled())
            self.autostart.blockSignals(False)

    # ---------------------------------------------------------------- window
    def closeEvent(self, event) -> None:
        # Closing the window keeps the app running in the tray. With no tray
        # (e.g. GNOME without the AppIndicator extension) hiding would strand
        # the app invisibly, so minimise instead.
        if self._save_timer.isActive():
            self._save_timer.stop()
            self._save()
        event.ignore()
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.hide()
        else:
            self.showMinimized()
