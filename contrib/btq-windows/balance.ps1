# Bitcoin Quantum test network: balance of your quantum address.
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$cli = Join-Path $here "bitcoin-cli.exe"
$net = @("-chain=btqtest", "-datadir=$here\data")
# Not "Cli": in Windows PowerShell that is an alias of Clear-Item, and aliases win over functions.
function BtqCli { (& $cli @net @args) -join "`n" }
function BtqCliJson { BtqCli @args | ConvertFrom-Json }
$keyFile = Join-Path $here "quantum-key.json"
if (-not (Test-Path $keyFile)) { Write-Host "Ключа ещё нет: запустите 2-mine.bat."; exit 1 }
$key = Get-Content $keyFile -Raw | ConvertFrom-Json
$height = [int](BtqCli getblockcount)
# Windows PowerShell 5 strips plain quotes from native arguments (and -stdin gets a BOM), so escape them.
$desc = '[\"addr(' + $key.address + ')\"]'
$scan = BtqCliJson scantxoutset start $desc
$mature = 0; $young = 0
foreach ($u in $scan.unspents) {
    if ($u.coinbase -and ($height - $u.height) -lt 100) { $young += $u.amount } else { $mature += $u.amount }
}
Write-Host "Адрес:        $($key.address)"
Write-Host "Высота сети:  $height"
Write-Host "Всего:        $($scan.total_amount) tBTQ"
Write-Host "Можно тратить: $mature tBTQ (награда за блок созревает через 100 блоков)"
Write-Host "Созревает:    $young tBTQ"
