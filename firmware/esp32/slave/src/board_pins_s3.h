#pragma once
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
