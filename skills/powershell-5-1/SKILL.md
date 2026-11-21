---
name: powershell-5-1
description: Write, fix and review scripts for Windows PowerShell 5.1 (Desktop edition, .NET Framework 4.x). Use when a script must run on powershell.exe / PS 5.1, or when fixing 5.1-only issues such as encoding/mojibake, TLS errors, "&&" parser errors, NativeCommandError, ConvertFrom-Json limits, or Invoke-WebRequest IE errors. For PowerShell 7 use the powershell-7 skill instead.
---

# Windows PowerShell 5.1

Use this for scripts that need 5.1, such as PnP.PowerShell 1.12 with -UseWebLogin. The Claude Code PowerShell tool runs PowerShell 7, so start them with powershell.exe. Check with `$PSVersionTable.PSVersion` and `$PSVersionTable.PSEdition` (`Desktop` = 5.1).

## 1. Syntax NOT available in 5.1 (PS 7 only) -> 5.1 replacement

| PS 7 | 5.1 equivalent |
|---|---|
| `a && b` | `a; if ($?) { b }` |
| `a \|\| b` | `a; if (-not $?) { b }` |
| `$x ? 'y' : 'n'` | `if ($x) { 'y' } else { 'n' }` |
| `$a ?? 'default'` | `if ($null -ne $a) { $a } else { 'default' }` |
| `$a ??= 1` | `if ($null -eq $a) { $a = 1 }` |
| `$obj?.Prop` | `if ($null -ne $obj) { $obj.Prop }` |
| `ForEach-Object -Parallel` | `Start-Job` / runspaces / `Start-ThreadJob` (ThreadJob module from Gallery) |
| `ConvertFrom-Json -AsHashtable` | Convert manually (see §5) or use `[System.Web.Script.Serialization.JavaScriptSerializer]` |
| `Invoke-RestMethod -SkipHttpErrorCheck` | `try/catch` and read the error response (see §4) |
| `Get-Content -AsByteStream` | `Get-Content -Encoding Byte -ReadCount 0` or `[IO.File]::ReadAllBytes()` |
| `Join-String` | `-join` operator |
| `clean {}` block | `try { } finally { }` |

## 2. Encoding (most common 5.1 bug source)
- Defaults vary by cmdlet: `>`, `>>` and `Out-File` write UTF-16LE ("Unicode"), `Set-Content`/`Add-Content` write the ANSI code page, and `Export-Csv` writes ASCII. They can be overridden by `$PSDefaultParameterValues`, so check the profile before assuming.
- ALWAYS pass `-Encoding UTF8` explicitly (5.1 writes UTF-8 WITH BOM).
- UTF-8 without BOM (needed by many Linux tools, JSON consumers, git hooks):
```powershell
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($path, $content, $utf8NoBom)
```
- Script files containing non-ASCII characters (ñ, á, €) MUST be saved as UTF-8 **with BOM**, or 5.1 misreads them as ANSI and produces mojibake.
- `Get-Content` of a UTF-8 no-BOM file: pass `-Encoding UTF8`.
- Console output of accents: `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8`.
- `Export-Csv`/`Import-Csv`: use `-Encoding UTF8 -NoTypeInformation`. For Excel in ES locale use `-Delimiter ';'`.

## 3. Web and TLS
- Enable TLS 1.2 at the top of any script that calls HTTPS (5.1 may default to TLS 1.0/1.1):
```powershell
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
```
- Always use `Invoke-WebRequest -UseBasicParsing`. Without it, the cmdlet depends on the IE engine and fails on servers or when IE first-run was never completed.
- `Install-Module` failures: run the TLS line, then `Install-PackageProvider NuGet -MinimumVersion 2.8.5.201 -Force -Scope CurrentUser`, then `Install-Module X -Scope CurrentUser`.
- Bearer auth: `-Headers @{ Authorization = "Bearer $token" }` (5.1 has no `-Authentication Bearer`).
- JSON body with non-ASCII: send bytes, or the body is sent as ISO-8859-1:
```powershell
$body = $obj | ConvertTo-Json -Depth 10
Invoke-RestMethod -Uri $uri -Method Post -Headers $h -ContentType 'application/json; charset=utf-8' `
  -Body ([System.Text.Encoding]::UTF8.GetBytes($body))
