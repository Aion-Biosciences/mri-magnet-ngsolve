param(
    [string]$ResultsDirectory = (Join-Path (Split-Path $PSScriptRoot -Parent) 'gui/projects'),
    [string]$Destination = (Join-Path $env:APPDATA 'Autodesk/Autodesk Fusion 360/API/AddIns/MagnetSectionSketch')
)
$ErrorActionPreference = 'Stop'
$sourcePath = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'MagnetSectionSketch')).Path
$destinationPath = [IO.Path]::GetFullPath($Destination)
if ($destinationPath -eq $sourcePath -or $destinationPath.StartsWith($sourcePath + [IO.Path]::DirectorySeparatorChar)) {
    throw 'Installation destination must be separate from the source folder.'
}
if (Test-Path -LiteralPath $destinationPath) {
    $manifestPath = Join-Path $destinationPath 'MagnetSectionSketch.manifest'
    if (!(Test-Path -LiteralPath $manifestPath)) { throw 'Destination exists and is not this add-in.' }
    # Fusion's locale map contains an empty-string key, which older PowerShell
    # ConvertFrom-Json cannot deserialize. Read only our fixed manifest ID.
    $previousManifest = Get-Content -LiteralPath $manifestPath -Raw
    if ($previousManifest -notmatch '(?m)^\s*"id"\s*:\s*"508370c8-f997-4e63-ad52-86b12ab1f542"\s*,?\s*$') {
        throw 'Destination belongs to another add-in.'
    }
    # Preserve the complete previous add-in outside the auto-discovered directory.
    $backupRoot = Join-Path (Split-Path (Split-Path $destinationPath -Parent) -Parent) 'MagnetSectionSketchBackups'
    New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null
    $backupPath = Join-Path $backupRoot ((Get-Date -Format 'yyyyMMdd_HHmmss') + '_' + [guid]::NewGuid().ToString('N'))
    Copy-Item -LiteralPath $destinationPath -Destination $backupPath -Recurse
    Write-Output ('Previous version preserved: ' + $backupPath)
}
New-Item -ItemType Directory -Path $destinationPath -Force | Out-Null
Get-ChildItem -LiteralPath $sourcePath -Force | Where-Object { $_.Name -notin @('__pycache__','settings.json') } | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $destinationPath -Recurse -Force
}
$settings = @{ results_directory = [IO.Path]::GetFullPath($ResultsDirectory) } | ConvertTo-Json
[IO.File]::WriteAllText((Join-Path $destinationPath 'settings.json'), $settings, [Text.UTF8Encoding]::new($false))
Write-Output ('Installed: ' + $destinationPath)
Write-Output ('Saved results: ' + [IO.Path]::GetFullPath($ResultsDirectory))
Write-Output 'Fusion: Utilities > Add-Ins > Scripts and Add-Ins > Add-Ins > MagnetSectionSketch > Run.'
