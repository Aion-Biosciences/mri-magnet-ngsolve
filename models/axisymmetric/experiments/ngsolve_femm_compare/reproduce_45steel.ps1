param(
  [string]$Destination = 'C:\dev\ngsolve_45steel_replay',
  [string]$Python = 'C:\dev\ngsolve_femm_compare\.venv\Scripts\python.exe'
)
$ErrorActionPreference = 'Stop'
if (Test-Path -LiteralPath $Destination) { throw 'Destination already exists. Use a fresh directory to preserve previous results.' }
if (-not (Test-Path -LiteralPath $Python)) { throw 'Select a Python environment with requirements-lock.txt installed.' }
$resolved = [System.IO.Path]::GetFullPath($Destination)
New-Item -ItemType Directory -Path $resolved | Out-Null
foreach ($f in @('axisym.py','shape_adjoint.py','shape_safety.py','optimization_run.py','optimize_small.py','material_law.py','study_45steel.py','validate_45steel.py','test_material_law.py','test_axisym.py','test_shape_safety.py','test_optimization_stop.py','requirements-lock.txt')) {
  Copy-Item -LiteralPath (Join-Path $PSScriptRoot $f) -Destination (Join-Path $resolved $f)
}
foreach ($f in @('test_boundary_diagnosis.py','test_recovery.py','analytic_disk.py','recovery.py')) { Copy-Item -LiteralPath (Join-Path $PSScriptRoot $f) -Destination (Join-Path $resolved $f) }
foreach ($folder in @('inputs','adjoint','deliverables','verification')) { New-Item -ItemType Directory -Path (Join-Path $resolved $folder) | Out-Null }
foreach ($name in @('D80_H25_flat','D80_H40_flat','D50_H25_best')) {
  Copy-Item -LiteralPath (Join-Path $PSScriptRoot ('inputs\'+$name)) -Destination (Join-Path $resolved ('inputs\'+$name)) -Recurse
}
foreach ($f in @('optimization_adjoint.json','taylor_validation.json')) { Copy-Item -LiteralPath (Join-Path $PSScriptRoot ('adjoint\'+$f)) -Destination (Join-Path $resolved ('adjoint\'+$f)) }
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'deliverables\SHAPE_GRADIENT_NEXT_STAGE.json') -Destination (Join-Path $resolved 'deliverables\SHAPE_GRADIENT_NEXT_STAGE.json')
Push-Location $resolved
try {
  & $Python -m pytest -q
  if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
  & $Python -u study_45steel.py init
  if ($LASTEXITCODE -ne 0) { throw 'Material baseline or derivative validation failed' }
  & $Python -u study_45steel.py optimize sensors2024_box3_iter60 3 60
  if ($LASTEXITCODE -ne 0) { throw 'Optimization failed; inspect saved failure.json. Do not continue this run.' }
  & $Python -u study_45steel.py optimize sensors2024_box3_confirm_iter10 3 10 material45_study\sensors2024_box3_iter60\result.json
  if ($LASTEXITCODE -ne 0) { throw 'Convergence confirmation failed; inspect its saved result.' }
  & $Python -u validate_45steel.py material45_study\sensors2024_box3_confirm_iter10\result.json
  if ($LASTEXITCODE -ne 0) { throw 'Independent validation failed' }
} finally { Pop-Location }
