@echo off
rem Bitcoin Qnics test network node. Close this window to stop the node.
cd /d "%~dp0"
if not exist data mkdir data
if not exist data\bitcoin.conf copy /y bitcoin.conf data\bitcoin.conf >nul
title Bitcoin Qnics test node
"%~dp0bitcoind.exe" -chain=btqtest -datadir="%~dp0data" -printtoconsole
pause
