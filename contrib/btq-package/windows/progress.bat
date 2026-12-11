@echo off
rem Shows how far the node is: look at "blocks" (target for step 1: 979499).
cd /d "%~dp0"
call "%~dp0settings.bat"
"%~dp0bitcoin-cli.exe" -datadir="%DATA%" getblockchaininfo
pause
