# slaveS3: nodo GEO/HAMMER ESP32-S3

Firmware único de esclavo. Se comunica con `masterS3` por ESP-NOW y con
`AcondicionamientoAnalogico.cydsn` por I2C. El PSoC informa en boot
`PSOC_HW_CLASS=0` para GEO o `PSOC_HW_CLASS=1` para HAMMER.

## Comportamiento por clase

GEO conserva el comportamiento de adquisición, control y calibración existente.

HAMMER:

- no ejecuta calibración ni publica etapas de calibración;
- selecciona entrada con `0xAC` (canal de vista, igual que en GEO): `0 = PCB086d20`, `1 = DaVinci`;
- al confirmar la entrada reenvía `0xA6` con la ganancia guardada para ella;
- guarda en NVS una ganancia PGA independiente para cada entrada;
- usa x1 la primera vez que una entrada no tiene valor guardado;
- usa ADC single-ended con rangos `0–5`, `0–1.25`, `0–2.048` y `0–1.024 V`;
- rechaza `0xAA`, reservado al IDAC GEO firmado por etapa.

El protocolo PSoC permanece unificado; no hay un firmware PSoC HAMMER separado.

## Compilación

```powershell
pio run
```

Esto compila todos los entornos de `platformio.ini`: nodos 1–4, simulador y
respaldo IDF 4.4.

## Pruebas offline

```powershell
python test_autotest_format.py
python usb_regression_test.py --self-test
python sd_max_regression_test.py --self-test
python adc_decim_transitions_test.py --self-test
python psoc_reset_recovery_test.py --self-test
```

Las ejecuciones sin `--self-test` abren un puerto serie y requieren hardware.

## Build status / Estado de compilacion

Build status (verified 2026-11-06 with PlatformIO, env `slaveS3`, board esp32-s3-devkitc-1, pioarduino platform 55.03.312 / Arduino 3.3.12 / ESP-IDF 5.5.5): compiles (default environment build, in a temporary copy).

Estado de compilacion (verificado 2026-11-06 con PlatformIO, entorno `slaveS3`, placa esp32-s3-devkitc-1, plataforma pioarduino 55.03.312 / Arduino 3.3.12 / ESP-IDF 5.5.5): compila (compilacion del entorno por defecto, en una copia temporal).
