# Bitcoin Quantum: open the web wallet and show its address for phones on the same Wi-Fi.
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$port = 8432
try {
    $null = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 "http://127.0.0.1:$port/btqwallet/api/info"
} catch {
    Write-Host "Узел не отвечает. Запустите 2-start-btq.bat и подождите минуту." -ForegroundColor Red
    exit 1
}
Write-Host "Кошелёк на этом ноутбуке: http://127.0.0.1:$port/btqwallet/" -ForegroundColor Green
Write-Host ""
Write-Host "На телефоне (тот же Wi-Fi) откройте в браузере один из адресов:" -ForegroundColor Green
Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
    ForEach-Object { Write-Host ("   http://" + $_.IPAddress + ":$port/btqwallet/") }
Write-Host ""
Write-Host "Если телефон не открывает страницу: при первом запуске узла Windows спрашивает про брандмауэр, нужно разрешить для частных сетей."
$keyFile = Join-Path $here "quantum-key-MAINNET.json"
if (Test-Path $keyFile) {
    Write-Host ""
    Write-Host "Чтобы видеть в кошельке намайненные монеты, нажмите в нём «Восстановить» и вставьте ключ seed из файла quantum-key-MAINNET.json." -ForegroundColor Yellow
}
Start-Process "http://127.0.0.1:$port/btqwallet/"
