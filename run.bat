@echo off
setlocal
set "APP_PYTHONW=pythonw.exe"
if exist "%~dp0.venv\Scripts\pythonw.exe" set "APP_PYTHONW=%~dp0.venv\Scripts\pythonw.exe"
start "" /D "%~dp0" "%APP_PYTHONW%" -m src.main

