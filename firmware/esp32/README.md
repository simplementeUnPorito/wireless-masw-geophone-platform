# ESP32-S3 communication nodes / Nodos de comunicación ESP32-S3

## English
PlatformIO projects (Arduino framework, board `esp32-s3-devkitc-1`, 16 MB flash, OTA partition table).

- `master/` gateway: ESP-NOW coordinator, Wi-Fi access point with a web UI served from LittleFS (`data/`), and a binary USB transport towards the host (MATLAB/Python). It can also forward captures to an optional HTTP sink (`software/python/sink`).
- `slave/` acquisition node (`NODE_ID` 1-4 by environment): talks to the PSoC over I2C (ESP32 is I2C slave at address `0x42`), drives the SYNC output to the PSoC (`SYNC_TO_PSOC_PIN=7`), stores captures on an SD card and has a local OLED/button UI. The `slaveS3_sim` environment simulates the PSoC for tests without the analog board.
- `scope_measurement.h` is a timing helper included by both projects (`../../scope_measurement.h`); `tools/` has helper scripts.

**Build.** `cd master && pio run && pio run -t buildfs`; `cd slave && pio run`. Select environments with `-e` (see `platformio.ini`). `build_dir`/`packages_dir` in `platformio.ini` point to `C:/piobuild/...` (the linker could not write the map file to a path with accents); change them as needed.

**Configuration (no credentials are stored).** The access point name is `GeoNetwork`. Its password is the placeholder `<AP_PASSWORD>` in `master/src/main.cpp` and `slave/src/main.cpp`; override it with build flags (`-DMASTER_AP_PASS_OVERRIDE='"..."'` for the master, `-DMASTER_AP_PASS='"..."'` for the slave; WPA2 needs 8-63 characters). The optional web login token is set with `-DWS_AUTH_TOKEN='"<TOKEN>"'`. The upstream Wi-Fi network and sink URL are entered from the web UI and kept in NVS.

**Interfaces**
- *ESP-NOW* (`src/sync_protocol.h`, packed structs, max 250 bytes): `CMD_ARM 0x10`, `CMD_START 0x12`, `CMD_DATA 0x20`, `CMD_SET_CONFIG 0x21`, `CMD_VIEW 0x24`, `CMD_STATUS 0x30`, `CMD_HELLO 0x40`, `CMD_PRESTART 0x61`, `CMD_TIME_MARK 0x78`, OTA `0x7A..0x7C`. HELLO reports `hw_class` (0 GEO, 1 HAMMER).
- *PSoC link*: commands go out by UART (frames `[0xAB][cmd]...[checksum]`), data returns by I2C (see `../psoc/README.md`).
- *SYNC*: after `PRESTART`/`HOT_WAIT` the slave raises a GPIO wired to the PSoC `SYNC_IN` pin so armed nodes start on the same edge; FTM ranging with the master is used for clock offset estimation.
- *USB*: binary packets towards the host; see `master/README.md` and `PORT_S3.md` (Spanish).

**Offline tests.** `python ack_contract_test.py` (master) and the `--self-test` scripts in `slave/` and `master/`. Scripts that open a COM port need the bench hardware.

## Español
Proyectos PlatformIO para ESP32-S3: `master/` (pasarela ESP-NOW, AP Wi-Fi con web en LittleFS y USB binario) y `slave/` (nodo de adquisición: I2C con el PSoC en `0x42`, salida SYNC, SD, UI local). Compilar con `pio run` en cada carpeta. No hay credenciales en el repositorio: la contraseña del AP es `<AP_PASSWORD>` y se sobreescribe con flags de compilación; la red de salida y la URL del sink se cargan desde la web. Interfaces: ESP-NOW (`sync_protocol.h`), UART de comandos + I2C de datos hacia el PSoC, pulso SYNC y USB binario.
