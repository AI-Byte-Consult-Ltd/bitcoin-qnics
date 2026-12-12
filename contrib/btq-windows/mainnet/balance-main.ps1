# Bitcoin Qnics mainnet: balance of your quantum address.
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$cli = Join-Path $here "bitcoin-cli.exe"
$net = @("-datadir=C:\NICS\BitcoinQuantum\mainnet-data")
function BtqCli { (& $cli @net @args) -join "`n" }
function BtqCliJson { BtqCli @args | ConvertFrom-Json }
$addrFile = Join-Path $here "mining-address.txt"
if (-not (Test-Path $addrFile)) { Write-Host "Адреса ещё нет: запустите 3-mine.bat."; exit 1 }
$key = [pscustomobject]@{ address = (Get-Content $addrFile -Raw).Trim() }
$height = [int](BtqCli getblockcount)
$desc = '[\"addr(' + $key.address + ')\"]'
$scan = BtqCliJson scantxoutset start $desc
Write-Host "Адрес:       $($key.address)"
Write-Host "Высота:      $height (форк на 979 500)"
Write-Host "Баланс:      $($scan.total_amount) BQN (награда тратится через 100 блоков)"
