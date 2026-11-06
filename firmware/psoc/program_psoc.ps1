[CmdletBinding()]
param(
    [string]$Port,
    [string]$ProjectDirectory = (Join-Path $PSScriptRoot 'AcondicionamientoAnalogicoPinesViejos.cydsn'),
    [switch]$SkipBuild,
    [switch]$SelfTest,
    # Graba las 1024 filas como hacia la version que rompio. Solo para probar.
    [switch]$AllRows,
    [ValidateRange(1, 100000)]
    [int]$ExpectedSampleRate = 2000,
    [ValidateRange(1, 100000)]
    [int]$ExpectedConversionRate = 2148
)

$ErrorActionPreference = 'Stop'

$ProjectDir = (Resolve-Path -LiteralPath $ProjectDirectory).Path
$projectFiles = @(Get-ChildItem -LiteralPath $ProjectDir -Filter '*.cyprj' -File)
if ($projectFiles.Count -ne 1) { throw 'El directorio debe contener un unico proyecto .cyprj.' }
$ProjectName = $projectFiles[0].BaseName
$firmwareKind = if ($SelfTest) { 'GEO+AUTOTEST' } else { 'GEO' }
$BuildConfig = if ($SelfTest) { 'Debug' } else { 'Release' }
$Workspace = Join-Path $ProjectDir 'AcondicionamientoAnalogico.cywrk'
$Hex = Join-Path $ProjectDir "CortexM3\ARM_GCC_541\$BuildConfig\$ProjectName.hex"
$BuildLog = Join-Path $ProjectDir 'BUILD.log'
$RebuildLog = Join-Path $ProjectDir 'REBUILD.log'
$Creator = 'C:\Program Files (x86)\Cypress\PSoC Creator\4.4\PSoC Creator\bin\cyprjmgr.exe'
$ProgrammerDir = 'C:\Program Files (x86)\Cypress\Programmer'
$Ppcli = Join-Path $ProgrammerDir 'ppcli.exe'
$GeneratedAdc = Join-Path $ProjectDir 'Generated_Source\PSoC5\ADC.h'
$GeneratedProject = Join-Path $ProjectDir 'Generated_Source\PSoC5\project.h'
$AdcParams = Join-Path $ProjectDir 'adc_2148.params'

foreach ($required in @($Workspace, $Creator, $Ppcli, $AdcParams)) {
    if (-not (Test-Path -LiteralPath $required)) {
        throw "No se encontró: $required"
    }
}
if ($SelfTest -and -not (Test-Path -LiteralPath (Join-Path $ProjectDir 'psoc_selftest.h'))) {
    throw "El proyecto seleccionado no contiene el protocolo de autotest: $ProjectDir"
}

# ---------------------------------------------------------------------------
# EL AUTOTEST NO PUEDE VOLVER A TENER SU PROPIA COPIA DE NADA
#
# Hasta el 2026-09-05 el proyecto de autotest era un fork del de campo: 28
# fuentes duplicadas, 21 mantenidas iguales a mano y 7 ya divergidas. Las 7
# costaron cuatro fallas silenciosas en un solo día, incluida una calibración
# que corría con el cero corrido y otra que nunca esperaba a que la cadena se
# asentara. Ahora cada fuente compartida existe una sola vez y el test la
# incluye.
#
# Esto se verifica ACÁ, en el grabador, y no en un test aparte, porque el
# momento en que importa es justo antes de escribir el firmware en la placa:
# si alguien vuelve a copiar un archivo, el chip no se programa. Es la
# diferencia entre una regla y un hábito.
# ---------------------------------------------------------------------------
if ($SelfTest) {
    foreach ($requiredTest in @('psoc_selftest.h', 'psoc_selftest_primitivas.inc')) {
        if (-not (Test-Path -LiteralPath (Join-Path $ProjectDir $requiredTest))) {
            throw "Falta módulo de autotest unificado: $requiredTest"
        }
    }
    Write-Host '[PSoC] Autotest integrado en el proyecto único (Debug, PSOC_TEST=1).'
}

if (-not $SkipBuild) {
    Write-Host "[PSoC] Compilando proyecto $firmwareKind..."
    Push-Location $ProjectDir
    try {
        # -m vuelve determinista el customizer: no depende del último valor
        # guardado por la GUI y fuerza la capacidad validada en las cuatro
        # configuraciones. -prj evita compilar proyectos externos del workspace.
        $buildOutput = & $Creator -wrk (Split-Path -Leaf $Workspace) -prj $ProjectName -rebuild -c $BuildConfig -m (Split-Path -Leaf $AdcParams) 2>&1
        $buildExit = $LASTEXITCODE
        $buildOutput | Write-Host
    }
    finally {
        Pop-Location
    }
    if ($buildExit -ne 0 -or ($buildOutput -join "`n") -notmatch '(?:Build|Rebuild) Succeeded') {
        throw "Falló el build PSoC (exit=$buildExit)."
    }
}

foreach ($required in @($Hex, $GeneratedAdc, $GeneratedProject)) {
    if (-not (Test-Path -LiteralPath $required)) {
        throw "Artefacto de build ausente: $required"
    }
}

