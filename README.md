<p align="center"><img src="docs/img/banner.svg" width="100%" alt="Wireless MASW Geophone Platform"></p>

<p align="center"><br>
<img src="https://img.shields.io/badge/PSoC-5LP-1f6feb"> <img src="https://img.shields.io/badge/ESP32--S3-ESP--NOW-e7352c"> <img src="https://img.shields.io/badge/Python-PyQt6%20%7C%20FastAPI-3776ab"> <img src="https://img.shields.io/badge/MATLAB-Simulink-orange"> <img src="https://img.shields.io/badge/PCB-KiCad%20%7C%20JitX-314cb6"> <img src="https://img.shields.io/badge/IEEE-URUCON%202026-00629b"></p>

<p align="center"><a href="#english">English</a> · <a href="#español">Español</a></p>

---

## English

### Overview
Multichannel Analysis of Surface Waves (MASW) infers ground shear-wave velocity profiles from the dispersion of Rayleigh waves recorded by an array of geophones. Commercial seismographs for this work are expensive and require cables. This research project develops a **distributed, wireless alternative**: each geophone has its own acquisition node, the nodes synchronize and send data to a master unit over ESP-NOW, and Python tools handle field review and processing.

Each node uses a **Digitally Assisted Analog Front-End (DA-AFE)** on a PSoC 5LP. Its analog multiplexer, delta-sigma ADC, digital filter block and voltage DACs form a feedback system that recenters every analog stage before acquisition. The signal path remains unchanged during acquisition.

This work is my Electronics Engineering thesis at Universidad Católica "Nuestra Señora de la Asunción" (Paraguay). Advisor: Enrique A. Vargas Cabral, PhD.


<p align="center"><img src="docs/img/field-records-waterfall.png" width="760" alt="Seismic field records acquired with the platform: hammer shot recorded at offsets from 10 m to 50 m"><br><sub>Seismic field records acquired with the platform: hammer shot recorded at offsets from 10 m to 50 m</sub></p>

### Highlights
- **Peer-reviewed paper accepted at IEEE URUCON 2026** (Montevideo, Nov 2026): *Digitally Assisted Analog Front-End for Geophone Instrumentation.*
- **Residual DC offset at the ADC input cut from 2.9–45.8 % to 0.4–3.9 % of full scale.** Validated on two independently assembled boards and eight gain configurations, with one controller configuration for all of them. A one-sided sign test rejected "no reduction" in 10/10 paired restarts for every configuration (p ≤ 10⁻³, survives Bonferroni).
- **Foreground calibration of a 4-stage chain (PGA → band-pass → summing → low-pass).** Each stage has its own VDAC, uses a PI law with deadband and anti-windup, and the PSoC's digital filter is reused as a 128-tap FIR DC estimator. Codes are stored per gain in EEPROM with CRC.
- **Distributed wireless architecture.** ESP32-S3 slave nodes talk to a master/gateway over ESP-NOW. The gateway offers a web UI and USB. A dedicated SYNC line starts capture on every node.
- **Field-tested** with hammer-source surveys (records above: offsets 10–50 m). Results presented orally at the XI Encuentro de Investigadores del Paraguay 2026.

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

### Field and bench photos
<table><tr>
<td align="center" width="33%"><img src="docs/img/photos/01-night-field-survey.jpg" width="280" alt="Night field survey with acquisition equipment"><br><sub>Night field survey with acquisition equipment</sub></td><td align="center" width="33%"><img src="docs/img/photos/02-geophone-sensor.jpg" width="280" alt="Geophone sensor with BNC cable"><br><sub>Geophone sensor with BNC cable</sub></td><td align="center" width="33%"><img src="docs/img/photos/03-geophone-wire-solder.jpg" width="280" alt="Geophone case with soldered signal wires"><br><sub>Geophone case with soldered signal wires</sub></td>
</tr><tr>
<td align="center" width="50%"><img src="docs/img/photos/04-scope-impulse.jpg" width="360" alt="Oscilloscope showing damped impulse response"><br><sub>Oscilloscope showing damped impulse response</sub></td><td align="center" width="50%"><img src="docs/img/photos/08-lab-bench.jpg" width="360" alt="Lab bench with acquisition boards and test equipment"><br><sub>Lab bench with acquisition boards and test equipment</sub></td>
</tr></table>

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

Es mi tesis de Ingeniería Electrónica en la Universidad Católica "Nuestra Señora de la Asunción" (Paraguay). Tutor: Enrique A. Vargas Cabral, PhD.

### Logros
- **Artículo aceptado con revisión por pares en IEEE URUCON 2026** (Montevideo, nov. 2026).
- **Offset DC residual reducido de 2,9–45,8 % a 0,4–3,9 % del rango del ADC.** Validado en dos placas y ocho configuraciones de ganancia, con una única configuración del controlador.
- **Calibración en primer plano de 4 etapas** (PGA → pasabanda → sumador → pasabajos). Cada etapa tiene su VDAC y usa una ley PI con banda muerta y anti-windup. El filtro digital se reutiliza como estimador DC FIR de 128 taps. Los códigos se guardan por ganancia en EEPROM con CRC.
- **Arquitectura inalámbrica distribuida.** Nodos esclavos ESP32-S3 se comunican por ESP-NOW con un maestro con UI web y USB. Una línea SYNC dedicada inicia la captura en todos los nodos.
- **Probado en campo** con fuente de martillo (registros de 10 a 50 m). Presentado oralmente en el XI Encuentro de Investigadores del Paraguay 2026.

### Estructura
Firmware PSoC y ESP32-S3, software Python, modelos Python/MATLAB y diseño de PCB en KiCad/JitX. Cada carpeta tiene su README con instrucciones de compilación y ejecución.

### Fotos de campo y laboratorio
<table><tr>
<td align="center" width="33%"><img src="docs/img/photos/01-night-field-survey.jpg" width="280" alt="Night field survey with acquisition equipment"><br><sub>Night field survey with acquisition equipment</sub></td><td align="center" width="33%"><img src="docs/img/photos/02-geophone-sensor.jpg" width="280" alt="Geophone sensor with BNC cable"><br><sub>Geophone sensor with BNC cable</sub></td><td align="center" width="33%"><img src="docs/img/photos/03-geophone-wire-solder.jpg" width="280" alt="Geophone case with soldered signal wires"><br><sub>Geophone case with soldered signal wires</sub></td>
</tr><tr>
<td align="center" width="50%"><img src="docs/img/photos/04-scope-impulse.jpg" width="360" alt="Oscilloscope showing damped impulse response"><br><sub>Oscilloscope showing damped impulse response</sub></td><td align="center" width="50%"><img src="docs/img/photos/08-lab-bench.jpg" width="360" alt="Lab bench with acquisition boards and test equipment"><br><sub>Lab bench with acquisition boards and test equipment</sub></td>
</tr></table>

### Autor
**Elías David Álvarez Martínez**, Investigador Júnior, FCT – Universidad Católica "Nuestra Señora de la Asunción", Paraguay · elias.alvarez@uc.edu.py

### Licencia
El código de este repositorio se distribuye bajo la licencia MIT; consulte [LICENSE](LICENSE).

---
<sub>Code released under the MIT License. © 2026 Elías David Álvarez Martínez.</sub>
