param([string]$Destination = [Environment]::GetFolderPath('Desktop'))
$ErrorActionPreference = 'Stop'
$guiDirectory = $PSScriptRoot
$workspaceDirectory = Split-Path -Parent $guiDirectory
$launcher = Join-Path $guiDirectory 'launch_desktop.ps1'
$icon = Join-Path $guiDirectory 'web\assets\magnet-studio.ico'
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
foreach ($required in @($launcher, $icon, $powershell)) {
    if (-not (Test-Path -LiteralPath $required -PathType Leaf)) { throw "Missing launcher file: $required" }
}
if (-not (Test-Path -LiteralPath $Destination -PathType Container)) { throw "Shortcut folder does not exist: $Destination" }
$Destination = (Resolve-Path -LiteralPath $Destination).Path
$arguments = '-NoProfile -STA -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $launcher + '"'
$shell = New-Object -ComObject WScript.Shell
try {
    # Update our own shortcut on reruns, but do not overwrite an unrelated link.
    for ($suffix = 0; $suffix -lt 100; $suffix++) {
        $name = if ($suffix -eq 0) { 'Magnet Studio.lnk' } else { "Magnet Studio (NGSolve $suffix).lnk" }
        $linkPath = Join-Path $Destination $name
        $shortcut = $shell.CreateShortcut($linkPath)
        if (Test-Path -LiteralPath $linkPath) {
            $ours = $shortcut.TargetPath -eq $powershell -and $shortcut.Arguments -eq $arguments -and $shortcut.WorkingDirectory -eq $workspaceDirectory
            if (-not $ours) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shortcut); continue }
        }
        $shortcut.TargetPath = $powershell
        $shortcut.Arguments = $arguments
        $shortcut.WorkingDirectory = $workspaceDirectory
        $shortcut.IconLocation = $icon + ',0'
        $shortcut.Description = 'Magnet Studio - NGSolve magnet design and saved field viewer'
        $shortcut.WindowStyle = 7
        $shortcut.Save()
        [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shortcut)
        Write-Output $linkPath
        exit 0
    }
    throw 'Could not choose an unused shortcut name.'
} finally {
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shell)
}
