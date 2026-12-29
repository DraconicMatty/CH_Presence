#!/usr/bin/env bash
# Builds a standalone chpresence binary for the current OS.
#   macOS  -> dist/chpresence.app
#   Linux  -> dist/chpresence
# Windows uses build.bat (chpresence.spec) instead. The excluded modules below
# are the spec's: keep the two in step. Run it inside a virtual environment:
# it installs its dependencies with pip.
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"

echo "Installing build dependencies..."
"$PY" -m pip install --upgrade pip
# PyInstaller 7 stops building one-file .app bundles; stay on 6 until the
# macOS build is moved to a folder bundle.
"$PY" -m pip install -r requirements.txt "pyinstaller>=6,<7"

OS="$(uname -s)"

EXCLUDES=(
    tkinter unittest pydoc_data
    PySide6.QtQml PySide6.QtQuick PySide6.QtQuickWidgets PySide6.QtWebEngineCore
    PySide6.QtWebEngineWidgets PySide6.QtWebChannel PySide6.QtMultimedia
    PySide6.QtMultimediaWidgets PySide6.QtCharts PySide6.QtDataVisualization
    PySide6.Qt3DCore PySide6.Qt3DRender PySide6.QtPdf PySide6.QtPdfWidgets
    PySide6.QtSql PySide6.QtTest PySide6.QtOpenGL PySide6.QtOpenGLWidgets
    PySide6.QtSvg PySide6.QtSvgWidgets PySide6.QtBluetooth PySide6.QtPositioning
    PySide6.QtSerialPort PySide6.QtDesigner PySide6.QtHelp PySide6.QtUiTools
)

ARGS=(
    --name chpresence
    --onefile
    --windowed
    --clean
    --noconfirm
    --collect-submodules chpresence
    --add-data "$PWD/LICENSE:."
    --add-data "$PWD/LICENSES:LICENSES"
    --specpath "$PWD/build"         # the generated spec must not replace chpresence.spec
)
for module in "${EXCLUDES[@]}"; do
    ARGS+=(--exclude-module "$module")
done

# On macOS --windowed makes a proper .app bundle; give it a stable identifier.
if [ "$OS" = "Darwin" ]; then
    ARGS+=(--osx-bundle-identifier com.chpresence.app)
fi

echo
echo "Building for $OS..."
"$PY" -m PyInstaller "${ARGS[@]}" run.py

echo
if [ "$OS" = "Darwin" ]; then
    echo "Done - dist/chpresence.app"
else
    echo "Done - dist/chpresence"
fi
