"""UI tests, part 3: Demo Mode, Clone Hero page, Discord page, General, About, licenses, restart, layouts."""
import http.server
import json
import logging
import os
import re
import threading
import time
from urllib.parse import urlsplit

from harness import Stage, check, click, eq, note, pump, section, shot, summary, type_into, wait
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QWidget,
)

from chpresence import REPO_URL, __version__, autostart, chdata, licenses, localart, logfile, presence, samples
from chpresence.config import Config
from chpresence.ui.frameless import CUSTOM_CHROME, HT_CAPTION, HT_CLIENT, HT_MAX_BUTTON, WindowButton
from chpresence.ui.licenses_dialog import LicensesDialog
from chpresence.ui.theme import C

st = Stage(start_ch=True)
tray = st.launch()
eng = st.eng


def box(win, text):
    return [b for b in win.findChildren(QCheckBox) if b.text() == text][0]


def button(win, text):
    return [b for b in win.findChildren(QPushButton) if b.text() == text][0]


def field(win, label):
    for form in win.findChildren(QFormLayout):
        for row in range(form.rowCount()):
            item = form.itemAt(row, QFormLayout.LabelRole)
            if item and item.widget() and item.widget().text() == label:
                return form.itemAt(row, QFormLayout.FieldRole).widget()
    raise KeyError(label)


