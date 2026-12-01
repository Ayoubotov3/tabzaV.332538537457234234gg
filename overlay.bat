@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
title CS2 Radar - Native Overlay

rem Find a usable Python: PATH first, then the py launcher, then a local install.
set "PY=python"
where python >nul 2>nul || set "PY=py"
where %PY% >nul 2>nul || set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"

echo [Radar] Installing Pillow for map images (first run only)...
%PY% -m pip install Pillow --quiet 2>nul
echo [Radar] Launching native exclusive overlay window...
%PY% overlay_exclusive.py %*
pause
endlocal
