# Bitcoin Qnics mainnet: CPU mining on several threads to your quantum address.
param([int]$Threads = 4)
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$cli = Join-Path $here "bitcoin-cli.exe"
$net = @("-datadir=C:\NICS\BitcoinQuantum\mainnet-data")
# Not "Cli": in Windows PowerShell that is an alias of Clear-Item.
function BtqCli { (& $cli @net @args) -join "`n" }
function BtqCliJson { BtqCli @args | ConvertFrom-Json }

$height = BtqCli getblockcount
if ($LASTEXITCODE -ne 0) { Write-Host "The node does not answer. Run 2-start-btq.bat and wait a minute." -ForegroundColor Red; exit 1 }
if ([int]$height -lt 979499) { Write-Host "Bitcoin history is not downloaded yet: block $height of 979,499." -ForegroundColor Red; exit 1 }

# Mining needs only the address (mining-address.txt, public). The key file can then
# be kept encrypted (e.g. a 7-Zip archive with a password); it is not read here.
$keyFile = Join-Path $here "quantum-key-MAINNET.json"
$addrFile = Join-Path $here "mining-address.txt"
if (-not (Test-Path $addrFile)) {
    if (-not (Test-Path $keyFile)) {
        BtqCli createquantumkey | Set-Content -Encoding UTF8 $keyFile
        Write-Host "Created a mainnet quantum key: quantum-key-MAINNET.json. This is real money: copy the file to a USB stick." -ForegroundColor Yellow
    }
    (Get-Content $keyFile -Raw | ConvertFrom-Json).address | Set-Content -Encoding ASCII $addrFile
}
$key = [pscustomobject]@{ address = (Get-Content $addrFile -Raw).Trim() }
if ($key.address -notmatch '^(bc1z|bqn1z)[02-9ac-hj-np-z]{58}$') { Write-Host "mining-address.txt does not hold a quantum address bqn1z (or bc1z): $($key.address)" -ForegroundColor Red; exit 1 }
Write-Host "Reward address: $($key.address)" -ForegroundColor Cyan
Write-Host "Mining threads: $Threads. To stop: close this window."

$jobs = 1..$Threads | ForEach-Object {
    Start-Job -ArgumentList $cli, $key.address -ScriptBlock {
        param($cli, $addr)
        while ($true) { & $cli -rpcclienttimeout=0 "-datadir=C:\NICS\BitcoinQuantum\mainnet-data" generatetoaddress 1 $addr 20000000 | Out-Null }
    }
}
# Optional message queue (coinbase-queue.json next to this script; see coinbase-queue.ps1).
$queue = Test-Path (Join-Path $here "coinbase-queue.json")
if ($queue) { . (Join-Path $here "coinbase-queue.ps1"); Write-Host "Coinbase message queue: on" -ForegroundColor Cyan }
try {
    $last = [int](BtqCli getblockcount)
    while ($true) {
        Start-Sleep -Seconds 5
        if ($queue) { CoinbaseQueueStep }
        $h = [int](BtqCli getblockcount)
        if ($h -gt $last) {
            $info = BtqCliJson getmininginfo
            Write-Host ("{0}  Block {1}! Reward 3.125 BQN. Difficulty {2:G4}" -f (Get-Date -Format "HH:mm:ss"), $h, $info.difficulty) -ForegroundColor Green
            $last = $h
        } else { Write-Host -NoNewline "." }
    }
} finally { $jobs | Stop-Job; $jobs | Remove-Job }
