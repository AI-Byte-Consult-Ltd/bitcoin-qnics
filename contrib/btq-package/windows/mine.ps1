# Bitcoin Qnics: CPU mining on several threads to your quantum (bqn1z...) address.
param([string]$Data, [int]$Threads = 0)
# Default: all CPU cores but one, so the computer stays usable (RandomX is CPU-heavy).
if ($Threads -le 0) { $Threads = [Math]::Max(1, [Environment]::ProcessorCount - 1) }
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$cli = Join-Path $here "bitcoin-cli.exe"
$net = @("-datadir=$Data")
function BtqCli { (& $cli @net @args) -join "`n" }
function BtqCliJson { BtqCli @args | ConvertFrom-Json }

$height = BtqCli getblockcount
if ($LASTEXITCODE -ne 0) { Write-Host "The node does not answer. Start 2-start-node.bat and wait a minute." -ForegroundColor Red; exit 1 }
if ([int]$height -lt 979499) { Write-Host "Bitcoin history is not complete yet: block $height of 979 499. Finish step 1 first." -ForegroundColor Red; exit 1 }
$peers = [int](BtqCli getconnectioncount)
if ($peers -eq 0) {
    Write-Host "WARNING: the node has no peers. Blocks you mine now stay on your own copy of the chain" -ForegroundColor Yellow
    Write-Host "and are lost when you join the network later. Mine alone only if you know you run the only node." -ForegroundColor Yellow
    if ((Read-Host "Type SOLO to mine anyway") -ne "SOLO") { exit 1 }
}

$keyFile = Join-Path $here "quantum-key.json"
if (-not (Test-Path $keyFile)) {
    BtqCli createquantumkey | Set-Content -Encoding UTF8 $keyFile
    Write-Host "Created your quantum key: quantum-key.json. It holds real money: copy it to a USB stick and never share it." -ForegroundColor Yellow
}
$key = Get-Content $keyFile -Raw | ConvertFrom-Json
Write-Host "Rewards go to: $($key.address)" -ForegroundColor Cyan
Write-Host "Mining threads: $Threads. Stop: close this window."

$jobs = 1..$Threads | ForEach-Object {
    Start-Job -ArgumentList $cli, $Data, $key.address -ScriptBlock {
        param($cli, $data, $addr)
        while ($true) { & $cli -rpcclienttimeout=0 "-datadir=$data" generatetoaddress 1 $addr 20000000 | Out-Null }
    }
}
try {
    $last = [int](BtqCli getblockcount)
    while ($true) {
        Start-Sleep -Seconds 5
        $h = [int](BtqCli getblockcount)
        if ($h -gt $last) {
            $info = BtqCliJson getmininginfo
            Write-Host ("{0}  New block {1}. Difficulty {2:G4}" -f (Get-Date -Format "HH:mm:ss"), $h, $info.difficulty) -ForegroundColor Green
            $last = $h
        } else { Write-Host -NoNewline "." }
    }
} finally { $jobs | Stop-Job; $jobs | Remove-Job }
