@echo off
setlocal
cd /d "%~dp0"
if "%PORT%"=="" set PORT=8787
if "%HOST%"=="" set HOST=0.0.0.0
if "%AUTO_WAKE%"=="" set AUTO_WAKE=1

where py >nul 2>&1
if %ERRORLEVEL%==0 (
  echo Starting Android Desk Hub on http://127.0.0.1:%PORT% ...
  py -3 server.py
) else (
  echo Starting Android Desk Hub on http://127.0.0.1:%PORT% ...
  python server.py
)
