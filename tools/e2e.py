"""End-to-end test: a fake Clone Hero + the mock Discord + the real Engine.

    python tools/e2e.py

The stand-ins come from tools/staging.py: a renamed ping.exe is the game
process, so process detection and folder discovery run for real, and the
script writes currentsong.txt / scorestats.json the way Clone Hero does. It
then checks what reaches the mock Discord pipe. No window is involved (see
tools/test_ui.py for that), and nothing is read from or written to a real
install, the real settings or the web.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import fixtures
from PySide6.QtCore import QCoreApplication
from staging import SONGS, FakeCloneHero, fake_cover, pump, sandbox, start_mock_discord, stub_art_lookup

from chpresence import samples, scoredata
from chpresence.config import Config
from chpresence.engine import Engine


def wait_activity(mock, pred, timeout=20.0, what=""):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        pump(0.25)
        if mock.activities and pred(mock.activities[-1][1]):
            return mock.activities[-1][1]
    last = mock.activities[-1][1] if mock.activities else None
    raise AssertionError(f"timed out waiting for {what}; last activity: {json.dumps(last, ensure_ascii=False)}")


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="chp_e2e_")
    unity = os.path.join(tmp, "unity")
    game = FakeCloneHero(os.path.join(tmp, "Clone Hero"), unity)
    game.finish(2, instrument="Drums", difficulty="Hard", ago=3600)      # a result from an earlier session
    # Saved bests for the first song: 412,880 on Expert Pro Drums (id 9) and 50,000 on Hard Drums (id 8).
    first = fixtures.checksum_for(SONGS[0]["song"], SONGS[0]["artist"], SONGS[0]["charter"])
    fixtures.write_scoredata(os.path.join(game.gdata, "scoredata.bin"),
                             {first: (7, [(9, 3, 93, 100, 6, 412_880), (8, 2, 80, 100, 4, 50_000)])})
    mock = start_mock_discord()
    game.start()
    _app = QCoreApplication(sys.argv[:1])      # kept alive for the Engine's timers and signals
    state = sandbox(tmp, unity)
    cfg = Config(os.path.join(state, "settings.json"))
    cfg.set("discord_client_id", "123456789012345678")
    cfg.set("results", dict(cfg.get("results"), seconds=6))
    eng = Engine(cfg)
    eng.sources = scoredata.Sources(unity)
    stub_art_lookup(eng)
    ok = False
    t0 = time.monotonic()

    def log(stage: str, *text) -> None:
        print(f"[{time.monotonic() - t0:5.1f}s] {stage:9}", *text)

    try:
        eng.start()

        a = wait_activity(mock, lambda a: a and a.get("details") == "Choosing Song",
                          what="menu (nothing played this session yet)")
        log("menu", json.dumps(a, ensure_ascii=False))
        assert eng.data_dir == game.pdata, (eng.data_dir, game.pdata)
        assert a["state"] == "Hard · Drums · 2x Kick", a["state"]      # the part from the earlier session
        assert a["timestamps"]["start"] > 0

        game.play(0)
        started = os.path.getmtime(game.cur)
        a = wait_activity(mock, lambda a: a and a.get("details") == "Saurian King – Shadow of Intent", what="song")
        log("song", json.dumps(a, ensure_ascii=False))
        assert a["state"] == "Hard · Drums · 2x Kick", a["state"]
        ts = a["timestamps"]
        assert abs(ts["start"] / 1000 - started) < 1.5, (ts, started)
        assert ts["end"] - ts["start"] == 326_368, ts                  # length from the song cache
        assert a["assets"]["large_image"] == samples.BUILTIN_ART["Saurian King"], a["assets"]

        game.finish(0, score=123_456, hit=950, total=1000, stars=5)
        a = wait_activity(mock, lambda a: a and "95%" in (a.get("state") or ""), what="results")
        log("results", json.dumps(a, ensure_ascii=False))
        assert "timestamps" not in a
        assert a["state"] == "Result: 95% (Expert · Pro Drums · 2x Kick)", a["state"]
        assert a["assets"]["small_text"] == "Full stats: 95% · ★★★★★ · 123,456", a["assets"]
        # The card guessed Hard Drums during the song; the result was Expert Pro Drums.
        # "New Best" is judged against the part actually played: 123,456 is no best there.
        assert eng.extras.prev_best_score == 412_880, eng.extras

        game.leave_song()
        a = wait_activity(mock, lambda a: a and a.get("details") == "Choosing Song (1 Play This Session)",
                          timeout=20, what="back to menu after results")
        log("menu", json.dumps(a, ensure_ascii=False))
        assert a["state"] == "Expert · Pro Drums · 2x Kick", a["state"]

        # A song with no built-in cover: the album art lookup lands as a second update.
        game.play(1)
        cover = fake_cover("ExileLord", "Coalescence & Segmentation")
        a = wait_activity(mock, lambda a: a and (a.get("assets") or {}).get("large_image") == cover,
                          what="looked-up album art")
        log("art", a["details"], "|", a["assets"]["large_image"])
        assert a["state"] == "Expert · Pro Drums · 2x Kick", "part remembered from the last result"

        game.stop()
        wait_activity(mock, lambda a: a is None, timeout=20, what="cleared when Clone Hero closes")
        log("closed", "activity cleared")

        # Pausing with nothing on Discord must still tell the UI (the tray icon
        # turns grey), even though the activity doesn't change.
        heard = []
        eng.changed.connect(lambda: heard.append(1))
        eng.set_paused(True)
        assert heard, "pausing with Clone Hero closed didn't notify the UI"
        heard.clear()
        eng.set_paused(False)
        assert heard, "resuming with Clone Hero closed didn't notify the UI"
        log("pause", "UI notified with Clone Hero closed")

        # Demo Mode: no Clone Hero running; a short scripted run of a built-in song.
        samples.TEST_MENU_SECONDS = 2.0
        samples.TEST_LENGTHS.append(("6", "6 Seconds", 6_000))
        eng.start_test("Revenge", "ProDrums", "Expert", ["DoubleKick"], "6")
        a = wait_activity(mock, lambda a: a and (a.get("details") or "").startswith(("Choosing Song", "Revenge")),
                          what="demo: in menus or song")
        log("demo", a["details"], "|", a.get("state"))
        assert a.get("name") == samples.DEMO_NAME, a        # a demo is named as one, not as Clone Hero
        a = wait_activity(mock, lambda a: a and a.get("details") == "Revenge – Adrenalized" and "timestamps" in a,
                          what="demo: song")
        assert a["timestamps"]["end"] - a["timestamps"]["start"] == 6_000, a["timestamps"]
        assert a["state"] == "Expert · Pro Drums · 2x Kick", a["state"]
        assert a["assets"]["large_image"] == samples.BUILTIN_ART["Revenge"], "built-in cover, no lookup"
        assert a.get("name") == samples.DEMO_NAME, a
        log("demo", "song:", a["state"])
        a = wait_activity(mock, lambda a: a and "100%" in (a.get("state") or ""), what="demo: results")
        assert a["state"] == "Result: 100% (Expert · Pro Drums · 2x Kick)", a["state"]
        assert a.get("name") == samples.DEMO_NAME, a
        log("demo", "results:", a["state"])
        wait_activity(mock, lambda a: a is None, timeout=30, what="demo ends by itself")
        assert eng.test is None
        log("demo", "finished by itself, back to the real state (cleared)")
        ok = True
    finally:
        game.stop()
        eng.shutdown()
        mock.stop()
        shutil.rmtree(tmp, ignore_errors=True)
    print("\nE2E PASSED" if ok else "\nE2E FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
