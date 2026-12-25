param([Parameter(Mandatory)][string]$Folder)
$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force -Path $Folder | Out-Null
foreach ($kind in 'movie','book') {
    $origin = "https://$kind.douban.com"
    foreach ($state in 'profile','do','collect','wish') {
        $suffix = if ($state -eq 'profile') { '' } else { $state }
        $url = "$origin/people/143593978/$suffix"
        for ($page=0; $page -lt 150; $page++) {
            Start-Sleep -Seconds 3
            try {
                $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 25 -MaximumRedirection 3
            } catch {
                Write-Warning "$kind $state page $page failed: $($_.Exception.Message)"
                break
            }
            $html = $response.Content
            $file = Join-Path $Folder "$kind-$state-$page.html"
            [IO.File]::WriteAllText($file, $html)
            Write-Host "$kind $state $page"
            $next = [regex]::Match($html, '(?s)<span class="next">\s*(?:<link[^>]*>\s*)?<a href="([^"]+)"')
            if (!$next.Success -or $state -eq 'profile') { break }
            $path = [Net.WebUtility]::HtmlDecode($next.Groups[1].Value)
            if ($path -notmatch "^/people/(Ja50nQiu|143593978)/$state\?(?:[^#]*&)?start=\d+") { break }
            $url = $origin + $path
        }
    }
}
