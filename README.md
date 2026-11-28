<p align="center"><img src="docs/img/banner.svg" width="100%" alt="Wireless MASW Geophone Platform"></p>

<p align="center"><img src="https://img.shields.io/badge/Year-2025--2026-555"> <img src="https://img.shields.io/badge/PSoC-5LP-1f6feb"> <img src="https://img.shields.io/badge/ESP32--S3-ESP--NOW-e7352c"> <img src="https://img.shields.io/badge/Python-PyQt6%20%7C%20FastAPI-3776ab"> <img src="https://img.shields.io/badge/MATLAB-Simulink-orange"> <img src="https://img.shields.io/badge/PCB-KiCad%20%7C%20JitX-314cb6"> <img src="https://img.shields.io/badge/IEEE-URUCON%202026-00629b"></p>

<p align="center"><a href="#english">English</a> · <a href="#español">Español</a></p>

---

## English

### Overview
Multichannel Analysis of Surface Waves (MASW) infers ground shear-wave velocity profiles from the dispersion of Rayleigh waves recorded by an array of geophones. Commercial seismographs for this work are expensive and require cables. This research project develops a **distributed, wireless alternative**: each geophone has its own acquisition node, the nodes synchronize and send data to a master unit over ESP-NOW, and Python tools handle field review and processing.

Each node uses a **Digitally Assisted Analog Front-End (DA-AFE)** on a PSoC 5LP. Its analog multiplexer, delta-sigma ADC, digital filter block and voltage DACs form a feedback system that recenters every analog stage before acquisition. The signal path remains unchanged during acquisition.

This work is my Electronics Engineering thesis at Universidad Católica "Nuestra Señora de la Asunción" (Paraguay). Advisors: Eng. Enrique A. Vargas Cabral, PhD, and Eng. Vicente A. González, PhD.


<p align="center"><img src="docs/img/field-records-waterfall.png" width="760" alt="Seismic field records acquired with the platform: hammer shot recorded at offsets from 10 m to 50 m"><br><sub>Seismic field records acquired with the platform: hammer shot recorded at offsets from 10 m to 50 m</sub></p>

