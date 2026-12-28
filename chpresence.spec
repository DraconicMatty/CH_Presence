# -*- mode: python ; coding: utf-8 -*-
# Windows build: one windowed exe, dist\chpresence.exe. Used by build.bat and
# the release workflow. macOS / Linux builds use build.sh.
from PyInstaller.utils.hooks import collect_submodules

hiddenimports = []
hiddenimports += collect_submodules('chpresence')

# Qt modules the app doesn't use; keeps the exe small.
excludes = [
    'tkinter', 'unittest', 'pydoc_data',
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
    # License texts travel inside the binary (shown in Settings -> General).
    datas=[('LICENSE', '.'), ('LICENSES', 'LICENSES')],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)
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
