param([Parameter(Mandatory=$true)][string]$GpuRun,[Parameter(Mandatory=$true)][string]$CpuRun)
$ErrorActionPreference = 'Stop'
$benchProject = Split-Path -Parent $PSScriptRoot
$benchGpuRoot = Join-Path $benchProject ('runs/' + $GpuRun)
$benchCpuRoot = Join-Path $benchProject ('runs/' + $CpuRun)
$benchOutput = Join-Path $benchGpuRoot 'validation/host_clock.json'
function Read-BenchmarkJson([string]$FilePath) {
    if (-not (Test-Path -LiteralPath $FilePath)) { return $null }
    try { return Get-Content -LiteralPath $FilePath -Raw | ConvertFrom-Json } catch { return $null }
}
function Get-BenchmarkStamp([string]$FilePath) { return (Get-Item -LiteralPath $FilePath).LastWriteTimeUtc }
$benchBaselineStart = Get-BenchmarkStamp (Join-Path $benchGpuRoot 'baseline/request.json')
$benchBaselineEnd = Get-BenchmarkStamp (Join-Path $benchGpuRoot 'baseline_preflight.json')
$benchData = [ordered]@{
    complete=$false; monitor_started_utc=[DateTime]::UtcNow.ToString('o')
    timing_source='Windows host NTFS LastWriteTimeUtc at stage transitions; independent of the drifting WSL monotonic clock'
    polling_seconds=1
    initial_GPU_baseline_boundary='baseline/request.json to baseline_preflight.json; excludes a few milliseconds of folder preparation'
    methods=@{
        gpu_adjoint=@{baseline_seconds=($benchBaselineEnd-$benchBaselineStart).TotalSeconds}
        cpu_fd=@{baseline_seconds=0.0}
    }
    calibration=@{context='Historical diagnostic on 2026-10-29, not a new calibration on each invocation';requested_linux_sleep_seconds=20;linux_monotonic_seconds=20.000064334999934;linux_utc_seconds=22.28027081489563;windows_stopwatch_seconds=21.8911846;windows_utc_seconds=21.892}
}
$benchRoots=@{gpu_adjoint=$benchGpuRoot;cpu_fd=$benchCpuRoot}
while ($true) {
    foreach ($benchMethod in @('gpu_adjoint','cpu_fd')) {
        $benchEntry=$benchData.methods[$benchMethod]
        $benchStatusPath=Join-Path $benchRoots[$benchMethod] 'benchmark_status.json'
        $benchStatus=Read-BenchmarkJson $benchStatusPath
        if ($null -eq $benchStatus) { continue }
        if ($benchStatus.stage -eq 'failed') {
            $benchData.failed_method=$benchMethod
            $benchData | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $benchOutput -Encoding utf8
            throw "Optimization failed: $benchMethod; timing is incomplete"
        }
        if (-not $benchEntry.ContainsKey('start_utc')) {
            $benchExpected=if ($benchMethod -eq 'gpu_adjoint') {'optimization_phase1'} else {'fresh_baseline'}
            if ($benchStatus.stage -ne $benchExpected) {
                if ($benchStatus.stage -in @('fresh_baseline','baseline_preflight_complete')) { continue }
                throw "Missed starting boundary for $benchMethod"
            }
            $benchEntry.start_utc=(Get-BenchmarkStamp $benchStatusPath).ToString('o')
        }
        if ($benchMethod -eq 'cpu_fd' -and $benchStatus.stage -eq 'optimization_phase1' -and $benchEntry.baseline_seconds -eq 0) {
            $benchEntry.baseline_seconds=((Get-BenchmarkStamp $benchStatusPath)-[DateTimeOffset]::Parse($benchEntry.start_utc).UtcDateTime).TotalSeconds
        }
        if ($benchStatus.stage -eq 'complete' -and -not $benchEntry.ContainsKey('finish_utc')) {
            $benchFinish=Get-BenchmarkStamp $benchStatusPath
            $benchEntry.finish_utc=$benchFinish.ToString('o')
            $benchEntry.optimization_seconds=($benchFinish-[DateTimeOffset]::Parse($benchEntry.start_utc).UtcDateTime).TotalSeconds
            if ($benchMethod -eq 'gpu_adjoint') { $benchEntry.optimization_seconds += $benchEntry.baseline_seconds }
            Write-Output "$benchMethod optimization complete: $($benchEntry.optimization_seconds) host seconds"
        }
    }
    $benchValidationPath=Join-Path $benchGpuRoot 'validation/endpoint_status.json'
    $benchValidation=Read-BenchmarkJson $benchValidationPath
    if ($null -ne $benchValidation -and $benchValidation.stage -eq 'independent_field') {
        $benchEntry=$benchData.methods[$benchValidation.method]
        if (-not $benchEntry.ContainsKey('validation_start_utc')) {
            $benchEntry.validation_start_utc=(Get-BenchmarkStamp $benchValidationPath).ToString('o')
        }
    }
    $benchResultsPath=Join-Path $benchGpuRoot 'independent_checks/results.json'
    $benchResults=Read-BenchmarkJson $benchResultsPath
    if ($null -ne $benchResults) {
        foreach ($benchMethod in @('gpu_adjoint','cpu_fd')) {
            $benchEntry=$benchData.methods[$benchMethod]
            if ($null -ne $benchResults.$benchMethod -and -not $benchEntry.ContainsKey('validation_finish_utc')) {
                $benchFinish=Get-BenchmarkStamp $benchResultsPath
                $benchEntry.validation_finish_utc=$benchFinish.ToString('o')
                $benchEntry.validation_seconds=($benchFinish-[DateTimeOffset]::Parse($benchEntry.validation_start_utc).UtcDateTime).TotalSeconds
                $benchEntry.total_seconds=$benchEntry.optimization_seconds+$benchEntry.validation_seconds
                Write-Output "$benchMethod independent validation complete"
            }
        }
    }
    $benchData.updated_utc=[DateTime]::UtcNow.ToString('o')
    $benchData.complete=$benchData.methods.gpu_adjoint.ContainsKey('total_seconds') -and $benchData.methods.cpu_fd.ContainsKey('total_seconds')
    $benchData | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $benchOutput -Encoding utf8
    if ($benchData.complete) { break }
    Start-Sleep -Seconds 1
}
