@echo off
setlocal
pushd "%~dp0" || exit /b 1
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -I -B -X utf8 tools\launch.py %*
    goto done
)
py -3.12 -I -B -c "import sys;sys.exit(sys.version_info[:2]!=(3,12))" >nul 2>&1
if not errorlevel 1 (
    py -3.12 -I -B -X utf8 tools\launch.py %*
    goto done
)
python -I -B -c "import sys;sys.exit(sys.version_info[:2]!=(3,12))" >nul 2>&1
if not errorlevel 1 (
    python -I -B -X utf8 tools\launch.py %*
    goto done
)
echo Install Python 3.12 from python.org and try again. See docs\INSTALL.md.
popd
pause
exit /b 1
:done
set "rc=%ERRORLEVEL%"
popd
if not "%rc%"=="0" pause
exit /b %rc%
