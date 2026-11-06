#!/usr/bin/env python3
"""Sincroniza el firmware actual WROOM con los proyectos ESP32-S3.

Conserva platformio.ini, README y herramientas de cada port. Regenera solo
src/ y, para el maestro, data/; despues aplica el delta mecanico S3.
"""

from __future__ import annotations

import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


MASTER_BOARD = r'''#pragma once
/* Delta de placa ESP32-S3 N16R8. Este archivo se fuerza con platformio.ini. */
#if !defined(ARDUINO_ESP32S3_DEV)
#error "masterS3 requiere ESP32-S3; usar master para ESP32 clasico"
#endif

#define SYNC_OUT_PIN 7
'''


SLAVE_BOARD = r'''#pragma once
/* Delta de placa ESP32-S3 N16R8. Este archivo se fuerza con platformio.ini. */
#if !defined(ARDUINO_ESP32S3_DEV)
#error "slaveS3 requiere ESP32-S3; usar slave para ESP32 clasico"
#endif

/* Enlace PSoC y sincronismo. */
#define PSOC_I2C_ENABLE 1
#define PSOC_I2C_ADDR 0x42
#define PSOC_UART_BAUD 115200
#define SOC_OUT_PIN SYNC_TO_PSOC_PIN
#define SOC_PERIOD_NS 500000ULL
#define PSOC_CLK_OUT_ENABLE 0
#define PSOC_CLK_OUT_PIN -1

/* OLED y botones. */
#define LOCAL_UI_ENABLE 1
#define LOCAL_OLED_SPI_HZ 8000000UL
#define LOCAL_BUTTON_USE_INTERNAL_PULLUPS 1
#define LOCAL_CAPTURE_BATCHES 10

/* Pines de SD sobre el bus SPI compartido con la OLED. */
#define LIVE_SD_HZ 1000000
#define SD_SPI_HOST LIVE_SD_SPI_HOST
#define SDDIAG_SCK LIVE_SD_SCK
#define SDDIAG_MISO LIVE_SD_MISO
#define SDDIAG_MOSI LIVE_SD_MOSI
#define SDDIAG_CS LIVE_SD_CS

/* 2048 x 32 x 90 B = 5,90 MiB; deja margen en los 8 MiB de PSRAM. */
#define LIVE_MAX_PAGES 2048u
#define LIVE_SD_RT_RING 512u
'''


# Propios del port S3: el build de pioarduino (IDF 5) los necesita en src/.
KEEP_IN_TARGET = ("idf_component.yml",)


def sync_tree(source: Path, target: Path) -> None:
    kept = {}
    if target.exists():
        for name in KEEP_IN_TARGET:
            if (target / name).exists():
                kept[name] = (target / name).read_bytes()
        shutil.rmtree(target)
    shutil.copytree(source, target)
    for name, data in kept.items():
        (target / name).write_bytes(data)


def replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"{path}: se esperaba 1 coincidencia, hay {count}")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def replace_all(path: Path, old: str, new: str, expected: int) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != expected:
        raise RuntimeError(f"{path}: se esperaban {expected} coincidencias, hay {count}")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")



def replace_span(path: Path, start: str, end: str, replacement: str) -> None:
    data = path.read_text(encoding="utf-8")
    if data.count(start) != 1 or data.count(end) != 1:
        raise RuntimeError(f"{path}: marcadores de rango ambiguos")
    first = data.index(start)
    last = data.index(end, first)
    path.write_text(data[:first] + replacement + data[last:], encoding="utf-8", newline="\n")


def patch_master() -> None:
    src = ROOT / "masterS3" / "src"
    (src / "board_pins_s3.h").write_text(MASTER_BOARD, encoding="utf-8", newline="\n")
    replace_once(
        src / "main.cpp",
        "#define SYNC_OUT_PIN 25",
        "#ifndef SYNC_OUT_PIN\n#define SYNC_OUT_PIN 25\n#endif",
    )


