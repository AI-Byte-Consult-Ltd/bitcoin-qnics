@echo off
rem Step 2 (after step 1 reached block 979 499): run Bitcoin Quantum alone, no connections.
rem The web wallet is served at http://<this laptop>:8432/btqwallet/ for devices on the same Wi-Fi.
cd /d "%~dp0"
set DATA=C:\NICS\BitcoinQuantum\mainnet-data
set BLOCKS=D:\BitcoinQuantum\blocks
title Bitcoin Quantum mainnet node
bitcoind.exe -datadir="%DATA%" -blocksdir="%BLOCKS%" -connect=0 -listen=0 -dbcache=4000 -btqwallet="%~dp0wallet" -rpcbind=0.0.0.0 -rpcallowip=192.168.0.0/16 -rpcallowip=10.0.0.0/8 -rpcallowip=172.16.0.0/12 -printtoconsole
pause
