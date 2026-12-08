@echo off
rem Starts TalkPilot on http://127.0.0.1:8765 . Needs Python 3.12 and Node 20 the first time.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating the Python environment...
  py -3.12 -m venv .venv || goto :fail
  ".venv\Scripts\python.exe" -m pip install -e ".[dev]" || goto :fail
)
if not exist "web\dist\index.html" (
  echo Building the web console...
  pushd web
  call npm install --no-audit --no-fund || goto :failweb
  call npm run build || goto :failweb
  popd
)
start "" http://127.0.0.1:8765
".venv\Scripts\talkpilot.exe" serve
goto :eof
:failweb
popd
:fail
echo Setup failed. See the messages above.
pause
