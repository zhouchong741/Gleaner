$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path $python)) { & "$PSScriptRoot\setup.ps1" }
$output = Join-Path (Split-Path $PSScriptRoot) 'output'
$stage = Join-Path $output ('win-build-' + [guid]::NewGuid().ToString('N'))
$app = Join-Path $output 'windows-x64'
$previous = "$stage-old"
try {
    dotnet publish "$PSScriptRoot\Desktop" -c Release -r win-x64 --self-contained true -o $stage
    if ($LASTEXITCODE) { throw 'Desktop build failed.' }
    dotnet publish "$PSScriptRoot\Capture" -c Release -r win-x64 --self-contained true -o "$stage\Paper\bin"
    if ($LASTEXITCODE) { throw 'Scanner build failed.' }
    & $python -I -B "$PSScriptRoot\stage.py" $stage
    if ($LASTEXITCODE) { throw 'Staging failed.' }
    & "$stage\runtime\python.exe" -I -B -c "import numpy,cryptography,twain,rapidocr_onnxruntime,pywintypes,win32file,win32pipe,win32security,reportlab,pypdfium2,pillow_heif"
    if ($LASTEXITCODE) { throw 'Bundled Python validation failed.' }
    if (Test-Path $app) {
        if (!(Test-Path "$app\Gleaner.exe")) { throw 'Destination is not a Gleaner build.' }
        & $python -I -B "$PSScriptRoot\stage.py" --verify $app
        if ($LASTEXITCODE) { throw 'Build output changed. Move it to a safe location before rebuilding.' }
        Move-Item $app $previous
    }
    try { Move-Item $stage $app }
    catch { if (Test-Path $previous) { Move-Item $previous $app }; throw }
    if (Test-Path $previous) { Remove-Item -Recurse -Force $previous }
    Write-Host "Built $app\Gleaner.exe"
} finally {
    if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
}
