# -*- mode: python ; coding: utf-8 -*-
# Windows build: one windowed exe, dist\chpresence.exe. Used by build.bat and
# the release workflow. macOS / Linux builds use build.sh, which lists the
# same excluded modules: keep the two in step.
from PyInstaller.utils.hooks import collect_submodules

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
#
# The last line keeps the exe the same on every build machine. Where the
# machine has them, PyInstaller also picks up a second OpenSSL for Qt (which
# uses Windows' own TLS without it) and the Universal C Runtime (part of
# Windows 10 and later).
UNUSED = ('opengl32sw.dll', 'qt6quick', 'qt6qml', 'qt6pdf', 'qt6virtualkeyboard',
          'qtvirtualkeyboardplugin', 'imageformats/qpdf', '/translations/',
          'pywin32_system32/', 'win32/win32',
          'qopensslbackend', 'libcrypto-3-x64', 'libssl-3-x64', 'api-ms-win-', 'ucrtbase')


def wanted(entry):
    name = entry[0].replace('\\', '/').lower()
    return not any(part in name for part in UNUSED)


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
    icon='chpresence/assets/chpresence.ico',
)
