param(
    [Parameter(Mandatory = $true)]
    [string]$SessionId,

    [Parameter(Mandatory = $true)]
    [string]$Prompt,

    [string]$BridgeRoot = "$env:LOCALAPPDATA\CodexClaudeBridge"
)

$ErrorActionPreference = "Stop"

$sessionRoot = Join-Path $BridgeRoot $SessionId
$inbox = Join-Path $sessionRoot "inbox"
$pidFile = Join-Path $sessionRoot "bridge.pid"

if (-not (Test-Path -LiteralPath $pidFile)) {
    throw "Visible Claude bridge is not running for session $SessionId"
}

New-Item -ItemType Directory -Path $inbox -Force | Out-Null

$stamp = Get-Date -Format "yyyyMMddTHHmmssfff"
$id = [Guid]::NewGuid().ToString("N")
$temporaryPath = Join-Path $inbox "$stamp-$id.prompt.tmp"
$readyPath = Join-Path $inbox "$stamp-$id.prompt.ready"

[System.IO.File]::WriteAllText(
    $temporaryPath,
    $Prompt,
    [System.Text.UTF8Encoding]::new($false)
)
Move-Item -LiteralPath $temporaryPath -Destination $readyPath

Write-Output $readyPath
