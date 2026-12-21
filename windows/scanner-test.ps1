param([ValidatePattern('^[0-9a-f]{64}$')][string]$Id,[switch]$Scan,[switch]$Twain)
$ErrorActionPreference = 'Stop'
if ($Scan -and !$Id) { throw 'List devices first and pass -Id <id> to scan.' }
$bin = Join-Path (Split-Path $PSScriptRoot) 'output\windows-x64'
if (!(Test-Path "$bin\Gleaner.exe")) { throw 'Run windows\build.ps1 first.' }
$driver = if ($Twain) { 'twain' } else { 'wia' }
$action = if ($Scan) { '--scan' } elseif ($Id) { '--check' } else { '--list' }
$opts = @('-I','-B','-X','utf8',"$PSScriptRoot\diagnose.py",$bin,$driver,$action)
if ($Id) { $opts += $Id }
& "$bin\runtime\python.exe" @opts
if ($LASTEXITCODE) { throw "Scanner diagnostic failed: $LASTEXITCODE" }
