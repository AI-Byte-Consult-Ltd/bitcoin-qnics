# Bitcoin Quantum: open the web wallet and show its address for phones on the same Wi-Fi.
$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$port = 8432
try {
    $null = Invoke-WebRequest -UseBasicParsing -TimeoutSec 5 "http://127.0.0.1:$port/btqwallet/api/info"
} catch {
    Write-Host "The node does not answer. Start 2-start-node.bat and wait a minute." -ForegroundColor Red
    exit 1
}
Write-Host "Wallet on this computer: http://127.0.0.1:$port/btqwallet/" -ForegroundColor Green
Write-Host "The key stays in this browser, encrypted with your wallet password. The node never sees it."
$keyFile = Join-Path $here "quantum-key.json"
if (Test-Path $keyFile) {
    Write-Host ""
    Write-Host "To see your mined coins in the wallet, choose Restore and paste the seed from quantum-key.json." -ForegroundColor Yellow
}
Start-Process "http://127.0.0.1:$port/btqwallet/"
