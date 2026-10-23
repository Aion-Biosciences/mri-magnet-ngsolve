param([string]$PdfPath, [string]$OutputFolder)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime] | Out-Null
$taskMethod = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Await-Result($Operation, [Type]$ResultType) {
    $task = $taskMethod.MakeGenericMethod($ResultType).Invoke($null, @($Operation))
    $task.Wait()
    return $task.Result
}
$source = Await-Result ([Windows.Storage.StorageFile]::GetFileFromPathAsync($PdfPath)) ([Windows.Storage.StorageFile])
$document = Await-Result ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($source)) ([Windows.Data.Pdf.PdfDocument])
[System.IO.Directory]::CreateDirectory($OutputFolder) | Out-Null
foreach ($pageNumber in @(0, 1, 2, 4, 8)) {
    $page = $document.GetPage([uint32]$pageNumber)
    $stream = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    [System.WindowsRuntimeSystemExtensions]::AsTask($page.RenderToStreamAsync($stream)).Wait()
    $reader = New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
    $loaded = Await-Result ($reader.LoadAsync([uint32]$stream.Size)) ([uint32])
    $bytes = New-Object byte[] $loaded
    $reader.ReadBytes($bytes)
    [System.IO.File]::WriteAllBytes((Join-Path $OutputFolder ('page_{0:D2}.png' -f ($pageNumber+1))), $bytes)
    $reader.Dispose(); $stream.Dispose(); $page.Dispose()
}
@{ pdf = $PdfPath; pages = $document.PageCount; renderer = 'Windows.Data.Pdf'; output = $OutputFolder } | ConvertTo-Json
