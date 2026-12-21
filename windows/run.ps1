param([switch]$Mock,[switch]$Twain,[switch]$NoBuild)
$ErrorActionPreference = 'Stop'
if ($Twain -and $Mock) { throw 'Choose one scanner backend.' }
if (!$NoBuild) { & "$PSScriptRoot\build.ps1" }
$exe = Join-Path (Split-Path $PSScriptRoot) 'output\windows-x64\Gleaner.exe'
if ($Mock) { Start-Process $exe -ArgumentList '--mock' }
elseif ($Twain) { Start-Process $exe -ArgumentList '--twain' }
else { Start-Process $exe }
