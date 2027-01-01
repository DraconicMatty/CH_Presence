"""UI tests, part 2: the Card page. Every control, every preset, the preview pane."""
import json
import re

from harness import Stage, check, click, eq, note, pump, section, shot, summary, type_into, wheel
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QFormLayout, QLabel, QLineEdit, QSpinBox, QToolButton, QToolTip

from chpresence import presence, presets, samples, templates
from chpresence.ui.theme import C

st = Stage(start_ch=False)
tray = st.launch()
eng = st.eng


def field(win, label):
    for form in win.findChildren(QFormLayout):
        for row in range(form.rowCount()):
            item = form.itemAt(row, QFormLayout.LabelRole)
            if item and item.widget() and item.widget().text() == label:
                return form.itemAt(row, QFormLayout.FieldRole).widget()
    raise KeyError(label)


def box(win, text):
    return [b for b in win.findChildren(QCheckBox) if b.text() == text][0]


def act(win, phase):
    return win.cards[phase].activity


try:
    win = st.win
    win.show_page("Card")
    pump(1.0)
    cfg = st.cfg

    # ------------------------------------------------------------------
    section("activity type")
    eq(act(win, "song").get("type", 0), 0, "default: Playing")
    demos = {kind: card.preview.activity for kind, card in win.type_cards.items()}
    eq((demos["playing"].get("type", 0), demos["listening"].get("type")), (0, 2),
       "the Activity Type cards draw the sample song as Playing and as Listening")
    eq(demos["playing"], act(win, "song"), "the Playing example is the Playing a Song preview card")
    eq((demos["listening"]["details"], demos["listening"]["assets"]), (demos["playing"]["details"], demos["playing"]["assets"]),
       "the Listening example is the same card in the other style")
    check("end" in demos["listening"]["timestamps"], "with the timestamps Discord draws a progress bar from")
    playing, listening_card = win.type_cards["playing"], win.type_cards["listening"]
    check(playing.y() == listening_card.y() and playing.x() < listening_card.x(), "the two choices sit side by side")
    small, full = playing.preview, win.cards["song"]
    check(0.6 <= small._scale() <= 0.8 and small.width() < full.width(),
          "their cards are reduced copies, smaller than the Preview's", f"{small._scale():.2f} {small.width()} {full.width()}")
    eq(small.height(), round(small._height() * small._scale()), "and exactly as tall as that scale needs")
    points = {kind: [lab.text() for lab in card.findChildren(QLabel)] for kind, card in win.type_cards.items()}
    check("Combined Status / First Line" in points["playing"], "Playing card lists the combined Status / First Line")
    check("Separate Status / First Line" in points["listening"], "Listening card lists the separate Status / First Line")
    listening = win.type_cards["listening"]
    click(listening, QPoint(listening.width() // 2, listening.height() - 20))       # the card body, not the radio
    eq(cfg.get("activity_type"), "listening", "clicking the Listening card selects it")
    eq(act(win, "song").get("type"), 2, "sample card: Listening")
    eq((win.type_cards["playing"].preview.activity.get("type", 0), win.type_cards["listening"].preview.activity["type"]),
       (0, 2), "the two examples keep their own styles whichever is chosen")
    check(listening.property("selected") and not win.type_cards["playing"].property("selected"), "selection highlight moves")
    eq(win.status_lines["song"].text(), "Status Line: Listening to Clone Hero", "status under the sample card")
    eq([win._line_labels[f"song.{line}"].text() for line in ("name", "details", "state", "large_text", "small_text")],
       ["Status Line", "First Line", "Second Line", "Third Line / Big Image Hover", "Small Image Hover"],
       "a Listening card's lines are named for where Discord draws them")
    eq(win._line_labels["menu.large_text"].text(), "Third Line / Big Image Hover", "on every tab")
    eq(win._line_labels["results.large_text"].text(), "Third Line / Big Image Hover",
       "the Results tab names the line it borrows from Playing a Song")
    check(win._preset_rows["song.large_text"][2].text().startswith("Shows: "), "the big image hover's example reads as a line",
          win._preset_rows["song.large_text"][2].text())
    card, a = win.cards["song"], act(win, "song")
    eq([text for text, _font, _colour in card._text_lines(a, playing_style=False)],
       ["Saurian King – Shadow of Intent", "Expert · Pro Drums · 2x Kick", "Elegy (2022)"],
       "a Listening card ends with the big image's hover text, as Discord draws it")
    eq([text for text, _font, _colour in win.cards["menu"]._text_lines(act(win, "menu"), playing_style=False)][-1],
       a_menu_hover := act(win, "menu")["assets"]["large_text"], "on the In Menus card too")
    check(a_menu_hover.startswith("Last Played: "), "which is the Last Played line by default", a_menu_hover)
    eq([text for text, _font, _colour in card._text_lines(a, playing_style=True)],
       ["Clone Hero", "Saurian King – Shadow of Intent", "Expert · Pro Drums · 2x Kick"],
       "a Playing card keeps it as a hover only")
    shot(win, "20_card_listening")
    click(win.type_cards["playing"].radio, QPoint(8, 8))
    eq(cfg.get("activity_type"), "playing", "clicking the Playing radio selects it")
    eq([win._line_labels[f"song.{line}"].text() for line in ("name", "details", "state", "large_text", "small_text")],
       ["Status Line / First Line", "Second Line", "Third Line", "Big Image Hover", "Small Image Hover"],
       "a Playing card's lines: the Status Line is its first")
    check(win._preset_rows["song.large_text"][2].text().startswith("Hover shows: "), "and its big image text is a hover again")
    eq(win._line_labels["results.large_text"].text(), "Big Image Hover", "the Results tab's borrowed line follows")
    points = {kind: [lab.text() for lab in card.findChildren(QLabel)] for kind, card in win.type_cards.items()}
    check({"Song Timer", "No Progress Bar"} <= set(points["playing"]) and "Progress Bar" in points["listening"],
          "the pros and cons are in Title Case", str(points))

    # ------------------------------------------------------------------
    section("status line")
    status = win.preset_combo("song.name")
    eq(status.count(), 10, "nine choices and Custom…, like the other lines")
    eq(status.itemText(0), "Clone Hero", "the default is the game's name")
    eq(act(win, "song").get("name"), "Clone Hero", "and it is sent, not left to the application's name")
    eq(win.status_lines["song"].text(), "Status Line: Playing Clone Hero", "sample status text")
    eq(win._preset_rows["song.name"][2].text(), "Shows: Clone Hero", "and its example says so")
    status.setCurrentIndex(1)
    pump(0.1)
    eq(act(win, "song").get("name"), "Saurian King – Shadow of Intent", "Song – Artist: sent as the activity's name")
    check("status_display_type" not in act(win, "song"), "the old status choice isn't sent")
    eq(win.status_lines["song"].text(), "Status Line: Playing Saurian King – Shadow of Intent", "sample status follows")
    eq(win.cards["song"]._text_lines(act(win, "song"), playing_style=True)[0][0], "Saurian King – Shadow of Intent",
       "and it is the Playing card's first line")
    eq(win.status_lines["results"].text(), "Status Line: Playing Clone Hero", "each tab has its own: results unchanged")
    status.setCurrentIndex(status.count() - 1)                      # Custom…
    type_into(win._preset_rows["song.name"][1], "{artist} Live")
    eq(act(win, "song").get("name"), "Shadow of Intent Live", "typed text works like any other line")
    win.preset_combo("menu.name").setCurrentIndex(1)
    pump(0.1)
    eq(win.status_lines["menu"].text(), "Status Line: Playing Clone Hero: In Menus", "In Menus has its own status line")
    status.setCurrentIndex(status.count() - 1)                      # Custom…, cleared
    type_into(win._preset_rows["song.name"][1], "")
    eq(act(win, "song").get("name"), "Clone Hero", "an emptied Status Line still sends the game's name")
    eq(win._preset_rows["song.name"][2].text(), "Shows: Clone Hero", "and says so")
    win.preset_combo("menu.name").setCurrentIndex(0)
    status.setCurrentIndex(0)
    pump(0.1)
    eq(act(win, "song").get("name"), "Clone Hero", "back to the game's name")

    # ------------------------------------------------------------------
    section("big image")
    big = field(win, "Big Image")
    url_row = field(win, "Image URL")
    labels = [big.itemText(i) for i in range(big.count())]
    eq(labels, ["Album Art", "Source Icon", "Clone Hero Icon", "Custom Image", "None"], "choices")
    for i in range(big.count()):
        big.setCurrentIndex(i)
        pump(0.15)
        a = act(win, "song")
        large = (a.get("assets") or {}).get("large_image", "")
        kind = big.currentData()
        check(url_row.isVisible() == (kind == "custom"), f"{labels[i]}: Image URL row {'shown' if kind == 'custom' else 'hidden'}")
        if kind == "album":
            eq(large, samples.BUILTIN_ART["Saurian King"], "Album Art: the song's cover")
        elif kind in ("source", "clonehero"):
            eq(large, presence.CH_ICON_URL, f"{labels[i]}: Clone Hero icon for a built-in song")
        elif kind == "custom":
            eq(large, presence.CH_ICON_URL, "Custom with no URL: falls back to the Clone Hero icon")
            type_into(url_row, "https://example.com/cover.png")
            eq(act(win, "song")["assets"]["large_image"], presence.CH_ICON_URL, "Custom: a URL isn't used mid-typing")
            pump(0.8)
            eq(act(win, "song")["assets"]["large_image"], "https://example.com/cover.png", "Custom: typed URL is used")
            type_into(url_row, "not a url")
            pump(0.8)
            eq(act(win, "song")["assets"]["large_image"], presence.CH_ICON_URL, "Custom: junk falls back")
            shot(win, "21_card_custom_image")
        else:
            check("large_image" not in (a.get("assets") or {}), "None: no big image", str(a.get("assets")))
            note(f"None: assets = {a.get('assets')}")
            shot(win, "22_card_no_big_image")
    big.setCurrentIndex(0)

    section("small image")
    small = field(win, "Small Image")
    eq([small.itemText(i) for i in range(small.count())], ["Instrument Badge", "Source Icon", "None"], "choices")
    eq(act(win, "song")["assets"].get("small_image"), "prodrums", "Instrument Badge: asset key")
    small.setCurrentIndex(1)
    pump(0.15)
    note(f"Source Icon (built-in song): small = {act(win, 'song')['assets'].get('small_image')!r}")
    small.setCurrentIndex(2)
    pump(0.15)
    check("small_image" not in act(win, "song")["assets"], "None: no small image")
    check("small_text" not in act(win, "song")["assets"], "None: no small hover text")
    small.setCurrentIndex(0)

    section("show song progress / live refresh")
    progress = box(win, "Show Song Progress")
    check("end" in act(win, "song")["timestamps"], "on: start and end")
    click(progress, QPoint(10, progress.height() // 2))
    check("end" not in act(win, "song")["timestamps"] and "start" in act(win, "song")["timestamps"], "off: start only",
          str(act(win, "song").get("timestamps")))
    shot(win, "23_card_no_progress")
    click(progress, QPoint(10, progress.height() // 2))
    refresh = field(win, "Live Refresh")
    eq((refresh.minimum(), refresh.maximum(), refresh.suffix()), (5, 120, " Seconds"), "Live Refresh range")
    refresh.setValue(30)
    eq(cfg.get("live_refresh_seconds"), 30, "Live Refresh saves")
    refresh.setValue(5)

    section("mouse wheel over a dropdown")
    before = big.currentIndex()
    big.clearFocus()
    wheel(big)
    eq(big.currentIndex(), before, "unfocused dropdown ignores the wheel")
    refresh.clearFocus()
    wheel(refresh)
    eq(refresh.value(), 5, "unfocused number box ignores the wheel")
    big.setFocus()
    wheel(big)
    check(big.currentIndex() != before, "focused dropdown uses the wheel")
    big.setCurrentIndex(0)

    section("a dropdown opened with the mouse")
    click(big)
    pump(0.8)                                # Qt ignores a release right after the popup opens
    view = big.view()
    check(view.isVisible(), "popup opens")
    shot(view.window(), "24_dropdown_popup")
    rect = view.visualRect(big.model().index(2, 0))
    QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.NoModifier, rect.center())
    pump(0.3)
    eq(big.currentData(), "clonehero", "clicking an item selects it")
    big.setCurrentIndex(0)

    # ------------------------------------------------------------------
    section("every preset on every line")
    bad = re.compile(r"[{}\[\]]|\(\s*\)|  |^[\s·,–\-|:]|[\s·,–\-|(:]$|· ·|– –|\( ·|· \)")
    rows = []
    for key, choices in presets.PRESETS.items():
        phase = key.split(".")[0]
        win.show_phase(phase)
        combo, edit, example, warning = win._preset_rows[key]
        eq(combo.count(), 10, f"{key}: nine choices + Custom")
        for i, (label, template) in enumerate(choices):
            combo.setCurrentIndex(i)
            pump(0.02)
            ok = cfg.get(key) == template and not warning.isVisible() and not edit.parentWidget().isVisible()
            text = example.text()
            shown = text.split(": ", 1)[1] if ": " in text else text
            if template and not ok:
                check(False, f"{key} [{label}] applies cleanly", f"cfg={cfg.get(key)!r} warn={warning.text()!r}")
            if text != "Shows nothing." and bad.search(shown):
                check(False, f"{key} [{label}] renders cleanly", shown)
            rows.append((key, label, shown))
        combo.setCurrentIndex(0)
    check(True, f"{len(rows)} preset choices applied")
    for key, label, shown in rows:
        print(f"      {key:18} {label[:44]:44} -> {shown}")
    eq(cfg.get("song.details"), "{song} – {artist}", "back on the defaults")

    section("presets under awkward data")
    now = 1_800_000_000.0
    contexts = {}
    full_song = samples.builtin_song("Saurian King")
    from dataclasses import replace
    bare_song = replace(full_song, album="", year="", genre="", charter="", playlist="", length_ms=0)
    for name, song, part_source in (("full", full_song, "last"), ("bare song, hidden part", bare_song, "hide")):
        settings = dict(cfg.data, part_source=part_source)
        for phase in ("song", "results", "menu"):
            state, extras = samples.sample(phase, now, song=song)
            if name != "full":
                extras = presence.Extras()
            contexts[(name, phase)] = presence.build_context(settings, state, extras, now)
    first_menu = presence.TrackerState(phase="menu", proc=samples.CHProcess(0, "", now - 100))
    contexts[("first launch", "menu")] = presence.build_context(cfg.data, first_menu, presence.Extras(), now)
    problems = 0
    for (name, phase), ctx in contexts.items():
        for key, choices in presets.PRESETS.items():
            if key.split(".")[0] != phase:
                continue
            for label, template in choices:
                text = templates.render(template, ctx)
                if text and bad.search(text):
                    problems += 1
                    check(False, f"[{name}] {key} [{label}]", text)
    check(problems == 0, "no stray brackets, braces or dangling separators in any preset")
    for (name, phase), ctx in contexts.items():
        if name == "full":
            continue
        for key in presets.PRESETS:
            if key.split(".")[0] == phase:
                print(f"      [{name}] {key:18} default -> {templates.render(cfg.get(key), ctx)!r}")

    # ------------------------------------------------------------------
    section("Custom…")
    win.show_phase("song")
    combo, edit, example, warning = win._preset_rows["song.state"]
    combo.setCurrentIndex(3)                                 # "By Artist"
    combo.setCurrentIndex(combo.count() - 1)
    pump(0.1)
    check(edit.parentWidget().isVisible(), "Custom shows the editor")
    eq(edit.text(), "by {artist}", "editor starts from the choice you were on")
    eq(cfg.get("song.state"), "by {artist}", "choosing Custom alone changes nothing")
    type_into(edit, "{artist} on {instrument}")
    eq(example.text(), "Shows: Shadow of Intent on Pro Drums", "typed text renders")
    eq(act(win, "song").get("state"), "Shadow of Intent on Pro Drums", "preview card follows")
    type_into(edit, "{artist}}{ · {sogn}")
    check(warning.isVisible(), "typos show a warning")
    note(f"warning text: {warning.text()!r}; shows: {example.text()!r}")
    shot(win, "25_custom_warning")
    type_into(edit, "")
    eq(example.text(), "Shows nothing.", "empty line says so")
    check("state" not in act(win, "song"), "empty line is left off the card")
    # the { } button
    button = edit.parentWidget().findChild(QToolButton)
    from PySide6.QtWidgets import QMenu
    submenus = button.menu().findChildren(QMenu)
    actions = [a for sub in submenus for a in sub.actions()]
    eq(len(actions), 39, "the { } menu lists all 39 fields")
    type_into(edit, "A ")
    actions[0].trigger()
    eq(edit.text(), "A {song}", "picking a field inserts it at the cursor")
    lowercase = [a.text() for a in actions if re.search(r"\}\s+[a-z]", a.text())]
    check(not lowercase, "field descriptions are Title Case", str(lowercase))
    button.menu().popup(button.mapToGlobal(QPoint(0, button.height())))
    pump(0.3)
    sub = submenus[4]
    sub.popup(button.menu().mapToGlobal(QPoint(button.menu().width(), 0)))
    pump(0.3)
    shot(sub, "26_field_menu_results")
    sub.hide()
    button.menu().hide()
    # a matching template shows as its preset again after reopening the window
    type_into(edit, "[{difficulty} · {instrument} · {modifiers}]")
    eq(presets.index_of("song.state", cfg.get("song.state")), 0, "typing a preset's text counts as that preset")
    combo.setCurrentIndex(0)
    check(not edit.parentWidget().isVisible(), "picking a choice hides the editor")

    # ------------------------------------------------------------------
    section("phase tabs and their switches")
    for index, (label, phase) in enumerate((("Playing a Song", "song"), ("Results Screen", "results"), ("In Menus", "menu"))):
        eq(win.phase_group.button(index).text(), label, f"tab {index + 1} is named {label}")
        click(win.phase_group.button(index))
        eq(win.phase_stack.currentIndex(), index, f"{label} tab shows its lines")
        shot(win, f"27_phase_{phase}")
    show_results = box(win, "Show Results After a Song")
    win.show_phase("results")
    show_results.setChecked(False)
    pump(0.1)
    eq(cfg.get("results.enabled"), False, "Show Results After a Song saves")
    eq(eng.tracker.results_seconds, 0.0, "results are skipped when off")
    keep = [s for s in win.findChildren(QSpinBox) if s.maximum() == 600][0]
    check(not keep.isEnabled() and not win.preset_combo("results.details").isEnabled(),
          "the rest of the tab greys out while results are off")
    eq(win.cards["results"].empty_text, "Results aren't shared.", "the sample card says so")
    note(f"results sample card with results off: activity={'present' if act(win, 'results') else 'none'}")
    shot(win, "28_results_off")
    show_results.setChecked(True)
    check(keep.isEnabled() and win.preset_combo("results.details").isEnabled(), "and comes back when switched on")
    win.show_phase("menu")
    menus = box(win, "Show When In Menus")
    menus.setChecked(False)
    pump(0.1)
    eq(act(win, "menu"), None, "menus off: no card")
    eq(win.cards["menu"].empty_text, "Menus aren't shared.", "menus off: sample says so")
    eq(win.status_lines["menu"].text(), "", "menus off: no status text")
    shot(win, "29_browsing_off")
    menus.setChecked(True)
    timer = box(win, "Show Session Timer")
    timer.setChecked(False)
    pump(0.1)
    check("timestamps" not in act(win, "menu"), "session timer off: no timestamps")
    timer.setChecked(True)
    logo = box(win, "Show Clone Hero Icon")
    logo.setChecked(False)
    pump(0.1)
    check("assets" not in act(win, "menu"), "icon off: no image", str(act(win, "menu")))
    shot(win, "30_browsing_no_icon")
    logo.setChecked(True)

    # ------------------------------------------------------------------
    section("link buttons")
    hints = [w.text() for w in win.findChildren(QLabel) if w.text().startswith("Adds buttons under your card.")]
    check(hints and "Only visible to other users viewing your card and not yourself.</span>" in hints[0]
          and C["bad"] in hints[0], "the Buttons hint, its second sentence in red", str(hints))
    b1 = box(win, "Show \u201cFind on YouTube\u201d Button")
    b2 = box(win, "Show \u201cFind on Spotify\u201d Button")
    texts = [w.text() for w in win.findChildren(QLabel)]
    check("Opens a YouTube search for the shown song name and artist." in texts
          and "Opens a Spotify search for the shown song name and artist." in texts, "each switch says what its button opens")
    check(not [e for e in win.findChildren(QLineEdit) if e.placeholderText() in ("Label", "https://…")],
          "there is nowhere to type a button's label or address")
    check(not b1.isChecked() and not b2.isChecked(), "both are off to begin with")
    h0 = win.cards["song"].sizeHint().height()
    b1.setChecked(True)
    pump(0.15)
    youtube = {"label": "Find on YouTube",
               "url": "https://www.youtube.com/results?search_query=Shadow%20of%20Intent+Saurian%20King"}
    eq(act(win, "song").get("buttons"), [youtube], "the YouTube button, with its fixed label and search")
    eq(cfg.get("buttons"), {"youtube": True, "spotify": False}, "the settings hold only the switches")
    check(win.cards["song"].sizeHint().height() == h0 + 40, "preview card grows for the button")
    check("buttons" not in act(win, "menu"), "no buttons in the menus")
    check(act(win, "results").get("buttons"), "buttons on results too")
    b2.setChecked(True)
    pump(0.1)
    eq(act(win, "song")["buttons"],
       [youtube, {"label": "Find on Spotify", "url": "https://open.spotify.com/search/Shadow%20of%20Intent%20Saurian%20King"}],
       "both buttons, YouTube first")
    shot(win, "31_buttons")
    b1.setChecked(False)
    b2.setChecked(False)
    check("buttons" not in act(win, "song"), "switched off again: no buttons")

    # ------------------------------------------------------------------
    section("preview pane")
    card = win.cards["song"]
    pump(0.3)
    for rect, want, name in ((card._small_rect, act(win, "song")["assets"]["small_text"], "small"),
                             (card._large_rect, act(win, "song")["assets"]["large_text"], "big")):
        pos = QPointF(rect.center()) if name == "small" else QPointF(rect.left() + 8, rect.top() + 8)
        ev = QMouseEvent(QMouseEvent.MouseMove, pos, QPointF(card.mapToGlobal(pos.toPoint())), Qt.NoButton, Qt.NoButton, Qt.NoModifier)
        QApplication.sendEvent(card, ev)
        pump(0.2)
        eq(QToolTip.text(), want, f"hovering the {name} image shows its text")
    QToolTip.hideText()
    eq(win.cards["live"].empty_text, "Clone Hero isn't running.", "live card: why nothing is shared")
    shot(win, "32_card_final")

    section("settings file after all that")
    pump(0.9)
    with open(st.cfg_path, encoding="utf-8") as f:
        saved = json.load(f)
    from chpresence.config import DEFAULTS
    diffs = {k: (saved.get(k), v) for k, v in DEFAULTS.items()
             if saved.get(k) != v and k not in ("discord_client_id", "last_ch_exe", "custom_image_url")}
    check(not diffs, "every control was put back to its default and saved", str(diffs))
    eq(saved.get("custom_image_url"), "not a url", "custom URL kept as typed")
finally:
    st.close()
raise SystemExit(summary())
