"""The log file, CHPresence.log, next to the settings. Qt-free.

Written by default. The General page's "Write Log File" turns it off; nothing
is written from then on, and a file already there is left alone.
"""
from __future__ import annotations

import logging
import logging.handlers
import os
import re

from . import APP_ID
from .config import state_dir

_handler: logging.Handler | None = None
_handler_path = ""


def path() -> str:
    return os.path.join(state_dir(), f"{APP_ID}.log")


def short(file_path: str) -> str:
    """A path for the log, with the home folder written as "~": logs get
    pasted into bug reports, and the home folder is named after its user."""
    home = os.path.expanduser("~")
    if home and os.path.normcase(file_path).startswith(os.path.normcase(home) + os.sep):
        return "~" + file_path[len(home):]
    return file_path


class _HomeFreeFormatter(logging.Formatter):
    """Writes the home folder as "~" wherever it appears, error messages and
    tracebacks included."""

    def __init__(self, fmt: str):
        super().__init__(fmt)
        home = os.path.expanduser("~")
        spellings = {home, home.replace("\\", "/")} if len(home) > 3 else set()
        self._home = re.compile("|".join(re.escape(s) for s in sorted(spellings)),
                                re.IGNORECASE if os.name == "nt" else 0) if spellings else None

    def format(self, record: logging.LogRecord) -> str:
        text = super().format(record)
        return self._home.sub("~", text) if self._home else text


def enable(on: bool) -> None:
    """Start or stop writing the log file. Calling it again with the same
    answer changes nothing."""
    global _handler, _handler_path
    root = logging.getLogger()
    target = path() if on else ""
    if target == _handler_path:
        return
    if _handler is not None:
        root.removeHandler(_handler)
        _handler.close()
        _handler = None
    if on:
        # delay: the file is only created once there is something to write
        _handler = logging.handlers.RotatingFileHandler(target, maxBytes=512 * 1024, backupCount=1,
                                                        encoding="utf-8", delay=True)
        _handler.setFormatter(_HomeFreeFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(_handler)
    _handler_path = target
