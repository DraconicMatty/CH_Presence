"""Licensing and attribution text shown on the About page.

CH Presence itself is MIT (see LICENSE). The standalone builds also bundle the
components below; their license texts ship inside the build (LICENSES/) and are
shown under Settings -> About -> Open-Source Licenses. Keep this table in step
with the "Third-Party Licenses" section of README.md.
"""
from __future__ import annotations

import os
import sys

# Shown on the About page; README.md carries the same statement.
AI_DISCLOSURE = ("CH Presence was made with AI coding assistance, and directed and tested by the "
                 "project's maintainer.")

# (component, license, license file in LICENSES/, what it's for)
THIRD_PARTY: list[tuple[str, str, str, str]] = [
    ("Qt 6 and Qt for Python (PySide6, Shiboken6)",
     "LGPL-3.0-only", "LGPL-3.0.txt",
     "The GUI toolkit. Used unmodified and loaded as separate libraries, so you can rebuild this "
     "app against your own Qt. "
     "Qt's source: https://download.qt.io/official_releases/QtForPython/ "
     "Licenses used in Qt: https://doc.qt.io/qt-6/licenses-used-in-qt.html"),
    ("GNU General Public License v3", "GPL-3.0", "GPL-3.0.txt",
     "Included with the LGPL v3, which builds on it."),
    ("Python", "PSF-2.0", "Python.txt",
     "The interpreter and standard library. Includes OpenSSL (Apache-2.0) and libffi (MIT)."),
    ("psutil", "BSD-3-Clause", "psutil.txt", "Finds the Clone Hero process."),
    ("PyInstaller Bootloader", "GPL-2.0 + Bootloader Exception", "PyInstaller.txt",
     "Packs the builds. Its exception allows any license for the result."),
]


def _base_dir() -> str:
    """The source checkout's root, or the unpacked PyInstaller bundle."""
    return getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def licenses_dir() -> str:
    return os.path.join(_base_dir(), "LICENSES")


def project_license_path() -> str:
    return os.path.join(_base_dir(), "LICENSE")


def project_license_text() -> str:
    """The MIT license with its hard line breaks removed, so a label can wrap
    it to any width. Paragraphs stay separated by blank lines."""
    try:
        with open(project_license_path(), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return "MIT License. See the LICENSE file that came with this app."
    paragraphs = [" ".join(block.split()) for block in text.split("\n\n")]
    return "\n\n".join(p for p in paragraphs if p)
