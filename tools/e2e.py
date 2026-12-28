"""End-to-end test: fake Clone Hero process + mock Discord + the real Engine.

    python tools/e2e.py

A copy of ping.exe named "Clone Hero.exe" (in a temp folder with a PlayerData
dir) stands in for the game, so process detection and data-folder discovery run
for real. The script then writes currentsong.txt / scorestats.json the way CH
does (verified in a VM run) and checks what reaches the mock Discord pipe.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from mock_discord import MockDiscord  # noqa: E402
from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer  # noqa: E402

from chpresence.config import Config  # noqa: E402
from chpresence.engine import Engine  # noqa: E402


def pump(seconds: float) -> None:
    loop = QEventLoop()
    QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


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
    ch = os.path.join(tmp, "Clone Hero")
    pdata = os.path.join(ch, "PlayerData")
    os.makedirs(pdata)
    exe = os.path.join(ch, "Clone Hero.exe")
    shutil.copy(os.path.join(os.environ["SystemRoot"], "System32", "PING.EXE"), exe)
    with open(os.path.join(pdata, "settings.ini"), "w", encoding="utf-8") as f:
        f.write("[game]\nno_fail = 1\n\n[streamer]\ncustom_song_export = %s%n%a%n%c\nsong_export = 1\n")
    stats_path = os.path.join(pdata, "scorestats.json")
    cur_path = os.path.join(pdata, "currentsong.txt")

    def write_stats(song, score, hit, total, inst="ProDrums", diff="Expert"):
        with open(stats_path, "w", encoding="utf-8") as f:
            json.dump({"song_name": song, "artist_name": "$uicideboy$", "charter_name": "tomato",
                       "checksum": "00", "playback_speed": 100, "game_mode": "Quickplay",
                       "score_timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
                       "players": [{"instrument": inst, "difficulty": diff, "profile_name": "Player 1",
                                    "modifiers": ["DoubleKick"], "score": score, "stars": 5,
                                    "notes_hit": hit, "total_notes": total, "is_fc": hit == total,
                                    "is_bot": False, "remote_network_player": False}]}, f)

    write_stats("Older Song", 1000, 10, 20, inst="Drums", diff="Hard")
    old = time.time() - 3600
    os.utime(stats_path, (old, old))

    mock = MockDiscord()
    mock.start()
    mock.ready.wait(5)
    fake = subprocess.Popen([exe, "-n", "900", "127.0.0.1"], stdout=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    _app = QCoreApplication(sys.argv[:1])      # kept alive for the Engine's timers and signals
    cfg = Config(os.path.join(tmp, "settings.json"))
    cfg.set("discord_client_id", "123456789012345678")
    cfg.set("results", dict(cfg.get("results"), seconds=6))
    cfg.set("part_source", "last")         # exercises remembering the part
    eng = Engine(cfg)
    ok = False
    try:
        eng.start()
        t0 = time.monotonic()

        a = wait_activity(mock, lambda a: a and a.get("details") == "Choosing Song",
                          what="menu (nothing played this session yet)")
        print(f"[{time.monotonic()-t0:5.1f}s] menu     ", json.dumps(a, ensure_ascii=False))
        assert eng.data_dir == pdata, (eng.data_dir, pdata)
        assert a["state"] == "Hard · Drums · 2x Kick", a["state"]
        assert a["timestamps"]["start"] > 0

        with open(cur_path, "w", encoding="utf-8") as f:
            f.write("Champion of Death\n$uicideboy$\ntomato\n")
        start_written = os.path.getmtime(cur_path)
        a = wait_activity(mock, lambda a: a and a.get("details") == "Champion of Death – $uicideboy$", what="song")
        print(f"[{time.monotonic()-t0:5.1f}s] song     ", json.dumps(a, ensure_ascii=False))
        assert a["state"] == "Hard · Drums · 2x Kick", a["state"]
        ts = a["timestamps"]
        assert abs(ts["start"] / 1000 - start_written) < 1.5, (ts, start_written)
        if eng.index and eng.index.find("Champion of Death", "$uicideboy$", "tomato"):
            assert ts["end"] - ts["start"] == 118114, ts   # length from CH's songcache
            print("           song length came from Clone Hero's songcache (1:58)")
        # album art lookup lands a moment later as a second update
        try:
            a = wait_activity(mock, lambda a: a and a.get("details") == "Champion of Death – $uicideboy$"
                              and "mzstatic" in a.get("assets", {}).get("large_image", "")
                              or "dzcdn" in (a or {}).get("assets", {}).get("large_image", ""),
                              timeout=15, what="album art")
            print(f"[{time.monotonic()-t0:5.1f}s] art      ", a["assets"]["large_image"])
        except AssertionError as exc:
            print("           (no online cover found; card keeps the fallback icon)", str(exc)[:80])

        write_stats("Champion of Death", 123456, 950, 1000)
        a = wait_activity(mock, lambda a: a and "95%" in (a.get("state") or ""), what="results")
        print(f"[{time.monotonic()-t0:5.1f}s] results  ", json.dumps(a, ensure_ascii=False))
        assert "timestamps" not in a
        assert a["state"] == "Result: 95% (Expert · Pro Drums · 2x Kick)", a["state"]
        assert a["assets"]["small_text"] == "95% · ★★★★★", a["assets"]

        open(cur_path, "w").close()         # CH empties the file when you leave the song
        a = wait_activity(mock, lambda a: a and a.get("details") == "Choosing Song (1 Play This Session)",
                          timeout=20, what="back to menu after results")
        print(f"[{time.monotonic()-t0:5.1f}s] menu     ", json.dumps(a, ensure_ascii=False))
        assert a["state"] == "Expert · Pro Drums · 2x Kick", a["state"]

        with open(cur_path, "w", encoding="utf-8") as f:
            f.write("Champion of Death\n$uicideboy$\ntomato\n")
        a = wait_activity(mock, lambda a: a and a.get("details") == "Champion of Death – $uicideboy$", what="replay")
        print(f"[{time.monotonic()-t0:5.1f}s] replay   ", a["state"])
        assert a["state"] == "Expert · Pro Drums · 2x Kick", "part remembered from the last result"

        fake.kill()
        fake.wait(5)
        wait_activity(mock, lambda a: a is None, timeout=20, what="cleared when CH closes")
        print(f"[{time.monotonic()-t0:5.1f}s] CH closed -> activity cleared")

        # Pausing with nothing on Discord must still tell the UI (the tray icon
        # turns grey), even though the activity doesn't change.
        heard = []
        eng.changed.connect(lambda: heard.append(1))
        eng.set_paused(True)
        assert heard, "pausing with Clone Hero closed didn't notify the UI"
        heard.clear()
        eng.set_paused(False)
        assert heard, "resuming with Clone Hero closed didn't notify the UI"
        print(f"[{time.monotonic()-t0:5.1f}s] pause/resume with CH closed -> UI notified")

        # Test Mode: no Clone Hero running; a short scripted run of a built-in song.
        from chpresence import samples
        samples.TEST_MENU_SECONDS = 2.0
        samples.TEST_LENGTHS.append(("6", "6 seconds", 6_000))
        eng.start_test("Revenge", "ProDrums", "Expert", ["DoubleKick"], "6")
        a = wait_activity(mock, lambda a: a and (a.get("details") or "").startswith(("Choosing Song", "Revenge")),
                          what="test: browsing or song")
        print(f"[{time.monotonic()-t0:5.1f}s] test     ", a["details"], "|", a.get("state"))
        a = wait_activity(mock, lambda a: a and a.get("details") == "Revenge – Adrenalized" and "timestamps" in a,
                          what="test: song")
        assert a["timestamps"]["end"] - a["timestamps"]["start"] == 6_000, a["timestamps"]
        assert a["state"] == "Expert · Pro Drums · 2x Kick", a["state"]
        assert a["assets"]["large_image"] == samples.BUILTIN_ART["Revenge"], "built-in cover, no lookup"
        print(f"[{time.monotonic()-t0:5.1f}s] test     song:", a["state"])
        a = wait_activity(mock, lambda a: a and "100%" in (a.get("state") or ""), what="test: results")
        assert a["state"] == "Result: 100% (Expert · Pro Drums · 2x Kick)", a["state"]
        print(f"[{time.monotonic()-t0:5.1f}s] test     results:", a["state"])
        wait_activity(mock, lambda a: a is None, timeout=30, what="test ends by itself")
        assert eng.test is None
        print(f"[{time.monotonic()-t0:5.1f}s] test finished by itself -> back to real state (cleared)")
        ok = True
    finally:
        if fake.poll() is None:
            fake.kill()
        eng.shutdown()
        mock.stop()
        shutil.rmtree(tmp, ignore_errors=True)
    print("\nE2E PASSED" if ok else "\nE2E FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
