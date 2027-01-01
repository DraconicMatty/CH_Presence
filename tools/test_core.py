"""Core tests: parsing, templates, phase tracking, activity payloads.

    python tools/test_core.py [path-to-a-Clone-Hero-install]

Everything runs from fixtures; no Qt, Discord or Clone Hero needed. Give the
folder of a standalone Clone Hero install to also check its real songcache,
scoredata and scorestats files.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from chpresence import chdata, presence, scoredata, songcache, templates
from chpresence.chdata import CHProcess, PlayerResult, ScoreStats, SongInfo

CH_INSTALL = sys.argv[1] if len(sys.argv) > 1 else ""

PASSED, FAILED = [], []


def test(fn):
    try:
        fn()
        PASSED.append(fn.__name__)
        print("  ok   ", fn.__name__)
    except Exception:
        FAILED.append(fn.__name__)
        print("  FAIL ", fn.__name__)
        traceback.print_exc()
    return fn


def eq(a, b, msg=""):
    assert a == b, f"{msg}\n  expected: {b!r}\n  got:      {a!r}"


# ------------------------------------------------------------------ export

@test
def export_default_format():
    s = chdata.parse_currentsong("Saurian King\nShadow of Intent\nClone Hero Charting Team\n", "%s%n%a%n%c")
    eq((s.song, s.artist, s.charter), ("Saurian King", "Shadow of Intent", "Clone Hero Charting Team"))


@test
def export_probe_format_captured_from_ch():
    # Verbatim output Clone Hero 1.1 wrote for this format.
    fmt = "S[%s]A[%a]B[%b]C[%c]F[%f]G[%g]L[%l]P[%p]V[%v]X[%x]Y[%y]%nLINE2"
    text = ("S[Saurian King]A[Shadow of Intent]B[Elegy]C[Clone Hero Charting Team]"
            "F[c:\\games\\clone hero_data\\streamingassets\\songs\\saurian king.srb]"
            "G[Symphonic Death Metal]L[326368]P[Clone Hero]V[%v]X[%x]Y[2022]\nLINE2")
    s = chdata.parse_currentsong(text, fmt)
    eq(s.song, "Saurian King")
    eq(s.album, "Elegy")
    eq(s.genre, "Symphonic Death Metal")
    eq(s.year, "2022")
    eq(s.length_ms, 326368)
    eq(s.playlist, "Clone Hero")
    assert s.path.endswith("saurian king.srb"), s.path


@test
def export_enhanced_crlf_markup_and_legacy_year():
    fmt = chdata.ENHANCED_EXPORT_FORMAT
    text = "\r\n".join(["Song &amp; Dance", "Band", "<color=#ff0000>Char</color>ter", "LP",
                        ", 2008", "Rock", "240000", "Setlist", r"c:\songs\band - song\notes.mid"]) + "\r\n"
    s = chdata.parse_currentsong(text, fmt)
    eq(s.song, "Song & Dance")
    eq(s.charter, "Charter")
    eq(s.year, "2008")
    eq(s.length_ms, 240000)
    eq(s.path, r"c:\songs\band - song\notes.mid")


@test
def export_empty_means_not_in_song():
    eq(chdata.parse_currentsong("", "%s%n%a%n%c"), None)
    eq(chdata.parse_currentsong("\n\n", "%s%n%a%n%c"), None)


@test
def export_mismatch_falls_back_to_lines():
    s = chdata.parse_currentsong("Title\nArtist\nCharter", "Song: %s | %a")
    eq((s.song, s.artist, s.charter), ("Title", "Artist", "Charter"))


# ------------------------------------------------------------------ settings.ini

SAMPLE_INI = """[game]
no_fail = 1

[streamer]
custom_song_export = %s%n%a%n%c
song_export = 0
highway_placement = 0

