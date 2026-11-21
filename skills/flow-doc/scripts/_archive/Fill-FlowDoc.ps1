<#
.SYNOPSIS
  Fills a copy of the user's "Flow Template.docx" with the content of a content.json file,
  using Word COM, and exports it to PDF. The template itself is never modified.

.DESCRIPTION
  Windows PowerShell 5.1 + Microsoft Word (desktop) required.
  Layout rules follow the canonical example (DM_DOCCON-ApprovalSignature&ReleaseDoc_V01):
    - both headers (main + annexes) filled with the same Name / Rev / Release Date / Type / Trigger
    - section 13 "Flows & Scripts Related" kept as in the template (one row per related flow/script)
    - Annex A has two columns (Platform - Action | Code), no numbering column
    - Annex B, C, D (and optional E) built from blocks
  Inline markup in text cells: **bold** and ~~italic~~ ; "\n" = new paragraph in the same cell ;
  a line starting with "- " becomes a bullet. Code cells (Annex A "Code" column) are written raw.

.EXAMPLE
  & '<skill>\scripts\Fill-FlowDoc.ps1' -ContentPath .\content.json -OutDir .\out

.NOTES
  Run it in the current PowerShell session with the call operator (&). Do not change Word Options or ScreenUpdating
  (user-level settings). Normal run: about 1 minute to "saving", then a few seconds for save and PDF.
  Known issue (2026-09-29, this machine): Word COM sometimes never returns from SaveAs2 / ExportAsFixedFormat
  (busy CPU, no dialog), even for a blank new document. If the log stays at "saving" for more than 3 minutes,
  stop only the WINWORD.EXE whose command line contains /Automation and that started after this run, and tell
  the user (restart Word / Windows, then run again). See the ERROR RECORD in the docs-writer handoff.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$ContentPath,
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$TemplatePath,
    [switch]$NoPdf
)
$ErrorActionPreference = 'Stop'

# Word constants
$wdFormatDocumentDefault = 16; $wdExportFormatPDF = 17; $wdCollapseEnd = 0
$wdStyleNormal = -1; $wdAlignLeft = 0; $wdAlignCenter = 1; $wdAlignJustify = 3
$wdPreferredWidthPoints = 3; $wdCellAlignVerticalCenter = 1; $wdLineStyleSingle = 1; $wdLineWidth050pt = 4
$wdColorGray50 = 8421504; $wdColorAutomatic = -16777216
$FillMain = 15987699   # F3F3F3 (BGR int) - body tables of the template
$FillAnnex = 14277081  # D9D9D9 - annex tables of the canonical example

$content = Get-Content -LiteralPath $ContentPath -Raw -Encoding UTF8 | ConvertFrom-Json
$ContentDir = Split-Path -Parent (Resolve-Path -LiteralPath $ContentPath).Path
if (-not $TemplatePath) { $TemplatePath = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) '..\assets\Flow Template.docx' }
$TemplatePath = (Resolve-Path -LiteralPath $TemplatePath).Path
if (-not (Test-Path -LiteralPath $OutDir)) { New-Item -ItemType Directory -Path $OutDir | Out-Null }
$OutDir = (Resolve-Path -LiteralPath $OutDir).Path
$docxPath = Join-Path $OutDir ($content.file_base + '.docx')
$pdfPath = Join-Path $OutDir ($content.file_base + '.pdf')
Copy-Item -LiteralPath $TemplatePath -Destination $docxPath -Force

$script:sw = [Diagnostics.Stopwatch]::StartNew()
function Step([string]$m) { Write-Output ('[{0,5:N0}s] {1}' -f $script:sw.Elapsed.TotalSeconds, $m) }

function Get-Arr($x) { if ($null -eq $x) { return , @() } return , @($x) }

