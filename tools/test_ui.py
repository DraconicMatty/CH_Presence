"""UI tests: drive the real settings window and tray app (Windows).

    python tools/test_ui.py [part ...]        e.g. python tools/test_ui.py 2

Each part in tools/ui/ launches the app against a fake Clone Hero and the mock
Discord pipe, then clicks, types and picks its way through the interface,
checking what reaches Discord and what the window shows:

    1  first run, connection states, Status page, a real game flow, the tray
    2  the Card page: every control and preset, the preview pane
    3  Demo Mode, the Clone Hero, Discord, General and About pages, layouts
    4  Discord coming and going, live fields, custom songs, odd settings files

Screenshots of each step are saved to the folder named in CHP_UI_SHOTS (a temp
folder by default). The parts run in separate processes, about five minutes
in all.
"""
from __future__ import annotations

import glob
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main(argv: list[str]) -> int:
    parts = sorted(glob.glob(os.path.join(HERE, "ui", "part*.py")))
    if argv:
        parts = [p for p in parts if re.search(r"part(\d+)", p).group(1) in argv]
    passed = failed = 0
    broken = []
    for path in parts:
        name = os.path.basename(path)
        print(f"##### {name}", flush=True)
        run = subprocess.run([sys.executable, "-u", path], cwd=os.path.dirname(path), capture_output=True,
                             text=True, encoding="utf-8", errors="replace")
        sys.stdout.write(run.stdout)
        tally = re.search(r"^(\d+) ok, (\d+) FAIL", run.stdout, re.MULTILINE)
        if tally is None:                     # crashed before its summary
            sys.stdout.write(run.stderr[-3000:])
            broken.append(name)
            continue
        passed += int(tally.group(1))
        failed += int(tally.group(2))
    print(f"\n{passed} checks passed, {failed} failed" + (f", crashed: {', '.join(broken)}" if broken else ""))
    return 1 if failed or broken else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
