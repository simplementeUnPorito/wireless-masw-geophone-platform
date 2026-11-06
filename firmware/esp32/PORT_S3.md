# Port S3 — estado vigente

La migración terminó en una arquitectura exclusiva `masterS3 + slaveS3`. Los
proyectos retirados pueden consultarse en el tag `legacy-esp32-pre-s3`; no forman
parte del build ni del despliegue actual.

## Topología

- `masterS3` se comunica con los esclavos por ESP-NOW.
- Cada `slaveS3` se comunica por I2C con
  `src/firmware/psoc/AcondicionamientoAnalogico.cydsn`.
- El mismo PSoC se compila con `PSOC_HW_CLASS=GEO` (`0`) o `HAMMER` (`1`).
- Un `link_model` ausente o desconocido se acepta como I2C para mantener HELLO
  antiguos legibles; no habilita funciones retiradas.

## HAMMER

HAMMER no tiene etapas de calibración. `0xAC` (canal de vista, el mismo de GEO) selecciona `PCB086d20` (`0`) o
`DaVinci` (`1`); el rechazo se informa con ok=0 en el ACK. La PGA se
guarda por entrada en NVS del esclavo, con x1 como valor inicial. La conversión
ADC es single-ended con rangos `0–5`, `0–1.25`, `0–2.048` y `0–1.024 V`.

`0xAA` queda reservado al IDAC GEO firmado: `p1 = signo | etapa 0..3` y
`p2 = magnitud`. HAMMER lo rechaza.

## Pinout slaveS3

| Función | GPIO |
|---|---:|
| I2C PSoC SDA / SCL | 8 / 9 |
| UART TX hacia PSoC | 17 |
| SYNC hacia PSoC | 7 |
| Reset solicitado por PSoC | 16 |
| SD/OLED SCK, MOSI, MISO | 38, 39, 40 |
| SD CS | 41 |
| OLED CS, DC, RESET | 42, 10, 11 |
| Botones UP, DOWN, OK, BACK | 1, 2, 21, 47 |

## Entornos y verificación

```powershell
cd masterS3
pio run
pio run -t buildfs

cd ../slaveS3
pio run
```

`pio run` sin `-e` compila todos los entornos declarados. Las pruebas Python con
`--self-test` son offline; las demás requieren puerto serie o red y se ejecutan
solo en banco.
