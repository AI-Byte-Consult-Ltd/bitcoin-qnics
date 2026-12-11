@echo off
cd /d "%~dp0"
call "%~dp0settings.bat"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0mine.ps1" -Data "%DATA%"
pause
