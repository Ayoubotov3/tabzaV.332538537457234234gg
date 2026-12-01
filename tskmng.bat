@echo off
setlocal
cd /d "%~dp0"

rem Find a usable Python: PATH first, then the py launcher, then a local install.
set "PY=python"
where python >nul 2>nul || set "PY=py"
where %PY% >nul 2>nul || set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"

start "" %PY% launch.py

echo Radar started inside Task Manager.
echo.
echo Accept the UAC prompt when it appears.
echo To stop it, double-click stop.bat
timeout /t 3 >nul
endlocal
