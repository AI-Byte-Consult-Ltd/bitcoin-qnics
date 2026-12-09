# Bitcoin Quantum test network: CPU mining to your quantum address.
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$cli = Join-Path $here "bitcoin-cli.exe"
$net = @("-chain=btqtest", "-datadir=$here\data")
# Not "Cli": in Windows PowerShell that is an alias of Clear-Item, and aliases win over functions.
function BtqCli { (& $cli @net @args) -join "`n" }
function BtqCliJson { BtqCli @args | ConvertFrom-Json }

try { BtqCli getblockcount | Out-Null } catch { }
if ($LASTEXITCODE -ne 0) {
    Write-Host "Узел не запущен. Сначала откройте 1-start-node.bat и подождите 10 секунд." -ForegroundColor Red
    exit 1
}

$keyFile = Join-Path $here "quantum-key.json"
if (-not (Test-Path $keyFile)) {
    BtqCli createquantumkey | Set-Content -Encoding UTF8 $keyFile
    Write-Host "Создан новый квантовый ключ (ML-DSA-44), он сохранён в quantum-key.json." -ForegroundColor Green
}
$key = Get-Content $keyFile -Raw | ConvertFrom-Json
Write-Host "Ваш квантовый адрес: $($key.address)" -ForegroundColor Cyan
Write-Host "Майнинг идёт на процессоре. Остановить: закрыть окно или Ctrl+C."
Write-Host ""

while ($true) {
    $found = BtqCliJson generatetoaddress 1 $key.address 3000000
    if ($found.Count -gt 0) {
        $info = BtqCliJson getmininginfo
        $time = Get-Date -Format "HH:mm:ss"
        Write-Host ("{0}  Найден блок {1}! Награда 50 tBTQ. Сложность {2:G4}" -f $time, $info.blocks, $info.difficulty) -ForegroundColor Green
    } else {
        Write-Host -NoNewline "."
    }
}
