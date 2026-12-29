"""CH Presence: Discord Rich Presence for Clone Hero.

    python run.py            start, and open Settings unless that is turned off
    python run.py --show     start and open Settings
    python run.py --tray     start in the tray
"""
import sys

from chpresence.app import main

if __name__ == "__main__":
    sys.exit(main())
