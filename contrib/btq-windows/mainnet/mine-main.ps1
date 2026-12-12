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
if ($LASTEXITCODE -ne 0) { Write-Host "Узел не отвечает. Запустите 2-start-btq.bat и подождите минуту." -ForegroundColor Red; exit 1 }
if ([int]$height -lt 979499) { Write-Host "История Bitcoin ещё не скачана: блок $height из 979 499." -ForegroundColor Red; exit 1 }

# Mining needs only the address (mining-address.txt, public). The key file can then
# be kept encrypted (e.g. a 7-Zip archive with a password); it is not read here.
$keyFile = Join-Path $here "quantum-key-MAINNET.json"
$addrFile = Join-Path $here "mining-address.txt"
if (-not (Test-Path $addrFile)) {
    if (-not (Test-Path $keyFile)) {
        BtqCli createquantumkey | Set-Content -Encoding UTF8 $keyFile
        Write-Host "Создан квантовый ключ основной сети: quantum-key-MAINNET.json. Это настоящие деньги: сделайте копию файла на флешку." -ForegroundColor Yellow
    }
    (Get-Content $keyFile -Raw | ConvertFrom-Json).address | Set-Content -Encoding ASCII $addrFile
}
$key = [pscustomobject]@{ address = (Get-Content $addrFile -Raw).Trim() }
if ($key.address -notmatch '^(bc1z|bqn1z)[02-9ac-hj-np-z]{58}$') { Write-Host "В mining-address.txt не квантовый адрес bqn1z (или bc1z): $($key.address)" -ForegroundColor Red; exit 1 }
Write-Host "Адрес для наград: $($key.address)" -ForegroundColor Cyan
Write-Host "Потоков майнинга: $Threads. Остановить: закрыть окно."

$jobs = 1..$Threads | ForEach-Object {
    Start-Job -ArgumentList $cli, $key.address -ScriptBlock {
        param($cli, $addr)
        while ($true) { & $cli -rpcclienttimeout=0 "-datadir=C:\NICS\BitcoinQuantum\mainnet-data" generatetoaddress 1 $addr 20000000 | Out-Null }
    }
}
try {
    $last = [int](BtqCli getblockcount)
    while ($true) {
        Start-Sleep -Seconds 5
        $h = [int](BtqCli getblockcount)
        if ($h -gt $last) {
            $info = BtqCliJson getmininginfo
            Write-Host ("{0}  Блок {1}! Награда 3.125 BQN. Сложность {2:G4}" -f (Get-Date -Format "HH:mm:ss"), $h, $info.difficulty) -ForegroundColor Green
            $last = $h
        } else { Write-Host -NoNewline "." }
    }
} finally { $jobs | Stop-Job; $jobs | Remove-Job }
