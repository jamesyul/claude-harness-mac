---
name: powershell-7
description: Write, fix and review scripts for PowerShell 7.x (pwsh, cross-platform, .NET). Current lines verified 2026-09-26 are 7.6.6 LTS (recommended), 7.5.11 and 7.4.20 (LTS until Nov 2026); 7.7 is in preview. Use when the user asks for PowerShell 7 / pwsh, cross-platform scripts, ForEach-Object -Parallel, PnP.PowerShell 2.x/3.x, modern REST calls, or migrating scripts from Windows PowerShell 5.1. For 5.1-only environments use the powershell-5-1 skill.
---

# PowerShell 7.x

Check the version with `$PSVersionTable.PSVersion`. Edition is `Core`. Executable: `pwsh` (not `powershell.exe`).
Install or update on Windows: `winget install --id Microsoft.PowerShell -e` (installs side by side with 5.1; it does not replace it).

## 1. Version lines (as of 2026-09-26)
| Line | Latest | .NET | Support |
|---|---|---|---|
| 7.6 | 7.6.6 | .NET 10 | LTS: default target for new work |
| 7.5 | 7.5.11 | .NET 9 | STS |
| 7.4 | 7.4.20 | .NET 8 | LTS, ends Nov 2026: plan the upgrade |
| 7.7 | preview | - | do not use in production |

Target 7.4+ in `#Requires -Version 7.4` unless a newer feature is required. PnP.PowerShell 3.x needs 7.4.6+.

## 2. Language features to use (not in 5.1)
```powershell
# Pipeline chain operators
npm ci && npm run build || Write-Error 'build failed'

# Ternary, null-coalescing, null-conditional
$label = $count -gt 0 ? "$count items" : 'empty'
$name  = $user.DisplayName ?? $user.Mail ?? 'unknown'
$cfg.Timeout ??= 30
$city  = ${user}?.Address?.City       # braces needed when the var name could include '?'

# Parallel loops (runspaces), $using: to pass variables in
$results = $sites | ForEach-Object -Parallel {
    $tok = $using:token
    Invoke-RestMethod -Uri "$($_.Url)/_api/web" -Authentication Bearer -Token $tok
} -ThrottleLimit 8

# Thread jobs built in
$job = Start-ThreadJob { Get-ChildItem -Recurse C:\Temp }; Receive-Job $job -Wait

# Clean block (7.3+): always runs, even on Ctrl+C, for resource cleanup
function Get-Data { begin {} process {} end {} clean { $conn?.Dispose() } }
```

## 3. Web cmdlets (major improvements)
```powershell
$secure = ConvertTo-SecureString $token -AsPlainText -Force
$resp = Invoke-RestMethod -Uri $uri -Authentication Bearer -Token $secure `
    -SkipHttpErrorCheck -StatusCodeVariable status -ResponseHeadersVariable headers `
    -MaximumRetryCount 3 -RetryIntervalSec 5
if ($status -ge 400) { Write-Error "HTTP $status : $($resp | ConvertTo-Json -Depth 5)" }
```
- `-UseBasicParsing` is obsolete (always basic). Drop it.
- Built-in retries handle 429/5xx. `Retry-After` is honored for 429 (7.4+ behavior). Keep a manual loop only if you need custom backoff.
- `-Form @{ file = Get-Item .\a.pdf }` gives multipart uploads.
- Pagination helper for OData or REST: `-FollowRelLink` (Link headers only; OData `@odata.nextLink` still needs a loop).
- Bodies are sent as UTF-8 by default. No byte-array trick is needed.

## 4. JSON
- `ConvertFrom-Json -AsHashtable`, `-Depth`, `-NoEnumerate`, `-DateKind` (7.5+).
- `ConvertTo-Json` still defaults to `-Depth 2` but now WARNS when truncating. Always set `-Depth`.
- `Test-Json -Json $s -Schema $schema` validates against a schema.

## 5. Encoding
- The default for every cmdlet is UTF-8 **without BOM** (`utf8NoBOM`). Use `-Encoding utf8BOM` if a 5.1 consumer must read the file.
- Byte reads use `Get-Content -AsByteStream` (not `-Encoding Byte`).

## 6. Errors and native commands
- `Get-Error` shows the full error detail. `$ErrorView = 'ConciseView'` is the default.
- `$PSNativeCommandUseErrorActionPreference = $true` (7.4+) makes a non-zero exit code from an exe honor `$ErrorActionPreference = 'Stop'`.
- Native argument passing is fixed (`$PSNativeCommandArgumentPassing = 'Windows'` by default on Windows): quotes inside arguments are passed correctly.
- Redirecting native stderr (`2>&1`) no longer makes `$?` false by itself (7.2+). Still rely on `$LASTEXITCODE` for success checks.

## 7. Compatibility with 5.1 modules
- Most modules work. For Windows-only modules that don't load: `Import-Module X -UseWindowsPowerShell` (implicit remoting to a 5.1 session; objects are deserialized).
- Not available in 7: `Out-GridView` on non-Windows (Windows needs the `Microsoft.PowerShell.GraphicalTools` module), `*-WmiObject` (use `*-CimInstance`), Workflows, `Add-Type` with .NET Framework-only assemblies.
- Module path: `$HOME\Documents\PowerShell\Modules` (different from 5.1's `WindowsPowerShell`). Install modules separately for each edition.
- Use `$IsWindows`, `$IsLinux`, `$IsMacOS` for cross-platform branching, and `Join-Path` / `[IO.Path]::Combine` rather than hard-coded `\`.

## 8. Migrating a 5.1 script to 7
1. Remove `-UseBasicParsing` and the TLS 1.2 `ServicePointManager` line (no longer needed).
2. Replace `Get-WmiObject` with `Get-CimInstance`.
3. Check file encodings: 7 writes files without BOM, which older 5.1 consumers may misread.
4. Replace the manual HTTP error parsing with `-SkipHttpErrorCheck -StatusCodeVariable`.
5. Replace hand-written runspace pools with `ForEach-Object -Parallel`.
6. PnP: `-UseWebLogin` does not exist in PnP.PowerShell 2.x+. Use `-Interactive -ClientId <own Entra app>` (since Sept 2024 you must register your own app) or certificate app-only.
7. Change `#Requires -Version 5.1` to `#Requires -Version 7.4` and `-PSEdition Core` if 7-only features are used.
8. Test with `pwsh -NoProfile -File .\script.ps1`.

## 9. Conventions (same as 5.1)
Use `[CmdletBinding()]`, typed `param()` with validation, approved verbs, `Set-StrictMode -Version Latest`, `List[T]` instead of `+=`, and no interactive prompts in automation. Analyze with `Invoke-ScriptAnalyzer` (`Install-Module PSScriptAnalyzer`) and test with Pester 5 (`Install-Module Pester -MinimumVersion 5.0 -SkipPublisherCheck`).
