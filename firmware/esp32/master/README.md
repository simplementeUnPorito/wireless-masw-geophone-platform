# masterS3: gateway ESP32-S3

Maestro único soportado para los nodos `slaveS3`. Coordina ESP-NOW, expone la
interfaz web desde LittleFS y transporta paquetes binarios por USB hacia MATLAB.

## Modelo de nodos

El HELLO informa `hw_class`: `0 = GEO`, `1 = HAMMER`. El enlace operativo es
I2C; valores `link_model` antiguos o desconocidos se normalizan a I2C sin activar
compatibilidad retirada.

- GEO mantiene calibración, lazo PI, PGAout e IDAC manual firmado por etapa.
- HAMMER no calibra y rechaza `0xAA`.
- `0xAC` (canal de vista) elige en HAMMER la entrada: `0 = PCB086d20`,
  `1 = DaVinci` (`0xFF` = mantener); en GEO sigue siendo la etapa del AMux. Es
  el mismo selector de la web, con opciones según `hwClass`.
- La web muestra para HAMMER rangos ADC single-ended `0–5`, `0–1.25`, `0–2.048`
  y `0–1.024 V`.

`0xAA` requiere el paquete dirigido de siete bytes, con `p1 = signo | etapa` y
`p2 = magnitud`, y solo se reenvía a nodos GEO.

## Compilación

```powershell
pio run
pio run -t buildfs
```

Los entornos declarados cubren Arduino/IDF actual, variantes de log y respaldo
IDF 4.4. Los logs de banco usan `Serial1`; `Serial` queda para el transporte
binario.

## Pruebas offline

```powershell
python ack_contract_test.py
python start_flow_regression_test.py --self-test
python ws_fault_test.py --self-test
node --check data/js/app.js
```

Los scripts que abren COM o WebSocket necesitan el banco y no son pruebas
offline.

## Build status / Estado de compilacion

Build status (verified 2026-11-06 with PlatformIO, env `masterS3`, board esp32-s3-devkitc-1, pioarduino platform 55.03.312 / Arduino 3.3.12 / ESP-IDF 5.5.5): compiles (default environment build, in a temporary copy).

Estado de compilacion (verificado 2026-11-06 con PlatformIO, entorno `masterS3`, placa esp32-s3-devkitc-1, plataforma pioarduino 55.03.312 / Arduino 3.3.12 / ESP-IDF 5.5.5): compila (compilacion del entorno por defecto, en una copia temporal).