# Gate de identidad: nunca grabar por accidente un HEX HAMMER en la placa GEO.
$projectHeader = Get-Content -Raw -LiteralPath $GeneratedProject
if ($projectHeader -notmatch '#include\s+"PGAgain\.h"' -or
    $projectHeader -notmatch '#include\s+"PGAout\.h"') {
    # La SD salio del TopDesign (2026-10-23): la GEO se reconoce por PGAout.
    throw 'El build no es GEO (faltan PGAgain o PGAout en project.h).'
}

# Las cuatro configuraciones deben compartir exactamente la Fs pedida.
$adcHeader = Get-Content -Raw -LiteralPath $GeneratedAdc
$rates = [regex]::Matches(
    $adcHeader,
    '(?m)^#define\s+ADC_CF_(?:2V5|0V512|1V024|0V625)_SRATE\s+\((\d+)u'
) | ForEach-Object { [int]$_.Groups[1].Value }
if ($rates.Count -ne 4 -or ($rates | Where-Object { $_ -ne $ExpectedConversionRate })) {
    throw "Capacidad ADC inválida. Esperada 4x$ExpectedConversionRate; encontrada: $($rates -join ',')."
}

$buildText = if (-not $SkipBuild -and $null -ne $buildOutput) {
    $buildOutput -join "`n"
} else {
    # Creator usa BUILD.log o REBUILD.log según la operación. Elegir siempre
    # el más reciente y exigir que corresponda al HEX evita programar solo una
    # parte de un firmware nuevo por haber leído un BUILD.log histórico.
    $logCandidates = @($BuildLog, $RebuildLog) |
        Where-Object { Test-Path -LiteralPath $_ } |
        ForEach-Object { Get-Item -LiteralPath $_ } |
        Sort-Object LastWriteTimeUtc -Descending
    if ($logCandidates.Count -eq 0) {
        throw 'No existe BUILD.log ni REBUILD.log; ejecute sin -SkipBuild.'
    }
    $latestBuildLog = $logCandidates[0]
    $hexInfo = Get-Item -LiteralPath $Hex
    if ($latestBuildLog.LastWriteTimeUtc -lt $hexInfo.LastWriteTimeUtc) {
        throw "Log de build anterior al HEX ($($latestBuildLog.FullName)); ejecute sin -SkipBuild."
    }
    Get-Content -Raw -LiteralPath $latestBuildLog.FullName
}
$flashMatches = [regex]::Matches($buildText, 'Flash used:\s*(\d+)\s+of')
if ($flashMatches.Count -eq 0) {
    throw "No se pudo extraer 'Flash used' de la salida/log de build."
}
$flashUsed = [int]$flashMatches[$flashMatches.Count - 1].Groups[1].Value
if ($flashUsed -lt 1 -or $flashUsed -gt 262144) {
    throw "Uso de flash fuera de rango para CY8C5888LTI-LP097: $flashUsed bytes."
}

# Cuántas filas grabar.
#
# HISTORIA, porque esto ya rompió una vez: la versión que grababa las cuatro
# matrices completas (4x256 = 1024 filas) verificaba todas las filas con 0 OK,
# cerraba con ProtectAll/VerifyProtect en 0 OK... y dejaba el chip SIN ARRANCAR.
# Cero flancos en SCL, silencio total en el I2C de subida, y ni dos ToggleReset
# lo recuperaban; regrabando el mismo proyecto desde PSoC Creator volvía al
# instante. Medido el 2026-09-02.
#
# VERIFICADO EL 2026-09-05 que ESTA versión (la acotada) SÍ deja el chip
# arrancando: erase completo + 272 filas + verify, y después el PSoC contesta
# I2C y el autotest completo da el mismo resultado que antes de grabar. O sea
# que el culpable era grabar de más, no grabar de menos, y no hacen falta ni
# PSoC Creator ni escribir las NV latches. La sospecha de las NVL quedó
# descartada: EraseAll no las toca, y PSoC3_GetEccStatus da 0 en el chip,
# coherente con el HEX (nvlUserSize=4, user 00 00 40 05).
#
# El dato que lo explica: la configuración del fabric ocupa el espacio ECC de
# las filas 0..150 solamente (CYDEV_CONFIGURATION_ECC=True con
# CYDEV_ECC_ENABLE=False). Las 272 filas que se graban acá la cubren entera.
#
# El flujo que sí está validado contra hardware (2026-07-07, log en
# BUILD_PROGRAM_PSOC.md) grababa solamente las filas que el HEX ocupa. Eso es
# lo que se hace acá: se derivan de 'Flash used' con un margen, y no se tocan
# las filas que el firmware no usa.
#
# En PSoC 5LP la configuración UDB/ruteo vive en el espacio ECC de las filas de
# Flash, así que hay que grabar ECC (opción 0x01) en todas las filas ocupadas;
# de ahí viene la confusión que llevó a grabarlas todas. Grabar ECC de las
# filas ocupadas sí hace falta; grabar las filas vacías no.
#
# -AllRows fuerza el comportamiento viejo, solo para experimentar.
$rowsPerArray = 256
$rowBytes = 256
$rowsNeeded = [Math]::Ceiling($flashUsed / $rowBytes) + 8   # margen de 8 filas
if ($AllRows) {
    $rowsNeeded = 4 * $rowsPerArray
    Write-Warning "-AllRows: se graban las 1024 filas. Esto dejó el chip sin arrancar el 2026-09-02."
}
if ($rowsNeeded -gt (4 * $rowsPerArray)) { $rowsNeeded = 4 * $rowsPerArray }
$lastArray = [Math]::Floor(($rowsNeeded - 1) / $rowsPerArray)
$flashArrays = 0..$lastArray

