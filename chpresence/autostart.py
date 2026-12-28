"""Start the app at login, per platform, without touching the registry.

  Windows  a shortcut in the user's Startup folder (visible and removable in
           Explorer / Task Manager's Startup tab)
  macOS    a LaunchAgent plist in ~/Library/LaunchAgents (RunAtLoad)
  Linux    an XDG autostart entry in ~/.config/autostart (GNOME, KDE, XFCE...)
"""
from __future__ import annotations

import logging
import os
import plistlib
import subprocess
import sys

from . import APP_ID, APP_NAME, APP_TAGLINE

log = logging.getLogger(__name__)

LABEL = "com.chpresence.app"


def supported() -> bool:
    return sys.platform in ("win32", "darwin") or sys.platform.startswith("linux")


def _command() -> list[str]:
    """argv that launches this app straight to the tray."""
    if getattr(sys, "frozen", False):
        exe = sys.executable
        if sys.platform == "darwin" and ".app/Contents/MacOS/" in exe:
            bundle = exe.split(".app/Contents/MacOS/")[0] + ".app"
            return ["/usr/bin/open", "-a", bundle, "--args", "--tray"]
        return [exe, "--tray"]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    py = sys.executable
    if sys.platform == "win32":
        pyw = os.path.join(os.path.dirname(py), "pythonw.exe")
        py = pyw if os.path.exists(pyw) else py
    return [py, os.path.join(root, "run.py"), "--tray"]


def _xdg_exec(args: list[str]) -> str:
    """Quote an argv for a .desktop Exec= key: the spec allows only double
    quotes, with ", `, $ and \\ backslash-escaped inside them."""
    out = []
    for a in args:
        if a and not any(c in a for c in ' \t\n"\'\\><~|&;$*?#()`'):
            out.append(a)
        else:
            out.append('"' + "".join("\\" + c if c in '"`$\\' else c for c in a) + '"')
    return " ".join(out)


def entry_path() -> str:
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA", os.path.expanduser(r"~\AppData\Roaming"))
        return os.path.join(appdata, "Microsoft", "Windows", "Start Menu", "Programs", "Startup",
                            f"{APP_NAME}.lnk")
    if sys.platform == "darwin":
        return os.path.expanduser(f"~/Library/LaunchAgents/{LABEL}.plist")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "autostart", f"{APP_ID}.desktop")


def is_enabled() -> bool:
    return supported() and os.path.exists(entry_path())


def set_enabled(on: bool) -> str:
    """Returns an error message, or "" on success."""
    if not supported():
        return "Starting at login isn't supported on this system."
    path = entry_path()
    if not on:
        try:
            if os.path.exists(path):
                os.remove(path)
            return ""
        except OSError as exc:
            return f"Couldn't remove the login item: {exc}"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if sys.platform == "win32":
            return _write_lnk(path)
        if sys.platform == "darwin":
            with open(path, "wb") as f:
                plistlib.dump({"Label": LABEL, "ProgramArguments": _command(),
                               "RunAtLoad": True, "ProcessType": "Interactive"}, f)
            return ""
        with open(path, "w", encoding="utf-8") as f:
            f.write("[Desktop Entry]\nType=Application\n"
                    f"Name={APP_NAME}\nComment={APP_TAGLINE}\n"
                    f"Exec={_xdg_exec(_command())}\nTerminal=false\n"
                    "X-GNOME-Autostart-enabled=true\n")
        return ""
    except OSError as exc:
        return f"Couldn't create the login item: {exc}"


def _write_lnk(path: str) -> str:
    cmd = _command()
    target, args = cmd[0], subprocess.list2cmdline(cmd[1:])
    # Start in the app's folder: the exe's own, or run.py's when run from source.
    started_from = cmd[1] if len(cmd) > 2 else target
    # WScript.Shell is the stock way to write a .lnk; values go through
    # environment variables so no path ever needs shell quoting.
    script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:CHP_LNK);"
              "$s.TargetPath=$env:CHP_TARGET;$s.Arguments=$env:CHP_ARGS;"
              "$s.WorkingDirectory=$env:CHP_CWD;$s.IconLocation=$env:CHP_TARGET;"
              "$s.Description=$env:CHP_DESC;$s.Save()")
    env = dict(os.environ, CHP_LNK=path, CHP_TARGET=target, CHP_ARGS=args, CHP_DESC=APP_TAGLINE,
               CHP_CWD=os.path.dirname(os.path.abspath(started_from)))
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                       env=env, check=True, capture_output=True, timeout=20,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("couldn't create the Startup shortcut: %s", exc)
        return "Couldn't create the Startup shortcut."
    return "" if os.path.exists(path) else "Couldn't create the Startup shortcut."