function Get-Plain([string]$text, [bool]$markup) {
    # returns @{ Text; Bold = spans; Italic = spans; Bullets = paragraph indexes }  (spans = @(start, end))
    $text = $text -replace "`r`n", "`n"
    $lines = $text -split "`n"
    $bullets = @()
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($markup -and $lines[$i].StartsWith('- ')) { $lines[$i] = $lines[$i].Substring(2); $bullets += $i }
    }
    $joined = $lines -join "`r"
    if (-not $markup) { return @{ Text = $joined; Bold = @(); Italic = @(); Bullets = @() } }
    $sb = New-Object System.Text.StringBuilder
    $bold = @(); $ital = @(); $bs = -1; $is = -1; $i = 0
    while ($i -lt $joined.Length) {
        $two = if ($i + 1 -lt $joined.Length) { $joined.Substring($i, 2) } else { '' }
        if ($two -eq '**') { if ($bs -lt 0) { $bs = $sb.Length } else { $bold += , @($bs, $sb.Length); $bs = -1 }; $i += 2; continue }
        if ($two -eq '~~') { if ($is -lt 0) { $is = $sb.Length } else { $ital += , @($is, $sb.Length); $is = -1 }; $i += 2; continue }
        [void]$sb.Append($joined[$i]); $i++
    }
    return @{ Text = $sb.ToString(); Bold = $bold; Italic = $ital; Bullets = $bullets }
}

function Set-Rich($doc, $range, [string]$text, [bool]$markup = $true) {
    if ($null -eq $text) { $text = '' }
    $p = Get-Plain $text $markup
    $range.Text = $p.Text
    $start = $range.Start
    foreach ($s in $p.Bold) { $doc.Range($start + $s[0], $start + $s[1]).Font.Bold = 1 }
    foreach ($s in $p.Italic) { $doc.Range($start + $s[0], $start + $s[1]).Font.Italic = 1 }
    foreach ($i in $p.Bullets) { $range.Paragraphs.Item($i + 1).Range.ListFormat.ApplyBulletDefault() }
}

function Set-Cell($doc, $table, [int]$r, [int]$c, [string]$text, [bool]$markup = $true) {
    $cell = $table.Cell($r, $c)
    $rg = $cell.Range
    $rg.MoveEnd(1, -1) | Out-Null   # exclude end-of-cell mark
    Set-Rich $doc $rg $text $markup
}

function Fill-Rows($doc, $table, $rows, [int]$colOffset, [int[]]$rawCols = @()) {
    $rows = Get-Arr $rows
    $need = $rows.Count + 1
    while ($table.Rows.Count -lt $need) { [void]$table.Rows.Add() }
    while ($table.Rows.Count -gt $need -and $table.Rows.Count -gt 2) { $table.Rows.Item($table.Rows.Count).Delete() }
    for ($i = 0; $i -lt $rows.Count; $i++) {
        $vals = Get-Arr $rows[$i]
        for ($j = 0; $j -lt $vals.Count; $j++) {
            $markup = -not ($rawCols -contains $j)
            Set-Cell $doc $table ($i + 2) ($j + 1 + $colOffset) ([string]$vals[$j]) $markup
        }
    }
}

function Find-Heading($doc, [string]$text) {
    # Find is much faster than enumerating every paragraph through COM
    $rg = $doc.Content
    $f = $rg.Find
    $f.ClearFormatting(); $f.Text = $text; $f.MatchCase = $true; $f.Forward = $true; $f.Wrap = 0
    while ($f.Execute()) {
        $p = $rg.Paragraphs.Item(1)
        if ($p.OutlineLevel -eq 1 -and $p.Range.Text.Trim() -eq $text) { return $p }
        $rg.Collapse($wdCollapseEnd)
    }
    throw "Heading not found: $text"
}

function New-ParaBefore($doc, $tail) {
    # $script:pos = start of the tail paragraph; a new empty Normal paragraph is inserted there
    if ($script:last) { $script:pos = $script:last.Range.End }
    $doc.Range($script:pos, $script:pos).InsertParagraphBefore()
    $p = $doc.Range($script:pos, $script:pos).Paragraphs.Item(1)
    $p.Style = $doc.Styles.Item($wdStyleNormal)
    $p.Range.ListFormat.RemoveNumbers()
    $p.Range.Font.Reset(); $p.Range.ParagraphFormat.Reset()
    $script:last = $p
    return $p
}

