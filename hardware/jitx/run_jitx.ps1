param(
    [switch]$OpenBoard
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$JitxInstall = "C:\Program Files (x86)\JITX\4.2.2"

if (-not (Test-Path -LiteralPath $VenvPython)) {
    throw "Missing .venv. Run .\setup_jitx.ps1 first."
}

$env:PATH = "$(Split-Path -Parent $VenvPython);$JitxInstall;$env:PATH"
Push-Location $ProjectRoot
try {
    & $VenvPython -m jitx runtime status *> $null
    if ($LASTEXITCODE -ne 0) {
        & $VenvPython -m jitx runtime start --background
        if ($LASTEXITCODE -ne 0) {
            throw "Could not start the JITX runtime."
        }
    }

    & $VenvPython -m tesis_carrier.validate
    if ($LASTEXITCODE -ne 0) {
        throw "Static carrier validation failed."
    }

    & $VenvPython -m jitx find
    if ($LASTEXITCODE -ne 0) {
        throw "JITX could not discover the carrier design."
    }

    & $VenvPython -m jitx build tesis_carrier.main.TesisCarrier
    if ($LASTEXITCODE -ne 0) {
        throw "JITX build failed. If the license expired, run: .\.venv\Scripts\python.exe -m jitx auth refresh"
    }

    # The KiCad export carries only the fabrication floor from substrate.py -- the
    # per-class track widths, the analog/digital separation and the jumper-layer
    # penalty from rules.py are not exported at all, and Freerouting reads the DSN
    # that KiCad builds from those settings.  This puts them back, so a rebuild
    # never silently drops the board rules.
    & $VenvPython -m tesis_carrier.kicad_postprocess
    if ($LASTEXITCODE -ne 0) {
        throw "Could not apply the board rules to the KiCad export."
    }

    if ($OpenBoard) {
        & $VenvPython -m jitx ui open --board --design tesis_carrier.main.TesisCarrier
        if ($LASTEXITCODE -ne 0) {
            throw "Could not open the JITX board editor."
        }
    }
}
finally {
    Pop-Location
}
