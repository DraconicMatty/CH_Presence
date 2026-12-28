@echo off
REM Builds dist\chpresence.exe - a single file with no Python needed.
setlocal
cd /d "%~dp0"

set "PY=python"
where python >nul 2>nul || set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"

echo Installing build dependencies...
"%PY%" -m pip install --upgrade pip
"%PY%" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto fail

echo.
echo Building...
"%PY%" -m PyInstaller chpresence.spec --clean --noconfirm
if errorlevel 1 goto fail

echo.
echo Done - dist\chpresence.exe
goto end

:fail
echo.
echo Build failed. Check the output above.
exit /b 1

:end
endlocal
