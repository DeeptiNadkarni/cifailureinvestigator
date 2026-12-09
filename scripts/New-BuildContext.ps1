#requires -Version 7.0
[CmdletBinding()]
param(
    [string] $Destination
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (-not $Destination) {
    $Destination = Join-Path $root ('.local\build-context-' + [guid]::NewGuid().ToString('N'))
}
$destinationPath = [IO.Path]::GetFullPath($Destination)
if (Test-Path -LiteralPath $destinationPath) {
    throw 'Build context destination must not already exist. Nothing was copied.'
}

$files = [System.Collections.Generic.List[string]]::new()
foreach ($relative in @(
    'Dockerfile', '.dockerignore', 'requirements.txt', 'main.py',
    'frontend\package.json', 'frontend\package-lock.json',
    'frontend\tsconfig.json', 'frontend\vite.config.ts', 'frontend\index.html'
)) {
    $files.Add($relative)
}
foreach ($source in @(
    @{ Path = 'src'; Extensions = @('.py', '.json') },
    @{ Path = 'frontend\src'; Extensions = @('.ts', '.tsx', '.css') }
)) {
    if ((Get-Item -LiteralPath (Join-Path $root $source.Path)).LinkType) {
        throw "Symbolic source directories are not allowed: $($source.Path)"
    }
    Get-ChildItem -LiteralPath (Join-Path $root $source.Path) -File -Recurse | ForEach-Object {
        if ($_.Extension -in $source.Extensions) {
            $files.Add([IO.Path]::GetRelativePath($root, $_.FullName))
        }
    }
}

foreach ($relative in $files) {
    $item = Get-Item -LiteralPath (Join-Path $root $relative)
    if ($item.LinkType) {
        throw "Symbolic links are not allowed in build inputs: $relative"
    }
}

New-Item -ItemType Directory -Path $destinationPath | Out-Null
foreach ($relative in $files) {
    $target = Join-Path $destinationPath $relative
    New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $root $relative) -Destination $target
}
[pscustomobject]@{ Path = $destinationPath; Files = $files.Count }
