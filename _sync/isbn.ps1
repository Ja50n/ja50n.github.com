param([int]$Limit=60)
$ErrorActionPreference = 'Stop'
$dataRoot = Join-Path $PSScriptRoot '../data/douban'
$books = Get-Content (Join-Path $dataRoot 'books.json') -Raw -Encoding utf8 | ConvertFrom-Json
$path = Join-Path $PSScriptRoot 'isbn.json'
$index = if (Test-Path $path) { Get-Content $path -Raw | ConvertFrom-Json -AsHashtable } else { @{} }
$found = 0
$errorsInRow = 0
foreach ($book in ($books.collect.items + $books.do.items + $books.wish.items)) {
    $id = [string]$book.id
    if ($id -notmatch '^\d+$' -or $index.Contains($id)) { continue }
    if ($Limit-- -le 0) { break }
    Start-Sleep -Seconds 3
    try {
        $html = (Invoke-WebRequest -Uri "https://book.douban.com/subject/$id/" -TimeoutSec 15 -UseBasicParsing).Content
        $isbn = [regex]::Match($html, '(?i)"isbn"\s*:\s*"([0-9X]{10,13})"|"book:isbn"\s+content="([0-9X]{10,13})"')
        if (!$isbn.Success) {
            if ($html -match 'id="info"') { $index[$id] = '' }
            continue
        }
        $index[$id] = $isbn.Groups[1].Value + $isbn.Groups[2].Value
        $found++
        $errorsInRow = 0
        Write-Host "ISBN $id $($index[$id])"
    } catch {
        Write-Warning "ISBN unavailable for $id"
        $errorsInRow++
        if ($errorsInRow -ge 3 -or [int]$_.Exception.Response.StatusCode -in (403,418,429)) { break }
    }
}
if ($found -gt 0 -or !(Test-Path $path)) { $index | ConvertTo-Json | Set-Content -Encoding utf8NoBOM $path }
Write-Host "New ISBNs: $found"
