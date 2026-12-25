@echo off
cd /d "%~dp0"
pythonw.exe "%~dp0app.py"
if errorlevel 1 pause
