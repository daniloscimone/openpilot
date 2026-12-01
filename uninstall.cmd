@echo off
setlocal
where py >nul 2>nul
if errorlevel 1 goto python
py -3.12 -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>nul
if errorlevel 1 goto python
py -3.12 "%~dp0scripts\source_launcher.py" uninstall %*
exit /b %errorlevel%
:python
where python >nul 2>nul
if errorlevel 1 (
    echo Install Python 3.12 and add it to PATH. 1>&2
    exit /b 1
)
python "%~dp0scripts\source_launcher.py" uninstall %*
exit /b %errorlevel%
