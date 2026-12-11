@echo off
cd /d "%~dp0"
"%~dp0bitcoin-cli.exe" -datadir="C:\NICS\BitcoinQuantum\mainnet-data" getblockchaininfo
pause
