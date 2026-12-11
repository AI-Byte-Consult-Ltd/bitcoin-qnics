@echo off
rem Step 1: download Bitcoin's history (blocks up to 979 499) from the Bitcoin network.
rem Takes 10-20 hours. Keep the laptop on and plugged in. Close this window to pause.
cd /d "%~dp0"
set DATA=C:\NICS\BitcoinQuantum\mainnet-data
if not exist "%DATA%" mkdir "%DATA%"
title Bitcoin Quantum - downloading Bitcoin history
"%~dp0bitcoind.exe" -btcsync -listen=0 -datadir="%DATA%" -prune=10000 -dbcache=8000 -printtoconsole
pause
