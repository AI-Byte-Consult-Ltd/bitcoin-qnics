# Bitcoin Qnics: optional queue of coinbase messages for the miner.
# Loaded by mine-main.ps1 only when coinbase-queue.json sits next to it:
#   { "next": "https://.../bqn-message-next", "mined": "https://.../bqn-message-mined", "token": "..." }
# The file is private (it holds the token): never put it into the repository.
# Flow: when the node holds no pending message, ask "next" for one line and set it
# with setcoinbasetext. The node clears it once a block mined here carries it; we
# then find that block and report it to "mined". The state survives restarts in
# coinbase-queue-state.json. A message set by hand (e.g. the opening headline with
# its not_before time) is never touched: the queue waits until it is mined.

$script:CbqDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script:CbqConf = Get-Content (Join-Path $CbqDir "coinbase-queue.json") -Raw | ConvertFrom-Json
$script:CbqStateFile = Join-Path $CbqDir "coinbase-queue-state.json"
$script:CbqState = if (Test-Path $CbqStateFile) { Get-Content $CbqStateFile -Raw | ConvertFrom-Json } else { $null }
$script:CbqNextCheck = Get-Date

# JSON-RPC over HTTP with the node's cookie: no shell quoting, so any printable text goes through as is.
function CbqRpc([string]$method, [object[]]$params) {
    $cookie = (Get-Content "C:\NICS\BitcoinQuantum\mainnet-data\.cookie" -Raw).Trim()
    $auth = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes($cookie))
    $body = @{ jsonrpc = "1.0"; id = "cbq"; method = $method; params = @($params) } | ConvertTo-Json -Depth 5 -Compress
    $r = Invoke-RestMethod -Uri "http://127.0.0.1:8432/" -Method Post -Body $body -ContentType "application/json" -Headers @{ Authorization = "Basic $auth" } -TimeoutSec 60
    return $r.result
}

function CbqPost([string]$url, [hashtable]$data) {
    $data.token = $CbqConf.token
    return Invoke-RestMethod -Uri $url -Method Post -Body ($data | ConvertTo-Json -Compress) -ContentType "application/json" -TimeoutSec 30
}

function CbqSave { if ($CbqState) { $CbqState | ConvertTo-Json -Compress | Set-Content -Encoding UTF8 $CbqStateFile } elseif (Test-Path $CbqStateFile) { Remove-Item $CbqStateFile } }

function CbqHex([string]$s) { -join ([Text.Encoding]::ASCII.GetBytes($s) | ForEach-Object { $_.ToString("x2") }) }

# Look back from the tip for the block whose coinbase carries $text.
function CbqFindBlock([string]$text, [int]$fromHeight) {
    $hex = CbqHex $text
    $tip = [int](CbqRpc "getblockcount" @())
    for ($h = $tip; $h -ge [Math]::Max($fromHeight, $tip - 200); $h--) {
        $hash = CbqRpc "getblockhash" @($h)
        $b = CbqRpc "getblock" @($hash, 2)
        if ($b.tx[0].vin[0].coinbase -like "*$hex*") { return @{ height = $h; hash = $hash } }
    }
    return $null
}

function CoinbaseQueueStep {
    if ((Get-Date) -lt $script:CbqNextCheck) { return }
    $script:CbqNextCheck = (Get-Date).AddSeconds(30)
    try {
        $pending = (CbqRpc "setcoinbasetext" @()).text
        if ($pending) { return }                       # a message is waiting for our next block
        if ($script:CbqState) {                        # our message is gone: mined, or lost in a node restart
            $found = CbqFindBlock $CbqState.text ([int]$CbqState.setAt)
            if ($found) {
                $r = CbqPost $CbqConf.mined @{ ref = $CbqState.ref; height = $found.height; hash = $found.hash }
                Write-Host ("{0}  Message {1} is in block {2} (reported: {3})" -f (Get-Date -Format "HH:mm:ss"), $CbqState.ref, $found.height, $r.ok) -ForegroundColor Magenta
                $script:CbqState = $null; CbqSave
            } else {
                CbqRpc "setcoinbasetext" @($CbqState.text, 0) | Out-Null   # node restarted: set it again
                return
            }
        }
        $n = CbqPost $CbqConf.next @{}
        if ($n.ref) {
            CbqRpc "setcoinbasetext" @([string]$n.text, 0) | Out-Null
            $script:CbqState = [pscustomobject]@{ ref = [string]$n.ref; text = [string]$n.text; setAt = [int](CbqRpc "getblockcount" @()) }
            CbqSave
            Write-Host ("{0}  Next block carries message {1}" -f (Get-Date -Format "HH:mm:ss"), $n.ref) -ForegroundColor Magenta
        }
    } catch {
        Write-Host ("{0}  Message queue: {1}" -f (Get-Date -Format "HH:mm:ss"), $_.Exception.Message) -ForegroundColor DarkYellow
    }
}
