# Bitcoin Quantum: balance of your mining address (from quantum-key.json).
param([string]$Data)
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$cli = Join-Path $here "bitcoin-cli.exe"
$net = @("-datadir=$Data")
function BtqCli { (& $cli @net @args) -join "`n" }
function BtqCliJson { BtqCli @args | ConvertFrom-Json }
$keyFile = Join-Path $here "quantum-key.json"
if (-not (Test-Path $keyFile)) { Write-Host "No key yet: run 3-mine.bat first, or check any address on https://explorer.aibyteconsult.com/"; exit 1 }
$key = Get-Content $keyFile -Raw | ConvertFrom-Json
$height = [int](BtqCli getblockcount)
$desc = '[\"addr(' + $key.address + ')\"]'
Write-Host "Scanning the coin database, about 2 minutes..."
$scan = BtqCliJson scantxoutset start $desc
Write-Host "Address:  $($key.address)"
Write-Host "Height:   $height (fork at 979 500)"
Write-Host "Balance:  $($scan.total_amount) BTQ (mining rewards become spendable after 100 blocks)"