function Add-Block($doc, $tail, $block) {
    switch ($block.type) {
        'subheading' {
            $p = New-ParaBefore $doc $tail
            $rg = $p.Range; $rg.MoveEnd(1, -1) | Out-Null
            Set-Rich $doc $rg $block.text $true
            $rg = $p.Range; $rg.MoveEnd(1, -1) | Out-Null
            if ($block.bold -ne $false) { $rg.Font.Bold = 1 }
            $p.SpaceBefore = 10; $p.KeepWithNext = -1
        }
        'paragraph' {
            $p = New-ParaBefore $doc $tail
            $rg = $p.Range; $rg.MoveEnd(1, -1) | Out-Null
            Set-Rich $doc $rg $block.text $true
            $p.Alignment = $wdAlignJustify
            if ($block.italic) { $rg = $p.Range; $rg.MoveEnd(1, -1) | Out-Null; $rg.Font.Italic = 1 }
            if ($block.small) { $p.Range.Font.Size = 9 }
            if ($block.center) { $p.Alignment = $wdAlignCenter }
            if ($block.indent) { $p.LeftIndent = 18 }
        }
        'bullets' {
            foreach ($it in (Get-Arr $block.items)) {
                $p = New-ParaBefore $doc $tail
                $rg = $p.Range; $rg.MoveEnd(1, -1) | Out-Null
                Set-Rich $doc $rg ([string]$it) $true
                $p.Range.ListFormat.ApplyBulletDefault()
                $p.Alignment = $wdAlignJustify
            }
        }
        'bullet_heading' {
            # canonical Annex C form: a bullet line followed by indented paragraphs
            $p = New-ParaBefore $doc $tail
            $rg = $p.Range; $rg.MoveEnd(1, -1) | Out-Null
            Set-Rich $doc $rg $block.text $true
            $p.Range.ListFormat.ApplyBulletDefault(); $p.KeepWithNext = -1; $p.SpaceBefore = 8
            foreach ($t in (Get-Arr $block.paragraphs)) {
                $q = New-ParaBefore $doc $tail
                $rg = $q.Range; $rg.MoveEnd(1, -1) | Out-Null
                Set-Rich $doc $rg ([string]$t) $true
                $q.LeftIndent = 36; $q.Alignment = $wdAlignJustify
            }
        }
        'table' {
            $cols = (Get-Arr $block.columns)
            $rows = (Get-Arr $block.rows)
            $p = New-ParaBefore $doc $tail
            $tbl = $doc.Tables.Add($p.Range, $rows.Count + 1, $cols.Count)
            $tbl.Borders.Enable = 1
            foreach ($bi in -1, -2, -3, -4, -5, -6) {
                $b = $tbl.Borders.Item($bi); $b.LineStyle = $wdLineStyleSingle; $b.LineWidth = $wdLineWidth050pt; $b.Color = $wdColorGray50
            }
            $tbl.AllowAutoFit = $false
            $tbl.Rows.HeadingFormat = 0; $tbl.Rows.Item(1).HeadingFormat = -1
            $tbl.TopPadding = 2; $tbl.BottomPadding = 2
            $total = 550.0
            $widths = Get-Arr $block.widths
            for ($c = 1; $c -le $cols.Count; $c++) {
                $w = if ($widths.Count -ge $c) { [double]$widths[$c - 1] } else { 100.0 / $cols.Count }
                $tbl.Columns.Item($c).PreferredWidthType = $wdPreferredWidthPoints
                $tbl.Columns.Item($c).PreferredWidth = $total * $w / 100.0
            }
            $align = Get-Arr $block.align
            $boldCols = Get-Arr $block.bold_cols
            $rawCols = Get-Arr $block.raw_cols
            for ($c = 1; $c -le $cols.Count; $c++) {
                Set-Cell $doc $tbl 1 $c ([string]$cols[$c - 1]) $true
                $cell = $tbl.Cell(1, $c)
                $cell.Shading.BackgroundPatternColor = $FillAnnex
                $cell.Range.Font.Bold = 0
                $cell.Range.ParagraphFormat.Alignment = if ($block.header_left) { $wdAlignLeft } else { $wdAlignCenter }
                $cell.VerticalAlignment = $wdCellAlignVerticalCenter
            }
            for ($r = 0; $r -lt $rows.Count; $r++) {
                $vals = Get-Arr $rows[$r]
                for ($c = 1; $c -le $cols.Count; $c++) {
                    $v = if ($vals.Count -ge $c) { [string]$vals[$c - 1] } else { '' }
                    Set-Cell $doc $tbl ($r + 2) $c $v (-not ($rawCols -contains ($c - 1)))
                    $cell = $tbl.Cell($r + 2, $c)
                    $cell.VerticalAlignment = $wdCellAlignVerticalCenter
                    $a = if ($align.Count -ge $c) { $align[$c - 1] } else { 'left' }
                    $cell.Range.ParagraphFormat.Alignment = switch ($a) { 'center' { $wdAlignCenter } 'justify' { $wdAlignJustify } default { $wdAlignLeft } }
                    if ($boldCols -contains ($c - 1)) { $cell.Range.Font.Bold = 1 }
                }
            }
            if ($block.italic) { $tbl.Range.Font.Italic = 1; for ($c = 1; $c -le $cols.Count; $c++) { $tbl.Cell(1, $c).Range.Font.Italic = 1 } }
            $script:last = $null; $script:pos = $tbl.Range.End
        }
        'figure' {
            $p = New-ParaBefore $doc $tail
            $p.Alignment = $wdAlignCenter
            $img = [string]$block.path
            if (-not [IO.Path]::IsPathRooted($img)) { $img = Join-Path $ContentDir $img }
            $img = (Resolve-Path -LiteralPath $img).Path
            $shape = $doc.InlineShapes.AddPicture($img, $false, $true, $p.Range)
            $maxW = 520.0; $maxH = 560.0
            $ratio = [Math]::Min($maxW / $shape.Width, $maxH / $shape.Height)
            if ($ratio -lt 1) { $shape.LockAspectRatio = -1; $shape.Width = $shape.Width * $ratio }
            $c = New-ParaBefore $doc $tail
            $c.Alignment = $wdAlignCenter
            $rg = $c.Range; $rg.MoveEnd(1, -1) | Out-Null
            $rg.Text = 'Figure 1: '
            $rg.Collapse($wdCollapseEnd)
            $rg.InsertAfter([string]$block.caption)
            if ($block.link) { [void]$doc.Hyperlinks.Add($rg, [string]$block.link) }
        }
        default { throw "Unknown block type: $($block.type)" }
    }
}

