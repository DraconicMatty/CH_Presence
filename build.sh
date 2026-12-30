#!/usr/bin/env bash
# Builds a standalone chpresence binary for the current OS.
#   macOS  -> dist/CH Presence.app
#   Linux  -> dist/chpresence       (from chpresence.spec, like Windows)
# Windows uses build.bat instead. The excluded modules below are the spec's:
# keep the two in step. Run it inside a virtual environment: it installs its
# dependencies with pip.
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"

echo "Installing build dependencies..."
"$PY" -m pip install --upgrade pip
# PyInstaller 7 stops building one-file .app bundles; stay on 6 until the
# macOS build is moved to a folder bundle.
"$PY" -m pip install -r requirements.txt "pyinstaller>=6,<7"

OS="$(uname -s)"

if [ "$OS" != "Darwin" ]; then
    echo
    echo "Building for $OS..."
    "$PY" -m PyInstaller chpresence.spec --clean --noconfirm
    echo
    echo "Done - dist/chpresence"
    exit 0
fi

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

# --windowed makes a proper .app bundle; give it a stable identifier.
ARGS+=(--osx-bundle-identifier com.chpresence.app)
ARGS+=(--icon "$PWD/chpresence/assets/chpresence.icns")

echo
echo "Building for $OS..."
"$PY" -m PyInstaller "${ARGS[@]}" run.py

# PyInstaller has no option for the bundle's name or version. Editing
# Info.plist breaks the ad-hoc signature Apple silicon needs, so sign again.
APP="dist/CH Presence.app"
PLIST="$APP/Contents/Info.plist"
VERSION="$("$PY" -c 'import chpresence; print(chpresence.__version__)')"
rm -rf "$APP"
mv dist/chpresence.app "$APP"
plutil -replace CFBundleName -string "CH Presence" "$PLIST"
plutil -replace CFBundleDisplayName -string "CH Presence" "$PLIST"
plutil -replace CFBundleShortVersionString -string "$VERSION" "$PLIST"
plutil -replace CFBundleVersion -string "$VERSION" "$PLIST"
codesign --force --deep --sign - "$APP"
codesign --verify --strict "$APP"

echo
echo "Done - dist/CH Presence.app"
