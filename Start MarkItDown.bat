@echo off
setlocal
set "PYTHONW=%~dp0.venv\Scripts\pythonw.exe"

if not exist "%PYTHONW%" (
    echo MarkItDown is not set up yet.
    echo Run the installation steps in README.md first.
    pause
    exit /b 1
)

start "" "%PYTHONW%" -m markitdown_desktop.app
