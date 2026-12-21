param([switch]$NoBuild)
$ErrorActionPreference = 'Stop'
if (!$NoBuild) { & "$PSScriptRoot\build.ps1" }
$output = Join-Path (Split-Path $PSScriptRoot) 'output'
$zip = Join-Path $output 'Gleaner-windows-x64.zip'
& "$PSScriptRoot\.venv\Scripts\python.exe" -I -B "$PSScriptRoot\stage.py" --verify "$output\windows-x64"
if ($LASTEXITCODE) { throw 'Unexpected files in build directory. Package cancelled.' }
Add-Type -AssemblyName System.IO.Compression.FileSystem
$stage = "$zip.$([guid]::NewGuid().ToString('N'))"
[IO.Compression.ZipFile]::CreateFromDirectory("$output\windows-x64", $stage)
Move-Item -Force $stage $zip
Get-FileHash $zip | Format-List
