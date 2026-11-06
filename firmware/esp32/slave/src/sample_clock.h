#pragma once

#include <Arduino.h>

namespace sample_clock {

void begin();
void start();
void stop();
void service();
void armStart(int64_t localEspUs, uint32_t masterMacUs, bool masterValid);
void printStatus();
uint32_t nominalRateMilliHz();
bool enabled();
/* Banco causal: 0=ancho, 1=angosto, 2=quiet. Producción conserva el modo
 * inicial de cada plataforma hasta que llega un comando explícito. */
bool setBenchMode(uint8_t mode);
uint8_t benchMode();
bool setBenchDuty256(uint8_t duty);
uint8_t benchDuty256();

}  // namespace sample_clock
