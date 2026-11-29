@echo off
rem Launch the source app without a console, using the repository as its working directory.
start "" /D "%~dp0" pythonw -m src.main

