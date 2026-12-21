param([switch]$Desktop,[switch]$NoBuild)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$bin = Join-Path $root 'output\windows-x64'
if (!$NoBuild) { & "$PSScriptRoot\build.ps1" }
$python = Join-Path $bin 'runtime\python.exe'
$oldHome=$env:SHITI_HOME
$temp=Join-Path ([IO.Path]::GetTempPath()) ('gleaner-tests-'+[guid]::NewGuid().ToString('N'))
$env:SHITI_HOME=$temp
New-Item -ItemType Directory $temp | Out-Null
Push-Location $root
try {
    & $python -s -E -B -X utf8 -m unittest discover -s windows/tests -v
    if ($LASTEXITCODE) { throw 'Platform tests failed.' }
    & $python -s -E -B -X utf8 -m unittest discover -s ai
    if ($LASTEXITCODE) { throw 'AI tests failed.' }
    Push-Location shiti
    try {
        & $python -s -E -B -X utf8 -m unittest test_service test_bands test_batch test_marks test_pairing test_print_geometry test_print_layout test_recognize test_recrop test_source_ai test_teacher test_teacher_batch test_page_tx
        if ($LASTEXITCODE) { throw 'Shared business tests failed.' }
    } finally { Pop-Location }
    if ($Desktop) {
        $proc = Start-Process "$bin\Gleaner.exe" -ArgumentList '--mock','--smoke' -PassThru
        if (!$proc.WaitForExit(240000)) { $proc.Kill(); throw 'Desktop smoke test timed out.' }
        if ($proc.ExitCode -ne 0) { throw "Desktop smoke test failed ($($proc.ExitCode))." }
    }
} finally {
    Pop-Location
    $env:SHITI_HOME=$oldHome
    Remove-Item -Recurse -Force $temp
}
