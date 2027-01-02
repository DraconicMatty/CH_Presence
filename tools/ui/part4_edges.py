"""UI tests, part 4: Discord coming and going, live fields, custom songs, the enhanced export, the previews' image
store and Pause, odd settings files."""
import http.server
import json
import os
import threading
import time

from harness import Stage, check, eq, note, pump, section, shot, summary, wait
from PySide6.QtCore import QBuffer, QByteArray, QIODevice
from staging import start_mock_discord

from chpresence import chdata, icons
from chpresence.config import DEFAULTS, Config
from chpresence.ui.preview import ImageCache

st = Stage(start_ch=True)
st.mock.stop()                      # start with Discord "closed"
pump(0.5)
# ...and with a settings file that has a typo in it
with open(st.cfg_path, "w", encoding="utf-8") as f:
    f.write('{"discord_client_id": "123456789012345678",}')
st.cfg = Config(st.cfg_path)
st.cfg.set("discord_client_id", "123456789012345678")
tray = st.launch()
eng = st.eng
try:
    win = st.win
    cfg = st.cfg

    section("starting with an unreadable settings file")
    check(st.messages and st.messages[0][0] == "warning" and "couldn't be read" in st.messages[0][1],
          "a warning says the settings couldn't be read", str(st.messages))
    check(os.path.exists(st.cfg_path + ".bad"), "the unreadable file was kept as a .bad copy")

    section("Discord not running, then started")
    ok = wait(lambda: eng.discord.get("state") == "waiting", 8)
    check(ok, "waits while Discord is closed", str(eng.discord))
    win.show_page("Status")
    pump(0.3)
    eq(win.row_discord.detail.text(), "Waiting for Discord…", "status row")
    eq(tray.act_status.text(), "Discord: Waiting", "tray")
    eq(tray._icon_state, "off", "tray icon: off")
    check(win.cards["live"].activity is None, "the Live card is empty: nothing is on Discord")
    eq(win.cards["live"].empty_text, "Waiting for Discord…", "and says why")
    check(win.cards["menu"].activity is not None, "the sample cards still show what would be sent")
    shot(win, "60_discord_waiting")
    st.mock = start_mock_discord()
    t0 = time.time()
    ok = wait(lambda: eng.discord.get("state") == "connected", 25)
    check(ok, f"connects once Discord appears ({time.time() - t0:.0f}s)", str(eng.discord))
    ok = st.sent(lambda a: a and a.get("details") == "Choosing Song", 10)
    check(ok, "and sends the current activity straight away", str(st.last_activity()))

    section("Discord drops the connection mid-session")
    hs = len(st.mock.handshakes)
    n = len(st.mock.activities)
    st.mock.kick_next = True                             # hang up right after the next update
    st.play(0)
    ok = wait(lambda: len(st.mock.handshakes) > hs, 20)
    check(ok, "reconnects by itself", str(eng.discord))
    ok = wait(lambda: len(st.mock.activities) >= n + 2 and (st.last_activity() or {}).get("details", "").startswith("Saurian King"), 15)
    check(ok, "and re-sends the song after reconnecting", str(st.last_activity()))
    ok = wait(lambda: eng.discord.get("state") == "connected", 5)
    check(ok, "status back to connected", str(eng.discord))

    section("live fields refresh on the interval, not every second")
    win.show_page("Card")
    combo = win.preset_combo("song.state")
    combo.setCurrentIndex(7)                             # Elapsed / Total
    st.sent(lambda a: a and "/ 5:26" in (a.get("state") or ""), 8)
    n0 = len(st.mock.activities)
    pump(16)
    sent = [a.get("state") for _t, a in st.mock.activities[n0:]]
    check(2 <= len(sent) <= 4, f"about one update per 5 seconds ({len(sent)} in 16s)", str(sent))
    note(f"live updates: {sent}")
    combo.setCurrentIndex(0)
    st.sent(lambda a: a and "state" not in a or (a.get("state") or "").startswith("Expert"), 8)
    n0 = len(st.mock.activities)
    pump(8)
    eq(len(st.mock.activities) - n0, 0, "no updates at all without live fields")

    section("a custom song that isn't in the song cache")
    long_title = "The Incredibly Long Song Title That Just Keeps Going And Going (Extended Anniversary Remaster) [Live at the Arena]"
    with open(st.cur, "w", encoding="utf-8") as f:
        f.write(f"{long_title}\nÆther & the Ünïcødé Band — 日本語\nSomeCharter\n")
    ok = st.sent(lambda a: a and a.get("details", "").startswith("The Incredibly Long"), 12)
    check(ok, "custom song shown", str(st.last_activity()))
    a = st.last_activity()
    check(len(a["details"]) <= 128, f"first line within Discord's 128 characters ({len(a['details'])})")
    check("end" not in a.get("timestamps", {}), "unknown length: no end time", str(a.get("timestamps")))
    eq(a["assets"]["large_image"], "https://covers.invalid/Æther & the Ünïcødé Band — 日本語/" + long_title + ".jpg",
       "album art looked up by artist and title")
    check("large_text" not in a["assets"], "no album known: no hover text", str(a["assets"]))
    pump(0.5)
    win.show_page("Status")
    pump(0.3)
    shot(win, "61_long_title")

    section("markup in song names is stripped")
    with open(st.cur, "w", encoding="utf-8") as f:
        f.write("<color=#FF0000>Red</color> <b>Bold</b> Song\n<i>Artist</i>\nCharter\n")
    ok = st.sent(lambda a: a and "Red" in a.get("details", ""), 12)
    eq(st.last_activity().get("details"), "Red Bold Song – Artist", "tags removed")

    section("the enhanced export format")
    st.leave_song()
    st.sent(lambda a: a and a.get("details", "").startswith("Choosing Song"), 12)
    st.stop_ch()
    wait(lambda: eng.proc is None, 15)
    err = eng.apply_ch_export(chdata.ENHANCED_EXPORT_FORMAT)
    eq(err, "", "enhanced format applied with Clone Hero closed")
    st.start_ch()
    st.sent(lambda a: a and a.get("details", "").startswith("Choosing Song"), 15)
    pump(1.2)
    with open(st.cur, "w", encoding="utf-8") as f:
        f.write("Custom Tune\nSome Band\nCharter\nThe Album\n1999\nRock\n185000\nSetlist\nc:/songs/custom tune\n")
    ok = st.sent(lambda a: a and a.get("details") == "Custom Tune – Some Band", 12)
    check(ok, "song read in the enhanced format", str(st.last_activity()))
    a = st.last_activity()
    eq(a["timestamps"]["end"] - a["timestamps"]["start"], 185_000, "length straight from Clone Hero")
    eq(a["assets"].get("large_text"), "The Album (1999)", "album and year straight from Clone Hero")
    st.leave_song()

    section("preview images: saved once, and nothing requested while paused")
    raw = QByteArray()
    buffer = QBuffer(raw)
    buffer.open(QIODevice.WriteOnly)
    icons.placeholder_art(64).save(buffer, "PNG")
    png, hits = raw.data(), []

    class Images(http.server.BaseHTTPRequestHandler):
        """A web server on this PC, counting what is asked of it."""

        def do_GET(self):
            hits.append(self.path)
            if self.path == "/go.png":                  # a redirect, as the Cover Art Archive answers
                self.send_response(307)
                self.send_header("Location", "/cover.png")
                self.end_headers()
            elif self.path in ("/cover.png", "/other.png"):
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(png)))
                self.end_headers()
                self.wfile.write(png)
            else:
                self.send_error(404)

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Images)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    folder = os.path.join(st.tmp, "image_store")
    fetch = ImageCache.real_get                         # the harness swaps get() for generated art

    def store(offline: bool = False) -> ImageCache:
        cache = ImageCache(win)
        cache.folder = folder
        cache.set_offline(offline)
        return cache

    first = store()
    check(fetch(first, base + "/go.png") is None, "an image that isn't saved yet is asked for")
    ok = wait(lambda: fetch(first, base + "/go.png") is not None, 8)
    check(ok and hits == ["/go.png", "/cover.png"], "it loads, through a redirect", str(hits))
    eq([name.endswith(".img") for name in os.listdir(folder)], [True], "and is saved as one file")
    again = store()                                     # the next run of the app
    check(fetch(again, base + "/go.png") is not None and len(hits) == 2, "next time it comes from the file: no request",
          str(hits))
    paused = store(offline=True)
    check(fetch(paused, base + "/go.png") is not None, "paused: a saved image still shows")
    check(fetch(paused, base + "/other.png") is None, "paused: an image that was never saved stays blank")
    pump(1.0)
    check(fetch(paused, base + "/other.png") is None and len(hits) == 2, "and nothing is requested while paused", str(hits))
    paused.set_offline(False)
    fetch(paused, base + "/other.png")
    ok = wait(lambda: fetch(paused, base + "/other.png") is not None, 8)
    check(ok and hits[2:] == ["/other.png"], "resumed: it is fetched", str(hits))
    fetch(first, base + "/nope.png")
    pump(1.0)
    check(fetch(first, base + "/nope.png") is None and len(os.listdir(folder)) == 2, "a failed download saves nothing",
          str(os.listdir(folder)))
    server.shutdown()

    section("Pause Sharing takes the window's previews offline")
    eng.set_paused(True)
    win.refresh_preview()
    check(win.images.offline, "paused: the previews only use saved images")
    eng.start_test("Saurian King", "ProDrums", "Expert", [], "30")
    win.refresh_preview()
    check(not win.images.offline, "a demo started while paused may load its images")
    eng.stop_test()
    win.refresh_preview()
    check(win.images.offline, "after the demo: saved images only again")
    eng.set_paused(False)
    win.refresh_preview()
    check(not win.images.offline, "resumed: images load again")
finally:
    st.close()

section("settings files in odd states")
import tempfile

d = tempfile.mkdtemp()
p = os.path.join(d, "s.json")
with open(p, "w", encoding="utf-8") as f:
    f.write("{ this is not json")
c = Config(p)
check(c.load_error, "a broken file is reported", c.load_error)
eq(c.get("song.details"), DEFAULTS["song"]["details"], "and defaults are used")
eq(chdata.read_text(p), "{ this is not json", "the broken file is not overwritten on load")
with open(p, "w", encoding="utf-8") as f:
    json.dump({"settings_version": 6, "song": "oops", "buttons": [], "unknown_key": 1, "live_refresh_seconds": "x"}, f)
c = Config(p)
check(isinstance(c.get("song"), dict), "a wrong-typed section falls back to defaults", str(c.get("song")))
eq(c.get("buttons"), {"youtube": False, "spotify": False}, "an old buttons list becomes the two switches, off")
eq(c.get("live_refresh_seconds"), 5, "text where a number belongs falls back to the default")
with open(p, "w", encoding="utf-8") as f:
    f.write("[]")
c = Config(p)
eq(c.get("song.details"), DEFAULTS["song"]["details"], "a file that isn't an object is ignored")
raise SystemExit(summary())
