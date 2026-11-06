param(
    [string]$PythonVersion = "3.13"
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $VenvPython)) {
    & py "-$PythonVersion" -m venv (Join-Path $ProjectRoot ".venv")
}

& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -e $ProjectRoot
& $VenvPython -m pip install "ruff==0.14.9" "pyright>=1.1.398,<1.2.0"
& $VenvPython -m jitx project layout vscode $ProjectRoot

Write-Host "JITX environment ready at $ProjectRoot\.venv"