```
- Corporate proxy: `[Net.WebRequest]::DefaultWebProxy.Credentials = [Net.CredentialCache]::DefaultNetworkCredentials`.

## 4. Error handling
- Cmdlet non-terminating errors do not reach `catch`: use `-ErrorAction Stop` or set `$ErrorActionPreference = 'Stop'` at the top.
- Reading the HTTP error body in 5.1:
```powershell
try {
    Invoke-RestMethod -Uri $uri -Headers $h -ErrorAction Stop
} catch {
    $status = $_.Exception.Response.StatusCode.value__
    $detail = $_.ErrorDetails.Message
    if (-not $detail -and $_.Exception.Response) {
        $reader = New-Object System.IO.StreamReader($_.Exception.Response.GetResponseStream())
        $detail = $reader.ReadToEnd()
    }
    Write-Warning "HTTP $status : $detail"
}
```
- Retry-After / throttling (429/503): read `$_.Exception.Response.Headers['Retry-After']`, `Start-Sleep -Seconds` that value, then retry with a max attempt count.
- Native exe stderr: `2>&1` wraps each line in an ErrorRecord (`NativeCommandError`) and makes `$?` false even on exit code 0. Don't redirect; check `$LASTEXITCODE` instead.

## 5. JSON quirks
- `ConvertTo-Json` default `-Depth` is 2 and silently truncates deeper objects. Always pass `-Depth 10` (or more).
- A single-item array becomes a bare object: force arrays with `ConvertTo-Json -InputObject @($items)`.
- `ConvertFrom-Json` returns a PSCustomObject. To iterate properties: `$obj.PSObject.Properties | ForEach-Object { $_.Name; $_.Value }`.
- JSON to hashtable:
```powershell
function ConvertTo-Hashtable($o) {
    if ($o -is [System.Collections.IEnumerable] -and $o -isnot [string]) { return @($o | ForEach-Object { ConvertTo-Hashtable $_ }) }
    if ($o -is [psobject]) { $h = @{}; foreach ($p in $o.PSObject.Properties) { $h[$p.Name] = ConvertTo-Hashtable $p.Value }; return $h }
    return $o
}
```
- `ConvertFrom-Json` fails above ~2 MB with the default serializer limit. For big payloads use `JavaScriptSerializer` with `MaxJsonLength = [int]::MaxValue` (`Add-Type -AssemblyName System.Web.Extensions`).

## 6. Performance
- Never do `$array += $item` in loops (O(n²)). Use `$list = New-Object System.Collections.Generic.List[object]; $list.Add($x)`, or collect loop output: `$result = foreach (...) { ... }`.
- Build strings with `[System.Text.StringBuilder]` or `-join`.
- Cache lookups in hashtables instead of repeated `Where-Object`.
- `Where-Object`/`ForEach-Object` pipelines are slow on large sets. Prefer the `.Where({})` / `.ForEach({})` methods or `foreach` statements.
- Suppress output with `[void]` or `$null = ...` (faster than `| Out-Null`).

## 7. Script conventions
- Header: `#Requires -Version 5.1`, `[CmdletBinding()]`, a `param()` block with validation attributes, and `Set-StrictMode -Version Latest` where practical.
- Approved verbs (`Get-Verb`), `Verb-Noun` naming, comment-based help for public functions.
- Use `[ordered]@{}` for predictable key order in output and CSV.
- Use `Join-Path` for paths. Long paths above 260 chars need the `\\?\` prefix or the LongPathsEnabled registry setting.
- Modules path: `$HOME\Documents\WindowsPowerShell\Modules` (5.1) vs `$HOME\Documents\PowerShell\Modules` (7). They are different folders.
- Execution policy: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, and `Unblock-File` for downloaded scripts.
- No interactive prompts (`Read-Host`, `Get-Credential`) in scripts meant for automation. Take parameters instead.

## 8. Related
- SharePoint with PnP in 5.1: skill `sppnp` (legacy PnP.PowerShell 1.x and `-UseWebLogin`). PnP.PowerShell 2.x+ requires PowerShell 7.
- Microsoft Graph PowerShell SDK works in 5.1 (see `microsoft-graph`).
- Code that must run on both 5.1 and 7: write to the 5.1 subset and test in both (`powershell.exe` and `pwsh`).
