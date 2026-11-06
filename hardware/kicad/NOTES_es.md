# PCB intermedia con kits de desarrollo

Este proyecto usa los módulos completos `CY8CKIT-059` y
`ESP32-DevKitC V4 (38 pines)` como componentes enchufables de una placa
portadora de una cara.

> **Estado al 2 de septiembre de 2026 — no fabricar desde aquí.**
> `Tesis.kicad_sch`, `Tesis_complete.kicad_sch` y `Tesis.kicad_pcb` son el
> primer traspaso manual del TopDesign, de la revisión anterior. **No están
> cableados**: los símbolos están colocados y las etiquetas de red flotan
> sueltas, pero los archivos tienen cero `wire`, así que no definen ninguna
> conexión. `Tesis.kicad_pcb` está vacío (cero footprints).
>
> El diseño de portadora que avanzó es el de JitX, en
> `PCBs/JitX/designs/tesis_carrier.main.TesisCarrier/`, cuyo netlist coincide
> pin a pin con `cyfitter.h` del build vigente. Tampoco está fabricado: la
> placa que existe hoy sigue la topología del TopDesign.

## Bibliotecas locales

- `Tesis_DevKits.kicad_sym`: símbolos del PSoC 5LP y del ESP32.
- `Tesis_DevKits.pretty`: huellas para zócalos hembra THT.
- `sym-lib-table` y `fp-lib-table`: registro local de ambas bibliotecas.
- `generate_devkit_symbols.ps1`: regenera los símbolos.
- `generate_devkit_footprints.ps1`: regenera las huellas.
- `generate_complete_schematic.ps1`: genera el traspaso preliminar completo
  del TopDesign en `Tesis_complete.kicad_sch`, sin sobrescribir el esquema
  base que puede estar abierto en KiCad.

Los números de pin conservan el encabezado físico, por ejemplo `J1.9` y
`J2.11`. De esta forma el netlist no pierde la correspondencia entre el
esquema y el pin que se debe cablear en la placa real.

## Enlace PSoC–ESP32

Actualizado contra `cyfitter.h`. La tabla anterior de este README estaba
desactualizada en `Tx`, `Rx` y `SYNC_IN`.

| Señal | CY8CKIT-059 | ESP32-DevKitC |
|---|---|---|
| UART ESP → PSoC | `Rx = P15[0]` | `GPIO26` |
| Inicio de captura | `SYNC_IN = P0[4]` | `GPIO27` |
| Subida PSoC → ESP (I2C) | `SDA = P2[1]`, `SCL = P2[3]` | `GPIO21`, `GPIO22` |
| Sync externa opcional | — | `GPIO32` |
| Referencia común | `GND` | `GND` |

Ya no hay pin `Tx` en el PSoC: la subida de datos pasó a I2C y la UART quedó
sólo como RX. `R1 = 4.7 kΩ` es hoy el pull-up de SDA a `3.3 V`; en la
portadora JitX se le suma `R17 = 4.7 kΩ` para SCL. No se unen las líneas de
`5 V` de los kits: cada uno puede alimentarse por su propio USB, pero ambos
deben compartir GND.

## Qué quedó desactualizado en el esquemático

Se corrigieron los valores que se podían corregir sin inventar conectividad:

| Referencia | Antes | Ahora | Motivo |
|---|---|---|---|
| `R7` | 47 k | **6.8 k** | error de transferencia: el sumador lleva 6.8 k de `BPo` al trimmer. El 47 k es `R5`, la realimentación del pasabanda |
| `D1` | LED_GREEN | NO POBLAR | el LED se eliminó del TopDesign; su pin, P1[2], es hoy la entrada `INp` del geófono |
| `R16` | 390 | NO POBLAR | ídem |
| `SW1` | USER_BUTTON | NO POBLAR | en la portadora los cuatro pulsadores cuelgan del ESP32 |

Sigue faltando, y no se agregó porque requiere redibujar el esquemático:

- `C17` (150 pF), en paralelo con `R5` y `C2` entre `BPm` y `BPo`.
- `R17` (4.7 k), el pull-up de SCL; aquí sólo está `R1` (SDA).
- Todo el cableado.

Si además se quiere reflejar la portadora JitX: el regulador `U1`
(AMS1117-ADJ) con `R22`, `R23`, `C18`, `C19`, las cuatro ramas de referencia
pasando de 15 k hacia `Vref` a 30 k hacia `VREF_2V048`, y la interfaz de
usuario (`SW2`..`SW5`, `R18`..`R21`, OLED `A3`).

## Si hace falta revivirlo

Conviene regenerarlo desde
`PCBs/JitX/designs/tesis_carrier.main.TesisCarrier/cache/netlist.json` en vez
de dibujarlo de nuevo a mano. No corregir estos archivos a ojo: el pinout que
documentan es el de la revisión vieja. Ver
`src/firmware/psoc/TOPDESIGN_TO_KICAD.md`.
