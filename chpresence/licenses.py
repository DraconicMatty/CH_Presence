"""Third-party components and where their license texts live.

CH Presence itself is MIT (see LICENSE). The standalone builds also bundle the
components below; their license texts ship inside the build (LICENSES/) and are
shown in Settings -> General -> Open-source licenses. Keep this table in step
with the "Third-party licenses" section of README.md.
"""
from __future__ import annotations

import os
import sys

# (component, license, license file in LICENSES/, what it's for / notes)
THIRD_PARTY: list[tuple[str, str, str, str]] = [
    ("Qt 6 and Qt for Python (PySide6, Shiboken6)",
     "LGPL-3.0-only", "LGPL-3.0.txt",
     "GUI toolkit. Used under the LGPL v3 (which builds on the GPL v3, also included). "
     "Unmodified Qt libraries are loaded dynamically; this app's full source and build "
     "scripts are published, so you can rebuild it against a modified Qt. Qt's source: "
     "https://download.qt.io/official_releases/QtForPython/ . Libraries Qt itself "
     "incorporates are listed at https://doc.qt.io/qt-6/licenses-used-in-qt.html"),
    ("GNU General Public License v3", "GPL-3.0", "GPL-3.0.txt",
     "Accompanies the LGPL v3 text, as the LGPL requires."),
    ("Python", "PSF-2.0", "Python.txt",
     "Interpreter and standard library, bundled in the standalone builds. The file also "
     "carries the licenses of software Python includes, e.g. OpenSSL (Apache-2.0) and "
     "libffi (MIT)."),
    ("psutil", "BSD-3-Clause", "psutil.txt", "Finds the running Clone Hero process."),
    ("PyInstaller bootloader", "GPL-2.0 with the Bootloader Exception", "PyInstaller.txt",
     "Packs the standalone builds. The exception allows distributing the result under "
     "any license."),
]


def licenses_dir() -> str:
    """LICENSES/ in a source checkout, or inside the PyInstaller bundle."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "LICENSES")


def project_license_path() -> str:
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "LICENSE")