### Highlights
- **IEEE URUCON 2026** (Montevideo, Nov 2026). Elías Álvarez presented the peer-reviewed paper *Digitally Assisted Analog Front-End for Geophone Instrumentation* as a poster. [Official program](https://urucon.uy/documents/ieee-urucon-2026-detailed-program.pdf#page=15).
- **Residual DC offset at the ADC input cut from 2.9–45.8 % to 0.4–3.9 % of full scale.** Validated on two independently assembled boards and eight gain configurations, with one controller configuration for all of them. A one-sided sign test rejected "no reduction" in 10/10 paired restarts for every configuration (p ≤ 10⁻³, survives Bonferroni).
- **Foreground calibration of a 4-stage chain (PGA → band-pass → summing → low-pass).** Each stage has its own VDAC, uses a PI law with deadband and anti-windup, and the PSoC's digital filter is reused as a 128-tap FIR DC estimator. Codes are stored per gain in EEPROM with CRC.
- **Distributed wireless architecture.** ESP32-S3 slave nodes talk to a master/gateway over ESP-NOW. The gateway offers a web UI and USB. A dedicated SYNC line starts capture on every node.
- **Field-tested** with hammer-source surveys (records above: offsets 10–50 m). Elías Álvarez presented the field results at the XI Encuentro de Investigadores del Paraguay 2026. [Oral presentation schedule, entry 226](https://www.encuentrodeinvestigadores.org.py/cronograma/Fisico_Matematicas_Ingenierias_Orales_2026.pdf#page=1).

### System architecture
<p align="center"><img src="docs/img/system-architecture.png" width="720" alt="System architecture: SM-24 geophone, PSoC 5LP analog front end, ADC, digital filter, DMA, autocalibration controller, ESP32 slave and master"></p>

```mermaid
flowchart LR
    G[SM-24 geophone] --> AFE[PSoC 5LP analog front end<br/>PGA → BP → SUM → LP]
    AFE --> ADC[18-bit ΔΣ ADC] --> DFB[Digital filter block<br/>FIR] --> DMA[DMA / SRAM buffers]
    DMA -- I²C --> S[ESP32-S3 slave node]
    S -- UART commands / SYNC --> AFE
    S -- ESP-NOW --> M[ESP32-S3 master<br/>web UI · USB]
    M --> PY[Python tools<br/>field review · MASW dispersion]
```

### Digitally assisted analog front-end
| Analog chain and calibration resources inside the PSoC 5LP | Foreground calibration workflow |
|---|---|
| <img src="docs/img/psoc-analog-front-end.png" alt="PSoC analog front end schematic with VDACs, multiplexer and ADC"> | <img src="docs/img/foreground-calibration.png" alt="Foreground calibration flow chart"> |

<p align="center"><img src="docs/img/autocalibration-trajectories.png" width="900" alt="(a) Stage outputs converging during calibration, (b) normalized geophone signal, (c) multichannel field record"><br>
<sub>(a) Stage outputs converging during foreground calibration · (b) normalized geophone response · (c) multichannel field record.</sub></p>

### Technology stack
| Layer | Technologies |
|---|---|
| Sensor | SM-24 moving-coil geophones, impact (hammer) source |
| Analog / mixed-signal | PSoC 5LP: PGA, op-amp filters, 4× VDAC, analog mux, 18-bit ΔΣ ADC, digital filter block, DMA, EEPROM |
| Wireless nodes | ESP32-S3 (PlatformIO / Arduino-ESP32), ESP-NOW, I²C, UART, SD logging, web UI |
| Software | Python (PyQt6 field GUI, FastAPI field server, MASW processing), MATLAB/Simulink (stage models, symbolic DC analysis, controller simulation) |
| Hardware design | KiCad and JitX (programmatic PCB design) |
| Research | Wi-Fi Fine Timing Measurement (FTM) for node time sync and array geometry |

### PCB
The node is split into four boards designed in EasyEDA Pro, so the analog front-end, the radio and the power stage can be revised independently. Source project: [`hardware/easyeda/geophone-iot.epro2`](hardware/easyeda/geophone-iot.epro2).

<p align="center"><img src="hardware/pcb/renders/panel-all-boards.png" width="520" alt="Panel with the four node boards"><br><sub>The four boards of one acquisition node.</sub></p>

<table><tr>
<td align="center" width="25%"><a href="hardware/pcb/renders/psoc-acquisition-board.png"><img src="hardware/pcb/renders/psoc-acquisition-board.png" width="260" alt="PSoC 5LP acquisition and analog front-end"></a><br><sub>PSoC 5LP acquisition and analog front-end</sub></td><td align="center" width="25%"><a href="hardware/pcb/renders/esp32s3-node-board.png"><img src="hardware/pcb/renders/esp32s3-node-board.png" width="260" alt="ESP32-S3 radio node"></a><br><sub>ESP32-S3 radio node</sub></td><td align="center" width="25%"><a href="hardware/pcb/renders/power-board.png"><img src="hardware/pcb/renders/power-board.png" width="260" alt="Isolated power (TRACO DC-DC)"></a><br><sub>Isolated power (TRACO DC-DC)</sub></td><td align="center" width="25%"><a href="hardware/pcb/renders/ui-board.png"><img src="hardware/pcb/renders/ui-board.png" width="260" alt="Operator interface: OLED and buttons"></a><br><sub>Operator interface: OLED and buttons</sub></td>
</tr></table>

Schematics: [PSoC / analog chain](hardware/pcb/renders/schematic-psoc-analog.png) · [ESP32-S3](hardware/pcb/renders/schematic-esp32s3.png) · [power](hardware/pcb/renders/schematic-power.png)

**As fabricated (October 2026).** The four boards were panelized and ordered as one four-layer, 1.6 mm panel of 129 x 155 mm. The view below is rendered from the fabrication Gerber files, so it shows copper, pads, vias and silkscreen exactly as manufactured: interface board (top left), isolated power board (top right), PSoC 5LP acquisition board (bottom left) and ESP32-S3 radio board (bottom right). Gerber and drill files: [`hardware/gerber/node-panel-4layer-gerber.zip`](hardware/gerber/node-panel-4layer-gerber.zip).

<p align="center"><img src="hardware/pcb/renders/fabricated-panel-top.png" width="620" alt="Fabricated four-layer panel, top side rendered from the Gerbers"><br><sub>Fabricated four-layer panel, top side (rendered from the fabrication Gerbers).</sub></p>

### Field and bench photos
<!-- Photos to be selected by the author. -->
_Coming soon._

### Publications
1. **E. D. Álvarez, V. A. González, E. A. Vargas Cabral**, "Digitally Assisted Analog Front-End for Geophone Instrumentation," *IEEE URUCON 2026*, Montevideo, Uruguay, Nov. 16–18, 2026. Accepted; link will be added once published.
2. **E. D. Álvarez, E. A. Vargas Cabral, V. A. González**, "Desarrollo y evaluación experimental de una plataforma electrónica distribuida para adquisición sísmica orientada al análisis MASW," *XI Encuentro de Investigadores del Paraguay*, Asunción, 2026. Peer-reviewed abstract, oral presentation #226.

### Repository layout
```
firmware/psoc/        PSoC 5LP acquisition + digitally assisted AFE (PSoC Creator project, tests, pinout docs)
firmware/esp32/       ESP32-S3 master (gateway, web UI, USB) and slave (acquisition node): PlatformIO
software/python/      Geophone Scope GUI (PyQt6), FastAPI field server, data sink, bench tools
models/python/        compensator design, PI calibration model, MASW benchmarks and dispersion imaging
models/matlab/        Simulink / analytical models of the analog chain, SM-24 geophone and controllers
hardware/gerber/      Gerber files of the fabricated panel
hardware/kicad/       schematic, board, symbols and footprints
hardware/jitx/        programmatic carrier-board design
docs/img/             figures used in this README
```
Each folder has its own README with build and run instructions and the interfaces it exposes (UART commands, I²C framing, SYNC line, ESP-NOW messages).

### Author
**Elías David Álvarez Martínez**, Junior Researcher, Facultad de Ciencias y Tecnología, Universidad Católica "Nuestra Señora de la Asunción", Paraguay · elias.alvarez@uc.edu.py

### License
The code in this repository is released under the MIT License; see [LICENSE](LICENSE).

---

## Español

### Resumen
El Análisis Multicanal de Ondas Superficiales (MASW) estima el perfil de velocidad de ondas de corte del suelo a partir de la dispersión de ondas Rayleigh registradas por un arreglo de geófonos. Los sismógrafos comerciales para este trabajo son costosos y requieren cables. Este proyecto de investigación desarrolla una **alternativa distribuida e inalámbrica**: cada geófono tiene su propio nodo de adquisición, los nodos se sincronizan y envían datos por ESP-NOW a una unidad maestra, y las herramientas en Python permiten revisar y procesar los datos de campo.

Cada nodo usa un **Frente Analógico Asistido Digitalmente (DA-AFE)** sobre PSoC 5LP. El multiplexor analógico, el ADC delta-sigma, el bloque de filtro digital y los VDAC forman un sistema de realimentación que recentra cada etapa analógica antes de la adquisición. Durante la adquisición, la ruta de señal permanece sin cambios.

Este trabajo corresponde a mi tesis de Ingeniería Electrónica en la Universidad Católica "Nuestra Señora de la Asunción" (Paraguay). Directores: Ing. Enrique A. Vargas Cabral, PhD, e Ing. Vicente A. González, PhD.

<p align="center"><img src="docs/img/field-records-waterfall.png" width="760" alt="Registros sísmicos de campo adquiridos con la plataforma: golpe de martillo registrado a distancias de 10 m a 50 m"><br><sub>Registros sísmicos de campo adquiridos con la plataforma: golpe de martillo registrado a distancias de 10 m a 50 m</sub></p>

### Logros
- **IEEE URUCON 2026** (Montevideo, nov. 2026). Elías Álvarez presentó como póster el artículo arbitrado *Digitally Assisted Analog Front-End for Geophone Instrumentation*. [Programa oficial](https://urucon.uy/documents/ieee-urucon-2026-detailed-program.pdf#page=15).
- **Offset DC residual en la entrada del ADC reducido de 2,9 a 45,8 % a 0,4 a 3,9 % de la escala completa.** Se validó en dos placas ensambladas de manera independiente y ocho configuraciones de ganancia, con una sola configuración del controlador para todas ellas. Una prueba de signos unilateral rechazó la hipótesis de "ninguna reducción" en 10/10 reinicios pareados para cada configuración (p ≤ 10⁻³, mantiene significancia con Bonferroni).
- **Calibración en primer plano de una cadena de 4 etapas (PGA → pasabanda → sumador → pasabajos).** Cada etapa cuenta con su propio VDAC, emplea una ley PI con banda muerta y anti-windup, y reutiliza el filtro digital del PSoC como estimador de DC FIR de 128 coeficientes. Los códigos se almacenan por ganancia en EEPROM con CRC.
- **Arquitectura inalámbrica distribuida.** Nodos esclavos ESP32-S3 se comunican por ESP-NOW con un maestro con UI web y USB. Una línea SYNC dedicada inicia la captura en todos los nodos.
- **Probado en campo** mediante campañas con fuente de martillo (registros anteriores: distancias de 10 a 50 m). Elías Álvarez presentó los resultados en el XI Encuentro de Investigadores del Paraguay 2026. [Cronograma de presentaciones orales, trabajo 226](https://www.encuentrodeinvestigadores.org.py/cronograma/Fisico_Matematicas_Ingenierias_Orales_2026.pdf#page=1).

### Arquitectura del sistema
<p align="center"><img src="docs/img/system-architecture.png" width="720" alt="Arquitectura del sistema: geófono SM-24, frente analógico PSoC 5LP, ADC, filtro digital, DMA, controlador de autocalibración, ESP32 esclavo y maestro"></p>

```mermaid
flowchart LR
    G[Geófono SM-24] --> AFE[Frente analógico PSoC 5LP<br/>PGA → BP → SUM → LP]
    AFE --> ADC[ADC ΔΣ de 18 bits] --> DFB[Bloque de filtro digital<br/>FIR] --> DMA[Búferes DMA / SRAM]
    DMA -- I²C --> S[Nodo esclavo ESP32-S3]
    S -- Comandos UART / SYNC --> AFE
    S -- ESP-NOW --> M[Maestro ESP32-S3<br/>UI web · USB]
    M --> PY[Herramientas Python<br/>revisión de campo · dispersión MASW]
```

### Frente analógico asistido digitalmente
| Cadena analógica y recursos de calibración dentro del PSoC 5LP | Flujo de calibración en primer plano |
|---|---|
| <img src="docs/img/psoc-analog-front-end.png" alt="Esquema del frente analógico PSoC con VDAC, multiplexor y ADC"> | <img src="docs/img/foreground-calibration.png" alt="Diagrama de flujo de la calibración en primer plano"> |

<p align="center"><img src="docs/img/autocalibration-trajectories.png" width="900" alt="(a) Salidas de las etapas convergiendo durante la calibración, (b) señal normalizada del geófono, (c) registro de campo multicanal"><br>
<sub>(a) Salidas de las etapas convergiendo durante la calibración en primer plano · (b) respuesta normalizada del geófono · (c) registro de campo multicanal.</sub></p>

### Tecnologías
| Capa | Tecnologías |
|---|---|
| Sensor | Geófonos de bobina móvil SM-24, fuente de impacto (martillo) |
| Analógica / señal mixta | PSoC 5LP: PGA, filtros con amplificadores operacionales, 4× VDAC, multiplexor analógico, ADC ΔΣ de 18 bits, bloque de filtro digital, DMA, EEPROM |
| Nodos inalámbricos | ESP32-S3 (PlatformIO / Arduino-ESP32), ESP-NOW, I²C, UART, registro en SD, UI web |
| Software | Python (GUI de campo PyQt6, servidor de campo FastAPI, procesamiento MASW), MATLAB/Simulink (modelos de etapas, análisis simbólico de DC, simulación del controlador) |
| Diseño de hardware | KiCad y JitX (diseño programático de PCB) |
| Investigación | Wi-Fi Fine Timing Measurement (FTM) para sincronización temporal de nodos y geometría del arreglo |

### PCB
El nodo se divide en cuatro placas diseñadas en EasyEDA Pro, de modo que el frente analógico, la radio y la etapa de potencia puedan revisarse por separado. Proyecto fuente: [`hardware/easyeda/geophone-iot.epro2`](hardware/easyeda/geophone-iot.epro2).

<p align="center"><img src="hardware/pcb/renders/panel-all-boards.png" width="520" alt="Panel con las cuatro placas del nodo"><br><sub>Las cuatro placas de un nodo de adquisición.</sub></p>

<table><tr>
<td align="center" width="25%"><a href="hardware/pcb/renders/psoc-acquisition-board.png"><img src="hardware/pcb/renders/psoc-acquisition-board.png" width="260" alt="Adquisición PSoC 5LP y frente analógico"></a><br><sub>Adquisición PSoC 5LP y frente analógico</sub></td><td align="center" width="25%"><a href="hardware/pcb/renders/esp32s3-node-board.png"><img src="hardware/pcb/renders/esp32s3-node-board.png" width="260" alt="Nodo de radio ESP32-S3"></a><br><sub>Nodo de radio ESP32-S3</sub></td><td align="center" width="25%"><a href="hardware/pcb/renders/power-board.png"><img src="hardware/pcb/renders/power-board.png" width="260" alt="Alimentación aislada (TRACO DC-DC)"></a><br><sub>Alimentación aislada (TRACO DC-DC)</sub></td><td align="center" width="25%"><a href="hardware/pcb/renders/ui-board.png"><img src="hardware/pcb/renders/ui-board.png" width="260" alt="Interfaz de operación: OLED y botones"></a><br><sub>Interfaz de operación: OLED y botones</sub></td>
</tr></table>

Esquemáticos: [PSoC / cadena analógica](hardware/pcb/renders/schematic-psoc-analog.png) · [ESP32-S3](hardware/pcb/renders/schematic-esp32s3.png) · [alimentación](hardware/pcb/renders/schematic-power.png)

**Versión fabricada (octubre de 2026).** Las cuatro placas se panelizaron y se encargaron como un solo panel de cuatro capas, 1,6 mm de espesor y 129 x 155 mm. La vista siguiente se generó a partir de los archivos Gerber de fabricación, por lo que muestra el cobre, los pads, las vías y la serigrafía tal como se fabricaron: placa de interfaz (arriba a la izquierda), placa de alimentación aislada (arriba a la derecha), placa de adquisición PSoC 5LP (abajo a la izquierda) y placa de radio ESP32-S3 (abajo a la derecha). Archivos Gerber y de taladrado: [`hardware/gerber/node-panel-4layer-gerber.zip`](hardware/gerber/node-panel-4layer-gerber.zip).

<p align="center"><img src="hardware/pcb/renders/fabricated-panel-top.png" width="620" alt="Panel fabricado de cuatro capas, cara superior generada desde los Gerber"><br><sub>Panel fabricado de cuatro capas, cara superior (generada desde los Gerber de fabricación).</sub></p>

### Fotos de campo y laboratorio
<!-- Fotos a elegir por el autor. -->
_Próximamente._

### Publicaciones
1. **E. D. Álvarez, V. A. González, E. A. Vargas Cabral**, "Digitally Assisted Analog Front-End for Geophone Instrumentation," *IEEE URUCON 2026*, Montevideo, Uruguay, Nov. 16 al 18, 2026. Aceptado; el enlace se agregará una vez publicado.
2. **E. D. Álvarez, E. A. Vargas Cabral, V. A. González**, "Desarrollo y evaluación experimental de una plataforma electrónica distribuida para adquisición sísmica orientada al análisis MASW," *XI Encuentro de Investigadores del Paraguay*, Asunción, 2026. Resumen con revisión por pares, presentación oral #226.

### Estructura del repositorio
```
firmware/psoc/        adquisición PSoC 5LP + AFE asistido digitalmente (proyecto PSoC Creator, pruebas, documentación de pines)
firmware/esp32/       maestro ESP32-S3 (gateway, UI web, USB) y esclavo (nodo de adquisición): PlatformIO
software/python/      GUI Geophone Scope (PyQt6), servidor de campo FastAPI, receptor de datos, herramientas de banco
models/python/        diseño del compensador, modelo de calibración PI, benchmarks MASW e imágenes de dispersión
models/matlab/        modelos Simulink / analíticos de la cadena analógica, el geófono SM-24 y los controladores
hardware/gerber/      archivos Gerber del panel fabricado
hardware/kicad/       esquemático, placa, símbolos y huellas
hardware/jitx/        diseño programático de la placa portadora
docs/img/             figuras utilizadas en este README
```
Cada carpeta cuenta con su propio README, con instrucciones de compilación y ejecución y las interfaces que expone (comandos UART, tramas I²C, línea SYNC, mensajes ESP-NOW).

### Autor
**Elías David Álvarez Martínez**, Investigador Júnior, Facultad de Ciencias y Tecnología, Universidad Católica "Nuestra Señora de la Asunción", Paraguay · elias.alvarez@uc.edu.py

### Licencia
El código de este repositorio se distribuye bajo la licencia MIT; consulte [LICENSE](LICENSE).

---
<sub>Code released under the MIT License. © 2026 Elías David Álvarez Martínez.</sub>
