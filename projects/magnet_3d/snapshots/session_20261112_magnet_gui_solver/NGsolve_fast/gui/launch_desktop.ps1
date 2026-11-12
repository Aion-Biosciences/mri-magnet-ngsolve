param([int]$Port = 8768, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'

try {
    # Reuse the existing local launcher and its server/workspace checks.
    & (Join-Path $PSScriptRoot 'launch.ps1') -Port $Port -NoBrowser:$NoBrowser
} catch {
    $launchError = $_ | Out-String
    $logDirectory = Join-Path $PSScriptRoot 'logs'
    try {
        New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
        $logPath = Join-Path $logDirectory 'desktop-launch.log'
        Add-Content -LiteralPath $logPath -Encoding UTF8 -Value ((Get-Date -Format o) + "`r`n" + $launchError)
    } catch { }
    if ($NoBrowser) {
        [Console]::Error.WriteLine($launchError)
    } else {
        Add-Type -AssemblyName System.Windows.Forms
        $message = "Magnet Studio could not start.`r`n`r`n" + $launchError + "`r`nSee gui\logs\desktop-launch.log."
        [System.Windows.Forms.MessageBox]::Show($message, 'Magnet Studio', 'OK', 'Error') | Out-Null
    }
    exit 1
}
