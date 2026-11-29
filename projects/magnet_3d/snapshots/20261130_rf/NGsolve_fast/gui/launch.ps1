param([int]$Port = 8768, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
$guiDirectory = $PSScriptRoot
$rootDirectory = Split-Path -Parent $guiDirectory
$url = "http://127.0.0.1:$Port/"
$health = $null
try { $health = Invoke-RestMethod -Uri ($url + 'api/health') -TimeoutSec 2 } catch { }
if ($health) {
    if ($health.app -ne 'magnet-studio') { throw 'Another service is using the configured port.' }
    if ($health.workspace -ne $rootDirectory) { throw 'Another Magnet Studio workspace is using this port. Choose a different -Port.' }
    if (-not $NoBrowser) { Start-Process $url }
    exit 0
}
if (-not (Test-Path -LiteralPath (Join-Path $guiDirectory 'node_modules/three/build/three.module.js'))) {
    throw 'Three.js assets are missing. From the gui directory run npm ci once.'
}
$candidates = @()
if ($env:MAGNET_GUI_PYTHON) { $candidates += $env:MAGNET_GUI_PYTHON }
$candidates += (Join-Path $rootDirectory '.venv/Scripts/python.exe')
$candidates += 'C:/dev/ngsolve_femm_compare/.venv/Scripts/python.exe'
$pythonPath = $null
foreach ($candidate in $candidates) {
    if (Test-Path -LiteralPath $candidate) {
        & $candidate -B -c 'import numpy; from netgen.occ import Box' 2>$null
        if ($LASTEXITCODE -eq 0) { $pythonPath = (Resolve-Path -LiteralPath $candidate).Path; break }
    }
}
if (-not $pythonPath) { throw 'Set MAGNET_GUI_PYTHON to a Python environment with numpy and netgen. No installation is performed automatically.' }
$env:OMP_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$arguments = @('-B', '-m', 'magnet_gui.server', '--port', "$Port")
Start-Process -FilePath $pythonPath -ArgumentList $arguments -WorkingDirectory $guiDirectory -WindowStyle Hidden
$ready = $false
for ($attempt = 0; $attempt -lt 40; $attempt++) {
    Start-Sleep -Milliseconds 250
    try {
        $health = Invoke-RestMethod -Uri ($url + 'api/health') -TimeoutSec 1
        if ($health.app -eq 'magnet-studio') { $ready = $true; break }
    } catch { }
}
if (-not $ready) { throw "Server did not start. See $guiDirectory/logs/server.log" }
if (-not $NoBrowser) { Start-Process $url }
