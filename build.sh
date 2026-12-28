#!/usr/bin/env bash
# Builds a standalone chpresence binary for the current OS.
#   macOS  -> dist/chpresence.app
#   Linux  -> dist/chpresence
# Windows uses build.bat (chpresence.spec) instead. Mirrors that spec's excludes.
set -euo pipefail

PY="${PYTHON:-python3}"

echo "Installing build dependencies..."
"$PY" -m pip install --upgrade pip
"$PY" -m pip install -r requirements.txt pyinstaller

OS="$(uname -s)"

ARGS=(
    --name chpresence
    --onefile
    --windowed
    --clean
    --noconfirm
    --collect-submodules chpresence
    --add-data "LICENSE:."
    --add-data "LICENSES:LICENSES"
    --exclude-module PySide6.QtWebEngineCore
    --exclude-module PySide6.QtWebEngineWidgets
    --exclude-module PySide6.Qt3DCore
    --exclude-module PySide6.QtMultimedia
    --exclude-module PySide6.QtQuick
    --exclude-module PySide6.QtQml
    --exclude-module PySide6.QtCharts
    --exclude-module PySide6.QtDataVisualization
    --exclude-module PySide6.QtPdf
    --exclude-module PySide6.QtSql
    --exclude-module tkinter
)

# On macOS --windowed makes a proper .app bundle; give it a stable identifier.
if [ "$OS" = "Darwin" ]; then
    ARGS+=(--osx-bundle-identifier com.chpresence.app)
fi

echo
echo "Building for $OS..."
"$PY" -m PyInstaller "${ARGS[@]}" run.py

echo
if [ "$OS" = "Darwin" ]; then
    echo "Done — dist/chpresence.app"
else
    echo "Done — dist/chpresence"
fi
