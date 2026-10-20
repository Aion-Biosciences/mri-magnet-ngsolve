param(
    [string]$BasePython = 'C:\Users\shiro\AppData\Local\Programs\Python\Python311\python.exe'
)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
$environmentPath = Join-Path $repoRoot '.venv'
if (Test-Path -LiteralPath $environmentPath) {
    throw "Environment already exists: $environmentPath. It has not been modified."
}
if (-not (Test-Path -LiteralPath $BasePython)) {
    throw 'Pass -BasePython with the path to an installed Python 3.11 interpreter.'
}
$version = & $BasePython -B -c 'import sys; print(".".join(map(str,sys.version_info[:2])))'
if ($LASTEXITCODE -ne 0 -or $version.Trim() -ne '3.11') {
    throw 'Python 3.11 is required for the recorded environment.'
}
& $BasePython -m venv $environmentPath
if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
$newPython = Join-Path $environmentPath 'Scripts\python.exe'
& $newPython -m pip install --index-url https://pypi.org/simple --requirement (Join-Path $repoRoot 'environment\requirements-lock.txt')
if ($LASTEXITCODE -ne 0) { throw 'Package installation failed. The new environment is retained for inspection.' }
& $newPython -B -c 'import ngsolve,sys; print(sys.version); print("NGSolve",ngsolve.__version__)'
if ($LASTEXITCODE -ne 0) { throw 'NGSolve import failed.' }
