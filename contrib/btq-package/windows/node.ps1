# Bitcoin Quantum node: starts bitcoind in BTQ mode with the peers from peers.txt.
param([string]$Data, [string]$PruneArg = "", [int]$DbCache = 4000)
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$peers = @(Get-Content (Join-Path $here "peers.txt") -ErrorAction SilentlyContinue |
    ForEach-Object { $_.Trim() } | Where-Object { $_ -and -not $_.StartsWith("#") })
$nodeArgs = @("-datadir=$Data", "-dbcache=$DbCache", "-btqwallet=$(Join-Path $here 'wallet')", "-printtoconsole")
if ($PruneArg) { $nodeArgs += $PruneArg }
if ($peers.Count -gt 0) {
    Write-Host ("Connecting to {0} Bitcoin Quantum peer(s) from peers.txt" -f $peers.Count) -ForegroundColor Green
    $nodeArgs += "-listen=0"
    foreach ($p in $peers) { $nodeArgs += "-connect=$p" }
} else {
    Write-Host "peers.txt is empty: the node runs alone and sees no other Bitcoin Quantum nodes." -ForegroundColor Yellow
    $nodeArgs += @("-connect=0", "-listen=0")
}
& (Join-Path $here "bitcoind.exe") @args
