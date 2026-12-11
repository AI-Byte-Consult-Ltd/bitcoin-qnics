@echo off
rem Step 2 (after step 1 reached block 979 499): run the Bitcoin Quantum node.
rem It connects only to the Bitcoin Quantum peers listed in peers.txt.
rem The web wallet is served at http://127.0.0.1:8432/btqwallet/ .
cd /d "%~dp0"
call "%~dp0settings.bat"
title Bitcoin Quantum node
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0node.ps1" -Data "%DATA%" -PruneArg "%PRUNEARG%" -DbCache %DBCACHE%
pause
