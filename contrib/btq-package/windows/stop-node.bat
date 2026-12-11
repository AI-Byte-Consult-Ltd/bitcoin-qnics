@echo off
rem Stops the node cleanly (same as Ctrl+C in its window).
cd /d "%~dp0"
call "%~dp0settings.bat"
"%~dp0bitcoin-cli.exe" -datadir="%DATA%" stop
pause
