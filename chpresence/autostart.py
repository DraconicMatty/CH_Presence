"""Start with Windows via a shortcut in the user's Startup folder.

A Startup-folder shortcut instead of a Run registry key: it's visible and
removable from Explorer / Task Manager's Startup tab, and keeps the app
registry-free (settings live in a JSON file next to it).
"""
from __future__ import annotations

import os
import subprocess
import sys

from . import APP_NAME


def _startup_dir() -> str:
    appdata = os.environ.get("APPDATA", os.path.expanduser(r"~\AppData\Roaming"))
    return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup")


def shortcut_path() -> str:
    return os.path.join(_startup_dir(), f"{APP_NAME}.lnk")


def supported() -> bool:
    return sys.platform == "win32"


def is_enabled() -> bool:
    return supported() and os.path.exists(shortcut_path())


def _target() -> tuple[str, str, str]:
    """(target, arguments, working dir) that launches this app to the tray."""
    if getattr(sys, "frozen", False):
        exe = sys.executable
        return exe, "--tray", os.path.dirname(exe)
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    return pyw, f'"{os.path.join(root, "run.py")}" --tray', root


def set_enabled(on: bool) -> str:
    """Returns an error message, or "" on success."""
    if not supported():
        return "Start with Windows is only available on Windows."
    path = shortcut_path()
    if not on:
        try:
            if os.path.exists(path):
                os.remove(path)
            return ""
        except OSError as exc:
            return str(exc)
    target, args, cwd = _target()
    # WScript.Shell is the stock way to write a .lnk; values are passed via
    # environment variables so no path ever needs shell quoting.
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:CHP_LNK);"
              "$s.TargetPath=$env:CHP_TARGET;$s.Arguments=$env:CHP_ARGS;"
              "$s.WorkingDirectory=$env:CHP_CWD;$s.IconLocation=$env:CHP_TARGET;"
              "$s.Description='Discord Rich Presence for Clone Hero';$s.Save()")
    env = dict(os.environ, CHP_LNK=path, CHP_TARGET=target, CHP_ARGS=args, CHP_CWD=cwd)
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                       env=env, check=True, capture_output=True, timeout=20,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        return f"Couldn't create the Startup shortcut: {exc}"
    return "" if os.path.exists(path) else "Couldn't create the Startup shortcut."
