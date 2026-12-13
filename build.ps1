#Requires -Version 5.1
<#
.SYNOPSIS
    Build PlumbGate native desktop app on Windows (venv, tests, PyInstaller onedir).
#>
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Push-Location $Root

try {
    $VenvDir = Join-Path $Root ".venv"
    if (-not (Test-Path $VenvDir)) {
        Write-Host "[PlumbGate] Creating virtual environment in $VenvDir..."
        python -m venv $VenvDir
    }

    $Python = Join-Path $VenvDir "Scripts\python.exe"
    $PyInstaller = Join-Path $VenvDir "Scripts\pyinstaller.exe"

    Write-Host "[PlumbGate] Installing package with [gui,dev] extras..."
    & $Python -m pip install --upgrade pip
    # TODO before release: pin plumbnote-common==0.2.0 from PyPI once it is published, then drop this line.
    & $Python -m pip install "plumbnote-common[qt] @ git+https://github.com/plumbnote/plumbnote-common@feat/design-system"
    & $Python -m pip install -e ".[gui,dev]"

    Write-Host "[PlumbGate] Running core unittest suite..."
    & $Python -m unittest discover -s tests -v
    if ($LASTEXITCODE -ne 0) { throw "Core unit tests failed." }

    Write-Host "[PlumbGate] Running policy decision tests..."
    & $Python -m plumbgate test examples/support-refunds/support-refunds.tests.json
    if ($LASTEXITCODE -ne 0) { throw "Policy decision tests failed." }

    if (Test-Path (Join-Path $Root "tests_gui")) {
        Write-Host "[PlumbGate] Running offscreen GUI pytest suite..."
        $env:QT_QPA_PLATFORM = "offscreen"
        & $Python -m pytest tests_gui -q
        if ($LASTEXITCODE -ne 0) { throw "GUI tests failed." }
    }

    Write-Host "[PlumbGate] Building Windows desktop bundle via plumbgate.spec..."
    & $PyInstaller --noconfirm (Join-Path $Root "plumbgate.spec")
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

    $OutExe = Join-Path $Root "dist\PlumbGate\PlumbGate.exe"
    if (-not (Test-Path $OutExe)) {
        throw "Expected executable not found at $OutExe"
    }

    $BundledIcon = Join-Path $Root "dist\PlumbGate\_internal\plumbgate\gui\resources\icon.ico"
    if (-not (Test-Path $BundledIcon)) {
        throw "Bundled GUI resource not found at $BundledIcon"
    }

    Write-Host "[PlumbGate] Smoke-testing PlumbGate.exe --version..."
    $VerOut = (& $OutExe --version | Out-String).Trim()
    if ($LASTEXITCODE -ne 0) { throw "PlumbGate.exe --version failed with exit code $LASTEXITCODE" }
    Write-Host "[PlumbGate] Version output: $VerOut"
    $Expected = (& $Python -c "import plumbgate; print(plumbgate.__version__)").Trim()
    if ($VerOut -notmatch [regex]::Escape($Expected)) {
        throw "Expected '$Expected' in --version output, got: $VerOut"
    }

    Write-Host "[PlumbGate] Smoke-testing PlumbGate.exe --selftest (offscreen)..."
    $env:QT_QPA_PLATFORM = "offscreen"
    & $OutExe --selftest
    if ($LASTEXITCODE -ne 0) { throw "PlumbGate.exe --selftest failed with exit code $LASTEXITCODE" }

    Write-Host "[PlumbGate] Build and smoke checks complete: $OutExe"
}
finally {
    Pop-Location
}
