@echo off
setlocal
title TalkPilot
cd /d "%~dp0"

echo ==========================================
echo   TALKPILOT  (talkpilot: a Bangla voice helpline)
echo ==========================================
echo.

where py >nul 2>&1
if errorlevel 1 (
  echo [X] Python was not found.
  echo     Install Python 3.12 from python.org, tick "Add to PATH",
  echo     then run this file again.
  echo.
  pause
  exit /b 1
)

rem another program on the same port stops the server from starting
netstat -ano | findstr /r /c:":8765 .*LISTENING" >nul && (
  echo [X] Port 8765 is already in use. Close the other TalkPilot window first.
  pause
  exit /b 1
)

echo [1/4] Checking the Python environment ...
if not exist ".venv\Scripts\python.exe" (
  echo       creating it, the first run takes a few minutes ...
  py -3.12 -m venv .venv || goto fail
  ".venv\Scripts\python.exe" -m pip install -e ".[dev]" || goto fail
)

echo [2/4] Checking the web console build ...
set "STAMP="
for /f %%h in ('git log -1 --format^=%%h -- web 2^>nul') do set "STAMP=%%h"
set "BUILT="
if exist "web\dist\.stamp" set /p BUILT=<"web\dist\.stamp"
if not exist "web\dist\index.html" set "BUILT="
if not "%BUILT%"=="%STAMP%" (
  where npm >nul 2>&1 || (
    echo [X] Node.js is needed once to build the console. Install Node 20 from nodejs.org.
    goto fail
  )
  echo       building it ...
  pushd web
  call npm install --no-audit --no-fund || (popd & goto fail)
  call npm run build || (popd & goto fail)
  popd
  if defined STAMP (echo %STAMP%)>"web\dist\.stamp"
)

set PYTHONUTF8=1
echo [3/4] Starting the call server ...
start "TalkPilot server" /min ".venv\Scripts\talkpilot.exe" serve

echo [4/4] Waiting for it to answer ...
for /l %%i in (1,1,40) do (
  curl -s -o nul http://127.0.0.1:8765/ && goto ready
  timeout /t 2 /nobreak >nul
)
echo [X] The server did not answer. Look at the "TalkPilot server" window for the error.
pause
exit /b 1

:ready
echo       Ready.
echo.
echo   Open        http://127.0.0.1:8765/
echo.
echo   Test call   press "Text call and clips", then type
echo               amar order ta kothay  and a phone number from the list
echo   Live voice  put GEMINI_API_KEY in .env; without it the offline rules answer
echo   Stop it     close the "TalkPilot server" window
echo.

start "" http://127.0.0.1:8765/
pause
exit /b 0

:fail
echo.
echo [X] TalkPilot did not start. Read the message above.
pause
exit /b 1
