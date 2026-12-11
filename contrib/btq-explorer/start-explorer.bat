@echo off
rem BQN Explorer: local block explorer for the Bitcoin Qnics node on this laptop.
rem Needs the node running (mainnet\2-start-btq.bat). Opens http://127.0.0.1:8480/
cd /d "%~dp0"
title BQN Explorer
set DATA=C:\NICS\BitcoinQuantum\mainnet-data
start "" http://127.0.0.1:8480/
python "%~dp0btq_explorer.py" --datadir "%DATA%" --bind 127.0.0.1 --port 8480
pause
