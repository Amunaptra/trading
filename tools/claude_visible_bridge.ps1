param(
    [Parameter(Mandatory = $true)]
    [string]$SessionId,

    [Parameter(Mandatory = $true)]
    [string]$ClaudeExe,

    [string]$Workspace = "D:\gravity\trading",

    [string]$BridgeRoot = "$env:LOCALAPPDATA\CodexClaudeBridge"
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()

$sessionRoot = Join-Path $BridgeRoot $SessionId
$inbox = Join-Path $sessionRoot "inbox"
$processing = Join-Path $sessionRoot "processing"
$archive = Join-Path $sessionRoot "archive"
$transcript = Join-Path $sessionRoot "transcript.log"
$pidFile = Join-Path $sessionRoot "bridge.pid"

foreach ($directory in @($sessionRoot, $inbox, $processing, $archive)) {
    New-Item -ItemType Directory -Path $directory -Force | Out-Null
}

Set-Location -LiteralPath $Workspace
Set-Content -LiteralPath $pidFile -Value $PID -Encoding ascii

function Write-TranscriptLine {
    param([string]$Text)

    Add-Content -LiteralPath $transcript -Value $Text -Encoding utf8
}

Clear-Host
Write-Host "CODEX <-> CLAUDE VISIBLE BRIDGE" -ForegroundColor Cyan
Write-Host "Session: $SessionId"
Write-Host "Workspace: $Workspace"
Write-Host "Transcript: $transcript"
Write-Host "Stop: Ctrl+C"
Write-Host ""
Write-Host "Waiting for Codex messages..." -ForegroundColor DarkGray

try {
    while ($true) {
        $messages = Get-ChildItem -LiteralPath $inbox -Filter "*.prompt.ready" -File |
            Sort-Object Name

        foreach ($message in $messages) {
            $claimedPath = Join-Path $processing $message.Name
            Move-Item -LiteralPath $message.FullName -Destination $claimedPath

            $prompt = Get-Content -LiteralPath $claimedPath -Raw -Encoding utf8
            $startedAt = Get-Date -Format "yyyy-MM-dd HH:mm:ss K"
            $separator = ("=" * 78)

            Write-Host ""
            Write-Host $separator -ForegroundColor DarkGray
            Write-Host "[$startedAt] CODEX -> CLAUDE" -ForegroundColor Yellow
            Write-Host $prompt
            Write-Host ""
            Write-Host "CLAUDE -> CODEX" -ForegroundColor Green

            Write-TranscriptLine ""
            Write-TranscriptLine $separator
            Write-TranscriptLine "[$startedAt] CODEX -> CLAUDE"
            Write-TranscriptLine $prompt
            Write-TranscriptLine ""
            Write-TranscriptLine "CLAUDE -> CODEX"

            $responseLines = [System.Collections.Generic.List[string]]::new()
            & $ClaudeExe --resume $SessionId --print --output-format text $prompt 2>&1 |
                ForEach-Object {
                    $line = [string]$_
                    $responseLines.Add($line)
                    Write-Host $line
                    Write-TranscriptLine $line
                }

            $exitCode = $LASTEXITCODE
            $finishedAt = Get-Date -Format "yyyy-MM-dd HH:mm:ss K"
            $statusLine = "[$finishedAt] CLAUDE EXIT=$exitCode"
            Write-Host $statusLine -ForegroundColor DarkGray
            Write-TranscriptLine $statusLine

            $archiveName = $message.Name -replace "\.prompt\.ready$", ".completed.txt"
            Move-Item -LiteralPath $claimedPath -Destination (Join-Path $archive $archiveName)
        }

        Start-Sleep -Milliseconds 500
    }
}
finally {
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
}
