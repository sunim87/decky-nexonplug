param(
    [string]$Repository = $env:GITHUB_REPOSITORY
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$output = Join-Path $project 'release'
$zip = Join-Path $output 'NexonPlug.zip'

if ($Repository -and $Repository -cnotmatch '^[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+$') {
    throw 'Repository must be in owner/repo format.'
}

$stage = Join-Path ([IO.Path]::GetTempPath()) ("nexonplug-" + [Guid]::NewGuid())
$plugin = Join-Path $stage 'NexonPlug'
try {
    New-Item -ItemType Directory -Path $plugin, (Join-Path $plugin 'dist'), $output -Force | Out-Null
    foreach ($file in @('plugin.json', 'package.json', 'main.py', 'launch.sh', 'dist/index.js', 'dist/index.js.map')) {
        Copy-Item -LiteralPath (Join-Path $project $file) -Destination (Join-Path $plugin $file)
    }
    $login = Join-Path $plugin 'login'
    New-Item -ItemType Directory -Path $login | Out-Null
    Get-ChildItem -LiteralPath (Join-Path $project 'login') -File |
        Where-Object Extension -in '.py', '.sh' |
        Copy-Item -Destination $login
    if ($Repository) {
        Set-Content -LiteralPath (Join-Path $plugin 'release-repository.txt') -Value $Repository -Encoding utf8NoBOM
    }
    Compress-Archive -LiteralPath $plugin -DestinationPath $zip -Force
    Write-Output $zip
} finally {
    $stagePath = [IO.Path]::GetFullPath($stage)
    if ((Split-Path -Parent $stagePath) -eq [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd([IO.Path]::DirectorySeparatorChar) -and
        (Split-Path -Leaf $stagePath) -match '^nexonplug-[0-9a-f-]{36}$' -and
        (Test-Path -LiteralPath $stagePath)) {
        Remove-Item -LiteralPath $stagePath -Recurse -Force
    }
}
