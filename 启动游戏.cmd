@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "RUNNER="
if exist ".venv\Scripts\python.exe" ".venv\Scripts\python.exe" -c "from aiohttp import web" >nul 2>&1 && set "RUNNER=.venv\Scripts\python.exe"
if not defined RUNNER python -c "from aiohttp import web" >nul 2>&1 && set "RUNNER=python"
if not defined RUNNER py -3 -c "from aiohttp import web" >nul 2>&1 && set "RUNNER=py -3"
if not defined RUNNER (
  echo Cannot find Python 3 with aiohttp. See README.md for setup instructions.
  pause
  exit /b 1
)
%RUNNER% server.py %*
if errorlevel 1 pause
