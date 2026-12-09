@echo off
REM One-click start for Windows (no Docker needed). Requires Python 3.10 or newer.
cd /d "%~dp0"
if not exist .venv (
    echo Creating virtual environment...
    python -m venv .venv
)
call .venv\Scripts\activate
echo Installing packages...
pip install -r requirements.txt
echo Starting dashboard. First run trains the model (about 30-60 seconds).
echo Open http://localhost:8000 in your browser.
python -m app.main
pause