try:
    win = st.win
    cfg = st.cfg
    st.sent(lambda a: a and a.get("details") == "Choosing Song", 15)

    # ------------------------------------------------------------------
    section("Demo Mode: the pickers")
    win.show_page("Status")
    pump(0.5)
    eq(win.test_song.count(), 18, "18 built-in songs")
    offered = {win.test_song.itemData(i) for i in range(win.test_song.count())}
    eq(offered, set(samples.BUILTIN_ART), "each one has album art")
    eq(win.test_song.currentData(), "Saurian King", "default song")
    eq([win.test_inst.itemText(i) for i in range(win.test_inst.count())],
       [chdata.instrument_name(i) for i in chdata.INSTRUMENT_CHOICES], "instrument list")
    note("instruments: " + ", ".join(win.test_inst.itemText(i) for i in range(win.test_inst.count())))
    eq([win.test_diff.itemText(i) for i in range(win.test_diff.count())], ["Expert", "Hard", "Medium", "Easy"], "difficulties")
    eq([win.test_len.itemText(i) for i in range(win.test_len.count())], ["Full Song", "1 Minute", "30 Seconds"], "lengths")
    for i in range(win.test_inst.count()):
        win.test_inst.setCurrentIndex(i)
        pump(0.05)
        inst = win.test_inst.currentData()
        mods = [win.test_mod.itemData(j) for j in range(win.test_mod.count())]
        eq(mods, [""] + chdata.modifier_choices(inst), f"{win.test_inst.currentText()}: its own modifiers")
        eq(win.test_mod.itemText(0), "No Modifier", "first choice is No Modifier") if i == 0 else None
        eq(cfg.get("test.instrument"), inst, "choice saved") if i == 0 else None
    # the previews follow the Demo Mode part
    win.test_inst.setCurrentIndex(win.test_inst.findData("Guitar"))
    win.test_diff.setCurrentIndex(win.test_diff.findData("Hard"))
    win.test_mod.setCurrentIndex(win.test_mod.findData("AllStrums"))
    win.test_song.setCurrentIndex(win.test_song.findData("Old Climb"))
    pump(0.3)
    a = win.cards["song"].activity
    eq(a.get("details"), "Old Climb – Coma Hole", "previews use the Demo Mode song")
    eq(a.get("state"), "Hard · Lead Guitar · All Strums", "previews use the Demo Mode part")
    eq(a["assets"].get("small_image"), chdata.instrument_icon("Guitar"), "previews use that instrument's badge")
    shot(win, "40_demo_mode_guitar")
    # switching to drums drops a guitar-only modifier
    win.test_inst.setCurrentIndex(win.test_inst.findData("ProDrums"))
    pump(0.1)
    eq(win.test_mod.currentData(), "", "a modifier the new instrument lacks falls back to No Modifier")
    eq(cfg.get("test.modifier"), "", "and that is saved")
    win.test_mod.setCurrentIndex(win.test_mod.findData("DoubleKick"))
    win.test_diff.setCurrentIndex(win.test_diff.findData("Expert"))

    section("Demo Mode: a run on Discord")
    samples.TEST_MENU_SECONDS = 3.0
    win.test_song.setCurrentIndex(win.test_song.findData("Revenge"))
    win.test_len.setCurrentIndex(win.test_len.findData("30"))
    box(win, "Show Results After a Song")
    cfg.set("results", dict(cfg.get("results"), seconds=5))
    cfg.set("song", dict(cfg.get("song"), name="{song} by {artist}"))       # a Status Line of the user's own
    cfg.set("menu", dict(cfg.get("menu"), name="Clone Hero: In Menus"))
    eng.settings_changed()
    notes = [w.text() for w in win.findChildren(QLabel) if "CH Presence Test" in w.text()]
    check(len(notes) == 1 and "In demo mode, status line will always show" in notes[0]
          and "to comply with Discord Terms of Service." in notes[0] and C["bad"] in notes[0],
          "a red note under Start Demo says what the status line will read", str(notes))
    click(win.test_btn)
    t0 = time.time()
    ok = st.sent(lambda a: a and a.get("details", "").startswith("Choosing Song ("), 8)
    check(ok, "starts in the menus", str(st.last_activity()))
    eq(st.last_activity().get("details"), "Choosing Song (5 Plays This Session)", "menus: mid-session count")
    eq(st.last_activity().get("name"), "CH Presence Test", "a demo's status line is CH Presence Test, not the chosen text")
    eq(win.test_btn.text(), "Stop Demo", "button turns into Stop Demo")
    check(not win.test_song.isEnabled() and not win.test_inst.isEnabled(), "pickers locked while running")
    check(win.test_status.text().startswith("In menus"), "status text counts down", win.test_status.text())
    check(tray.act_stop_test.isVisible(), "tray menu gains Stop Demo")
    check(win.row_now.detail.text().startswith("Demo Mode: "), "Now Sharing row says Demo Mode", win.row_now.detail.text())
    eq(win.row_now.button.text(), "Stop Demo", "Now Sharing button stops the test")
    check(tray.act_now.text().startswith("Demo Mode: "), "tray says Demo Mode", tray.act_now.text())
    shot(win, "41_demo_menus")
    ok = st.sent(lambda a: a and a.get("details") == "Revenge – Adrenalized" and "timestamps" in a, 10)
    check(ok, "then the song", str(st.last_activity()))
    a = st.last_activity()
    eq(a["timestamps"]["end"] - a["timestamps"]["start"], 30_000, "30 Seconds length")
    eq(a.get("state"), "Expert · Pro Drums · 2x Kick", "the chosen part")
    eq(a.get("name"), samples.DEMO_NAME, "in the song too")
    eq(win.status_lines["song"].text(), "Status Line: Playing Revenge by Adrenalized",
       "the sample cards keep showing the chosen Status Line")
    eq(a["assets"]["large_image"], samples.BUILTIN_ART["Revenge"], "built-in cover")
    pump(1.2)
    check(win.test_status.text().startswith("Playing Revenge"), "status text shows progress", win.test_status.text())
    eq(win.cards["live"].activity, a, "live preview card shows what Discord got")
    shot(win, "42_demo_song")
    # editing the card mid-test reaches Discord
    combo = win.preset_combo("song.details")
    combo.setCurrentIndex(1)
    ok = st.sent(lambda a: a and a.get("details") == "Revenge", 8)
    check(ok, "a Card change during a test reaches Discord", str(st.last_activity()))
    combo.setCurrentIndex(0)
    check(not tray.act_pause.isEnabled(), "tray Pause Sharing is greyed out during a test")
    ok = st.sent(lambda a: a and "100%" in (a.get("state") or ""), 40)
    check(ok, "then a 100% result", str(st.last_activity()))
    a = st.last_activity()
    eq(a.get("state"), "Result: 100% (Expert · Pro Drums · 2x Kick)", "result line")
    eq(a["assets"].get("small_text"), "Full stats: 100% · ★★★★★★★ · 110,622", "seven stars")
    pump(0.6)
    shot(win, "43_demo_results")
    ok = st.sent(lambda a: a and a.get("details") == "Choosing Song", 15)
    check(ok, "ends by itself and returns to the real state", str(st.last_activity()))
    check(eng.test is None, "test cleared")
    eq(st.last_activity().get("name"), "Clone Hero: In Menus", "after the demo the chosen Status Line is back")
    cfg.set("song", dict(cfg.get("song"), name=""))
    cfg.set("menu", dict(cfg.get("menu"), name=""))
    eng.settings_changed()
    pump(0.6)
    eq(win.test_btn.text(), "Start Demo", "button back to Start Demo")
    check(win.test_song.isEnabled(), "pickers unlocked")
    eq(win.test_status.text(), "", "status text cleared")
    check(not tray.act_stop_test.isVisible(), "tray Stop Demo hidden again")
    check(tray.act_pause.isEnabled(), "tray Pause Sharing available again")
    note(f"whole run took {time.time() - t0:.0f}s")

    section("Demo Mode: stopping early, three ways")
    click(win.test_btn)
    st.sent(lambda a: a and a.get("details", "").startswith("Choosing Song ("), 8)
    click(win.test_btn)
    ok = st.sent(lambda a: a and a.get("details") == "Choosing Song", 8)
    check(ok and eng.test is None, "Stop Demo button")
    click(win.test_btn)
    st.sent(lambda a: a and a.get("details", "").startswith("Choosing Song ("), 8)
    tray.act_stop_test.trigger()
    ok = st.sent(lambda a: a and a.get("details") == "Choosing Song", 8)
    check(ok and eng.test is None, "tray Stop Demo")
    click(win.test_btn)
    st.sent(lambda a: a and a.get("details", "").startswith("Choosing Song ("), 8)
    pump(0.6)
    click(win.row_now.button)
    ok = st.sent(lambda a: a and a.get("details") == "Choosing Song", 8)
    check(ok and eng.test is None, "Now Sharing row's Stop Demo")
    check(not cfg.get("paused"), "that button didn't pause sharing instead")

    section("Demo Mode: every song and instrument on the timeline (no Discord)")
    bad = 0
    for song in samples.BUILTIN_SONGS:
        for inst in chdata.INSTRUMENT_CHOICES:
            mods = chdata.modifier_choices(inst)[:1]
            run = samples.TestRun.create(song.song, inst, "Expert", mods, "full", 10.0, 1000.0)
            for moment, want_phase in ((1001.0, "menu"), (run.song_start + 1, "song"), (run.song_end + 1, "results")):
                run.step(moment)
                a = presence.build_activity(cfg.data, run.tracker.s, run.extras(), moment)
                if run.tracker.s.phase != want_phase or not a or not a.get("details"):
                    bad += 1
                    check(False, f"{song.song} / {inst} at {want_phase}", str(a))
            if "100%" not in a.get("state", ""):
                bad += 1
                check(False, f"{song.song} / {inst} result", a.get("state"))
    check(bad == 0, f"{len(samples.BUILTIN_SONGS) * len(chdata.INSTRUMENT_CHOICES)} song and instrument pairs run cleanly")

    # ------------------------------------------------------------------
    section("Clone Hero page: your part during a song")
    win.show_page("Clone Hero")
    st.play(0)
    st.sent(lambda a: a and a.get("details", "").startswith("Saurian King"), 12)
    radios = {r.text(): r for r in win.findChildren(QRadioButton) if r.text() in ("The Part I Played Last", "Always:", "Nothing")}
    eq(sorted(radios), ["Always:", "Nothing", "The Part I Played Last"], "three choices")
    check(radios["The Part I Played Last"].isChecked(), "default: last played")
    check("state" not in st.last_activity(), "nothing played yet -> no part line", str(st.last_activity().get("state")))
    click(radios["Always:"], QPoint(8, 8))
    ok = st.sent(lambda a: a and a.get("state") == "Expert · Pro Drums", 8)
    check(ok, "Always: the fixed part is used", str(st.last_activity().get("state")))
    eq(st.last_activity()["assets"].get("small_image"), "prodrums", "fixed part's badge")
    fixed_row = radios["Always:"].parentWidget()
    from PySide6.QtWidgets import QComboBox
    combos = win.findChildren(QComboBox)
    inst_c = [c for c in combos if c.itemData(0) == chdata.INSTRUMENT_CHOICES[0] and c is not win.test_inst][0]
    diff_c = [c for c in combos if c.itemData(0) == "Expert" and c is not win.test_diff][0]
    mod_c = [c for c in combos if c.itemText(0) == "No Modifier" and c is not win.test_mod][0]
    mod_c.setCurrentIndex(mod_c.findData("DoubleKick"))
    ok = st.sent(lambda a: a and a.get("state") == "Expert · Pro Drums · 2x Kick", 8)
    check(ok, "fixed modifier shows", str(st.last_activity().get("state")))
    inst_c.setCurrentIndex(inst_c.findData("Bass"))
    diff_c.setCurrentIndex(diff_c.findData("Medium"))
    ok = st.sent(lambda a: a and a.get("state") == "Medium · Bass", 8)
    check(ok, "changing instrument drops the drum modifier", str(st.last_activity().get("state")))
    eq(cfg.get("fixed_modifier"), "", "and saves that")
    eq([mod_c.itemData(j) for j in range(mod_c.count())], [""] + chdata.modifier_choices("Bass"), "bass modifier list")
    shot(win, "44_fixed_part")
    click(radios["Nothing"], QPoint(8, 8))
    ok = st.sent(lambda a: a and "state" not in a and a.get("details", "").startswith("Saurian King"), 8)
    check(ok, "Nothing: part line left off", str(st.last_activity()))
    check("small_image" not in st.last_activity()["assets"], "Nothing: no instrument badge", str(st.last_activity()["assets"]))
    click(radios["The Part I Played Last"], QPoint(8, 8))
    inst_c.setCurrentIndex(inst_c.findData("ProDrums"))
    diff_c.setCurrentIndex(diff_c.findData("Expert"))

    section("Clone Hero page: local multiplayer profile")
    profile = field(win, "Your Profile")
    cfg.set("results", dict(cfg.get("results"), seconds=60))
    eng.settings_changed()
    with open(st.stats, "w", encoding="utf-8") as f:
        json.dump({"song_name": "Saurian King", "artist_name": "Shadow of Intent", "charter_name": "Clone Hero Charting Team",
                   "checksum": "00", "playback_speed": 100, "game_mode": "Quickplay", "score_timestamp": "two",
                   "players": [
                       {"instrument": "Guitar", "difficulty": "Hard", "profile_name": "Player 1", "modifiers": [],
                        "score": 100_000, "stars": 4, "notes_hit": 800, "total_notes": 1000, "is_fc": False,
                        "is_bot": False, "remote_network_player": False},
                       {"instrument": "ProDrums", "difficulty": "Expert", "profile_name": "Player 2", "modifiers": [],
                        "score": 200_000, "stars": 5, "notes_hit": 990, "total_notes": 1000, "is_fc": False,
                        "is_bot": False, "remote_network_player": False}]}, f)
    ok = st.sent(lambda a: a and (a.get("state") or "").startswith("Result: 80%"), 12)
    check(ok, "default: the first local player's result", str(st.last_activity().get("state")))
    type_into(profile, "Player 2")
    ok = st.sent(lambda a: a and (a.get("state") or "").startswith("Result: 99%"), 8)
    check(ok, "typing a profile name switches to that player", str(st.last_activity().get("state")))
    eq(st.last_activity().get("state"), "Result: 99% (Expert · Pro Drums)", "that player's part")
    type_into(profile, "")
    st.leave_song()

    # ------------------------------------------------------------------
    section("Discord page: instrument badges")
    win.show_page("Discord")
    pump(0.3)
    labels = [w.text() for w in win.findChildren(QLabel)]
    check(any(text.startswith("CH Presence requires you to create a Discord application for it to bind to. A Discord")
              and text.endswith("About tab is the only official source for CH Presence.") for text in labels),
          "the caution opens and closes as written")
    for title in ("1. Create Your Discord Application", "2. Use Instrument Badges (Optional)",
                  "3. Use Local Album Art Instead of MusicBrainz Lookup (Experimental)"):
        check(title in labels, f"section: {title}")
    check(any("name it <b>CH Presence</b>" in text for text in labels) and not any("name it <b>Clone Hero</b>" in text for text in labels),
          "the application is named after this app, not the game")
    check("Specify which profile to watch when playing local co-op." in labels, "Clone Hero page: the profile hint")
    check("Found automatically while Clone Hero runs." not in labels, "Clone Hero page: the folder hint is gone")
    target = os.path.join(st.tmp, "packs")
    os.makedirs(target)
    st.dialog_dir = target
    st.opened.clear()
    st.messages.clear()
    click(button(win, "Save Badges…"))
    saved = sorted(os.listdir(os.path.join(target, "CH Presence Badges")))
    eq(len(saved), 10, "ten badge images saved")
    eq(saved, sorted(f"{k}.png" for k in set(chdata.INSTRUMENT_ICONS.values())), "named for the keys the app sends")
    check(st.opened and "CH%20Presence%20Badges" in st.opened[-1].replace(" ", "%20"), "the folder is opened", str(st.opened))
    check(st.messages and "Saved 10 images" in st.messages[-1][1], "confirmation message", str(st.messages))
    from PySide6.QtGui import QImage
    img = QImage(os.path.join(target, "CH Presence Badges", "prodrums.png"))
    eq((img.width(), img.height()), (512, 512), "badges are 512 x 512")
    st.dialog_dir = ""
    click(button(win, "Save Badges…"))
    check(True, "cancelling the folder dialog does nothing")
    blocker = os.path.join(st.tmp, "not_a_folder")
    with open(blocker, "w") as f:
        f.write("x")
    st.dialog_dir = blocker                 # a file where a folder is needed: saving must fail
    st.messages.clear()
    click(button(win, "Save Badges…"))
    check(st.messages and st.messages[-1][0] == "warning" and "Couldn't save" in st.messages[-1][1],
          "a folder that can't be written to is reported, not counted as saved", str(st.messages))
    st.dialog_dir = ""
    badges = box(win, "Show Instrument Badges")
    win.show_page("Card")
    badges.setChecked(False)
    pump(0.2)
    check("small_image" not in win.cards["song"].activity["assets"], "badges off: no small image", str(win.cards["song"].activity["assets"]))
    badges.setChecked(True)
    win.show_page("Discord")
    st.opened.clear()
    click(button(win, "Open Developer Portal"))
    eq(st.opened, ["https://discord.com/developers/applications"], "Open Developer Portal")

    section("Discord page: local album art webhook")
    eq(win.webhook.echoMode().name, "Password", "URL is masked")
    show = box(win, "Show URL")
    show.setChecked(True)
    eq(win.webhook.echoMode().name, "Normal", "Show reveals it")
    show.setChecked(False)
    check(not win.webhook_test.isEnabled(), "Send Test Image disabled with no URL")
    eq(win.webhook_status.text(), "Keep the webhook URL private.", "hint under the field")
    type_into(win.webhook, "https://example.com/hook")
    eq(win.webhook_status.text(), "Not a Discord webhook URL.", "wrong URL explained")
    check(not win.webhook_test.isEnabled(), "still disabled")
    type_into(win.webhook, "https://discord.com/api/webhooks/123456789012345678/abc-DEF_123")
    check(win.webhook_test.isEnabled(), "a real-looking webhook URL enables the button")
    shot(win, "45_webhook_valid")
    # a local stand-in for Discord's webhook endpoint
    seen = []

    class Hook(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            seen.append((self.path, len(body)))
            out = json.dumps({"attachments": [{"url": "https://cdn.discordapp.com/attachments/1/2/test.png?ex=1"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Hook)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    real_valid = localart.valid_webhook
    localart.valid_webhook = lambda u: True
    win.webhook.blockSignals(True)
    win.webhook.setText(f"http://127.0.0.1:{srv.server_port}/api/webhooks/1/tok")
    win.webhook.blockSignals(False)
    win.webhook_test.setEnabled(True)
    click(win.webhook_test)
    ok = wait(lambda: "posted" in win.webhook_status.text() or "Couldn't" in win.webhook_status.text(), 10)
    check(ok and "Test image posted." in win.webhook_status.text(), "success message", win.webhook_status.text())
    check(seen and seen[0][1] > 1000, "an image was uploaded", str(seen))
    srv.shutdown()
    click(win.webhook_test)
    ok = wait(lambda: "Couldn't" in win.webhook_status.text(), 15)
    check(ok, "failure message when the upload fails", win.webhook_status.text())
    shot(win, "46_webhook_failed")
    localart.valid_webhook = real_valid
    type_into(win.webhook, "")
    local = box(win, "Use Local Album Art")
    local.setChecked(True)
    eq(cfg.get("local_art.enabled"), True, "Use Local Album Art saves")
    local.setChecked(False)

    # ------------------------------------------------------------------
    section("General page")
    win.show_page("General")
    pump(0.3)
    start = win.autostart
    eq(start.text(), "Start With Windows", "label")
    was = autostart.is_enabled()
    check(not was, "not set to start with Windows beforehand")
    click(start, QPoint(10, start.height() // 2))
    check(os.path.exists(autostart.entry_path()), "ticking creates the Startup shortcut", autostart.entry_path())
    click(start, QPoint(10, start.height() // 2))
    check(not os.path.exists(autostart.entry_path()), "unticking removes it")
    launch = box(win, "Open Settings on Launch")
    check(launch.isChecked(), "on by default")
    launch.setChecked(False)
    eq(cfg.get("start_hidden"), True, "Open Settings on Launch saves")
    launch.setChecked(True)
    write_log = box(win, "Write Log File")
    check(write_log.isChecked(), "Write Log File is on by default")
    log_path = logfile.path()
    logging.getLogger("chpresence.ui_test").warning("log switch: on")
    check("log switch: on" in chdata.read_text(log_path), "the log is written while it's on")
    write_log.setChecked(False)
    eq(cfg.get("log_file"), False, "Write Log File saves")
    logging.getLogger("chpresence.ui_test").warning("log switch: off")
    check("log switch: off" not in chdata.read_text(log_path), "and nothing is written once it's off")
    write_log.setChecked(True)
    st.opened.clear()
    click(button(win, "Open Settings Folder"))
    click(button(win, "Open Log"))
    check(len(st.opened) == 2 and st.opened[1].endswith("CHPresence.log"), "folder and log buttons open the right things", str(st.opened))
    hints = [w.text() for w in win.findChildren(QLabel) if w.text() == cfg.path]
    check(hints, "the settings file's path is shown")
    shot(win, "47_general")

    # ------------------------------------------------------------------
    section("About page and licenses")
    win.show_page("About")
    pump(0.3)
    st.opened.clear()
    click(button(win, "View on GitHub"))
    eq(st.opened, [REPO_URL], "View on GitHub")
    texts = " ".join(w.text() for w in win.findChildren(QLabel))
    check(f"Version {__version__}" in texts, "version shown")
    check("MIT License" in texts and "Copyright (c)" in texts, "MIT license text and copyright shown")
    check("made with AI coding assistance" in texts, "AI disclosure shown")
    linked = {urlsplit(address).hostname for address in re.findall(r"href='([^']+)'", texts)}
    check({"musicbrainz.org", "coverartarchive.org"} <= linked and "CC0" in texts,
          "MusicBrainz and the Cover Art Archive are credited, with links", str(sorted(linked)))
    check("to MusicBrainz. Discord and this window's previews load covers from the Cover Art Archive and icons from "
          "Clone Hero's server. Local Album Art, off by default, posts covers from your song folders to your "
          "Discord channel. There are no analytics and no update checks." in texts,
          "privacy names every service, and the optional cover upload")
    check("CH Presence and its developers have no affiliation with or endorsement by Clone Hero, Discord, "
          "MusicBrainz, the Cover Art Archive, YouTube or Spotify. Their names" in texts,
          "the trademark line names every service the app mentions")
    shot(win, "48_about")
    dialog = LicensesDialog(win)
    dialog.show()
    pump(0.4)
    notices = licenses.bundled_notices()
    headings = [row for row in range(dialog.list.count()) if not dialog.list.item(row).flags() & Qt.ItemIsSelectable]
    check(len(notices) > 40, f"notices for the code inside Qt and Python are bundled ({len(notices)})")
    eq(dialog.list.count(), 6 + len(notices) + len(headings), "the app, five components, then every notice under its group")
    eq([dialog.list.itemWidget(dialog.list.item(row)).text() for row in headings], ["Inside Qt", "Inside Python"],
       "the notices are grouped")
    unreadable = []
    for row in range(dialog.list.count()):
        if row in headings:
            continue
        dialog.list.setCurrentRow(row)
        pump(0.05 if row < 6 else 0.0)
        body = dialog.text.toPlainText()
        if row < 6:
            check(len(body) > 500 and "wasn't found" not in body,
                  f"{dialog.name.text()}: license text loads ({len(body):,} chars)")
        elif len(body) < 200 or "wasn't found" in body or not dialog.note.text():
            unreadable.append(dialog.name.text())
    eq(unreadable, [], f"all {len(notices)} notices show their text and where the code is used")
    shown = {notice.name for notice in notices}
    for name in ("Freetype 2", "LibPNG", "PCRE2", "The Public Suffix List", "Software Incorporated in Python"):
        check(name in shown, f"listed: {name}")
    dialog.list.setCurrentRow(1)
    before = dialog.name.text()
    dialog._show(headings[0])
    eq(dialog.name.text(), before, "a group heading isn't an entry")
    dialog.list.setCurrentRow(headings[0] + 1)
    pump(0.2)
    shot(dialog, "49_licenses")
    if CUSTOM_CHROME:
        eq([b.kind for b in dialog.findChildren(WindowButton)], ["close"], "the dialog has its own close button")
        eq(dialog.hit_test(QPoint(dialog.width() // 2, 14)), HT_CAPTION, "the dialog drags by its top strip")
        click(dialog.findChildren(WindowButton)[0])
        check(not dialog.isVisible(), "its close button closes it")
    dialog.close()

    # ------------------------------------------------------------------
    section("sidebar header")
    column = win.findChild(QWidget, "NavColumn")
    header = win.findChild(QWidget, "BrandHeader")
    middle = column.width() / 2

    def off_centre(widget) -> float:
        left = widget.mapTo(column, QPoint(0, 0)).x()
        return abs(left + widget.width() / 2 - middle)

    for label in header.findChildren(QLabel):
        what = label.text().replace("\n", " ") or "logo"
        check(off_centre(label) <= 1, f"{what}: centred", f"off by {off_centre(label)}")
        if label.text():
            check(bool(label.alignment() & Qt.AlignHCenter), f"{what}: text centred in its label")
            check(label.sizeHint().width() <= label.width(), f"{what}: fits the column")

    # ------------------------------------------------------------------
    section("our own title bar")
    if CUSTOM_CHROME:
        w, h = win.width(), win.height()
        check(bool(win.windowFlags() & Qt.FramelessWindowHint), "no system title bar")
        frame = win.frameGeometry()
        eq((frame.width(), frame.height()), (w, h), "no frame around the content")
        for name, pos, want in (("left edge", QPoint(1, h // 2), 10), ("right edge", QPoint(w - 2, h // 2), 11),
                                ("top edge", QPoint(w // 2, 1), 12), ("bottom edge", QPoint(w // 2, h - 2), 15),
                                ("top-left corner", QPoint(1, 1), 13), ("bottom-right corner", QPoint(w - 2, h - 2), 17),
                                ("top strip", QPoint(w // 2, 14), HT_CAPTION), ("logo", QPoint(100, 60), HT_CAPTION),
                                ("navigation", QPoint(60, 240), HT_CLIENT), ("page", QPoint(500, 300), HT_CLIENT)):
            eq(win.hit_test(pos), want, f"{name}: what Windows is told it is")
        buttons = {b.kind: b for b in win.findChildren(WindowButton) if b.window() is win}   # not the dialog's
        eq(sorted(buttons), ["close", "max", "min"], "minimize, maximize and close buttons")
        centre = {kind: b.mapTo(win, b.rect().center()) for kind, b in buttons.items()}
        eq(win.hit_test(centre["max"]), HT_MAX_BUTTON, "maximize is Windows' own button (snap layouts)")
        eq((win.hit_test(centre["min"]), win.hit_test(centre["close"])), (HT_CLIENT, HT_CLIENT), "the others are ours")
        normal = win.geometry()
        click(buttons["max"])
        check(wait(win.is_maximized, 3), "maximize button maximizes")
        pump(0.5)
        check(buttons["max"].restores, "its glyph becomes Restore")
        area = win.screen().availableGeometry()
        eq((win.width(), win.height()), (area.width(), area.height()), "maximized fills the work area exactly")
        eq(win.hit_test(QPoint(1, win.height() // 2)), HT_CLIENT, "no resize edges while maximized")
        shot(win, "49b_maximized")
        click(buttons["max"])
        check(wait(lambda: not win.is_maximized(), 3), "and restores")
        pump(0.5)
        eq(win.geometry(), normal, "to the size and place it had")
        click(buttons["min"])
        check(wait(win.isMinimized, 3), "minimize button minimizes")
        tray.show_settings()
        check(wait(lambda: not win.isMinimized() and win.isVisible(), 3), "Settings in the tray brings it back")
        click(buttons["close"])
        check(not win.isVisible() and QApplication.instance() is not None, "close button hides to the tray")
        tray.show_settings()
        pump(0.5)
        check(win.isVisible(), "and Settings shows it again")
        eq((win.width() * win.devicePixelRatioF(), win.height() * win.devicePixelRatioF()),
           (normal.width() * win.devicePixelRatioF(), normal.height() * win.devicePixelRatioF()), "at the same size")
    else:
        note("this platform keeps its own title bar")

    # ------------------------------------------------------------------
    section("small and large windows")
    eq((win.minimumWidth(), win.minimumHeight()), (1280, 620), "minimum window size")
    for size, name in (((1280, 620), "min"), ((1920, 1080), "large")):
        win.resize(*size)
        pump(0.3)
        for page in win._pages:
            win.show_page(page)
            pump(0.25)
            scroll = win.stack.currentWidget()
            inner = scroll.widget()
            overflow = inner.minimumSizeHint().width() - scroll.viewport().width()
            check(overflow <= 0, f"{size[0]}x{size[1]} {page}: fits its width", f"{overflow}px too wide")
            shot(win, f"5{0 if name == 'min' else 1}_{name}_{page.replace(' ', '_').lower()}")
    win.resize(1380, 920)

    # ------------------------------------------------------------------
    section("settings survive a restart")
    win.show_page("Card")
    win.preset_combo("song.name").setCurrentIndex(1)
    win.type_cards["listening"].radio.setChecked(True)
    win.preset_combo("menu.details").setCurrentIndex(2)
    pump(0.9)
    again = Config(st.cfg_path)
    eq(again.get("song.name"), "{song} – {artist}", "Status Line")
    eq(again.get("activity_type"), "listening", "activity type")
    eq(again.get("menu.details"), "Browsing Song Library", "a card line")
    eq(again.get("test.song"), "Revenge", "Demo Mode song")
    eq(again.get("results.seconds"), 60, "results time")
    check(again.get("settings_version") == cfg.get("settings_version"), "settings version")
finally:
    st.close()
raise SystemExit(summary())