def patch_slave() -> None:
    src = ROOT / "slaveS3" / "src"
    (src / "board_pins_s3.h").write_text(SLAVE_BOARD, encoding="utf-8", newline="\n")

    live_header = src / "live_capture.h"
    replace_once(live_header, "#include <Arduino.h>", "#include <Arduino.h>\n#include <SPI.h>")
    replace_once(live_header, "namespace live {", "namespace live {\nSPIClass &spiBus();")

    live = src / "live_capture.cpp"
    replace_once(live, "namespace live {", "namespace live {\nSPIClass &spiBus() { return SPI; }")
    replace_once(live, "SPIClass g_spi(LIVE_SD_SPI_HOST);", "")
    replace_all(live, "g_spi.", "spiBus().", expected=4)
    replace_all(live, ", g_spi,", ", spiBus(),", expected=3)
    replace_once(
        live,
        "constexpr uint32_t MAX_PAGES       = 48;    /* 1536 lotes: mas de lo que entra sin PSRAM */",
        "constexpr uint32_t MAX_PAGES       = LIVE_MAX_PAGES;",
    )
    replace_once(
        live,
        "constexpr uint32_t SD_RT_RING      = 160;",
        "constexpr uint32_t SD_RT_RING      = LIVE_SD_RT_RING;",
    )

    ui = src / "local_ui.cpp"
    replace_once(
        ui,
        "#ifndef LOCAL_OLED_MOSI_PIN\n#define LOCAL_OLED_MOSI_PIN 23\n#endif",
        "#ifndef LOCAL_OLED_MOSI_PIN\n#define LOCAL_OLED_MOSI_PIN 23\n#endif\n"
        "#ifndef LOCAL_OLED_MISO_PIN\n#define LOCAL_OLED_MISO_PIN -1\n#endif",
    )
    replace_once(
        ui,
        "SPI.begin(LOCAL_OLED_SCK_PIN, -1, LOCAL_OLED_MOSI_PIN, LOCAL_OLED_CS_PIN);",
        "SPI.begin(LOCAL_OLED_SCK_PIN, LOCAL_OLED_MISO_PIN, "
        "LOCAL_OLED_MOSI_PIN, LOCAL_OLED_CS_PIN);",
    )

    main = src / "main.cpp"
    replace_once(main, "static SPIClass spiHspi(HSPI);", "static SPIClass &spiHspi = live::spiBus();")
    replace_all(main, "    spiHspi.end();\n", "", expected=5)
    replace_once(
        main,
        '''    if (g_state == SAMPLING && cmd != CMD_STOP && cmd != CMD_ARM &&
        cmd != CMD_STREAM_ACK) {''',
        '''    /* La rampa ESP es una prueba de radio: admitir DEBUG=0 para que
     * s3_link_test.py pueda detenerla sin un STOP global. */
    const bool stopDebug = g_debug_mode &&
        ((cmd == CMD_DEBUG && len == (int)sizeof(MsgDebug) &&
          ((const MsgDebug *)data)->enable == 0) ||
         (cmd == CMD_DEBUG_NODE && len == (int)sizeof(MsgDebugNode) &&
          ((const MsgDebugNode *)data)->node_id == NODE_ID &&
          ((const MsgDebugNode *)data)->enable == 0));
    if (g_state == SAMPLING && cmd != CMD_STOP && cmd != CMD_ARM &&
        cmd != CMD_STREAM_ACK && !stopDebug) {''',
    )
    replace_once(
        main,
        '    SLAVE_LOG_PRINTF("[SLAVE %d] boot\\n", NODE_ID);',
        '''    SLAVE_LOG_PRINTF("[slaveS3 %d] boot chip=%s flash=%u psram=%u\\n", NODE_ID,
                     ESP.getChipModel(), ESP.getFlashChipSize(), ESP.getPsramSize());''',
    )

    replace_once(main, "#define SDDIAG_CS   25", "/* SDDIAG_* vienen de board_pins_s3.h. */")
    replace_once(main, "#define SDDIAG_MISO 32\n", "")
    replace_once(main, "#define SDDIAG_SCK  14", "/* Pines SD definidos por la placa. */")
    replace_once(main, "#define SDDIAG_MOSI 13\n", "")
    replace_all(
        main,
        "spiHspi.begin(14, SDDIAG_MISO, 13, -1);",
        "spiHspi.begin(SDDIAG_SCK, SDDIAG_MISO, SDDIAG_MOSI, -1);",
        8,
    )
    replace_all(
        main,
        "spiHspi.begin(14, 32, 13, 25);",
        "spiHspi.begin(LIVE_SD_SCK, LIVE_SD_MISO, LIVE_SD_MOSI, LIVE_SD_CS);",
        3,
    )
    replace_once(main, "SD.begin(25, spiHspi, 4000000, \"/sd\", 5, true)",
                 "SD.begin(LIVE_SD_CS, spiHspi, 4000000, \"/sd\", 5, true)")
    replace_all(main, "SD.begin(25, spiHspi, 4000000)",
                "SD.begin(LIVE_SD_CS, spiHspi, 4000000)", 2)

    # El enlace de campo S3 es UART TX hacia el PSoC e I2C de regreso.
    uart_h = src / "psoc_uart.h"
    replace_once(uart_h, "PSOC_UART_TX (GPIO26) → RX del PSoC (P2[0])",
                 "PSOC_UART_TX (GPIO17) → RX del PSoC.")
    replace_once(uart_h, " * PSOC_UART_RX queda definido para los diagnósticos de pin, pero ya no llega\n * ningún dato por ahí.\n", "")
    replace_once(uart_h, "#ifndef PSOC_UART_RX\n#define PSOC_UART_RX 25\n#endif\n", "")
    replace_once(uart_h, "#ifndef PSOC_UART_RX_BUFFER_SIZE\n#define PSOC_UART_RX_BUFFER_SIZE 32768\n#endif\n", "")
    replace_once(uart_h, "#define PSOC_UART_TX 26", "#define PSOC_UART_TX 17")
    replace_once(uart_h, "void poll();                 /* drena UART y ensambla frames */",
                 "void poll();                 /* drena I2C y ensambla frames */")
    uart_cpp = src / "psoc_uart.cpp"
    replace_once(uart_cpp, "#include <driver/gpio.h>\n", "")
    replace_once(uart_cpp, "    _ser->setRxBufferSize(PSOC_UART_RX_BUFFER_SIZE);\n"
                 "    _ser->begin(PSOC_UART_BAUD, SERIAL_8N1, PSOC_UART_RX, PSOC_UART_TX);\n"
                 "    /* El TX actual del PSoC esta como open-drain-low. Esto no reemplaza al\n"
                 "     * pull-up externo a 3V3, pero ayuda a que la linea no quede flotando. */\n"
                 "    gpio_pulldown_dis((gpio_num_t)PSOC_UART_RX);\n"
                 "    gpio_pullup_en((gpio_num_t)PSOC_UART_RX);\n",
                 "    _ser->begin(PSOC_UART_BAUD, SERIAL_8N1, -1, PSOC_UART_TX);\n")

    replace_once(main, '#if PSOC_RESET_REQUEST_PIN == PSOC_UART_RX\n#error "PSOC_RESET_REQUEST_PIN y PSOC_UART_RX no pueden usar el mismo GPIO"\n#endif\n', "")
    replace_span(main, 'static volatile uint32_t g_psoc_rx_edges = 0;', '/* ── Objetos', '')
    replace_span(main, 'static void IRAM_ATTR onPsocRxEdge()', 'static const char *psocDiagName', 'static void logPsocUartDiag(const char *tag)\n{\n    const unsigned long bytes = (unsigned long)psoc.bytesRx();\n    const unsigned long mark  = (unsigned long)psoc.markersRx();\n    const unsigned long drop  = (unsigned long)psoc.syncDrops();\n    const unsigned long badLn = (unsigned long)psoc.badLen();\n    const unsigned long ping  = (unsigned long)psoc.pingsRx();\n    const unsigned long diag  = (unsigned long)psoc.diagEventsRx();\n\n    if (psoc.hasLastByte()) {\n        SLAVE_LOG_PRINTF(\n            "[SLAVE %d] %s bOK=%lu bBad=%lu i2cBytes=%lu mark=%lu drop=%lu badLen=%lu ping=%lu diag=%lu last=0x%02X age=%lu txOK=%lu txFail=%lu state=%d fill=%u/%u fs=%u\\n",\n            NODE_ID, tag,\n            (unsigned long)psoc.batchesOK(), (unsigned long)psoc.batchesBad(),\n            bytes, mark, drop, badLn, ping, diag,\n            psoc.lastByte(), (unsigned long)psoc.lastByteAgeMs(),\n            (unsigned long)transport.sentOK(), (unsigned long)transport.sentFail(),\n            (int)g_state, (unsigned)g_store_fill, (unsigned)g_rec_n_batches,\n            (unsigned)psoc.sampleRate());\n    } else {\n        SLAVE_LOG_PRINTF(\n            "[SLAVE %d] %s bOK=%lu bBad=%lu i2cBytes=%lu mark=%lu drop=%lu badLen=%lu ping=%lu diag=%lu last=none txOK=%lu txFail=%lu state=%d fill=%u/%u fs=%u\\n",\n            NODE_ID, tag,\n            (unsigned long)psoc.batchesOK(), (unsigned long)psoc.batchesBad(),\n            bytes, mark, drop, badLn, ping, diag,\n            (unsigned long)transport.sentOK(), (unsigned long)transport.sentFail(),\n            (int)g_state, (unsigned)g_store_fill, (unsigned)g_rec_n_batches,\n            (unsigned)psoc.sampleRate());\n    }\n}\n\n')
    replace_span(main, 'static void requestLabPinsFromUsb()', 'static void requestQuietWindowFromUsb', 'static void requestLabPinsFromUsb()\n{\n    SLAVE_LOG_PRINTF("[LAB] pins syncOut=%d uartTxPin=%u i2cSda=%d i2cScl=%d\\n",\n                     digitalRead(SYNC_TO_PSOC_PIN), (unsigned)PSOC_UART_TX,\n                     digitalRead(PSOC_I2C_SDA), digitalRead(PSOC_I2C_SCL));\n}\n\n')
    replace_once(main, '    g_psoc_rx_last_level = (uint8_t)digitalRead(PSOC_UART_RX);\n'
                 '    attachInterrupt(digitalPinToInterrupt(PSOC_UART_RX), onPsocRxEdge, CHANGE);\n'
                 '#if PSOC_RX_SCAN_ENABLE\n    beginPsocRxScan();\n#endif\n', '')
    replace_once(main, '#if PSOC_RX_SCAN_ENABLE\n        logPsocRxScan();\n#endif\n', '')
    replace_once(main,
                 '    /* Mientras se llena el store (Ver/Test con n_batches>0), imprimir UART cada 1 s.\n'
                 '     * Esto separa cable/pin (uartBytes=0) de protocolo/baud (bytes sin frames)',
                 '    /* Mientras se llena el store (Ver/Test con n_batches>0), imprimir I2C cada 1 s.\n'
                 '     * Esto separa cable/pin (i2cBytes=0) de protocolo (bytes sin frames)')
    replace_all(main, "logPsocUartDiag", "logPsocLinkDiag", expected=8)
    replace_all(main, "SLAVE_LOG_VIEW_UART", "SLAVE_LOG_VIEW_I2C", expected=3)
    replace_once(main, '"VIEW_UART"', '"VIEW_I2C"')

    selftest = src / "main_selftest.cpp"
    replace_once(selftest, "#ifndef PSOC_UART_RX\n#define PSOC_UART_RX 25\n#endif\n", "")
    replace_once(selftest, '    /* A6 — GPIO25 */\n'
                 '    stReportItem("A6", "GPIO25 (ex PSOC_UART_RX)", ST_V_SKIP,\n'
                 '                 "sin conectar por diseno: el PSoC nuevo no tiene pin Tx");',
                 '    /* A6 — retorno del PSoC */\n'
                 '    stReportItem("A6", "UART RX no conectado", ST_V_SKIP,\n'
                 '                 "respuesta del PSoC por I2C");')

def main() -> None:
    sync_tree(ROOT / "master" / "src", ROOT / "masterS3" / "src")
    sync_tree(ROOT / "master" / "data", ROOT / "masterS3" / "data")
    sync_tree(ROOT / "slave" / "src", ROOT / "slaveS3" / "src")
    patch_master()
    patch_slave()
    print("S3 sincronizado: masterS3/src+data y slaveS3/src")


if __name__ == "__main__":
    main()
