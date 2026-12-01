@echo off
setlocal
cd /d "%~dp0"

rem Find a usable Python: PATH first, then the py launcher, then a local install.
set "PY=python"
where python >nul 2>nul || set "PY=py"
where %PY% >nul 2>nul || set "PY=%LOCALAPPDATA%\Programs\Python\Python314\python.exe"

%PY% launch.py --stop

echo.
echo Done. You can close this window.
echo.
pause
endlocal
