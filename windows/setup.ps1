$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if (![Environment]::Is64BitOperatingSystem -or $env:OS -ne 'Windows_NT') { throw 'Requires Windows x64.' }
foreach ($tool in @('dotnet','uv')) {
    if (!(Get-Command $tool -ErrorAction SilentlyContinue)) { throw "Install $tool first. See windows/README.md." }
}
if (!(dotnet --list-sdks | Select-String '^10\.')) { throw 'Install .NET SDK 10 x64.' }
$venv = Join-Path $PSScriptRoot '.venv'
$python = Join-Path $venv 'Scripts\python.exe'
if (!(Test-Path $python)) {
    uv venv --managed-python --python 3.12 $venv
    if ($LASTEXITCODE) { throw 'Python setup failed.' }
}
$wheels = (Get-Content "$PSScriptRoot\requirements.lock" | Where-Object { $_ -notmatch '^pytwain==' } | ForEach-Object { ($_ -split '==')[0] }) -join ','
uv pip sync --python $python --only-binary $wheels "$PSScriptRoot\requirements.lock"
if ($LASTEXITCODE) { throw 'Dependency setup failed.' }
& $python -I -B -c "import sys,platform,win32file,win32security,win32pipe,onnxruntime,pypdfium2,twain; assert sys.version_info[:2]==(3,12) and platform.machine()=='AMD64'"
if ($LASTEXITCODE) { throw 'Check Windows x64 Python and Microsoft VC++ x64 runtime.' }

$tools = Join-Path $PSScriptRoot '.tools'
New-Item -Force -ItemType Directory $tools | Out-Null
$zip = Join-Path $tools 'restic.zip'
$sha = 'bba9061c3dce081701ab353ec8cb73a78be73b71a538aad560f2d1067602b7fe'
if (!(Test-Path $zip) -or (Get-FileHash $zip).Hash -ne $sha) {
    Invoke-WebRequest -UseBasicParsing 'https://github.com/restic/restic/releases/download/v0.20.0/restic_0.20.0_windows_amd64.zip' -OutFile $zip
}
if ((Get-FileHash $zip).Hash -ne $sha) { throw 'Unexpected Restic SHA-256.' }
Expand-Archive -Force $zip $tools
foreach ($project in 'Desktop','Capture') {
    dotnet restore "$PSScriptRoot\$project" -p:SelfContained=true
    if ($LASTEXITCODE) { throw "Cannot restore $project." }
}
