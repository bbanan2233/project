@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "PYTHONDONTWRITEBYTECODE=1"
py -3 -c "import sys; sys.exit(sys.version_info[:2] < (3,10))" >nul 2>nul
if not errorlevel 1 goto launcher
python -c "import sys; sys.exit(sys.version_info[:2] < (3,10))" >nul 2>nul
if not errorlevel 1 goto python
echo Нужен Python 3.10 или новее. Для автономного показа откройте index.html.
pause
exit /b 1
:launcher
py -3 server.py
goto finished
:python
python server.py
:finished
set "code=%errorlevel%"
pause
exit /b %code%
