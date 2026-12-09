#requires -Version 7.0
[CmdletBinding()]
param(
    [Parameter(Mandatory)]
    [string] $Destination
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$destinationPath = [IO.Path]::GetFullPath($Destination)
if (Test-Path -LiteralPath $destinationPath) {
    throw 'Submission destination must not already exist. Nothing was copied.'
}

$files = [System.Collections.Generic.List[string]]::new()
foreach ($relative in @(
    '.gitignore', '.dockerignore', '.env.sample', 'Dockerfile', 'main.py',
    'pyproject.toml', 'requirements.txt', 'requirements-dev.txt', 'README.md',
    'SYSTEM_DESIGN.md', 'CAPSTONE_DOCUMENTATION.md',
    'Trace-System-Design.pdf', 'Trace-Capstone-Documentation.pdf',
    'frontend\package.json', 'frontend\package-lock.json', 'frontend\tsconfig.json',
    'frontend\vite.config.ts', 'frontend\index.html',
    'infra\main.bicep', 'infra\bicepconfig.json', 'infra\main.parameters.example.json',
    'infra\modules\resources.bicep', 'infra\modules\role-assignments.bicep',
    'evaluation\README.md', 'evaluation\protocol.md', 'evaluation\cases.json',
    'evaluation\expanded-cases.json', 'evaluation\quality-recheck-cases.json', 'evaluation\results.public.json',
    'evaluation\regression-results.public.json', 'evaluation\expanded-results.public.json',
    'evaluation\quality-recheck-results.public.json', 'evaluation\quality-retention-results.public.json',
    'evaluation\adaptive-cases.json', 'evaluation\adaptive-results.public.json',
    'evaluation\web-research-results.public.json'
)) {
    $files.Add($relative)
}
foreach ($source in @(
    @{ Path = 'src'; Extensions = @('.py') },
    @{ Path = 'tests'; Extensions = @('.py') },
    @{ Path = 'frontend\src'; Extensions = @('.ts', '.tsx', '.css') },
    @{ Path = 'scripts'; Extensions = @('.py', '.ps1') }
)) {
    $directory = Get-Item -LiteralPath (Join-Path $root $source.Path)
    if ($directory.LinkType) { throw "Symbolic source directory is not allowed: $($source.Path)" }
    Get-ChildItem -LiteralPath $directory.FullName -Recurse | ForEach-Object {
        if ($_.LinkType) { throw "Symbolic source input is not allowed: $($_.FullName)" }
        if (-not $_.PSIsContainer -and $_.Extension -in $source.Extensions) {
            $files.Add([IO.Path]::GetRelativePath($root, $_.FullName))
        }
    }
}
foreach ($relative in $files) {
    if ((Get-Item -LiteralPath (Join-Path $root $relative)).LinkType) {
        throw "Symbolic submission input is not allowed: $relative"
    }
}
New-Item -ItemType Directory -Path $destinationPath | Out-Null
foreach ($relative in $files) {
    $target = Join-Path $destinationPath $relative
    New-Item -ItemType Directory -Path (Split-Path -Parent $target) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $root $relative) -Destination $target
}
[pscustomobject]@{ Path = $destinationPath; Files = $files.Count }
