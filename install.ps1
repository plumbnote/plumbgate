# PlumbGate installer for Windows (PowerShell 5.1+).
#   irm https://raw.githubusercontent.com/plumbnote/plumbgate/main/install.ps1 | iex
# Installs into a private virtualenv, puts `plumbgate` and `plumbgate-gui` on your user PATH,
# and adds a Start Menu shortcut for the desktop app.
# Installs release v1.1.1 by default (the latest published release; it predates the 1.2.0 features
# documented in README.md). Overrides: PLUMBGATE_VERSION (tag, default v1.1.1), PLUMBGATE_SOURCE (any pip source),
#            PLUMBGATE_INSTALL_DIR.
$ErrorActionPreference = 'Stop'

$Version = if ($env:PLUMBGATE_VERSION) { $env:PLUMBGATE_VERSION } else { 'v1.1.1' }
$Source = if ($env:PLUMBGATE_SOURCE) { $env:PLUMBGATE_SOURCE } else { "https://github.com/plumbnote/plumbgate/archive/refs/tags/$Version.zip" }
$InstallDir = if ($env:PLUMBGATE_INSTALL_DIR) { $env:PLUMBGATE_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA 'PlumbGate' }
$Venv = Join-Path $InstallDir 'venv'
$BinDir = Join-Path $InstallDir 'bin'

function Say($msg) { Write-Host "plumbgate: $msg" }

# `python` may be the Microsoft Store stub, so test each candidate by running it.
$Py = $null
foreach ($cand in @(@('py', '-3'), @('python'), @('python3'))) {
    if (-not (Get-Command $cand[0] -ErrorAction SilentlyContinue)) { continue }
    $exe = $cand[0]; $pre = @($cand | Select-Object -Skip 1)
    & $exe @pre -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>$null
    if ($LASTEXITCODE -eq 0) { $Py = $cand; break }
}
if (-not $Py) { throw 'plumbgate: Python 3.9 or newer is required (https://www.python.org/downloads/)' }
$PyExe = $Py[0]; $PyPre = @($Py | Select-Object -Skip 1)

Say "creating virtualenv in $Venv"
New-Item -ItemType Directory -Force -Path $InstallDir, $BinDir | Out-Null
& $PyExe @PyPre -m venv --clear $Venv
if ($LASTEXITCODE -ne 0) { throw 'plumbgate: could not create a virtualenv' }

$VenvPy = Join-Path $Venv 'Scripts\python.exe'
Say "installing PlumbGate from $Source"
& $VenvPy -m pip install --quiet --upgrade pip
if ($LASTEXITCODE -ne 0) { throw 'plumbgate: pip upgrade failed' }
& $VenvPy -m pip install --quiet "plumbgate[gui] @ $Source"
if ($LASTEXITCODE -ne 0) { throw 'plumbgate: pip install failed' }

# pip's launcher .exe files embed the venv python's absolute path, so copies work from $BinDir
# without putting the venv's python.exe on PATH.
foreach ($tool in 'plumbgate.exe', 'plumbgate-gui.exe') {
    Copy-Item -Force (Join-Path $Venv "Scripts\$tool") $BinDir
}

# Read the raw registry value: [Environment]::GetEnvironmentVariable expands %VARS%, and writing
# that back would silently rewrite the user's other PATH entries.
$EnvKey = Get-Item 'HKCU:\Environment'
$UserPath = [string]$EnvKey.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
if (-not (($UserPath -split ';') -contains $BinDir)) {
    $NewPath = (@($UserPath.TrimEnd(';'), $BinDir) | Where-Object { $_ }) -join ';'
    Set-ItemProperty -Path 'HKCU:\Environment' -Name 'Path' -Value $NewPath -Type ExpandString
    # Setting any user variable broadcasts WM_SETTINGCHANGE, so new terminals see the new PATH.
    [Environment]::SetEnvironmentVariable('PLUMBGATE_PATH_REFRESH', '1', 'User')
    [Environment]::SetEnvironmentVariable('PLUMBGATE_PATH_REFRESH', $null, 'User')
    Say "added $BinDir to your user PATH (open a new terminal to use it)"
}
$env:Path = "$BinDir;$env:Path"

$Programs = [Environment]::GetFolderPath('Programs')
if ($Programs) {
    $Shell = New-Object -ComObject WScript.Shell
    $Link = $Shell.CreateShortcut((Join-Path $Programs 'PlumbGate.lnk'))
    $Link.TargetPath = Join-Path $BinDir 'plumbgate-gui.exe'
    $Icon = Join-Path $Venv 'Lib\site-packages\plumbgate\gui\resources\icon.ico'
    if (Test-Path $Icon) { $Link.IconLocation = $Icon }
    $Link.Save()
    Say 'added PlumbGate to the Start Menu'
}

Say "installed $(& (Join-Path $BinDir 'plumbgate.exe') --version)"
Say "run 'plumbgate --help' or launch the desktop app with 'plumbgate-gui'"