function Fill-Annex($doc, [string]$heading, $blocks, $tableToDelete) {
    if ($null -ne $tableToDelete) { $tableToDelete.Delete() }
    $h = Find-Heading $doc $heading
    $hEnd = $h.Range.End
    $next = if ($hEnd -lt $doc.Content.End) { $doc.Range($hEnd, $hEnd).Paragraphs.Item(1) } else { $null }
    if ($null -eq $next -or $next.OutlineLevel -eq 1 -or $next.Range.Information(12)) {
        # no spacer paragraph after the heading (or a table follows): create one
        $h.Range.InsertParagraphAfter()
        $sp = $doc.Range($hEnd, $hEnd).Paragraphs.Item(1)
        $sp.Style = $doc.Styles.Item($wdStyleNormal); $sp.Range.ListFormat.RemoveNumbers()
    }
    $script:pos = $hEnd; $script:last = $null
    foreach ($b in (Get-Arr $blocks)) { Add-Block $doc $null $b }
}

$existing = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$word = $null; $doc = $null
try {
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $doc = $word.Documents.Open($docxPath, $false, $false, $false)

    # capture template tables before any change (order of the template)
    $T = @{}
    $names = 'owners1', 'owners2', 'purpose', 'brief', 'briefSteps', 'platforms', 'processMap', 'detailed', 'detailedSteps',
    'responsibilities', 'elements', 'actions', 'licenses', 'definitions', 'related', 'revisions', 'annexA', 'annexB', 'annexC'
    if ($doc.Tables.Count -lt $names.Count) { throw "Template has $($doc.Tables.Count) tables, expected $($names.Count)" }
    for ($i = 0; $i -lt $names.Count; $i++) { $T[$names[$i]] = $doc.Tables.Item($i + 1) }
    if ($T.briefSteps.Cell(1, 2).Range.Text -notmatch 'Step' -or $T.revisions.Cell(1, 1).Range.Text -notmatch 'Revision') {
        throw 'Template layout not recognised (table order changed).'
    }

    # 1. headers of both sections
    Step '1. headers of both sections'
    $h = $content.header
    foreach ($s in 1, 2) {
        $ht = $doc.Sections.Item($s).Headers.Item(1).Range.Tables.Item(1)
        Set-Cell $doc $ht 1 2 $h.name $false
        Set-Cell $doc $ht 1 4 $h.rev $false
        Set-Cell $doc $ht 1 6 $h.release_date $false
        Set-Cell $doc $ht 2 2 $h.type $false
        $cell = $ht.Cell(2, 4); $rg = $cell.Range; $rg.MoveEnd(1, -1) | Out-Null
        $rg.Text = ($h.trigger_prefix + $h.trigger_italic)
        $rg.Font.Bold = 1
        if ($h.trigger_italic) {
            $st = $rg.Start + $h.trigger_prefix.Length
            $doc.Range($st, $st + $h.trigger_italic.Length).Font.Italic = 1
        }
    }

    # 2. owner block
    Step '2. owner block'
    $o = $content.owners
    Set-Cell $doc $T.owners1 1 2 $o.primary_owner $false
    Set-Cell $doc $T.owners1 1 4 $o.service_account $false
    $add = Get-Arr $o.additional_owners
    $addCells = 2, 4, 6
    for ($i = 0; $i -lt 3; $i++) { Set-Cell $doc $T.owners1 2 $addCells[$i] $(if ($i -lt $add.Count) { $add[$i] } else { '' }) $false }
    Set-Cell $doc $T.owners2 1 2 $o.requestor $false
    Set-Cell $doc $T.owners2 1 4 $o.functional_approver $false
    Set-Cell $doc $T.owners2 2 2 $o.department $false
    Set-Cell $doc $T.owners2 2 4 $o.region $false

    # 3. single-cell boxes
    Step '3. single-cell boxes'
    Set-Cell $doc $T.purpose 1 1 ((Get-Arr $content.purpose) -join "`n")
    Set-Cell $doc $T.brief 1 1 ((Get-Arr $content.brief_description) -join "`n")
    Set-Cell $doc $T.processMap 1 1 ((Get-Arr $content.process_map) -join "`n")
    Set-Cell $doc $T.detailed 1 1 ((Get-Arr $content.detailed_description) -join "`n")
    foreach ($k in 'purpose', 'brief', 'processMap', 'detailed') {
        $T[$k].Range.ParagraphFormat.Alignment = $wdAlignJustify
        $T[$k].Range.ParagraphFormat.FirstLineIndent = 0
    }

    # 4. row tables (numbered first column left untouched)
    Step '4. row tables (numbered first column left untouched)'
    Fill-Rows $doc $T.briefSteps $content.brief_steps 1
    Step 'done: Fill-Rows $doc $T.briefSteps'
    Fill-Rows $doc $T.platforms $content.platforms 0
    Step 'done: Fill-Rows $doc $T.platforms'
    Fill-Rows $doc $T.detailedSteps $content.detailed_steps 1
    Step 'done: Fill-Rows $doc $T.detailedSteps'
    Fill-Rows $doc $T.responsibilities $content.responsibilities 0
    Step 'done: Fill-Rows $doc $T.responsibilities'
    Fill-Rows $doc $T.elements $content.elements 0
    Step 'done: Fill-Rows $doc $T.elements'
    Fill-Rows $doc $T.actions $content.relevant_actions 0
    Step 'done: Fill-Rows $doc $T.actions'
    Fill-Rows $doc $T.licenses $content.licenses 0
    Step 'done: Fill-Rows $doc $T.licenses'
    Fill-Rows $doc $T.definitions $content.definitions 0
    Step 'done: Fill-Rows $doc $T.definitions'
    Fill-Rows $doc $T.revisions $content.revisions 0
    Step 'done: Fill-Rows $doc $T.revisions'

    # 5. Annex A: canonical form has two columns (Platform - Action | Code)
    Step '5. Annex A: canonical form has two columns (Platform - Action | Code)'
    $T.annexA.Columns.Item(1).Delete()
    $T.annexA.Columns.Item(1).PreferredWidthType = $wdPreferredWidthPoints; $T.annexA.Columns.Item(1).PreferredWidth = 110
    $T.annexA.Columns.Item(2).PreferredWidthType = $wdPreferredWidthPoints; $T.annexA.Columns.Item(2).PreferredWidth = 440
    Fill-Rows $doc $T.annexA $content.annex_a 0 @(1)
    Step 'done: Fill-Rows $doc $T.annexA'
    for ($r = 2; $r -le $T.annexA.Rows.Count; $r++) {
        $T.annexA.Cell($r, 1).Range.ParagraphFormat.Alignment = $wdAlignCenter
        $T.annexA.Cell($r, 1).VerticalAlignment = $wdCellAlignVerticalCenter
        $T.annexA.Cell($r, 2).Range.ParagraphFormat.Alignment = $wdAlignLeft
    }

    # 6. Flows & Scripts Related (kept as in the template, user decision 2026-09-29)
    Step '6. Flows & Scripts Related'
    Fill-Rows $doc $T.related $content.related 0

    # 7. Annex B, C, D (+ optional E)
    Step '7. Annex B, C, D (+ optional E)'
    Fill-Annex $doc 'Annex B: Additional Technical Details' $content.annex_b $T.annexB
    Step 'done: Fill-Annex $doc ''Annex B: Additional Technical Details'''
    Fill-Annex $doc 'Annex C: Additional Functional Details' $content.annex_c $T.annexC
    Step 'done: Fill-Annex $doc ''Annex C: Additional Functional Details'''
    Fill-Annex $doc 'Annex D: Flowchart' $content.annex_d $null
    Step 'done: Fill-Annex $doc ''Annex D: Flowchart'''
    if ($content.annex_e) {
        $d = Find-Heading $doc 'Annex D: Flowchart'
        $end = $doc.Content; $end.Collapse($wdCollapseEnd)
        $end.InsertParagraphAfter()
        $end = $doc.Content; $end.Collapse($wdCollapseEnd)
        $end.FormattedText = $d.Range.FormattedText
        $last = $doc.Paragraphs.Item($doc.Paragraphs.Count - 1)
        $rg = $last.Range; $rg.MoveEnd(1, -1) | Out-Null; $rg.Text = $content.annex_e.title
        Fill-Annex $doc $content.annex_e.title $content.annex_e.blocks $null
    }

    # 8. properties, fields, save, PDF
    Step '8. properties, fields, save, PDF'
    # DocumentProperties need late-bound InvokeMember from PowerShell
    foreach ($pp in @(@('BuiltInDocumentProperties', 'Title', $h.name), @('CustomDocumentProperties', 'Revision', $h.rev))) {
        try {
            $coll = [System.__ComObject].InvokeMember($pp[0], 'GetProperty', $null, $doc, $null)
            $prop = [System.__ComObject].InvokeMember('Item', 'GetProperty', $null, $coll, @($pp[1]))
            [void][System.__ComObject].InvokeMember('Value', 'SetProperty', $null, $prop, @([string]$pp[2]))
        }
        catch { Write-Warning "Document property $($pp[1]) not set: $($_.Exception.Message)" }
    }
    $doc.Fields.Update() | Out-Null
    foreach ($s in 1, 2) { $doc.Sections.Item($s).Footers.Item(1).Range.Fields.Update() | Out-Null }
    Step 'saving'
    $doc.SaveAs2($docxPath, $wdFormatDocumentDefault)
    Step 'saved'
    if (-not $NoPdf) { $doc.ExportAsFixedFormat($pdfPath, $wdExportFormatPDF) }
    Write-Output "DOCX: $docxPath"
    if (-not $NoPdf) { Write-Output "PDF:  $pdfPath" }
}
catch {
    Write-Output ("ERROR at line {0}: {1}" -f $_.InvocationInfo.ScriptLineNumber, $_.Exception.Message)
    throw
}
finally {
    if ($doc) { try { $doc.Close([ref]0) } catch { } }
    if ($word) { try { $word.Quit() } catch { } ; [void][Runtime.InteropServices.Marshal]::ReleaseComObject($word) }
    [GC]::Collect(); [GC]::WaitForPendingFinalizers()
    Get-Process WINWORD -ErrorAction SilentlyContinue | Where-Object { $existing -notcontains $_.Id } | Stop-Process -Force -ErrorAction SilentlyContinue
}
