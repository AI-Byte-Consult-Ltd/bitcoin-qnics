@echo off
rem Step 1: download Bitcoin's block history up to block 979 499 (the fork parent)
rem from the ordinary Bitcoin network. Takes 10-30 hours depending on your internet
rem and disk. Close the window to pause; start it again to continue.
cd /d "%~dp0"
call "%~dp0settings.bat"
if not exist "%DATA%" mkdir "%DATA%"
title Bitcoin Quantum - step 1 - downloading Bitcoin history
"%~dp0bitcoind.exe" -btcsync -listen=0 -datadir="%DATA%" %PRUNEARG% -dbcache=%DBCACHE% -printtoconsole
pause
