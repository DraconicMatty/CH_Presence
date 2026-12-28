"""CH Presence: Discord Rich Presence for Clone Hero.

    python run.py            start in the tray (opens Settings on first run)
    python run.py --show     start and open Settings
"""
import sys

from chpresence.app import main

if __name__ == "__main__":
    sys.exit(main())
