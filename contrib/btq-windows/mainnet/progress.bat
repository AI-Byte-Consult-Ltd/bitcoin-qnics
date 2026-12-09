@echo off
cd /d "%~dp0"
bitcoin-cli.exe -datadir="C:\NICS\BitcoinQuantum\mainnet-data" getblockchaininfo
pause
