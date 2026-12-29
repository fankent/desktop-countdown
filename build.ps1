# Rebuild the onedir distribution (dist/CountdownBar/) from source.
# Usage:  powershell -ExecutionPolicy Bypass -File .\build.ps1
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    python -m venv .venv
}

& $python -m pip install --index-url https://pypi.org/simple -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "Dependency installation failed." }

& $python tools\make_icon.py
if ($LASTEXITCODE -ne 0) { throw "Icon generation failed." }

& $python -m unittest discover -s tests
if ($LASTEXITCODE -ne 0) { throw "Unit tests failed." }

& (Join-Path $PSScriptRoot ".venv\Scripts\pyinstaller.exe") --noconfirm --clean CountdownBar.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

Write-Host ""
Write-Host "Build finished: $(Join-Path $PSScriptRoot 'dist\CountdownBar\CountdownBar.exe')"
Write-Host "Qt DLLs remain replaceable in $(Join-Path $PSScriptRoot 'dist\CountdownBar\_internal\')"
