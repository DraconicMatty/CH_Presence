# -*- mode: python ; coding: utf-8 -*-
# The Windows and Linux builds: one windowed file, dist/chpresence(.exe). Used
# by build.bat, build.sh on Linux and the release workflow. The macOS build is
# a command line in build.sh, which lists the same excluded modules: keep the
# two in step.
import os
import sys

from PyInstaller.utils.hooks import collect_submodules

WINDOWS = sys.platform == 'win32'
LINUX = sys.platform.startswith('linux')

hiddenimports = []
hiddenimports += collect_submodules('chpresence')

# Qt modules the app doesn't use. Also pywin32: when it happens to be installed,
# PyInstaller pulls it in for logging's Windows event log handler, which the
# app never uses, and it would be one more license to ship.
excludes = [
    'tkinter', 'unittest', 'pydoc_data',
    'win32evtlog', 'win32evtlogutil', 'win32api', 'win32con', 'winerror', 'pywintypes', 'pythoncom', 'win32com',
    'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtQuickWidgets', 'PySide6.QtWebEngineCore',
    'PySide6.QtWebEngineWidgets', 'PySide6.QtWebChannel', 'PySide6.QtMultimedia',
    'PySide6.QtMultimediaWidgets', 'PySide6.QtCharts', 'PySide6.QtDataVisualization',
    'PySide6.Qt3DCore', 'PySide6.Qt3DRender', 'PySide6.QtPdf', 'PySide6.QtPdfWidgets',
    'PySide6.QtSql', 'PySide6.QtTest', 'PySide6.QtOpenGL', 'PySide6.QtOpenGLWidgets',
    'PySide6.QtSvg', 'PySide6.QtSvgWidgets', 'PySide6.QtBluetooth', 'PySide6.QtPositioning',
    'PySide6.QtSerialPort', 'PySide6.QtDesigner', 'PySide6.QtHelp', 'PySide6.QtUiTools',
]

a = Analysis(
    ['run.py'],
    pathex=[],
    binaries=[],
    # License texts travel inside the binary (shown under About -> Open-Source Licenses).
    datas=[('LICENSE', '.'), ('LICENSES', 'LICENSES')],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

# Excluding a module doesn't stop Qt's plugins pulling its library in. A
# widgets-only app never loads these, and they are about a third of the exe:
# the software OpenGL renderer, Qt Quick / QML, PDF, the on-screen keyboard,
# and Qt's own translations (the app is English only).
UNUSED = ('opengl32sw.dll', 'qt6quick', 'qt6qml', 'qt6pdf', 'qt6virtualkeyboard',
          'qtvirtualkeyboardplugin', 'imageformats/qpdf', '/translations/',
          'pywin32_system32/', 'win32/win32')
if WINDOWS:
    # These keep the exe the same on every build machine. Where the machine has
    # them, PyInstaller also picks up a second OpenSSL for Qt (which uses
    # Windows' own TLS without it) and the Universal C Runtime (part of
    # Windows 10 and later).
    UNUSED += ('qopensslbackend', 'libcrypto-3-x64', 'libssl-3-x64', 'api-ms-win-', 'ucrtbase')

# Linux: PyInstaller would also pack every system library that Qt and its
# plugins link to: X11, GLib, GTK and about ninety more, each under its own
# license, one of them (JBIG-KIT) the GPL. A Linux desktop has them already,
# so they stay there, and the build holds the same components as the Windows
# one. Only the libraries Python's own modules need are kept, since their
# file names differ between distributions; LICENSES/ covers those.
SYSTEM_FOLDERS = ('/lib/', '/lib64/', '/usr/lib/', '/usr/lib64/', '/usr/local/lib/')
PYTHON_NEEDS = ('libssl.so', 'libcrypto.so', 'libffi.so', 'libbz2.so', 'liblzma.so', 'libz.so', 'libexpat.so')


def left_to_the_system(entry):
    source = entry[1] or ''
    name = os.path.basename(source)
    return (LINUX and entry[2] == 'BINARY' and source.startswith(SYSTEM_FOLDERS)
            and 'python' not in source.lower() and not name.startswith(PYTHON_NEEDS))


def wanted(entry):
    name = entry[0].replace('\\', '/').lower()
    return not any(part in name for part in UNUSED) and not left_to_the_system(entry)


if LINUX:
    print('Left to the system:', ' '.join(sorted(os.path.basename(e[1]) for e in a.binaries if left_to_the_system(e))))
a.binaries = [entry for entry in a.binaries if wanted(entry)]
a.datas = [entry for entry in a.datas if wanted(entry)]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='chpresence',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='chpresence/assets/chpresence.ico' if WINDOWS else None,
)
