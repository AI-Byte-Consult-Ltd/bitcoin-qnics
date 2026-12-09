@echo off
rem Step 2 (after step 1 reached block 979 499): run Bitcoin Quantum alone, no connections.
cd /d "%~dp0"
set DATA=C:\NICS\BitcoinQuantum\mainnet-data
set BLOCKS=D:\BitcoinQuantum\blocks
title Bitcoin Quantum mainnet node
bitcoind.exe -datadir="%DATA%" -blocksdir="%BLOCKS%" -connect=0 -listen=0 -dbcache=4000 -printtoconsole
pause
