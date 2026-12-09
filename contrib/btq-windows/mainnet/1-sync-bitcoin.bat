@echo off
rem Step 1: download Bitcoin's history (blocks up to 979 499) from the Bitcoin network.
rem Takes 10-20 hours. Keep the laptop on and plugged in. Close this window to pause.
cd /d "%~dp0"
set DATA=C:\NICS\BitcoinQuantum\mainnet-data
set BLOCKS=D:\BitcoinQuantum\blocks
if not exist "%DATA%" mkdir "%DATA%"
if not exist "%BLOCKS%" mkdir "%BLOCKS%"
title Bitcoin Quantum - downloading Bitcoin history
bitcoind.exe -btcsync -listen=0 -datadir="%DATA%" -blocksdir="%BLOCKS%" -dbcache=8000 -printtoconsole
pause
