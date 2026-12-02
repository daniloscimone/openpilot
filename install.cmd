@echo off
setlocal DisableDelayedExpansion
where py >nul 2>nul
if errorlevel 1 goto python
py -3.12 -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>nul
if errorlevel 1 goto python
py -3.12 "%~dp0scripts\source_launcher.py" install %*
exit /b %errorlevel%
:python
where python >nul 2>nul
if errorlevel 1 goto cached
python -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>nul
if errorlevel 1 goto cached
python "%~dp0scripts\source_launcher.py" install %*
exit /b %errorlevel%
:cached
if not exist "%~dp0.openpilot-python-path" goto missing
set "cached="
set /p "cached="<"%~dp0.openpilot-python-path"
if not defined cached goto missing
if not exist "%cached%" goto missing
"%cached%" -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>nul
if errorlevel 1 goto missing
"%cached%" "%~dp0scripts\source_launcher.py" install %*
exit /b %errorlevel%
:missing
powershell -NoProfile -File "%~dp0scripts\python_bootstrap.ps1" %*
exit /b %errorlevel%