[directories]
path0 = C:\\Songs
"""


@test
def settings_ini_roundtrip():
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "settings.ini")
        with open(p, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(SAMPLE_INI)
        ex = chdata.read_export_settings(d)
        eq((ex.enabled, ex.fmt, ex.found), (False, "%s%n%a%n%c", True))
        chdata.write_settings_ini(p, {"streamer": {"song_export": "1",
                                                   "custom_song_export": chdata.ENHANCED_EXPORT_FORMAT},
                                      "newsec": {"k": "v"}})
        ex = chdata.read_export_settings(d)
        eq((ex.enabled, ex.fmt), (True, chdata.ENHANCED_EXPORT_FORMAT))
        ini = chdata.read_settings_ini(p)
        eq(ini["directories"]["path0"], "C:\\Songs")
        eq(ini["game"]["no_fail"], "1")
        eq(ini["newsec"]["k"], "v")
        with open(p, "rb") as f:
            raw = f.read()
        assert b"\r\n" in raw and not raw.startswith(b"\xef\xbb\xbf"), "kept CRLF, no BOM"
        assert os.path.exists(p + ".chpresence.bak")
        # adding a key that's missing from an existing section lands in that section
        chdata.write_settings_ini(p, {"game": {"added": "7"}})
        with open(p, encoding="utf-8") as f:
            text = f.read()
        assert text.index("added = 7") < text.index("[streamer]"), text
    finally:
        shutil.rmtree(d)


# ------------------------------------------------------------------ templates

@test
def template_optional_groups():
    ctx = {"artist": "Band", "difficulty": "Expert", "instrument": ""}
    eq(templates.render("{artist}[ · {difficulty} {instrument}]", ctx), "Band")
    ctx["instrument"] = "Pro Drums"
    eq(templates.render("{artist}[ · {difficulty} {instrument}]", ctx), "Band · Expert Pro Drums")
    eq(templates.render("{nope} x", ctx), "{nope} x")
    eq(templates.render("q={artist}+{instrument}", ctx, url=True), "q=Band+Pro%20Drums", "spaces in values become %20")


@test
def template_field_list_is_complete():
    ctx = presence.build_context({}, presence.TrackerState())
    missing = [f for _g, f, _d in templates.FIELDS if f not in ctx]
    eq(missing, [], "every documented field must exist in the context")


# ------------------------------------------------------------------ tracker

def _stats(song="Song", inst="ProDrums", diff="Expert", score=100000, hit=950, total=1000,
           fc=False, ts="t1", speed=100, mods=("DoubleKick",), checksum="ab" * 16):
    return ScoreStats(song=song, artist="Band", charter="Charter", checksum=checksum, speed=speed,
                      mode="Quickplay", timestamp=ts,
                      players=[PlayerResult(instrument=inst, difficulty=diff, profile="Player 1",
                                            score=score, stars=5, notes_hit=hit, total_notes=total,
                                            fc=fc, modifiers=list(mods))])


@test
def tracker_full_flow():
    tr = presence.Tracker(results_seconds=30)
    tr.prime(500.0, _stats(song="Old Song", ts="t0"))
    proc = CHProcess(1, "x", 1000.0)
    song = SongInfo(song="Song", artist="Band", charter="Charter", length_ms=200000)
    none = lambda: None  # noqa: E731

    tr.update(1001, proc, None, None, 500.0, none)
    eq(tr.s.phase, "menu")
    eq(tr.s.last.song, "Old Song", "primed history kept")

    tr.update(1010, proc, song, 1009.0, 500.0, none)
    eq((tr.s.phase, tr.s.song_started), ("song", 1009.0))

    tr.update(1020, proc, song, 1009.0, 500.0, none)
    eq(tr.s.song_started, 1009.0, "same write = same play")

    tr.update(1030, proc, song, 1029.0, 500.0, none)       # restart
    eq(tr.s.song_started, 1029.0, "rewrite = restart")

    tr.update(1240, proc, song, 1029.0, 1239.0, lambda: _stats(ts="t1"))
    eq(tr.s.phase, "results")
    eq(tr.s.session_songs, 1)

    tr.update(1245, proc, None, 1029.0, 1239.0, none)       # left results; file emptied
    eq(tr.s.phase, "results", "results linger for N seconds")
    tr.update(1300, proc, None, 1029.0, 1239.0, none)
    eq(tr.s.phase, "menu")

    tr.update(1301, None, None, None, 1239.0, none)
    eq(tr.s.phase, "closed")


@test
def tracker_ignores_stale_file_and_old_results():
    tr = presence.Tracker()
    tr.prime(None, None)
    proc = CHProcess(2, "x", 5000.0)
    song = SongInfo(song="Crashed", artist="A", charter="C")
    tr.update(5001, proc, song, 4000.0, 4500.0, lambda: _stats(ts="old"))
    eq(tr.s.phase, "menu", "file from before CH started is stale; old stats aren't 'results'")
    eq(tr.s.last.timestamp, "old", "but they still count as history")


@test
def tracker_new_song_ends_results():
    tr = presence.Tracker(results_seconds=60)
    proc = CHProcess(3, "x", 0.0)
    a = SongInfo(song="A", artist="X", charter="Y")
    b = SongInfo(song="B", artist="X", charter="Y")
    tr.update(10, proc, a, 9.0, None, lambda: None)
    tr.update(200, proc, a, 9.0, 199.0, lambda: _stats(song="A", ts="r"))
    eq(tr.s.phase, "results")
    tr.update(205, proc, b, 204.0, 199.0, lambda: None)
    eq((tr.s.phase, tr.s.song.song), ("song", "B"))


# ------------------------------------------------------------------ activity

def cfg(**over):
    import copy

    from chpresence.config import DEFAULTS
    c = copy.deepcopy(DEFAULTS)
    c.update(over)
    return c


@test
def activity_song_card():
    st = presence.TrackerState(phase="song", proc=CHProcess(1, "", 1000.0),
                               song=SongInfo(song="Coalescence & Segmentation", artist="ExileLord",
                                             album="Neural Noise", year="2021", charter="ExileLord",
                                             length_ms=1_200_000),
                               song_started=2000.0, last=_stats())
    ex = presence.Extras(art_url="https://img/x.jpg", best_score=400000, best_accuracy=97, best_stars=6, plays=3)
    act = presence.build_activity(cfg(part_source="last"), st, ex, now=2462.0)
    eq(act["details"], "Coalescence & Segmentation – ExileLord")
    eq(act["state"], "Expert · Pro Drums · 2x Kick")
    assert "type" not in act, "Playing (0) is Discord's default, so it isn't sent"
    eq(presence.build_activity(cfg(activity_type="listening"), st, ex, now=2462.0)["type"], 2)
    eq(act["timestamps"], {"start": 2_000_000, "end": 3_200_000})
    eq(act["assets"]["large_image"], "https://img/x.jpg")
    eq(act["assets"]["large_text"], "Neural Noise (2021)")
    eq(act["assets"]["small_image"], "prodrums")
    eq(act["assets"]["small_text"], "Played 3 times. Best result: 97% · ★★★★★★ · 400,000")
    assert "buttons" not in act
    eq(presence.build_activity(cfg(), st, ex, now=2462.0)["state"], "Expert · Pro Drums · 2x Kick",
       "default part source: whatever was played last")
    # fixed Pro Drums / Expert: 2x Kick only when chosen, and the line stays
    eq(presence.build_activity(cfg(part_source="fixed"), st, ex, now=2462.0)["state"], "Expert · Pro Drums")
    eq(presence.build_activity(cfg(part_source="fixed", fixed_modifier="DoubleKick"), st, ex, now=2462.0)["state"],
       "Expert · Pro Drums · 2x Kick")


@test
def status_line_is_the_activity_name():
    from chpresence import presets
    st = presence.TrackerState(phase="song", proc=CHProcess(1, "", 1000.0),
                               song=SongInfo(song="Coalescence & Segmentation", artist="ExileLord", length_ms=60_000),
                               song_started=2000.0, last=_stats())
    def build(settings, state=st):
        return presence.build_activity(settings, state, presence.Extras(), now=2010.0)

    act = build(cfg())
    eq(act["name"], "Clone Hero", "by default the game's name is sent, not left to the application's")
    assert "status_display_type" not in act, "no longer sent"
    c = cfg()
    c["song"] = dict(c["song"], name="{song} – {artist}")
    eq(build(c)["name"], "Coalescence & Segmentation – ExileLord")
    c["song"]["name"] = "[{album}]"
    eq(build(c)["name"], "Clone Hero", "nothing to show: the game's name again")
    c["song"]["name"] = ""
    eq(build(c)["name"], "Clone Hero", "an empty line too: a name is always sent")
    c["song"]["name"] = "X"
    eq(build(c)["name"], "X\u200b", "padded to Discord's 2 characters")
    c["menu"] = dict(c["menu"], name="Clone Hero: In Menus")
    menu = presence.TrackerState(phase="menu", proc=CHProcess(1, "", 1000.0))
    eq(build(c, menu)["name"], "Clone Hero: In Menus", "each phase has its own")
    for key in ("song.name", "results.name", "menu.name"):
        eq(presets.PRESETS[key][0], ("Clone Hero", "Clone Hero"), f"{key}: the first choice is the game's name")
        eq(presets.index_of(key, "Clone Hero"), 0)
    c["song"]["name"] = "{song} {time}"
    assert presence.uses_live_fields(c, "song"), "live fields count there too"


@test
def config_v10_status_line():
    from chpresence.config import DEFAULTS, SETTINGS_VERSION, Config
    assert "status_display" not in DEFAULTS
    eq([DEFAULTS[phase]["name"] for phase in ("song", "results", "menu")], ["Clone Hero"] * 3)
    d = tempfile.mkdtemp()
    try:
        lines = {"song": {"details": "{song}", "state": "[{instrument}]"},
                 "menu": {"details": "In the Menus", "state": ""}}
        # A status that followed an empty line showed the application's name: now the game's.
        for followed, want in (("details", ("{song}", DEFAULTS["results"]["details"], "In the Menus")),
                               ("state", ("[{instrument}]", DEFAULTS["results"]["state"], "Clone Hero")),
                               ("name", ("Clone Hero", "Clone Hero", "Clone Hero"))):
            p = os.path.join(d, f"{followed}.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump(dict(lines, settings_version=9, status_display=followed), f)
            c = Config(p)
            eq(tuple(c.get(f"{phase}.name") for phase in ("song", "results", "menu")), want,
               f"a status line that followed the {followed} line keeps reading the same")
            assert "status_display" not in c.data, "the old setting is gone"
            eq(c.get("settings_version"), SETTINGS_VERSION)
    finally:
        shutil.rmtree(d)


@test
def config_v13_status_line_always_has_a_name():
    """Until v13 an empty Status Line meant "the Discord application's name",
    which the setup steps had the user make "Clone Hero". They now have it
    "CH Presence", so an empty line becomes the game's name and a chosen one
    stays."""
    from chpresence.config import SETTINGS_VERSION, Config
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "settings.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 12, "song": {"name": ""}, "results": {"name": "{song}"},
                       "menu": {"name": ""}}, f)
        c = Config(p)
        eq([c.get(f"{phase}.name") for phase in ("song", "results", "menu")], ["Clone Hero", "{song}", "Clone Hero"])
        eq(c.get("settings_version"), SETTINGS_VERSION)
    finally:
        shutil.rmtree(d)


@test
def activity_live_fields_and_fallback_art():
    c = cfg()
    c["song"] = dict(c["song"], state="{time} ({progress})", small_text="")
    st = presence.TrackerState(phase="song", proc=CHProcess(1, "", 0.0),
                               song=SongInfo(song="S", artist="A", length_ms=300_000), song_started=100.0)
    act = presence.build_activity(c, st, presence.Extras(source_icon_url="https://i/src.png"), now=190.0)
    eq(act["state"], "1:30 / 5:00 (30%)")
    eq(act["assets"]["large_image"], "https://i/src.png", "no cover -> source icon")
    assert presence.uses_live_fields(c, "song")
    assert not presence.uses_live_fields(cfg(), "song")


@test
def activity_results_and_new_best():
    st = presence.TrackerState(phase="results", proc=CHProcess(1, "", 0.0),
                               result=_stats(score=423_240, hit=992, total=1029, fc=False))
    st.last = st.result
    act = presence.build_activity(cfg(), st, presence.Extras(prev_best_score=400_000), now=5.0)
    eq(act["details"], "Song – Band")
    eq(act["state"], "Result: 96.4% (Expert · Pro Drums · 2x Kick)", "results use the REAL part")
    assert "timestamps" not in act
    eq(act["assets"]["small_text"], "Full stats: 96.4% · ★★★★★ · 423,240")
    c = cfg()
    c["results"] = dict(c["results"], state="[{accuracy}][ · {stars}][ · {fc}][ · {new_best}]",
                        small_text="[{instrument} · {difficulty}][ · {score} pts]")
    act = presence.build_activity(c, st, presence.Extras(prev_best_score=400_000), now=5.0)
    eq(act["state"], "96.4% · ★★★★★ · New Best!")
    eq(act["assets"]["small_text"], "Pro Drums · Expert · 423,240 pts")
    st.result.players[0].modifiers = []
    eq(presence.build_activity(cfg(), st, presence.Extras(), now=5.0)["state"],
       "Result: 96.4% (Expert · Pro Drums)", "no modifiers: just that list item drops")


@test
def activity_menu_and_closed_and_paused():
    st = presence.TrackerState(phase="menu", proc=CHProcess(1, "", 1000.0), last=_stats(song="Prev"),
                               session_songs=1)
    act = presence.build_activity(cfg(), st, presence.Extras(library_size=15213), now=2000.0)
    eq(act["details"], "Choosing Song (1 Play This Session)", "singular for one play")
    eq(act["state"], "Expert · Pro Drums · 2x Kick")
    eq(act["timestamps"], {"start": 1_000_000})
    eq(act["assets"]["large_text"], "Last Played: Prev · 95% (Expert · Pro Drums · 2x Kick)")
    eq(presence.build_activity(cfg(part_source="hide"), st, presence.Extras(), now=2000.0)["assets"]["large_text"],
       "Last Played: Prev · 95%", "a hidden part drops only its own brackets")
    c = cfg()
    c["menu"] = dict(c["menu"], large_text="[{session_songs} Songs Played This Session]")
    eq(presence.build_activity(c, st, presence.Extras(), now=2000.0)["assets"]["large_text"],
       "1 Song Played This Session", "singular for one song")
    st.session_songs = 21
    eq(presence.build_activity(c, st, presence.Extras(), now=2000.0)["assets"]["large_text"],
       "21 Songs Played This Session")
    c = cfg()
    c["menu"] = dict(c["menu"], details="Browsing Song Library", state="[Last played: {last_song}][ · {last_accuracy}]",
                     large_text="Clone Hero[ · {library} songs]")
    act = presence.build_activity(c, st, presence.Extras(library_size=15213), now=2000.0)
    eq(act["state"], "Last played: Prev · 95%")
    eq(act["assets"]["large_text"], "Clone Hero · 15,213 songs")
    first = presence.TrackerState(phase="menu", proc=CHProcess(1, "", 1000.0))
    act = presence.build_activity(cfg(), first, now=2000.0)
    eq(act["details"], "Choosing Song", "nothing played yet: the (N Plays …) part drops")
    assert not act["assets"].get("large_text"), "nothing played yet: no Last Played hover text"
    eq(presence.build_activity(cfg(paused=True), st), None)
    eq(presence.build_activity(cfg(), presence.TrackerState(phase="closed")), None)


@test
def activity_limits_and_buttons():
    c = cfg(buttons={"youtube": True, "spotify": False})
    c["song"] = dict(c["song"], state="{artist}")
    st = presence.TrackerState(phase="song", proc=CHProcess(1, "", 0.0),
                               song=SongInfo(song="X" * 300, artist="Q"), song_started=1.0)
    act = presence.build_activity(c, st, now=2.0)
    eq(len(act["details"]), 128)
    assert act["details"].endswith("…")
    eq(act["state"], "Q\u200b", "1-char state padded to Discord's 2-char minimum")
    eq(act["buttons"], [{"label": "Find on YouTube",
                         "url": "https://www.youtube.com/results?search_query=Q+" + "X" * 300}])


@test
def certificates_fall_back_to_the_system_bundle():
    import ssl

    from chpresence import certs
    saved = (sys.platform, ssl.get_default_verify_paths, os.path.isfile, dict(os.environ))
    present = set()
    try:
        ssl.get_default_verify_paths = lambda: ssl.DefaultVerifyPaths(None, None, "", "", "", "")
        os.path.isfile = lambda path: path in present
        os.environ.pop("SSL_CERT_FILE", None)
        os.environ.pop("SSL_CERT_DIR", None)

        sys.platform = "win32"
        present.add("/etc/ssl/cert.pem")
        eq(certs.use_system_bundle(), None, "Windows uses its own store")

        sys.platform = "linux"
        present.clear()
        eq(certs.use_system_bundle(), None, "no bundle anywhere: nothing to point at")
        assert "SSL_CERT_FILE" not in os.environ

        present.update({"/etc/ssl/cert.pem", "/etc/pki/tls/certs/ca-bundle.crt"})
        eq(certs.use_system_bundle(), "/etc/pki/tls/certs/ca-bundle.crt", "Fedora's bundle, first in the list")
        eq(os.environ["SSL_CERT_FILE"], "/etc/pki/tls/certs/ca-bundle.crt")
        eq(certs.use_system_bundle(), None, "a location already set is left alone")

        os.environ.pop("SSL_CERT_FILE")
        sys.platform = "darwin"
        present.clear()
        present.add("/etc/ssl/cert.pem")
        eq(certs.use_system_bundle(), "/etc/ssl/cert.pem", "macOS")

        os.environ.pop("SSL_CERT_FILE")
        ssl.get_default_verify_paths = lambda: ssl.DefaultVerifyPaths("/etc/ssl/cert.pem", None, "", "", "", "")
        eq(certs.use_system_bundle(), None, "OpenSSL's own default works: nothing changes")
        assert "SSL_CERT_FILE" not in os.environ
    finally:
        sys.platform, ssl.get_default_verify_paths, os.path.isfile = saved[:3]
        os.environ.clear()
        os.environ.update(saved[3])


@test
def link_buttons_are_fixed():
    st = presence.TrackerState(phase="song", proc=CHProcess(1, "", 0.0),
                               song=SongInfo(song="Saurian King", artist="Shadow of Intent"), song_started=1.0)
    youtube = {"label": "Find on YouTube",
               "url": "https://www.youtube.com/results?search_query=Shadow%20of%20Intent+Saurian%20King"}
    spotify = {"label": "Find on Spotify", "url": "https://open.spotify.com/search/Shadow%20of%20Intent%20Saurian%20King"}
    eq(presence.build_activity(cfg(buttons={"youtube": True, "spotify": True}), st, now=2.0)["buttons"],
       [youtube, spotify])
    assert "buttons" not in presence.build_activity(cfg(), st, now=2.0), "both are off by default"
    # Nothing in the settings can change where a button goes or what it says.
    for crafted in ({"youtube": True, "label": "Free Nitro", "url": "https://evil.example", "evil": True},
                    {"youtube": True, "spotify": "yes", "other": {"label": "x", "url": "https://evil.example"}}):
        eq(presence.build_activity(cfg(buttons=crafted), st, now=2.0)["buttons"], [youtube], str(crafted))
    for crafted in ([{"enabled": True, "label": "Free Nitro", "url": "https://evil.example"}], "youtube", None, 1):
        assert "buttons" not in presence.build_activity(cfg(buttons=crafted), st, now=2.0), str(crafted)
    # A song name can't break out of the address: it is encoded.
    odd = presence.TrackerState(phase="song", proc=CHProcess(1, "", 0.0), song_started=1.0,
                                song=SongInfo(song="a&b=c#d/e?f", artist="x y"))
    eq(presence.build_activity(cfg(buttons={"spotify": True}), odd, now=2.0)["buttons"][0]["url"],
       "https://open.spotify.com/search/x%20y%20a%26b%3Dc%23d%2Fe%3Ff")
    eq([(key, label) for key, label, _address in presence.LINK_BUTTONS],
       [("youtube", "Find on YouTube"), ("spotify", "Find on Spotify")])
    assert all(address.startswith(("https://www.youtube.com/", "https://open.spotify.com/"))
               for _key, _label, address in presence.LINK_BUTTONS)


@test
def part_sources():
    st = presence.TrackerState(phase="song", last=_stats(inst="Drums", diff="Hard"))
    eq(presence.resolve_part(cfg(part_source="last"), st).instrument, "Drums")
    eq(presence.resolve_part(cfg(part_source="fixed", fixed_instrument="Bass",
                                 fixed_difficulty="Medium"), st).instrument, "Bass")
    eq(presence.resolve_part(cfg(part_source="hide"), st).instrument, "")
    fixed = dict(part_source="fixed", fixed_instrument="ProDrums")
    eq(presence.resolve_part(cfg(**fixed), st).modifiers, [], "fixed: no modifier unless one is chosen")
    eq(presence.resolve_part(cfg(**fixed, fixed_modifier="DoubleKick"), st).modifiers, ["DoubleKick"])
    eq(presence.resolve_part(cfg(**dict(fixed, fixed_instrument="Bass"), fixed_modifier="DoubleKick"), st).modifiers,
       [], "2x Kick only applies to drums")
    eq(presence.resolve_part(cfg(**dict(fixed, fixed_instrument="Bass"), fixed_modifier="AllStrums"), st).modifiers,
       ["AllStrums"])
    eq(cfg()["part_source"], "last", "default")
    st2 = presence.TrackerState(phase="song", last=_stats(speed=75))
    eq(presence.resolve_part(cfg(part_source="last"), st2).speed, 100, "speed isn't carried into the next song")


# ------------------------------------------------------------------ scoredata

@test
def scorebook_learning():
    rec = scoredata.Record(instrument=4, difficulty=3, accuracy=90, speed=100, stars=5, score=1234)
    book = scoredata.ScoreBook({"aa": scoredata.SongScores(2, [rec])})
    eq(book.best("aa", "SixFret", "Expert"), None, "unknown id -> blank, not a guess")
    eq(book.learn("AA", "SixFret", "Expert", 1234), 4)
    eq(book.best("aa", "SixFret", "Expert").score, 1234)
    eq(book.learn("aa", "SixFret", "Expert", 1234), None, "already known")
    hard = scoredata.Record(instrument=4, difficulty=2, accuracy=80, speed=100, stars=4, score=500)
    eq(book.best_of([hard, rec], "SixFret", "Expert").score, 1234, "best_of picks the part asked for")
    eq(book.best_of([hard, rec], "SixFret", "Hard").score, 500)
    eq(book.best_of([], "SixFret", "Expert"), None, "no records: blank")


# ------------------------------------------------------------------ demo mode

@test
def demo_mode_timeline():
    from chpresence import samples
    t0 = 10_000.0
    run = samples.TestRun.create("Revenge", "Drums", "Hard", ["DoubleKick"], "30", 12, t0)
    eq(run.song.length_ms, 30_000, "shortened to 30 s")
    c = cfg(part_source="last")

    run.step(t0 + 1)
    eq(run.tracker.s.phase, "menu")
    act = presence.build_activity(c, run.tracker.s, run.extras(), t0 + 1)
    eq(act["details"], "Choosing Song (5 Plays This Session)", "a pretend session part-way through")
    eq(act["state"], "Hard · Drums · 2x Kick")
    assert "In menus" in run.label(t0 + 1)

    t_song = run.song_start + 10
    run.step(t_song)
    eq((run.tracker.s.phase, run.tracker.s.song_started), ("song", run.song_start))
    act = presence.build_activity(c, run.tracker.s, run.extras("https://img/cover.jpg"), t_song)
    eq(act["details"], "Revenge – Adrenalized")
    eq(act["state"], "Hard · Drums · 2x Kick", "part comes from the primed previous result")
    eq(act["timestamps"]["end"] - act["timestamps"]["start"], 30_000)
    eq(act["assets"]["small_text"], "Played 11 times. Best result: 94% · ★★★★★ · 101,772")
    eq(run.label(t_song), "Playing Revenge — 0:10 / 0:30")

    t_res = run.song_end + 2
    run.step(t_res)
    eq(run.tracker.s.phase, "results")
    act = presence.build_activity(c, run.tracker.s, run.extras(), t_res)
    eq(act["state"], "Result: 100% (Hard · Drums · 2x Kick)")
    eq(act["assets"]["small_text"], "Full stats: 100% · ★★★★★★★ · 110,622")
    assert not run.finished(t_res)

    assert run.finished(run.end + 0.1)
    run.step(run.end + 0.1)
    eq(run.tracker.s.phase, "menu", "results expire exactly when the run ends")
    eq(presence.build_activity(c, run.tracker.s, run.extras(), run.end + 0.1)["details"],
       "Choosing Song (6 Plays This Session)", "the test song counts")

    g = samples.TestRun.create("Revenge", "Guitar", "Expert", ["AllStrums"], "30", 12, t0)
    g.step(g.song_start + 1)
    eq(presence.build_activity(c, g.tracker.s, g.extras(), g.song_start + 1)["state"],
       "Expert · Lead Guitar · All Strums", "not drum-specific")


@test
def demo_mode_without_results_and_full_length():
    from chpresence import samples
    run = samples.TestRun.create("Saurian King", "ProDrums", "Expert", [], "full", 0, 0.0)
    eq(run.song.length_ms, 326_368)
    run.step(run.song_end + 0.5)
    eq(run.tracker.s.phase, "menu", "results disabled -> straight back to the menus")
    assert run.finished(run.song_end + 1.0)


@test
def tracker_results_disabled():
    tr = presence.Tracker(results_seconds=0)
    proc = CHProcess(3, "x", 0.0)
    s = SongInfo(song="A", artist="X", charter="Y")
    tr.update(10, proc, s, 9.0, None, lambda: None)
    tr.update(200, proc, None, 9.0, 199.0, lambda: _stats(song="A", ts="r"))
    eq(tr.s.phase, "menu", "Show Results After a Song off means no results phase")
    eq(tr.s.last.timestamp, "r", "but the result still updates history")


# ------------------------------------------------------------------ presets / small image / config

@test
def presets_complete_and_rendering():
    from chpresence import presets, samples
    from chpresence.config import DEFAULTS
    now = 1_000_000.0
    ctxs = {ph: presence.build_context(cfg(), *samples.sample(ph, now), now) for ph in ("song", "results", "menu")}
    for key, items in presets.PRESETS.items():
        eq(len(items), 9, f"{key} needs exactly nine presets (+ Custom = ten)")
        phase, field = key.split(".")
        eq(items[0][1], DEFAULTS[phase][field], f"{key}: first preset must be the default")
        eq(presets.index_of(key, DEFAULTS[phase][field]), 0)
        for label, tpl in items:
            out = templates.render(tpl, ctxs[phase])
            assert "{" not in out and "[" not in out, f"{key} / {label!r} left markup: {out!r}"
    eq(presets.index_of("song.details", "my own {song} thing"), 9, "unknown template -> Custom")


@test
def small_source_icon_falls_back_to_badge():
    c = cfg(small_image="source")
    st = presence.TrackerState(phase="song", proc=CHProcess(1, "", 0.0),
                               song=SongInfo(song="S", artist="A"), song_started=1.0, last=_stats())
    src = "https://sources.clonehero.net/icons/ch.png"
    act = presence.build_activity(c, st, presence.Extras(source_icon_url=src), now=2.0)
    eq(act["assets"]["large_image"], src, "no cover: big image falls back to the source icon")
    eq(act["assets"]["small_image"], "prodrums", "so the small image shows the badge, not the same icon")
    act = presence.build_activity(c, st, presence.Extras(art_url="https://img/c.jpg", source_icon_url=src), now=2.0)
    eq(act["assets"]["small_image"], src, "with a cover, the source icon is the small image")


@test
def config_migrates_old_refresh_default():
    from chpresence.config import Config
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "s.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"live_refresh_seconds": 15}, f)                   # a v1 file
        eq(Config(p).get("live_refresh_seconds"), 5)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 2, "live_refresh_seconds": 15}, f)   # chosen in v2
        eq(Config(p).get("live_refresh_seconds"), 15)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"live_refresh_seconds": 30}, f)                   # v1 but user-chosen
        eq(Config(p).get("live_refresh_seconds"), 30)
    finally:
        shutil.rmtree(d)


@test
def config_v3_moves_old_default_text_only():
    from chpresence.config import DEFAULTS, SETTINGS_VERSION, Config
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "s.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 2,
                       "song": {"state": "{artist}[ · {difficulty} {instrument}]",     # v2 default
                                "details": "{song}[ · {difficulty} {instrument}]"},    # v2 preset
                       "menu": {"details": "Hello {last_song}"},                       # typed by user
                       "results": {"small_text": "[{instrument} · {difficulty}][ · {score} pts]"},
                       "part_source": "last"}, f)
        c = Config(p)
        eq(c.get("song.state"), DEFAULTS["song"]["state"])
        eq(c.get("song.details"), "{song}[ · {difficulty} · {instrument}]")
        eq(c.get("menu.details"), "Hello {last_song}", "custom text is never touched")
        eq(c.get("results.small_text"), DEFAULTS["results"]["small_text"])
        eq(c.get("part_source"), "last", "a choice, not text: left alone")
        eq(c.get("settings_version"), SETTINGS_VERSION)
    finally:
        shutil.rmtree(d)


@test
def templates_nest_and_keep_value_brackets():
    r = templates.render
    tpl = "[{difficulty} · {instrument}[ · {modifiers}]]"
    eq(r(tpl, {"difficulty": "Expert", "instrument": "Pro Drums", "modifiers": "2x Kick"}),
       "Expert · Pro Drums · 2x Kick")
    eq(r(tpl, {"difficulty": "Expert", "instrument": "Pro Drums", "modifiers": ""}), "Expert · Pro Drums")
    eq(r(tpl, {"difficulty": "", "instrument": "Pro Drums", "modifiers": "2x Kick"}),
       "Pro Drums · 2x Kick", "a list only needs one item")
    eq(r(tpl, {"difficulty": "", "instrument": "", "modifiers": "2x Kick"}), "",
       "an outer group with every list item empty drops its inner groups too")
    eq(r("[{song}]", {"song": "Intro [Live]"}), "Intro [Live]", "brackets in values aren't groups")
    eq(r("a [b {x}", {"x": "1"}), "a [b 1", "unclosed bracket stays literal")
    eq(r("a ] b", {}), "a ] b")
    eq(r("[{n} songs]", {"n": "1"}), "1 song")
    eq(r("[{n} songs]", {"n": "11"}), "11 songs")
    eq(r("[{n} songs]", {"n": "2,001"}), "2,001 songs")


@test
def template_lists_skip_empty_items():
    r = templates.render
    part = {"difficulty": "Expert", "instrument": "Pro Drums", "modifiers": ""}
    eq(r("[{difficulty} · {instrument} · {modifiers}]", part), "Expert · Pro Drums",
       "no modifiers (a fixed part): just that item goes, not the line")
    eq(r("[{difficulty} · {instrument} · {modifiers}]", dict(part, instrument="")), "Expert")
    eq(r("[{difficulty} · {instrument} · {modifiers}]", dict(part, modifiers="2x Kick")),
       "Expert · Pro Drums · 2x Kick")
    eq(r("[{a} · {b} - {c}]", {"a": "A", "b": "", "c": "C"}), "A · C",
       "an empty item takes the separator after it")
    eq(r("[{a} · {b} - {c}]", {"a": "", "b": "B", "c": "C"}), "B - C")
    eq(r("[{a} · {b} - {c}]", {"a": "A", "b": "B", "c": ""}), "A · B", "no separator left dangling")
    eq(r("[{a} · {b}]", {"a": "", "b": ""}), "", "every item empty: the group goes")
    eq(r("Results: [{accuracy} ({difficulty} · {instrument} · {modifiers})]",
         dict(part, accuracy="96.4%")), "Results: 96.4% (Expert · Pro Drums)")
    eq(r("Results: [{accuracy} ({difficulty} · {instrument})]",
         dict(part, accuracy="")), "Results:", "'(' isn't a separator: accuracy is still required")
    eq(r("[{elapsed} / {length}]", {"elapsed": "", "length": "4:56"}), "",
       "'/' isn't a separator: both halves needed")
    eq(r("[{difficulty} {instrument}]", dict(part, instrument="")), "",
       "a space alone isn't a separator")
    eq(r("[{instrument}][ · {difficulty}]", dict(part, instrument="")), "Expert",
       "a separator left at the start is trimmed")


@test
def template_typos_render_sensibly_and_are_reported():
    r, p = templates.render, templates.problems
    part = {"difficulty": "Expert", "instrument": "Pro Drums", "modifiers": ""}
    typo = "[{difficulty} · {instrument}}{ · {modifiers}]"     # "][" typed as "}{"
    eq(r(typo, part), "Expert · Pro Drums", "stray braces are left out")
    eq(r(typo, dict(part, modifiers="2x Kick")), "Expert · Pro Drums · 2x Kick")
    assert any('"]["' in m.replace("\u2060", "") for m in p(typo)), p(typo)
    eq(r("{{song}}", {"song": "S"}), "S")
    eq(r("[ ({sogn})]", {"song": "S"}), "({sogn})", "unknown fields show as typed, even in groups")
    assert any("{sogn}" in m for m in p("[ ({sogn})]"))
    assert any('"["' in m for m in p("a [b {song}"))
    assert any('"]"' in m for m in p("a ] b"))
    eq(r("q={artist}+{song}", {"artist": "", "song": "S"}, url=True), "q=+S", "URLs keep their text")
    from chpresence import presets
    from chpresence.config import DEFAULTS
    for key, items in presets.PRESETS.items():
        for label, tpl in items:
            eq(p(tpl), [], f"preset {key} / {label!r}")
    for section in ("song", "menu", "results"):
        for key, tpl in DEFAULTS[section].items():
            if isinstance(tpl, str):
                eq(p(tpl), [], f"default {section}.{key}")


@test
def part_lines_render_in_both_part_modes():
    """Part lines (one with a typo) must show the part with a fixed part too,
    where there is no modifier unless one is chosen."""
    from chpresence import samples
    lines = {"song.state": "[{difficulty} · {instrument}}{ · {modifiers}]",
             "menu.state": "[{difficulty} · {instrument} · {modifiers}]",
             "results.state": "Results: [{accuracy} ({difficulty} · {instrument} · {modifiers})]"}
    now = 1_000_000.0
    for mode, want in (("fixed", "Expert · Pro Drums"), ("last", "Expert · Pro Drums · 2x Kick")):
        c = cfg(part_source=mode, fixed_instrument="ProDrums", fixed_difficulty="Expert")
        for key, tpl in lines.items():
            phase = key.split(".")[0]
            ctx = presence.build_context(c, *samples.sample(phase, now), now)
            out = templates.render(tpl, ctx)
            if phase == "results":
                assert out.startswith("Results: ") and "Expert · Pro Drums" in out, (mode, out)
            else:
                eq(out, want, f"{mode} / {key}")


@test
def every_instrument_has_modifiers():
    for inst in chdata.INSTRUMENT_CHOICES:
        mods = chdata.modifier_choices(inst)
        assert mods, f"{inst} has no modifiers to pick"
        for m in mods:
            assert m.lower() in chdata.MODIFIER_NAMES, f"{m} has no display name"
    assert "DoubleKick" in chdata.modifier_choices("ProDrums")
    assert "DoubleKick" not in chdata.modifier_choices("Guitar")
    assert "AllStrums" in chdata.modifier_choices("SixFret")
    assert "Vocals" not in chdata.INSTRUMENT_CHOICES, "not playable in Clone Hero"
    eq(chdata.modifier_name("KickOnly"), "Only Kicks", "the manual's wording")


@test
def previews_follow_the_test_part():
    from chpresence import samples
    now = 1_000_000.0
    part = ("Guitar", "Hard", ["AllStrums"])
    for phase in ("song", "results", "menu"):
        ctx = presence.build_context(cfg(), *samples.sample(phase, now, part=part), now)
        eq(templates.render("[{difficulty} · {instrument} · {modifiers}]", ctx),
           "Hard · Lead Guitar · All Strums", phase)


@test
def config_v4_defaults_and_modifier_choice():
    from chpresence.config import DEFAULTS, SETTINGS_VERSION, Config
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "s.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 3,
                       "song": {"state": "[{difficulty} · {instrument}[ · {modifiers}]]"},          # v3 default
                       "menu": {"details": "Choosing Song ({session_songs} Plays This Session}",   # typed
                                "state": "[{difficulty} · {instrument}[ · {modifiers}]]"},
                       "results": {"state": "Results: {accuracy}[ ({difficulty} · {instrument}[ · {modifiers}])]"},
                       "fixed_double_kick": True,
                       "test": {"song": "Revenge", "instrument": "Drums", "double_kick": True}}, f)
        c = Config(p)
        eq(c.get("song.state"), DEFAULTS["song"]["state"])
        eq(c.get("menu.state"), DEFAULTS["menu"]["state"])
        eq(c.get("results.state"), DEFAULTS["results"]["state"])
        eq(c.get("menu.details"), "Choosing Song ({session_songs} Plays This Session}", "typed text stays")
        eq(c.get("fixed_modifier"), "DoubleKick")
        assert "fixed_double_kick" not in c.data
        eq(c.get("test.modifier"), "DoubleKick")
        assert "double_kick" not in c.get("test")
        eq(c.get("test.song"), "Revenge", "a choice: left alone")
        eq(c.get("settings_version"), SETTINGS_VERSION)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 3, "test": {"instrument": "Guitar", "double_kick": True}}, f)
        eq(Config(p).get("test.modifier"), "", "2x Kick was never shown for guitar")
    finally:
        shutil.rmtree(d)
    r = templates.render
    eq(r(DEFAULTS["menu"]["details"], {"session_songs": "1"}), "Choosing Song (1 Play This Session)")
    eq(r(DEFAULTS["menu"]["details"], {"session_songs": "4"}), "Choosing Song (4 Plays This Session)")
    eq(r(DEFAULTS["menu"]["details"], {"session_songs": ""}), "Choosing Song", "nothing played yet")


@test
def config_v5_title_cases_old_preset_text_only():
    from chpresence import presets
    from chpresence.config import DEFAULTS, SETTINGS_VERSION, Config
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "s.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 4,
                       "menu": {"large_text": "[{session_songs} songs played this session]",   # v4 default
                                "details": "In the menus",                                     # v4 preset
                                "state": "[my {library} songs]"},                              # typed
                       "results": {"small_text": "[{notes} notes]"},                           # v4 preset
                       "song": {"large_text": "[Played {plays} times]"}}, f)
        c = Config(p)
        eq(c.get("menu.large_text"), DEFAULTS["menu"]["large_text"])
        eq(c.get("menu.details"), "In the Menus")
        eq(c.get("menu.state"), "[my {library} songs]", "typed text stays")
        eq(c.get("results.small_text"), "[{notes} Notes]")
        eq(c.get("song.large_text"), "[Played {plays} Times]")
        eq(c.get("settings_version"), SETTINGS_VERSION)
        for key in ("menu.large_text", "menu.details", "results.small_text", "song.large_text"):
            assert presets.index_of(key, c.get(key)) < 9, f"{key} should show as a preset, not Custom"
    finally:
        shutil.rmtree(d)
    r = templates.render
    eq(r("[Played {plays} Times]", {"plays": "1"}), "Played 1 Time", "singular in any case")
    eq(r("[{session_songs} Songs Played This Session]", {"session_songs": "1"}), "1 Song Played This Session")


@test
def config_survives_wrong_types():
    from chpresence.config import DEFAULTS, Config
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "s.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 6, "song": "oops", "live_refresh_seconds": "fast", "paused": "no",
                       "menu": {"enabled": 1, "details": 5}, "buttons": ["x", {"enabled": True, "label": "A"}],
                       "show_progress": False, "results": {"seconds": 12.5}, "someday": {"new": True}}, f)
        c = Config(p)
        eq(c.get("song"), DEFAULTS["song"], "text where a section belongs: defaults")
        eq(c.get("live_refresh_seconds"), 5, "text where a number belongs: default")
        eq(c.get("paused"), False, "text where a switch belongs: default")
        eq(c.get("menu.enabled"), True, "a number where a switch belongs: default")
        eq(c.get("menu.details"), DEFAULTS["menu"]["details"], "a number where text belongs: default")
        eq(c.get("show_progress"), False, "right-typed values still load")
        eq(c.get("results.seconds"), 12, "a decimal where a whole number belongs is rounded down")
        eq(c.get("someday"), {"new": True}, "unknown keys are kept")
        eq(c.get("buttons"), {"youtube": False, "spotify": False},
           "button rows from an old file that weren't the two searches are dropped")
        st = presence.TrackerState(phase="menu", proc=CHProcess(1, "", 1000.0))
        assert presence.build_activity(c.data, st, now=2000.0), "and the card still builds"
        # JSON allows NaN and Infinity; an ID pasted without quotes is a number
        with open(p, "w", encoding="utf-8") as f:
            f.write('{"live_refresh_seconds": NaN, "results": {"seconds": Infinity}, '
                    '"discord_client_id": 1234567890123456789, "fixed_instrument": "Banjo", '
                    '"fixed_difficulty": "Impossible", "test": {"instrument": "Banjo", "length": "9"}}')
        c = Config(p)
        eq(c.load_error, "", "the file still loads")
        eq(c.get("live_refresh_seconds"), 5, "NaN: default")
        eq(c.get("results.seconds"), 30, "Infinity: default")
        eq(c.get("discord_client_id"), "1234567890123456789", "an unquoted Application ID is kept")
        eq((c.get("fixed_instrument"), c.get("fixed_difficulty")), ("ProDrums", "Expert"), "unknown part: default")
        eq((c.get("test.instrument"), c.get("test.length")), ("ProDrums", "full"), "and for Demo Mode's part")
    finally:
        shutil.rmtree(d)


@test
def settings_ini_edit_is_safe():
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "settings.ini")
        # a form feed and a Unicode line separator inside values: not line breaks
        original = "[game]\r\nname = a\x0cb\r\nnote = c\u2028d\r\n[streamer]\r\nsong_export = 0\r\n"
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(original)
        chdata.write_settings_ini(p, {"streamer": {"song_export": "1"}})
        with open(p, encoding="utf-8", newline="") as f:
            eq(f.read(), original.replace("song_export = 0", "song_export = 1"), "only the one value changed")
        with open(p + ".chpresence.bak", encoding="utf-8", newline="") as f:
            eq(f.read(), original, "the backup is the original")
        eq(sorted(os.listdir(d)), ["settings.ini", "settings.ini.chpresence.bak"], "nothing else is left behind")
    finally:
        shutil.rmtree(d)


@test
def config_v6_defaults():
    from chpresence import presets
    from chpresence.config import DEFAULTS, SETTINGS_VERSION, Config
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "s.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 5,
                       "song": {"details": "{song}"},                                          # v5 default
                       "results": {"details": "Finished {song}"},                              # a choice
                       "menu": {"large_text": "[{session_songs} Songs Played This Session]"},  # v5 default
                       "test": {"song": "Embrace", "instrument": "Guitar", "difficulty": "Hard",
                                "modifier": "", "length": "full"}}, f)
        c = Config(p)
        eq(c.get("song.details"), "{song} – {artist}")
        eq(c.get("results.details"), "Finished {song}", "a different choice stays")
        eq(c.get("menu.large_text"), presets.LAST_PLAYED)
        eq(c.get("test.modifier"), "", "a saved Demo Mode part keeps No Modifier")
        eq(c.get("settings_version"), SETTINGS_VERSION)
        eq(DEFAULTS["test"]["modifier"], "DoubleKick")
    finally:
        shutil.rmtree(d)


@test
def builtin_song_covers():
    from chpresence import samples
    eq(len(samples.BUILTIN_ART), 18)
    eq({s.song for s in samples.BUILTIN_SONGS}, set(samples.BUILTIN_ART), "Demo Mode only offers songs with a cover")
    assert all(u.startswith("https://coverartarchive.org/release/") and u.endswith("-500.jpg")
               for u in samples.BUILTIN_ART.values()), "covers come from the Cover Art Archive"
    assert samples.builtin_art("DragonForce", "Troopers of the Stars").startswith("https://")
    eq(samples.builtin_art("dragonforce", "TROOPERS OF THE STARS"),
       samples.builtin_art("DragonForce", "Troopers of the Stars"), "case-insensitive")
    eq(samples.builtin_art("Some Band", "Revenge"), "", "same title, different artist: no cover")
    eq(samples.builtin_art("APG", "Embrace"), "", "a built-in song with no cover there isn't offered")
    eq(samples.builtin_song("Embrace"), samples.SAMPLE_SONG, "and a saved choice of it falls back")
    from chpresence.config import DEFAULTS
    eq(DEFAULTS["test"]["song"], samples.SAMPLE_SONG.song, "the fallback is the default Demo Mode song")


@test
def config_v7_test_songs():
    from chpresence.config import DEFAULTS, SETTINGS_VERSION, Config
    d = tempfile.mkdtemp()
    try:
        for saved, want, why in (("Embrace", "Saurian King", "a song Demo Mode no longer offers moves to the default"),
                                 ("Revenge", "Revenge", "one it still offers stays")):
            p = os.path.join(d, f"{saved}.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"settings_version": 6, "test": {"song": saved, "instrument": "Guitar", "difficulty": "Hard",
                                                           "modifier": "", "length": "30"}}, f)
            c = Config(p)
            eq(c.get("test.song"), want, why)
            eq((c.get("test.instrument"), c.get("test.length")), ("Guitar", "30"), "the rest of the part stays")
            eq(c.get("settings_version"), SETTINGS_VERSION)
        eq(DEFAULTS["test"]["song"], "Saurian King")
    finally:
        shutil.rmtree(d)


@test
def config_v8_defaults():
    from chpresence import presets
    from chpresence.config import DEFAULTS, SETTINGS_VERSION, Config
    spotify = {"enabled": True, "label": "Find on Spotify", "url": "https://open.spotify.com/search/{artist}%20{song}"}
    eq(DEFAULTS["buttons"], {"youtube": False, "spotify": False})
    eq((DEFAULTS["results"]["seconds"], DEFAULTS["start_hidden"], DEFAULTS["log_file"]), (30, False, True))
    youtube = {"enabled": True, "label": "Find on YouTube", "url": "https://www.youtube.com/results?search_query={artist}+{song}"}
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "old-defaults.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 7, "results": {"seconds": 60}, "start_hidden": True,
                       "buttons": [youtube, {"enabled": False, "label": "", "url": ""}],
                       "menu": {"large_text": "Last Played: {last_song} · {last_accuracy} "
                                              "({difficulty} · {instrument} · {modifiers})"}}, f)
        c = Config(p)
        eq(c.get("results.seconds"), 30, "results at the old default follow the new one")
        eq(c.get("start_hidden"), False, "so does opening the window on launch")
        eq(c.get("buttons"), {"youtube": True, "spotify": False},
           "v12: a button that was on and still a search stays on; the empty row is off")
        eq(c.get("menu.large_text"), presets.LAST_PLAYED, "the hand-written Last Played line becomes the preset")
        eq(presets.index_of("menu.large_text", c.get("menu.large_text")), 0, "so the dropdown shows it")
        eq((c.get("log_file"), c.get("settings_version")), (True, SETTINGS_VERSION))

        p = os.path.join(d, "choices.json")
        mine = {"enabled": True, "label": "My Site", "url": "https://example.com"}
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 7, "results": {"seconds": 45}, "start_hidden": False, "log_file": False,
                       "buttons": [youtube, mine], "menu": {"large_text": "Clone Hero"}}, f)
        c = Config(p)
        eq((c.get("results.seconds"), c.get("start_hidden"), c.get("log_file")), (45, False, False), "choices stay")
        eq((c.get("buttons"), c.get("menu.large_text")), ({"youtube": True, "spotify": False}, "Clone Hero"),
           "v12: a button with an address of its own is dropped")
        p = os.path.join(d, "both.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 11, "buttons": [dict(youtube, label="Renamed"), spotify]}, f)
        eq(Config(p).get("buttons"), {"youtube": True, "spotify": True}, "v12: both searches on carry over")
        p = os.path.join(d, "new.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 12, "buttons": {"youtube": "yes", "spotify": True, "url": "https://x"}}, f)
        c = Config(p)
        eq((c.get("buttons.youtube"), c.get("buttons.spotify")), (False, True), "a switch that isn't true/false is off")
    finally:
        shutil.rmtree(d)


@test
def config_v9_hovers():
    from chpresence import presets
    from chpresence.config import DEFAULTS, SETTINGS_VERSION, Config
    eq((DEFAULTS["song"]["small_text"], DEFAULTS["results"]["small_text"]), (presets.SONG_HOVER, presets.RESULTS_HOVER))
    eq(presets.index_of("song.small_text", presets.SONG_HOVER), 0, "the first choice in its dropdown")
    eq(presets.index_of("results.small_text", presets.RESULTS_HOVER), 0, "and so is the results one")
    r = templates.render
    best = {"plays": "12", "best_accuracy": "93%", "best_stars": "★★★★★", "best_score": "388,120"}
    eq(r(presets.SONG_HOVER, best), "Played 12 times. Best result: 93% · ★★★★★ · 388,120")
    eq(r(presets.SONG_HOVER, dict(best, plays="1")), "Played 1 time. Best result: 93% · ★★★★★ · 388,120")
    eq(r(presets.SONG_HOVER, dict.fromkeys(best, "")), "", "a first play shows nothing, not an empty sentence")
    eq(r(presets.RESULTS_HOVER, {"accuracy": "96.4%", "stars": "★★★★★", "score": "423,240"}),
       "Full stats: 96.4% · ★★★★★ · 423,240")
    d = tempfile.mkdtemp()
    try:
        cases = (("old defaults", "[{instrument}][ · {difficulty}][ · {modifiers}][ · Best {best_accuracy}]",
                  "[{accuracy}][ · {stars}]", presets.SONG_HOVER, presets.RESULTS_HOVER),
                 ("typed without brackets",
                  "Played {plays} times. (Best result: {best_accuracy} · {best_stars} · {best_score})",
                  "Full stats: {accuracy} · {stars} · {score}", presets.SONG_HOVER, presets.RESULTS_HOVER),
                 ("other choices", "[{instrument}]", "[{score} pts]", "[{instrument}]", "[{score} pts]"))
        for name, song, results, want_song, want_results in cases:
            p = os.path.join(d, f"{name}.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"settings_version": 8, "song": {"small_text": song}, "results": {"small_text": results}}, f)
            c = Config(p)
            eq((c.get("song.small_text"), c.get("results.small_text")), (want_song, want_results), name)
            eq(c.get("settings_version"), SETTINGS_VERSION)
        # v11: the default lost the brackets round its best result; an edited line stays
        bracketed = "[Played {plays} times.][ (Best result: {best_accuracy} · {best_stars} · {best_score})]"
        for name, saved, want in (("the v10 default", bracketed, presets.SONG_HOVER),
                                  ("an edited line", bracketed + " !", bracketed + " !")):
            p = os.path.join(d, f"v10 {name}.json")
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"settings_version": 10, "song": {"small_text": saved}}, f)
            eq(Config(p).get("song.small_text"), want, name)
    finally:
        shutil.rmtree(d)


@test
def third_party_notices_ship():
    from chpresence import REPO_URL, licenses
    eq(REPO_URL, "https://github.com/DraconicMatty/CH_Presence", "the repository's name has no Discord mark in it")
    notices = licenses.bundled_notices()
    assert len(notices) > 40, len(notices)
    eq({notice.group for notice in notices}, {"Inside Qt", "Inside Python"})
    names = {notice.name for notice in notices}
    for name in ("Freetype 2", "LibPNG", "LibJPEG-turbo", "PCRE2", "HarfBuzz-NG", "The Public Suffix List",
                 "Data Compression Library (zlib)", "Software Incorporated in Python"):
        assert name in names, name
    eq(len({notice.path for notice in notices}), len(notices), "one file each")
    for notice in notices:
        assert notice.license_id and notice.note.endswith("."), notice
        with open(notice.path, encoding="utf-8") as f:
            text = f.read()
        assert len(text) > 200 and "(no license text given)" not in text, notice.name
        assert text.startswith(notice.name), notice.name
    with open(os.path.join(licenses.licenses_dir(), "third_party", "index.json"), encoding="utf-8") as f:
        eq(sorted(json.load(f)["versions"]), ["python", "qt"], "the index says which versions the notices are for")


@test
def log_paths_hide_the_home_folder():
    from chpresence import logfile
    home = os.path.expanduser("~")
    eq(logfile.short(os.path.join(home, "AppData", "songcache.bin")), os.path.join("~", "AppData", "songcache.bin"))
    elsewhere = os.path.join(os.path.dirname(home), "Shared", "songcache.bin")
    eq(logfile.short(elsewhere), elsewhere, "paths outside the home folder are left alone")
    eq(logfile.short(home + "2" + os.sep + "x"), home + "2" + os.sep + "x", "a folder that only starts like home")


@test
def log_file_switch():
    import logging

    from chpresence import logfile
    real_state_dir = logfile.state_dir
    d = tempfile.mkdtemp()
    first, second = os.path.join(d, "a"), os.path.join(d, "b")
    os.makedirs(first)
    os.makedirs(second)
    logger = logging.getLogger("chpresence.test")
    try:
        logfile.state_dir = lambda: first
        log = os.path.join(first, "CHPresence.log")
        eq(logfile.path(), log)
        logfile.enable(True)
        assert not os.path.exists(log), "no file until there is something to write"
        logger.warning("one")
        logfile.enable(True)                        # the same answer again changes nothing
        logger.warning("two")
        with open(log, encoding="utf-8") as f:
            text = f.read()
        assert "one" in text and "two" in text and text.count("\n") == 2, text
        logfile.enable(False)
        logger.warning("three")
        with open(log, encoding="utf-8") as f:
            eq(f.read(), text, "nothing is written while it's off, and the old file is kept")
        logfile.state_dir = lambda: second          # settings moved: the log follows
        logfile.enable(True)
        logger.warning("four")
        home = os.path.expanduser("~")
        logger.warning("couldn't open %s", os.path.join(home, "Games", "x.ini"))
        logger.warning("or %s", home.replace("\\", "/") + "/y.ini")
        with open(os.path.join(second, "CHPresence.log"), encoding="utf-8") as f:
            text = f.read()
        assert "four" in text
        assert home not in text and home.replace("\\", "/") not in text, "the home folder is written as ~"
        assert "~" + os.sep + os.path.join("Games", "x.ini") in text and "~/y.ini" in text, text
    finally:
        logfile.enable(False)
        logfile.state_dir = real_state_dir
        shutil.rmtree(d)


@test
def album_art_lookup():
    import urllib.error
    import urllib.parse

    from chpresence import REPO_URL, __version__, artwork

    def recording(title, credit, *releases):
        return {"title": title, "artist-credit": credit, "releases": list(releases)}

    def release(group, title, kind="Album", secondary=()):
        return {"title": title, "status": "Official",
                "release-group": {"id": group, "primary-type": kind, "secondary-types": list(secondary)}}

    def covers(name):
        base = f"http://coverartarchive.org/release/{name}/1"
        return {"images": [{"front": False, "image": f"{base}0.jpg", "thumbnails": {"500": f"{base}0-500.jpg"}},
                           {"front": True, "image": f"{base}.jpg", "thumbnails": {"500": f"{base}-500.jpg"}}]}

    def busy(retry_after="0"):
        return urllib.error.HTTPError("https://musicbrainz.org", 503, "busy", {"Retry-After": retry_after}, None)

    band = [{"name": "The Band", "joinphrase": " feat. "}, {"name": "Guest"}]
    rec_url, album_url, caa = (f"{artwork.MB_API}/recording?", f"{artwork.MB_API}/release-group?",
                               f"{artwork.CAA}/release-group/")
    web: dict = {}            # address prefix -> the answer, or a list of answers in turn
    asked: list[str] = []

    def fake_get(url):
        asked.append(url)
        for prefix, answer in web.items():
            if url.startswith(prefix):
                if isinstance(answer, list):
                    answer = answer.pop(0) if len(answer) > 1 else answer[0]
                if isinstance(answer, Exception):
                    raise answer
                return answer
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

    eq(artwork.USER_AGENT, f"CHPresence/{__version__} ( {REPO_URL} )", "MusicBrainz's format, with a contact")
    eq(artwork._phrase('AC/DC "Live"'), '"AC\\/DC \\"Live\\""', "Lucene's special characters are escaped")
    real_get, real_interval = artwork._get_json, artwork.MB_INTERVAL
    artwork._get_json, artwork.MB_INTERVAL = fake_get, 0.0
    d = tempfile.mkdtemp()
    try:
        def finder(name="art.json"):
            return artwork.ArtworkFinder(os.path.join(d, name))

        # the album named in the chart wins over a live album and another band's song
        album_cover = "https://coverartarchive.org/release/rel-album/1-500.jpg"
        live_cover = "https://coverartarchive.org/release/rel-live/1-500.jpg"
        other = recording("Song", [{"name": "Someone Else"}], release("rg-other", "The Album"))
        live = release("rg-live", "Live in Tokyo", secondary=["Live"])
        web.update({rec_url: {"recordings": [recording("Song", band, live, release("rg-album", "The Album")), other]},
                    caa + "rg-album": covers("rel-album"), caa + "rg-live": covers("rel-live"),
                    caa + "rg-other": covers("rel-other")})
        f = finder()
        eq(f.lookup("The Band", "Song (2x Kick)", "The Album"), album_cover, "the front cover's 500px image, https")
        eq(urllib.parse.parse_qs(asked[0].split("?")[1])["query"], ['recording:"Song" AND artist:"The Band"'],
           "searched by cleaned title and artist")
        eq(asked[1:], [caa + "rg-album"], "only the best album was asked for a cover")
        eq(f.cached("the band", "SONG"), (True, album_cover))
        n = len(asked)
        f.lookup("The Band", "Song", "The Album")
        eq(len(asked), n, "a cached song isn't looked up again")
        eq(finder().cached("The Band", "Song")[0], True, "and the cache survives a restart")

        # no cover for the best album: the next one's is used
        del web[caa + "rg-album"]
        eq(finder("b.json").lookup("The Band", "Song", "The Album"), live_cover)

        # the recording isn't in MusicBrainz, the album is
        web.clear()
        web.update({rec_url: {"recordings": []},
                    album_url: {"release-groups": [
                        {"id": "rg-wrong", "title": "The Album", "artist-credit": [{"name": "Someone Else"}]},
                        {"id": "rg-album", "title": "The Album", "artist-credit": band[:1]}]},
                    caa + "rg-album": covers("rel-album"), caa + "rg-wrong": covers("rel-wrong")})
        del asked[:]
        eq(finder("c.json").lookup("The Band", "Deep Cut", "The Album (Deluxe)"), album_cover, "found by album")
        eq(urllib.parse.parse_qs(asked[1].split("?")[1])["query"], ['releasegroup:"The Album" AND artist:"The Band"'])

        # nothing anywhere: a miss, remembered
        web.clear()
        web.update({rec_url: {"recordings": []}, album_url: {"release-groups": []}})
        f = finder("d.json")
        eq(f.lookup("The Band", "Song", "The Album"), None)
        eq(f.cached("The Band", "Song"), (True, None), "a real miss is remembered")

        # MusicBrainz is busy: asked again, and a lookup that never got through isn't a miss
        web.clear()
        found = {"recordings": [recording("Song", band, release("rg-album", "The Album"))]}
        web.update({rec_url: [busy(), busy(), found], caa + "rg-album": covers("rel-album")})
        del asked[:]
        eq(finder("e.json").lookup("The Band", "Song", "The Album"), album_cover, "a busy answer is asked again")
        eq(sum(u.startswith(rec_url) for u in asked), 3)
        web.clear()
        web.update({rec_url: busy(), album_url: busy("999")})
        del asked[:]
        f = finder("f.json")
        t0 = time.time()
        eq(f.lookup("The Band", "Song", "The Album"), None)
        eq(len(asked), 2 * artwork.MB_TRIES, "each search gives up after MB_TRIES")
        eq(f.cached("The Band", "Song"), (False, None), "an outage isn't remembered as a miss")
        assert time.time() - t0 < (artwork.MB_TRIES - 1) * artwork.MB_MAX_PAUSE + 5, "a long Retry-After is capped"

        # a cache written before v0.1.10 holds other catalogues' links: looked up again
        old = os.path.join(d, "old.json")
        with open(old, "w", encoding="utf-8") as fh:
            json.dump({artwork.ArtworkFinder.key("The Band", "Song"): {"url": "https://old.example/c.jpg", "t": 1}}, fh)
        eq(artwork.ArtworkFinder(old).cached("The Band", "Song"), (False, None), "old entries are dropped")
    finally:
        artwork._get_json, artwork.MB_INTERVAL = real_get, real_interval
        shutil.rmtree(d)


@test
def local_album_art_and_webhook_upload():
    import http.server
    import threading

    from chpresence import localart
    d = tempfile.mkdtemp()
    try:
        song = os.path.join(d, "Band - Song")
        os.makedirs(song)
        art = os.path.join(song, "Album.JPG")                           # odd case on purpose
        with open(art, "wb") as f:
            f.write(b"\xff\xd8fakejpeg")
        open(os.path.join(song, "notes.chart"), "w").close()
        eq(localart.find_album_art(os.path.join(song, "notes.chart")), art)
        eq(localart.find_album_art(song), art)
        eq(localart.find_album_art(os.path.join(d, "x.sng")), "", "packed songs are skipped")
        assert localart.valid_webhook("https://discord.com/api/webhooks/123/abc-DEF_1")
        assert localart.valid_webhook("https://canary.discord.com/api/webhooks/123/abc")
        assert not localart.valid_webhook("https://evil.example/api/webhooks/123/abc")

        seen = []

        class Hook(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                seen.append((self.path, self.headers["Content-Type"], body))
                ok = b"fakejpeg" in body and b"payload_json" in body
                self.send_response(200 if ok else 400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(json.dumps({"attachments": [
                    {"url": "https://cdn.discordapp.com/attachments/1/2/cover.jpg?ex=1"}]}).encode())

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), Hook)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        orig = localart.valid_webhook
        localart.valid_webhook = lambda u: True          # the mock is plain http on localhost
        try:
            wa = localart.WebhookArt(os.path.join(d, "cache.json"))
            hook = f"http://127.0.0.1:{srv.server_port}/api/webhooks/1/tok"
            url = wa.upload(hook, art)
            eq(url, "https://cdn.discordapp.com/attachments/1/2/cover.jpg?ex=1")
            assert seen[0][0].endswith("?wait=true"), seen[0][0]
            assert seen[0][1].startswith("multipart/form-data"), seen[0][1]
            eq(wa.upload(hook, art), url, "reused from the cache")
            eq(len(seen), 1, "no second upload within the reuse window")
            eq(localart.WebhookArt(os.path.join(d, "cache.json")).cached(art), url, "cache survives restarts")
            eq(wa.upload("http://127.0.0.1:1/api/webhooks/1/tok", os.path.join(song, "notes.chart")), None,
               "unreachable webhook -> None, no exception")
        finally:
            localart.valid_webhook = orig
            srv.shutdown()
    finally:
        shutil.rmtree(d)


# ------------------------------------------------------------------ robustness

@test
def unix_socket_poll_does_not_block():
    """The macOS/Linux connection check must answer at once: with a timeout on
    the socket, a non-blocking recv would wait the timeout out."""
    import socket
    import time

    from chpresence import discord_ipc
    ours, theirs = socket.socketpair()
    try:
        ours.settimeout(3.0)
        conn = object.__new__(discord_ipc._UnixSocket)
        conn.s = ours
        t0 = time.monotonic()
        eq(conn.available(), 0, "nothing to read")
        assert time.monotonic() - t0 < 0.5, "available() waited instead of answering"
        theirs.sendall(b"x")
        time.sleep(0.05)
        eq(conn.available(), 1, "data waiting")
        eq(ours.recv(1), b"x", "peeked, not consumed")
        theirs.close()
        time.sleep(0.05)
        try:
            conn.available()
            raise AssertionError("a closed socket must raise")
        except ConnectionError:
            pass
    finally:
        ours.close()
    assert discord_ipc.valid_client_id("123456789012345678")
    assert not discord_ipc.valid_client_id("１２３４５６７８９０１２３４５６７８"), "full-width digits aren't an ID"
    assert not discord_ipc.valid_client_id("12345")


@test
def unreadable_settings_file_is_kept():
    from chpresence.config import DEFAULTS, SETTINGS_VERSION, Config
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "s.json")
        broken = '{"discord_client_id": "123456789012345678",}'
        for content in (broken, "[]"):
            with open(p, "w", encoding="utf-8") as f:
                f.write(content)
            if os.path.exists(p + ".bad"):
                os.remove(p + ".bad")
            c = Config(p)
            assert c.load_error and "s.json.bad" in c.load_error, c.load_error
            eq(c.get("song.details"), DEFAULTS["song"]["details"], "defaults are used")
            c.save()                                    # what Quit does
            eq(chdata.read_text(p + ".bad"), content, "the unreadable file survives the next save")
        for version in ("6", None, True, 2.5):
            with open(p, "w", encoding="utf-8") as f:
                json.dump({"settings_version": version, "paused": True}, f)
            c = Config(p)
            eq((c.load_error, c.get("paused"), c.get("settings_version")), ("", True, SETTINGS_VERSION),
               f"settings_version {version!r} loads")
    finally:
        shutil.rmtree(d)


@test
def settings_outside_their_choices_fall_back():
    from chpresence.config import Config
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "s.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"settings_version": 6, "large_image": "Album", "activity_type": "watching",
                       "part_source": "", "small_image": "source", "live_refresh_seconds": 1,
                       "results": {"seconds": 9999},
                       "buttons": [{"enabled": "yes", "label": 5, "url": "https://example.com"}]}, f)
        c = Config(p)
        eq(c.get("large_image"), "album", "an unknown choice becomes the default")
        eq(c.get("activity_type"), "playing")
        eq(c.get("part_source"), "last")
        eq(c.get("small_image"), "source", "a valid choice is kept")
        eq(c.get("live_refresh_seconds"), 5, "below the range: the lowest allowed")
        eq(c.get("results.seconds"), 600, "above the range: the highest allowed")
        eq(c.get("buttons"), {"youtube": False, "spotify": False},
           "an old button row with an address of its own is dropped")
    finally:
        shutil.rmtree(d)


@test
def damaged_data_files_degrade():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import fixtures

    from chpresence import artwork, localart
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "songcache.bin")
        fixtures.write_songcache(p, [dict(song=f"Song {i}", artist="Band", album="LP", genre="Rock", year="1999",
                                          charter="Someone", playlist="Set", length_ms=180_000, icon="x")
                                     for i in range(40)])
        with open(p, "rb") as f:
            whole = f.read()
        eq(len(songcache.parse(p)), 40)
        for cut in (40, len(whole) // 3, len(whole) - 10):      # in the tables, mid-records, in the last checksum
            with open(p, "wb") as f:
                f.write(whole[:cut])
            got = songcache.parse(p)                            # must not raise
            assert len(got) < 40 and all(len(e.checksum) == 32 for e in got), (cut, len(got))

        s = os.path.join(d, "scorestats.json")
        for content in ('{"players": 5}', '{"song_name": 5, "players": [{"modifiers": "DoubleKick", "score": 1e999}]}'):
            with open(s, "w", encoding="utf-8") as f:
                f.write(content)
            st = chdata.parse_scorestats(s)
            assert st is not None and st.song == "", content
            assert all(pl.modifiers == [] and pl.score == 0 for pl in st.players), content

        for name, cls in (("art.json", artwork.ArtworkFinder), ("hook.json", localart.WebhookArt)):
            c = os.path.join(d, name)
            with open(c, "w", encoding="utf-8") as f:
                f.write('["not", "a", "cache"]')
            cls(c)                                              # must not raise
        eq(artwork.ArtworkFinder(os.path.join(d, "art.json")).cached("Band", "Song"), (False, None))
        eq(localart.WebhookArt(os.path.join(d, "hook.json")).cached(p), None)

        ini = os.path.join(d, "settings.ini")
        with open(ini, "wb") as f:
            f.write(b"[game]\r\npath = caf\xe9\r\n[streamer]\r\nsong_export = 0\r\n")
        chdata.write_settings_ini(ini, {"streamer": {"song_export": "1"}})
        with open(ini, "rb") as f:
            eq(f.read(), b"[game]\r\npath = caf\xe9\r\n[streamer]\r\nsong_export = 1\r\n",
               "bytes that aren't UTF-8 pass through untouched")
        book = scoredata.ScoreBook({}, {"guitar": "x", "bass": 3, 7: 1, "keys": True})
        eq(book.ids.get("bass"), 3, "learned ids of the wrong type are ignored")
        assert "guitar" not in book.ids and "keys" not in book.ids
    finally:
        shutil.rmtree(d)


@test
def text_edge_cases():
    from chpresence import artwork
    from chpresence.markup import strip_markup
    eq(strip_markup("Cut&copy"), "Cut&copy", "a bare entity name is just text")
    eq(strip_markup("Rock &amp; Roll &#39;n&#x27; <b>Soul</b>"), "Rock & Roll 'n' Soul")
    r = templates.render
    eq(r("{song}[ · {plays} Times]", {"song": "Level 1 Times Square", "plays": "3"}), "Level 1 Times Square · 3 Times",
       "a 1 inside a title isn't a count")
    eq(r("Browsing [{library} ]Songs", {"library": "1"}), "Browsing 1 Song", "a count of 1, across a group")
    eq(r("[{plays} plays]", {"plays": "1"}), "1 play")
    eq(r("[{plays} plays]", {"plays": "11"}), "11 plays")
    eq(presence.fmt_pct(99.96), "99.9%", "never rounded up to 100%")
    eq(presence.fmt_pct(100.0), "100%")
    eq(presence.fmt_pct(96.398), "96.4%")
    eq(presence.fmt_pct(98.0), "98%")
    assert artwork._norm("ヨルシカ") and artwork._norm("Кино"), "names without Latin letters keep an identity"
    assert artwork.ArtworkFinder.key("ヨルシカ", "春泥棒") != artwork.ArtworkFinder.key("Кино", "Группа крови")
    eq(artwork._score("ヨルシカ", "春泥棒", "ヨルシカ", "春泥棒"), 1.0)
    eq(artwork._score("X", "Los Angeles", "X Ambassadors", "Renegades"), 0.0, "a longer name's other song isn't theirs")
    eq(artwork._score("Muse", "Hysteria", "Muse", "Uprising"), 0.3, "the same artist's other song still is")
    eq(artwork._score("Beyoncé", "Halo", "Beyonce", "Halo"), 1.0, "accents don't matter")


@test
def results_off_never_flashes():
    tr = presence.Tracker(results_seconds=0)
    proc = CHProcess(1, "", 1000.0)
    tr.prime(None, None)
    song = SongInfo(song="A", artist="B")
    tr.update(1010.0, proc, song, 1005.0, None, lambda: None)
    # the result file's time is a moment AHEAD of "now" (clock sampled before the scan)
    tr.update(1100.0, proc, song, 1005.0, 1100.4, lambda: _stats(song="A"))
    eq(tr.s.phase, "song", "no results phase with results off")
    eq(tr.s.session_songs, 1, "the song still counts")


# ------------------------------------------------------------------ fixtures (run anywhere)

@test
def fixture_songcache_roundtrip():
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import fixtures
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "songcache.bin")
        songs = [dict(song="Coalescence & Segmentation", artist="ExileLord", album="Neural Noise",
                      genre="Suffering", year="2021", charter="<color=#ff0000>Exile</color>Lord",
                      playlist="Clone Hero", length_ms=1_200_000, icon="ch")]
        songs += [dict(song=f"Song {i}", artist=f"Band {i % 7}", album="LP", genre="Rock",
                       year="1999", charter="Someone", playlist="Set", length_ms=180_000 + i, icon="x")
                  for i in range(300)]                          # long tables -> 2-byte varints
        fixtures.write_songcache(p, songs)
        entries = songcache.parse(p)
        eq(len(entries), 301)
        e = entries[0]
        eq((e.song, e.artist, e.album, e.year, e.charter, e.length_ms, e.icon),
           ("Coalescence & Segmentation", "ExileLord", "Neural Noise", "2021", "ExileLord", 1_200_000, "ch"))
        eq(e.checksum, fixtures.checksum_for(songs[0]["song"], songs[0]["artist"], songs[0]["charter"]))
        eq(entries[-1].length_ms, 180_299)
        idx = songcache.SongIndex(entries)
        eq(idx.find("coalescence & segmentation", "EXILELORD", "ExileLord").album, "Neural Noise")

        sp = os.path.join(d, "scoredata.bin")
        fixtures.write_scoredata(sp, {e.checksum: (7, [(9, 3, 93, 100, 6, 412_880), (9, 3, 90, 100, 5, 400_000),
                                                       (8, 2, 99, 100, 7, 500_000)])})
        book = scoredata.ScoreBook(scoredata.parse(sp))
        best = book.best(e.checksum, "ProDrums", "Expert")
        eq((best.score, best.accuracy, best.stars), (412_880, 93, 6))
        eq(book.song(e.checksum).plays, 7)
        eq(book.best(e.checksum, "Drums", "Hard").score, 500_000)
    finally:
        shutil.rmtree(d)


# ------------------------------------------------------------------ real data

def _real(path):
    p = os.path.join(CH_INSTALL, path)
    return p if os.path.exists(p) else None


@test
def real_songcache_and_scores_join():
    cache = _real(os.path.join("GameData", "songcache.bin")) if CH_INSTALL else None
    if not cache:
        print("        (skipped: no Clone Hero install given, or it has no GameData\\songcache.bin)")
        return
    entries = songcache.parse(cache)
    assert entries, "the song cache parsed"
    assert all(e.song and len(e.checksum) == 32 for e in entries), "every song has a title and a checksum"
    idx = songcache.SongIndex(entries)
    first = entries[0]
    assert idx.find(first.song, first.artist, first.charter, first.path) is not None
    sd = _real(os.path.join("GameData", "scoredata.bin"))
    if sd:
        scores = scoredata.parse(sd)
        assert scores, "scoredata parsed"
        joined = sum(1 for e in entries if e.checksum in scores)
        assert joined, "no saved score matches a song in the cache"
        print(f"        songcache {len(entries):,} songs; scoredata {len(scores):,}; joined {joined:,}")


@test
def real_scorestats():
    p = _real(os.path.join("PlayerData", "scorestats.json")) if CH_INSTALL else None
    if not p:
        print("        (skipped)")
        return
    st = chdata.parse_scorestats(p)
    pl = st.player()
    assert pl and pl.instrument and pl.difficulty and pl.total_notes > 0
    eq(chdata.instrument_name("ProDrums"), "Pro Drums")
    eq(chdata.modifier_name("DoubleKick"), "2x Kick")


@test
def real_sources():
    unity = chdata.unity_data_dir()             # only read when a real install was asked for
    if not CH_INSTALL or not os.path.exists(os.path.join(unity, "sources.txt")):
        print("        (skipped)")
        return
    src = scoredata.Sources(unity)
    eq(src.name("rb3dlc"), "Rock Band 3 DLC")
    eq(src.icon_url("CH"), "https://sources.clonehero.net/icons/ch.png")


if __name__ == "__main__":
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
