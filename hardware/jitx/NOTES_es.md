# Port PSoC Creator -> JITX 4.2

Este proyecto modela la portadora física del TopDesign activo
`AcondicionamientoAnalogico` para JITX 4.2.2. No intenta convertir los bloques
analógicos internos del PSoC en integrados externos: esos bloques siguen dentro
del CY8C5888LTI-LP097 del `CY8CKIT-059`.

## Qué contiene

- Componentes y redes definidos únicamente en `tesis_carrier/spec.py`. El
  conteo vigente lo imprime el validador; no se duplica manualmente aquí.
- Footprints propios para ambos dev kits, OLED SPI, cuatro pulsadores,
  pasivos, conectores y potenciómetro.
- Los 52 taladros del CY8CKIT-059 y los 38 taladros del ESP32-DevKitC V4.
- El esquema y los pads usan únicamente nombres de pin reales: `P1_4`,
  `P1_5`, `VDD`, `VDDIO`, `GPIO25`, `GPIO27`, `D1`, `D3`, etc.
- Símbolos y footprints incluyen la referencia visual del USB en su posición
  real: entre `P2_0`/`VDD` en el PSoC y entre `V5`/`CLK` en el ESP32.
- Pinout bloqueado del fitter de PSoC Creator.
- Enlace PSoC/ESP actualizado: `GPIO26 -> P15_0` es la única UART y sólo va
  del ESP32 al PSoC; la salida del PSoC usa I²C maestro por
  `SDA=P2_1/GPIO21` y `SCL=P2_3/GPIO22`, según el Port Configuration report del
  fitter (`P2[1]=I2Cp(0)=SDA`, `P2[3]=I2Cp(1)=SCL`) y `PSOC_I2C_SDA/SCL` del
  `platformio.ini` del esclavo.
- No existe `SYNC_EXT`: el único sincronismo cableado es
  `GPIO27 -> P0_4 (SYNC_IN)`.
- El pulsador PSoC es el integrado del CY8CKIT-059 en `P2_2`; no se monta
  pulsador ni resistencia externos para él.
- OLED SSD1306 SPI: `GPIO18=SCK`, `GPIO23=MOSI`, `GPIO33=CS`, `GPIO16=DC` y
  `GPIO17=RESET`. Los botones locales usan GPIO34/35/36/39 con pull-ups THT
  externos de 10 kOhm a 3.3 V. Cada pulsador tiene cuatro pads y cuatro
  lengüetas visibles en silkscreen.
- La entrada del geófono es un terminal THT de tres posiciones ordenado como
  `GEO+ / GUARD / GEO-`; la guarda central está conectada a `VREF = 2.5 V`.
- La red `VREF` usa un símbolo de nodo local rotulado `VREF` en el esquema;
  no se dibuja como un cable largo entre todas las etapas analógicas.
- La serigrafía de placa encierra e identifica tres zonas funcionales:
  `GEOPHONE INPUT`, `SIGNAL CONDITIONING` y `LOW-PASS FILTER`. Estas divisiones
  son únicamente gráficas y no forman parte de los footprints.
- El conector `J6` es actualmente un header THT 1x02 de alimentación: une 5 V
  y GND con el PSoC, ESP32 y la entrada de 5 V del módulo microSD.
- Las dimensiones de placa y el placement se derivan de `BOARD_WIDTH`,
  `BOARD_HEIGHT` y `PLACEMENT` en `tesis_carrier/spec.py`.
- Especificación auditable en `tesis_carrier/spec.py` y validador independiente.

## Jerarquía del esquema

El `Hierarchical Diagram` contiene los bloques `psoc`, `esp32`,
`vref_regulator`, `rbias`, `signal_conditioning`, `low_pass_filter`,
`communication` y `ui`. Cada bloque tiene su propia hoja:

- `rbias`: conector del geófono y las dos resistencias de 50 kOhm; expone
  `GEO+`, `GEO-`, `VREF`, `IN+` e `IN-`.
- `signal_conditioning`: etapa analógica entre `SEo`, `VREF`, `BP_REF`,
  `SUM_REF`, `SUMo` y `PGAo`.
- `low_pass_filter`: etapa final entre `PGAo`, `VREF`, `LP_REF` y `LPo`.
- `vref_regulator`: implementación actualmente modelada de la referencia para
  las ramas IDAC; su topología está pendiente de decisión de hardware.
- `communication`: UART ESP32-TX/PSoC-RX, I²C SDA/SCL, sincronismo y microSD.
- `ui`: OLED SPI, cuatro botones locales y sus pull-ups.
- `psoc` y `esp32`: cada controlador aparece como bloque independiente, no
  dentro de una hoja raíz genérica.

Los límites son circuitos jerárquicos reales con puertos, no textos ni líneas
de separación agregados al footprint.

## Preparación

Desde PowerShell:

```powershell
cd hardware/jitx
.\setup_jitx.ps1
```

El script crea `.venv`, instala JITX 4.2.2 y regenera la configuración de VS
Code. La extensión de JITX ya está instalada en esta máquina.

## Validar y abrir

```powershell
.\.venv\Scripts\python.exe -m tesis_carrier.validate
.\.venv\Scripts\python.exe -m jitx find
.\run_jitx.ps1 -OpenBoard
```

`run_jitx.ps1` levanta automáticamente el runtime del proyecto. Si la licencia
local venció, se renueva con:

```powershell
.\.venv\Scripts\python.exe -m jitx auth refresh
```

También se puede abrir esta carpeta en VS Code, iniciar sesión en JITX y usar
la configuración `Run tesis_carrier.main.TesisCarrier` con F5.

## Fuentes de verdad

1. `src/firmware/psoc/AcondicionamientoAnalogico.cydsn/TopDesign/TopDesign.cysch`
2. `Generated_Source/PSoC5/cyfitter.h`
3. `src/firmware/psoc/AcondicionamientoAnalogico.cydsn/psoc_hw.[ch]`
4. `src/firmware/esp32/Nodo comunicación/slave/platformio.ini`

Los netlists KiCad anteriores contienen la UART bidireccional, `SYNC_EXT` y
el pulsador externo obsoletos; ya no son fuente de verdad para este JITX.

La licencia JITX local debe estar vigente para ejecutar el backend y abrir la
vista de placa. La validación estática, importación Python y descubrimiento del
diseño no dependen del backend.

## Decisiones conscientes

- El board es deliberadamente grande para la primera prueba y se puede compactar
  luego en Board View.
- El substrate usa el prototipo de dos capas de JITX 4.2. Para fabricar hay que
  reemplazarlo por el stackup/reglas del proveedor elegido.
- Los pasivos, zócalos, módulos y el header de alimentación `J6` son
  through-hole (THT).
- `J5` representa un módulo microSD compatible con 5 V. No conectar un socket
  de tarjeta 3.3 V crudo a la interfaz PSoC de 5 V.
- `A3` representa un módulo SSD1306 SPI con header THT en orden
  `GND,VCC,SCK,MOSI,CS,DC,RESET`. Antes de fabricar hay que confirmar que el
  módulo comprado use exactamente ese orden, porque no está estandarizado.
- `J6` es un header de entrada de 5 V dedicado a alimentación. No alimentar
  simultáneamente ese header y los USB propios del ESP32 o CY8CKIT-059
  sin agregar aislamiento de alimentación, porque podría haber backfeeding.
- Las referencias y valores son los del port KiCad; los MPN genéricos deben
  cerrarse antes de fabricación.
