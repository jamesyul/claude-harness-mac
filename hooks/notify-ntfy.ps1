#Requires -Version 5.1
<#
.SYNOPSIS
    Claude Code hook: sends phone push notifications through ntfy.

.DESCRIPTION
    Reads the hook payload (JSON) from stdin and posts a short message to the
    ntfy topic configured in ntfy.json (same folder).
    Events:
      Start         -> (UserPromptSubmit) records the prompt time; sends nothing
      Stop          -> main session finished; only notifies if the turn took
                       longer than minStopSeconds
      SubagentStop  -> a subagent finished
      Notification  -> Claude needs permission or input
    Message content from the conversation is NOT sent unless
    includeLastMessage is true in ntfy.json (ntfy.sh is a third-party server).
    Never fails the hook: all errors are swallowed and logged.
#>
param(
    [Parameter(Mandatory)]
    [ValidateSet('Start', 'Stop', 'SubagentStop', 'Notification')]
    [string]$Event
)

$ErrorActionPreference = 'Stop'
$logFile  = Join-Path $PSScriptRoot 'notify-ntfy.log'
$stateDir = Join-Path ([IO.Path]::GetTempPath()) 'claude-ntfy'   # $env:TEMP on Windows, $TMPDIR on macOS/Linux

function Write-Log([string]$text) {
    try { Add-Content -Path $logFile -Value "$(Get-Date -Format s) [$Event] $text" -Encoding UTF8 } catch { }
}

function Get-Short([string]$text, [int]$max) {
    if (-not $text) { return '' }
    $clean = ($text -replace '\s+', ' ').Trim()
    if ($clean.Length -le $max) { return $clean }
    return $clean.Substring(0, $max - 3) + '...'
}

try {
    $config = Get-Content (Join-Path $PSScriptRoot 'ntfy.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if (-not $config.enabled) { exit 0 }

    $raw = [Console]::In.ReadToEnd()
    $payload = if ($raw) { $raw | ConvertFrom-Json } else { New-Object psobject }

    $sessionId = if ($payload.session_id) { $payload.session_id } else { 'unknown' }
    $project   = if ($payload.cwd) { Split-Path $payload.cwd -Leaf } else { 'claude' }
    $stampFile = Join-Path $stateDir "$sessionId.txt"

    switch ($Event) {
        'Start' {
            if (-not (Test-Path $stateDir)) { New-Item -ItemType Directory -Path $stateDir | Out-Null }
            [IO.File]::WriteAllText($stampFile, [string][DateTime]::UtcNow.Ticks)
            exit 0
        }
        'Stop' {
            if ($payload.stop_hook_active) { exit 0 }
            if (-not (Test-Path $stampFile)) { exit 0 }
            $started = [DateTime]::new([long](Get-Content $stampFile -Raw), [DateTimeKind]::Utc)
            $elapsed = [int]([DateTime]::UtcNow - $started).TotalSeconds
            if ($elapsed -lt [int]$config.minStopSeconds) { exit 0 }
            $minutes = [math]::Round($elapsed / 60, 1)
            $title = "Claude finished ($project)"
            $body  = "Task done after $minutes min."
            $tags  = 'white_check_mark'
            $priority = '3'
        }
        'SubagentStop' {
            $agent = if ($payload.agent_type) { $payload.agent_type } else { 'subagent' }
            $title = "Agent $agent finished ($project)"
            $body  = "Subagent '$agent' completed its task."
            $tags  = 'robot'
            $priority = '3'
        }
        'Notification' {
            $title = "Claude needs you ($project)"
            $body  = if ($payload.message) { Get-Short $payload.message 200 } else { 'Waiting for your input.' }
            $tags  = 'warning'
            $priority = '4'
        }
    }

    if ($config.includeLastMessage -and $payload.last_assistant_message) {
        $body = "$body`n" + (Get-Short $payload.last_assistant_message 300)
    }

    $uri = "$($config.server.TrimEnd('/'))/$($config.topic)"
    $headers = @{ Title = $title; Tags = $tags; Priority = $priority }
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    try {
        Invoke-RestMethod -Uri $uri -Method Post -Headers $headers -ContentType 'text/plain; charset=utf-8' `
            -Body ([Text.Encoding]::UTF8.GetBytes($body)) -TimeoutSec 10 | Out-Null
    } catch {
        # Fallback for corporate TLS inspection (certificate revocation check failures)
        $isWin = $env:OS -eq 'Windows_NT'
        $curlArgs = @('-s') + $(if ($isWin) { @('--ssl-no-revoke') } else { @() }) + @('-m', '10', '-H', "Title: $title", '-H', "Tags: $tags", '-H', "Priority: $priority", '-d', $body, $uri)
        & $(if ($isWin) { 'curl.exe' } else { 'curl' }) @curlArgs | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "curl exit $LASTEXITCODE after: $($_.Exception.Message)" }
    }
} catch {
    Write-Log $_.Exception.Message
}
exit 0