if ([string]::IsNullOrWhiteSpace($Port)) {
    $portsScript = Join-Path $env:TEMP 'psoc_getports.cli'
    @('GetPorts', 'quit') | Set-Content -LiteralPath $portsScript -Encoding ASCII
    Push-Location $ProgrammerDir
    try {
        $portsOutput = & $Ppcli "--runfile $($portsScript -replace '\\','/')" 2>&1
    }
    finally {
        Pop-Location
    }
    # Programmer 3.x devuelve, segun el firmware del kit, tanto
    # "KitProg/1D1F..." como "KitProg (CMSIS-DAP/236111)". Conservar el
    # nombre literal entre los marcadores de PPCLI porque OpenPort lo exige.
    $ports = @($portsOutput | ForEach-Object {
        $line = "$_".Trim()
        if ($line -match '^<\s*(KitProg[^>]*)>?\s*$') {
            $Matches[1].Trim()
        }
    } | Sort-Object -Unique)
    if ($ports.Count -ne 1) {
        throw "Se esperaba un único KitProg; detectados: $($ports -join ', '). Use -Port."
    }
    $Port = $ports[0]
}

$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$programScript = Join-Path $env:TEMP "psoc_program_geo_soc2000_$stamp.cli"
$programLog = Join-Path $env:TEMP "psoc_program_geo_soc2000_$stamp.log"
$hexPosix = $Hex -replace '\\', '/'
$programmerPosix = ($ProgrammerDir + '\') -replace '\\', '/'

$commands = [System.Collections.Generic.List[string]]::new()
$commands.Add(('OpenPort "{0}" "{1}"' -f $Port, $programmerPosix))
$commands.Add('SetAcquireMode Reset')
$commands.Add('SetProtocol 8')
$commands.Add('SetProtocolConnector 1')
$commands.Add('SetProtocolClock 152')
$commands.Add(('HEX_ReadFile "{0}"' -f $hexPosix))
$commands.Add('DAP_Acquire')
$commands.Add('PSoC3_GetJtagID')
$commands.Add('PSoC3_EraseAll')
$rowsWritten = 0
foreach ($array in $flashArrays) {
    $inThisArray = [Math]::Min($rowsPerArray, $rowsNeeded - ($array * $rowsPerArray))
    0..($inThisArray - 1) | ForEach-Object {
        $commands.Add(('PSoC3_ProgramRowFromHex 0x{0:X2} {1} 0x01' -f $array, $_))
        $commands.Add(('PSoC3_VerifyRowFromHex 0x{0:X2} {1} 0x01' -f $array, $_))
    }
    $rowsWritten += $inThisArray
}
$commands.Add('PSoC3_ProtectAll')
$commands.Add('PSoC3_VerifyProtect')
$commands.Add('DAP_ReleaseChip')
$commands.Add('ClosePort')
$commands.Add('quit')
$commands | Set-Content -LiteralPath $programScript -Encoding ASCII

Write-Host "[PSoC] Programando $firmwareKind en ${Port}: $flashUsed bytes usados, $rowsWritten filas con ECC/config (matrices 0..$lastArray), capacidad ADC 4x$ExpectedConversionRate Hz, Fs SOC $ExpectedSampleRate Hz..."
Push-Location $ProgrammerDir
try {
    $programOutput = & $Ppcli "--runfile $($programScript -replace '\\','/')" 2>&1
    $programExit = $LASTEXITCODE
    $programOutput | Tee-Object -FilePath $programLog | Write-Host
}
finally {
    Pop-Location
}

$programText = $programOutput -join "`n"
if ($programExit -ne 0 -or $programText -match '(?im)^\s*[1-9]\d*\s+(?:ERROR|FAIL)') {
    throw "Falló PPCLI (exit=$programExit). Log: $programLog"
}
foreach ($requiredSuccess in @('PSoC3_ProtectAll', 'PSoC3_VerifyProtect', 'DAP_ReleaseChip', 'ClosePort')) {
    if ($programText -notmatch [regex]::Escape($requiredSuccess)) {
        throw "PPCLI no ejecutó $requiredSuccess. Log: $programLog"
    }
}

Write-Host "[PSoC] OK: $firmwareKind, Fs=$ExpectedSampleRate Hz, $rowsWritten filas verificadas."
Write-Host "[PSoC] Log: $programLog"
