"""IPC tests against the mock Discord pipe (Windows only).

    python tools/test_ipc.py
"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

from staging import start_mock_discord

from chpresence import discord_ipc


def wait_for(pred, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if pred():
            return True
        time.sleep(0.05)
    return False


def main() -> int:
    mock = start_mock_discord()
    statuses = []
    w = discord_ipc.PresenceWorker(on_status=statuses.append)
    w.start()

    # 1. no client id -> nothing connects
    assert wait_for(lambda: w.status.get("state") == "no_client_id"), w.status
    print("ok  no client id reported")

    # 2. bad client id -> error surfaced, no retry storm
    w.set_client_id("bad")
    assert wait_for(lambda: w.status.get("state") == "error"), w.status
    assert "Invalid Client ID" in w.status.get("message", ""), w.status
    print("ok  invalid client id surfaced:", w.status["message"])

    # 3. good id -> connects, sends the activity
    w.set_client_id("123456789012345678")
    song_a = {"details": "Song A", "state": "Artist"}
    w.set_activity(song_a)
    assert wait_for(lambda: mock.activities and mock.activities[-1][1] == song_a), mock.activities
    assert w.status == {"state": "connected", "user": "Test User"}, w.status
    print("ok  connected as", w.status["user"], "and sent activity")

    # 4. rate limit + coalescing: B, C, D in a burst -> only D arrives, >= 4 s later
    t0 = mock.activities[-1][0]
    n0 = len(mock.activities)
    for name in ("B", "C", "D"):
        w.set_activity({"details": f"Song {name}", "state": "Artist"})
        time.sleep(0.1)
    assert wait_for(lambda: len(mock.activities) > n0, 8), "burst never sent"
    time.sleep(1.0)
    sent = mock.activities[n0:]
    assert [a["details"] for _, a in sent] == ["Song D"], sent
    gap = sent[0][0] - t0
    assert gap >= discord_ipc.MIN_SEND_INTERVAL - 0.2, gap
    print(f"ok  burst coalesced to the latest, sent {gap:.1f}s after the previous update")

    # 4b. a Status Line of our own is the activity's name
    named = {"name": "Song E – Artist", "details": "Song E", "state": "Artist"}
    w.set_activity(named)
    assert wait_for(lambda: mock.activities[-1][1] == named, 10), mock.activities[-1]
    assert w.status == {"state": "connected", "user": "Test User"}, w.status
    print("ok  the Status Line is sent as the activity's name")

    # 4b2. a named activity Discord rejects for another reason leaves the name alone
    w.set_activity(dict(named, details="Bad", assets={"large_image": "reject"}))
    assert wait_for(lambda: "rejected" in w.status.get("message", ""), 10), w.status
    again = dict(named, details="Song E2")
    w.set_activity(again)
    assert wait_for(lambda: mock.activities[-1][1] == again, 10), mock.activities[-1]
    assert wait_for(lambda: w.status == {"state": "connected", "user": "Test User"}, 5), w.status
    print("ok  a rejection that isn't about the name keeps the Status Line")

    # 4c. Discord turns the name down -> the activity goes again without it, and stays without it
    mock.refuse_name = True
    refused = dict(named, details="Song F")
    plain = {"details": "Song F", "state": "Artist"}
    n0 = len(mock.activities)
    w.set_activity(refused)
    assert wait_for(lambda: mock.activities[-1][1] == plain, 10), mock.activities[-2:]
    assert [a for _, a in mock.activities[n0:]] == [refused, plain], mock.activities[n0:]
    assert wait_for(lambda: w.status.get("message") == discord_ipc.NAME_REFUSED, 5), w.status
    assert w.status["state"] == "connected"
    n0 = len(mock.activities)
    w.set_activity(dict(named, details="Song G"))
    assert wait_for(lambda: len(mock.activities) > n0, 10), "never sent"
    time.sleep(1.0)
    assert [a for _, a in mock.activities[n0:]] == [{"details": "Song G", "state": "Artist"}], mock.activities[n0:]
    assert w.status.get("message") == discord_ipc.NAME_REFUSED, w.status
    mock.refuse_name = False
    print("ok  a refused Status Line falls back to the application's name:", w.status["message"])

    # 5. Discord rejects a payload -> stays connected, message surfaced
    w.set_activity({"details": "Bad", "assets": {"large_image": "reject"}})
    assert wait_for(lambda: "rejected" in w.status.get("message", ""), 8), w.status
    assert w.status["state"] == "connected"
    print("ok  rejection surfaced:", w.status["message"])

    # 6. Discord drops the connection -> worker reconnects and re-sends
    mock.kick_next = True
    w.set_activity({"details": "After kick"})
    assert wait_for(lambda: mock.activities[-1][1] == {"details": "After kick"}, 10)
    n1 = len(mock.handshakes)
    assert wait_for(lambda: len(mock.handshakes) > n1, 10), "never reconnected"
    w.set_activity({"details": "Reconnected"})
    assert wait_for(lambda: mock.activities[-1][1] == {"details": "Reconnected"}, 10), mock.activities[-3:]
    print("ok  reconnected after Discord dropped the pipe")

    # 7. stopping clears the presence
    w.stop(clear=True, timeout=5)
    assert wait_for(lambda: mock.activities[-1][1] is None, 5), mock.activities[-1]
    print("ok  presence cleared on exit")
    mock.stop()
    print("\nall IPC tests passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
