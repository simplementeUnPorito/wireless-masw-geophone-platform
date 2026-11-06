#ifndef PSOC_HW_H
#define PSOC_HW_H

#include "project.h"

#define PSOC_HW_GEO    0u
#define PSOC_HW_HAMMER 1u

/* TODO(metadata-hw-revision): definir una revisión de circuito y un número de
 * placa estables, independientes de PSOC_HW_CLASS y de la versión de firmware.
 * Reportarlos al ESP mediante el protocolo PSoC->ESP y hacer que el ESP los
 * persista en los metadatos de cada captura junto con ganancia y calibración.
 * Esto debe permitir distinguir prototipos universales, placa planchada/ácido
 * y futuras PCB fabricadas, sin inferir la revisión analógica desde el código. */

#if defined(PGAgain_DEFAULT_GAIN)
    #define PSOC_HW_CLASS PSOC_HW_GEO
    #define PSOC_PGA_DEFAULT_CODE PGAgain_DEFAULT_GAIN
    #if defined(PGAvdac_DEFAULT_GAIN)
        #define PSOC_PGAVDAC_DEFAULT_CODE PGAvdac_DEFAULT_GAIN
    #else
        #define PSOC_PGAVDAC_DEFAULT_CODE 0u
    #endif
    /* PGAout: etapa de salida agregada al pipeline GEO en la placa nueva.
     * Va después del sumador y antes del LPF de entrada al ADC, así que su
     * ganancia se configura por separado de PGAgain. */
    #if defined(PGAout_DEFAULT_GAIN)
        #define PSOC_PGAOUT_DEFAULT_CODE PGAout_DEFAULT_GAIN
    #else
        #define PSOC_PGAOUT_DEFAULT_CODE 0u
    #endif
#elif defined(PGA_DEFAULT_GAIN)
    #define PSOC_HW_CLASS PSOC_HW_HAMMER
    #define PSOC_PGA_DEFAULT_CODE PGA_DEFAULT_GAIN
    #define PSOC_PGAVDAC_DEFAULT_CODE 0u
    /* HAMMER no tiene PGAout: el código igual existe para que el protocolo
     * sea uno solo, pero psoc_hw_set_pgaout() no toca hardware. */
    #define PSOC_PGAOUT_DEFAULT_CODE 0u
    /* HAMMER no tiene DACs de offset ni calibracion: calibration.c compila
     * solo stubs que contestan "listo" (ver su rama #else). La entrada se
     * elige con el MISMO comando que en GEO elige el tap del AMux
     * (PSOC_CMD_VIEW_CHANNEL, control_set_view_channel); en HAMMER el canal
     * mueve AMux_Signal + AMux_ref juntos:
     *   0 = PCB086d20 (martillo viejo): AMux_Signal_0 + AMux_ref_0
     *   1 = DaVinci   (martillo nuevo): AMux_Signal_1 + AMux_ref_1 */
    #if !defined(AMux_Signal_CHANNELS) || !defined(AMux_ref_CHANNELS)
        #error "HAMMER requiere AMux_Signal y AMux_ref en el TopDesign."
    #endif
    #define PSOC_HAMMER_INPUT_PCB086D20 0u
    #define PSOC_HAMMER_INPUT_DAVINCI   1u
    #define PSOC_HAMMER_INPUT_DEFAULT   PSOC_HAMMER_INPUT_PCB086D20
#else
    #error "Hardware no reconocido: el TopDesign debe tener PGAgain (GEO) o PGA (HAMMER)."
#endif

/* ===========================================================================
 * Mapa fisico de AMux_ADC
 * --------------------------------------------------------------------------
 * No usar literales de canal fuera de este bloque. Desde 2026-09-07 GEO tiene
 * dos puntos distintos alrededor de PGAout: OPA_SUMo es el sumador ANTES de
 * PGAout y SUMo es la salida DESPUES de PGAout. Agregar OPA_SUMo desplazo LP y
 * el capacitor una posicion.
 *
 * El canal OPA_SUM queda disponible como observacion/guarda de saturacion. La
 * calibracion actual todavia regula contra LPo; la futura estrategia conjunta
 * BP -> OPA_SUM -> SUM debe implementarse sin volver a cambiar este mapa.
 * ========================================================================== */
#if PSOC_HW_CLASS == PSOC_HW_GEO
    #define PSOC_AMUX_CH_PGA             0u
    #define PSOC_AMUX_CH_BP              1u
    #define PSOC_AMUX_CH_OPA_SUM         2u
    #define PSOC_AMUX_CH_SUM             3u
    #define PSOC_AMUX_CH_LP              4u
    /* El TopDesign de campo tiene sólo los cinco taps. La variante de
     * laboratorio agrega el capacitor como sexto canal; calibration.c lo
     * detecta por AMux_ADC_CHANNELS y no presupone que exista. */
    #define PSOC_AMUX_CH_CAP             5u
    #define PSOC_AMUX_SIGNAL_CHANNEL_COUNT 5u
    #define PSOC_AMUX_REQUIRED_CHANNELS    5u
#else
    /* HAMMER selecciona la entrada con AMux_Signal + AMux_ref
     * (0 = PCB086d20, 1 = DaVinci), no tiene DACs ni calibracion y usa el ADC
     * en modo single-ended. */
    #define PSOC_AMUX_SIGNAL_CHANNEL_COUNT         ((AMux_Signal_CHANNELS < AMux_ref_CHANNELS) ? AMux_Signal_CHANNELS : AMux_ref_CHANNELS)
#endif

/* ==========================================================================
 * Referencias de calibración: IDAC8 + resistencia a Vref (placa nueva)
 * --------------------------------------------------------------------------
 * Los cuatro DAC de calibración (VDAC_ref_PGA / VDAC_ref_LP / VDAC_ref_BP /
 * VDAC_Ref_Sum — nombres heredados, ver TopDesign) dejaron de ser VDAC8 y
 * ahora son IDAC8. Se usan como DAC de tensión inyectando la corriente sobre
 * una resistencia referida a Vref:
 *
 *     I(code) = code * (I_fondo_escala / 255)
 *     V(code) = Vref + I(code) * R
 *
 * Con los valores actuales de placa (R = 30 kΩ, Vref ≈ 2.062 V,
 * I = 0 .. 31.875 µA) el LSB es 125 nA -> 3.75 mV y el rango útil va de
 * Vref a Vref + 0.956 V. Si cambia la resistencia o la referencia de la placa,
 * alcanza con tocar las constantes de abajo (o pisar las globales en runtime):
 * las tablas de calibración y los helpers derivan todo de ellas.
 *
 * Vref NO es un número fijo: lo genera un AMS1117-ADJ en la placa y se calcula
 * a partir de su divisor, así que cambiar un resistor es cambiar un #define.
 * Hoja de datos UMW AMS1117, Figura 2 (Typical Adjustable Output Voltage):
 *
 *     VOUT = VREF * (1 + R2/R1) + IADJ * R2
 *
 * con R1 entre VOUT y ADJ (R22 en la placa) y R2 entre ADJ y GND (R23).
 * Ojo con la convención: es R2/R1, no R1/R2.
 * ========================================================================== */
#define PSOC_AMS1117_R1_OHM             1000u       /* R22: VOUT -> ADJ      */
#define PSOC_AMS1117_R2_OHM             620u        /* R23: ADJ  -> GND      */
#define PSOC_AMS1117_VREF_UV            1250000u    /* 1.250 V typ           */
#define PSOC_AMS1117_IADJ_NA            60000u      /* 60 µA typ             */

#define PSOC_IDAC_RSET_OHM_DEFAULT      30000u      /* R de conversión I->V  */
/* 1250000 + (1250000/1000)*620 + (60000*620)/1000 = 2062200 µV = 2.0622 V */
#define PSOC_IDAC_VREF_UV_DEFAULT                                              \
    (PSOC_AMS1117_VREF_UV                                                      \
     + (PSOC_AMS1117_VREF_UV / PSOC_AMS1117_R1_OHM) * PSOC_AMS1117_R2_OHM      \
     + (PSOC_AMS1117_IADJ_NA * PSOC_AMS1117_R2_OHM) / 1000u)
#define PSOC_IDAC_FULLSCALE_NA_DEFAULT  31875u      /* 31.875 µA en nA       */
#define PSOC_IDAC_OPASUM_FULLSCALE_NA   31875u      /* IDAC2: 0,125 µA/bit */
#define PSOC_IDAC_CODE_MAX              255u
#define PSOC_IDAC_PGA_RSET_OHM          15000u
#define PSOC_IDAC_BP_RSET_OHM           15000u
/* IDAC2 (sumador): 12 kOhm +-5 % segun el usuario el 2026-10-16. Antes 5,1 k
 * (inspeccion 2026-09-10). Nominal: 0,125 uA/cod * 12 k = 1,5 mV/cod, fondo de
 * escala 382,5 mV; con +-5 %: 1,425..1,575 mV/cod. Solo afecta telemetria y
 * calculos nominales: las pendientes del lazo (CP_COARSE_SLOPE_UV) son
 * MEDIDAS y no se derivan de este valor; hay que re-medirlas. */
#define PSOC_IDAC_OPASUM_RSET_OHM       12000u
#define PSOC_IDAC_OPASUM_RSET_TOL_PCT   5u
#define PSOC_IDAC_LP_RSET_TOL_PCT       5u
/* 10 kOhm. Estuvo en 1 kOhm el 2026-09-10 por la noche y se volvio a 10 k por
 * el zocalo; este #define se habia quedado con el valor viejo y el 2026-09-13
 * hizo calcular mal la autoridad de IDAC3. Con 10 k los numeros cierran: el
 * nodo de referencia del LP se mueve 1,25 mV por codigo (+-319 mV en total) y
 * LPo se mueve 6,68 mV por codigo medidos, o sea que la etapa amplifica x5,3
 * desde su referencia. Con 1 k habria que creerle un x53.
 * Solo afecta telemetria: NO se regraba firmware por esto. */
#define PSOC_IDAC_LP_RSET_OHM           10000u

/* ------------------------------------------------------------------
 * Referencias con signo
 * ------------------------------------------------------------------
 * Cada IDAC8 tiene una entrada `ipolarity` cableada a un bit del Control
 * Register `polarity_reg` del TopDesign. Con eso la referencia no queda de
 * un solo lado de Vref: vale Vref +- R*Idac. El codigo 0 pasa a ser
 * exactamente Vref, que es el punto natural para arrancar a calibrar.
 *
 * EL RANGO ES +-255, o sea el IDAC entero para cada lado: +-478 mV en la
 * referencia. Una version anterior lo acotaba a +-127 para que el codigo con
 * signo entrara sesgado en el uint8 que ya tenia el slot de EEPROM, pero ese
 * apano quedo obsoleto cuando psoc_nv.c paso a guardar MAGNITUD MAS UNA
 * MASCARA DE SIGNOS en un byte que estaba libre de la misma fila: con eso
 * entran magnitudes de hasta 255 sin tocar el layout ni el CRC.
 *
 * El 127 sobrevivio al cambio y tiraba a la basura la mitad de la autoridad de
 * control sin que nada lo dijera: todo barrido mas alla de +-127 devolvia el
 * mismo valor, y eso se leia como si la etapa estuviera saturando.
 *
 * OJO: que el bit en 1 signifique sumidero (por debajo de Vref) esta por
 * confirmar en banco. Si sale al reves, alcanza con dar vuelta
 * PSOC_IDAC_POLARITY_NEGATIVE_BIT. */
#define PSOC_IDAC_SIGNED_MAX            255
#define PSOC_IDAC_POLARITY_NEGATIVE_BIT 1u


extern uint32 g_psoc_idac_rset_ohm;
extern uint32 g_psoc_idac_vref_uv;
extern uint32 g_psoc_idac_fullscale_na;

/* Fija la polaridad de la etapa segun el signo y devuelve la magnitud que
 * hay que escribirle al IDAC. Se llama ANTES de escribir la magnitud. */
uint8 psoc_hw_idac_apply_polarity(uint8 stage, int16 code);
/* Satura un codigo con signo al rango util. */
int16 psoc_hw_idac_clamp_signed(int16 code);
/* Deja las cuatro referencias en polaridad positiva. */
void  psoc_hw_idac_polarity_reset(void);
uint8 psoc_hw_idac_polarity_mask(void);

/* Corriente inyectada por el IDAC para un código dado, en nA. */
uint32 psoc_idac_code_to_na(uint8 code);
/* Tensión que ve la etapa analógica para un código dado, en µV. */
uint32 psoc_idac_code_to_uv(uint8 code);
/* Igual pero con signo: devuelve la DESVIACION respecto de Vref, en µV, que
 * es lo que tiene sentido informar ahora que el codigo 0 es Vref. */
int32 psoc_idac_code_to_uv_signed(int16 code);
int32 psoc_idac_stage_code_to_uv_signed(uint8 stage, int16 code);
/* Código IDAC más cercano a una tensión pedida en µV (saturado al rango). */
uint8  psoc_idac_uv_to_code(uint32 uv);
/* Paso del DAC en µV (LSB). Útil para deadbands de la calibración. */
uint32 psoc_idac_lsb_uv(void);

#define PSOC_IDLE      0u
#define PSOC_ARMED     1u
#define PSOC_SAMPLING  2u
#define PSOC_CALIBRATING 3u

#define PSOC_CMD_PING      0xC0u
#define PSOC_CMD_PONG      0xC1u
#define PSOC_CMD_CFG_ACK   0xC2u
#define PSOC_CMD_FS_REPORT 0xC3u
#define PSOC_CMD_DIAG_EVT  0xC4u

#define PSOC_EVT_BOOT             0x01u
#define PSOC_EVT_ANALOG_READY     0x02u
#define PSOC_EVT_CAL_START        0x10u
#define PSOC_EVT_CAL_DONE         0x11u
#define PSOC_EVT_CAL_BUSY         0x12u
#define PSOC_EVT_CAL_STAGE_DAC    0x13u
#define PSOC_EVT_CAL_STAGE_MEAS   0x14u
#define PSOC_EVT_CAL_STAGE_BEGIN  0x15u
#define PSOC_EVT_CAL_STAGE_OK     0x16u
#define PSOC_EVT_CAL_VERIFY_BEGIN 0x17u
#define PSOC_EVT_CAL_VERIFY_OK    0x18u
#define PSOC_EVT_CAL_AMUX_IN      0x19u
#define PSOC_EVT_CAL_PROGRESS     0x1Au
#define PSOC_EVT_CAL_WATCHDOG     0x1Bu
#define PSOC_EVT_CAL_LP_BAD       0x1Cu
#define PSOC_EVT_CAL_STAGE_MEAS32 0x1Du
#define PSOC_EVT_SERVO_STAGE      0x1Eu
#define PSOC_EVT_SERVO_STEP       0x1Fu
#define PSOC_EVT_WAIT_ESP         0x20u
#define PSOC_EVT_ESP_SEEN         0x21u
#define PSOC_EVT_CAL_LOOP         0x22u
#define PSOC_EVT_CAL_STAGE_SAT    0x23u  /* value=1 si el candidato actual satura (|medido|>=sat_counts) */
#define PSOC_EVT_CAL_STAGE_SAT_ALL 0x24u /* todas las mediciones de la etapa saturaron (value=stage_index) */
#define PSOC_EVT_CAL_REALCHECK_BEGIN 0x25u /* value=stage_index, inicio fase de señal real para esa etapa */
#define PSOC_EVT_CAL_REALCHECK_DAC   0x26u /* value=dac actual evaluado en realcheck */
#define PSOC_EVT_CAL_REALCHECK_MEAS32 0x27u /* 4 bytes MSB-first, igual patron que CAL_STAGE_MEAS32 */
#define PSOC_EVT_CAL_REALCHECK_NUDGE 0x28u /* value=nudge aplicado, signed 8-bit (0xFF=-1,0x01=+1,0x00=revertido/sin cambio) */
#define PSOC_EVT_CAL_REALCHECK_OK    0x29u /* value=1 si la etapa quedo dentro de tol_counts, 0 si no */
#define PSOC_EVT_CAL_STAGE_TARGET32 0x2Au /* 4 bytes MSB-first: target_counts de la etapa activa */
#define PSOC_EVT_CAL_SWEEP_DAC      0x2Bu /* value=dac evaluado en sweep diagnostico */
#define PSOC_EVT_CAL_SWEEP_MEAS32   0x2Cu /* 4 bytes MSB-first: ADC directo para sweep diagnostico */
#define PSOC_EVT_ADC_SNAPSHOT_BEGIN 0x2Du /* value=stage_index, inicio snapshot ADC manual */
#define PSOC_EVT_ADC_RAW32          0x2Eu /* 4 bytes MSB-first: ADC directo del canal/VDAC actual */
#define PSOC_EVT_ADC_FILT32         0x2Fu /* 4 bytes MSB-first: salida Filter/DFB, reservado para diagnostico */
#define PSOC_EVT_RX_CMD           0x30u
#define PSOC_EVT_SETN             0x31u
#define PSOC_EVT_ARMED            0x32u
#define PSOC_EVT_SYNC_RISE        0x33u
#define PSOC_EVT_SYNC_FALL        0x34u
#define PSOC_EVT_SAMPLING_START   0x35u
#define PSOC_EVT_CAPTURE_DONE     0x36u
#define PSOC_EVT_DUMP_START       0x37u
#define PSOC_EVT_DUMP_DONE        0x38u
#define PSOC_EVT_START_NOW        0x39u
#define PSOC_EVT_DEBUG_MODE       0x3Au
#define PSOC_EVT_STATUS_REQ       0x3Bu
#define PSOC_EVT_BUTTON           0x3Cu
#define PSOC_EVT_BUTTON_IGNORED   0x3Du
#define PSOC_EVT_CAPTURE_CLAMPED  0x3Eu  /* value=lotes pedidos saturado a 8 bit; el equipo recortó a PSOC_CAPTURE_MAX_BATCHES */
#define PSOC_EVT_CAL_PI_GAIN32    0x3Fu  /* 4 bytes MSB-first: ganancia fisica VDAC->medida, x1000, con signo */
#define PSOC_EVT_CAL_PI_DEADBAND  0x40u  /* value=deadband en codigos DAC (saturado a 255 para telemetria) */
#define PSOC_EVT_CAL_PI_ERROR32   0x41u  /* 4 bytes MSB-first: error reescalado a codigos DAC */
#define PSOC_EVT_CAL_PI_BUCKET32  0x42u  /* 4 bytes MSB-first: celda cuantizada de error */
#define PSOC_EVT_CAL_PI_STABLE    0x43u  /* value=muestras consecutivas en la misma celda (saturado a 255) */
#define PSOC_EVT_CAL_AMUX_CAP     0x44u  /* value=canal AMux_ADC del capacitor conectado durante calibracion */
#define PSOC_EVT_CAPTURE_WATCHDOG 0x45u  /* value=state de superMaquina al vencer el watchdog de captura (Timer_3) */
#define PSOC_EVT_TIMER_STORM      0x46u  /* value=timer (0=Timer RX,1,2,3): IRQ en tormenta, breaker disparado y timer re-inicializado */
#define PSOC_EVT_CHAIN_NEXT       0x47u  /* value=lotes DECIMADOS acumulados; se terminó un trozo y se re-arma la próxima corrida (captura encadenada) */
#define PSOC_EVT_SD_STATUS        0x48u  /* bit0 presente, bits1-2 tipo, bit3 test, bit4 FAT, bit5 sesión, bit6 capture-enable */
#define PSOC_EVT_SD_SESSION       0x49u  /* value=1: GEOLAST.BIN COMPLETE/listo; 0: no válido */
#define PSOC_EVT_SD_ERROR         0x4Au  /* value: bit0 write fail, bit1 overrun ring, bit2 header/dir fail, bit3 read fail en dump */
#define PSOC_EVT_ARMED_TIMEOUT    0x4Bu  /* no llego SYNC dentro del limite; captura abortada y estado restaurado a IDLE */
#define PSOC_EVT_SD_DIAG_STAGE    0x4Cu  /* bits0-6: etapa init SD; bit7: timeout del periférico SPI */
#define PSOC_EVT_SD_DIAG_R1       0x4Du  /* última respuesta R1 recibida de la tarjeta (0xFF=sin respuesta) */
#define PSOC_EVT_SD_DIAG_PINS     0x4Eu  /* pares low/high vistos: MISO[1:0], SCK[3:2], MOSI[5:4], CS[7:6] */
#define PSOC_EVT_LAB_PING         0x4Fu  /* sdprobe modo 7: aviso por I2C en cada k*150 muestras (value = k & 0xFF) */
#define PSOC_EVT_LIVE_DONE        0x50u  /* captura en vivo cerrada; value = total de lotes completos & 0xFF */
#define PSOC_EVT_LIVE_OVERRUN     0x51u  /* el anillo se lleno sin confirmacion del ESP; la captura paro ahi */
#define PSOC_EVT_LIVE_TOTAL1      0x52u  /* bits 8-15 del total; llega antes de LIVE_DONE */
#define PSOC_EVT_LIVE_TOTAL2      0x53u  /* bits 16-23 del total; llega antes de LIVE_DONE */

#define PSOC_CMD_STATUS         0xA5u
#define PSOC_CMD_PGA            0xA6u
#define PSOC_CMD_PGAOUT         0xA8u  /* GEO: ganancia de la etapa PGAout (código 0-8) */
#define PSOC_CMD_PGAVDAC        0xA9u
#define PSOC_CMD_VDAC           0xAAu
#define PSOC_CMD_SETN           0xA3u
#define PSOC_CMD_STOP           0xA4u  /* cierre normal; LOW de SOC no es STOP */
#define PSOC_CMD_PRESTART       0xB1u
#define PSOC_CMD_ACCEPT_EXTERNAL_CAL 0xB0u
#define PSOC_ACCEPT_EXTERNAL_CAL_MAGIC 0xC7u
/* Parametros de calibracion ajustables EN CALIENTE. Dos bytes: p1 = que
 * parametro, p2 = valor. Existe para no tener que regrabar el PSoC por cada
 * numero que se quiera probar; Elias lo aprobo explicitamente el 2026-09-05
 * ("me parece maravilloso que metas todos los comandos posibles para poder
 * probar sin tanta interaccion conmigo").
 *
 *   p1 = 0  tau de la planta, en unidades de 250 ms. 118 = 29,5 s.
 *           Se eligio 250 ms porque tau tiene que entrar en UN byte y el frame
 *           lleva solo dos. 250 ms sobre 29,5 s son 0,85 % de resolucion, un
 *           orden por debajo de la dispersion del propio tau entre ensayos.
 *   p1 = 1  multiplicador de la espera de planta, en decimas de tau. 20 = 2 tau.
 *   p1 = 2  disparar la automedicion de tau (p2 ignorado).
 *
 * El ack devuelve el valor QUE QUEDO, no el que se pidio, para que el que manda
 * se entere si fue rechazado por estar fuera de rango. */
#define PSOC_CMD_CAL_PARAM      0xB2u
#define PSOC_CAL_PARAM_TAU      0u
#define PSOC_CAL_PARAM_MULT     1u
#define PSOC_CAL_PARAM_MEDIR    2u
/*   p1 = 3  espera despues de CADA paso del lazo, en decimas de tau. 10 = 1 tau.
 *           Es distinta de la de arriba: aquella se paga al entrar a la etapa,
 *           esta despues de cada movimiento de la referencia. Sin ella el lazo
 *           mide antes de que la cadena conteste y se va al riel. */
#define PSOC_CAL_PARAM_PASO     3u
/* Unidad del parametro de tau, en ms. */
#define PSOC_CAL_PARAM_TAU_UNIT_MS 250u

#define PSOC_CMD_DEBUG          0xB3u
#define PSOC_CMD_START_NOW      0xB4u
#define PSOC_CMD_CALIBRATE      0xB5u
#define PSOC_CMD_SAVE_EEPROM    0xB6u  /* Guardar config calibración en EEPROM */
#define PSOC_CMD_SELECT_STREAM  0xB7u  /* Param: 0=crudo, 1=filtrado FIR */
#define PSOC_CMD_ADC_SNAPSHOT   0xB8u  /* Reporte diagnostico de ADC por etapa */
#define PSOC_CMD_BLINK_LED      0xB9u  /* Reservado; se acepta sin accion. */
#define PSOC_CMD_ADC_CONFIG     0xBAu  /* Param: 1=ADC_CF_2V5 (±2.5V), 2=ADC_CF_0V512 (±0.512V),
                                          3=ADC_CF_1V024 (±1.024V), 4=ADC_CF_0V625 (±0.625V) */
#define PSOC_CMD_SET_DECIMATION 0xBBu  /* Param: factor de decimación 1..100 (1=sin decimar,
                                          Fs efectiva = 2604/factor). Promedia `factor` muestras
                                          consecutivas del stream ya elegido (raw/FIR) antes de
                                          guardarlas. Solo aceptado en PSOC_IDLE. */
#define PSOC_CMD_SD_STATUS      0xBCu  /* Reservado; ack 0xEE. */
#define PSOC_CMD_SD_TEST        0xBDu  /* Reservado; ack 0xEE. */
#define PSOC_CMD_SD_CAPTURE     0xBEu  /* Reservado; ack 0xEE. */
/* Captura en vivo. Con el modo en 1, la ISR escribe en g_capture_raw como
 * anillo de 512 lotes y el lazo principal pasa cada lote completo al ESP
 * mientras muestrea, sin esperar al final. El ESP confirma con LIVE_ACK lo que
 * ya guardo; sin confirmacion el PSoC retiene en su anillo y, si se llena,
 * para. N = 0 en este modo es "sin limite": termina con la bajada de SYNC.
 *   LIVE_MODE: 1 param, 0 = clasico, 1 = vivo, 2 = vivo con rampa de banco
 *              (indice de muestra en lugar del ADC). Solo IDLE. Ack: modo vigente.
 *   LIVE_ACK:  3 params, [lote lo][lote hi][flags]. Sin flags: el ESP guardo
 *              todo lo anterior a ese lote. LIVE_ACK_REWIND: volver a mandar
 *              desde ese lote. LIVE_ACK_ONE: mandar solo ese lote otra vez. */
#define PSOC_CMD_LIVE_MODE      0xAEu
#define PSOC_CMD_LIVE_ACK       0xAFu
#define PSOC_LIVE_FRAME         0x9Eu
#define LIVE_ACK_REWIND         0x01u
#define LIVE_ACK_ONE            0x02u
#define PSOC_CMD_SD_PROBE       0xADu  /* Reservado, 3 parametros; ack 0xEE. */
/* Param: canal del AMux que se digitaliza en la captura y en el stream
 * (0=PGA/SEo, 1=BP, 2=OPA_SUM, 3=SUM, 4=LP = la senal de siempre).
 * Es una VISTA de diagnostico: no toca el lazo de control, que sigue
 * regulando sobre su propio canal, y no se guarda en EEPROM. 0xFF
 * vuelve al canal de captura configurado. Solo se acepta en IDLE. */
/* Param: segundos de FORZADO del lazo PI (1..255, 0 = cancelar). Durante esa
 * ventana el lazo no se congela por histeresis: corrige a fondo y recien
 * despues vuelve a su operacion normal. Es lo que hay que usar para obligarlo
 * a rehacer el punto de trabajo (cambio de ganancia, toqueteo manual); NO es
 * la calibracion legacy por etapas (PSOC_CMD_CALIBRATE). Solo en IDLE. */
#define PSOC_CMD_FORCE_PI       0xABu

#define PSOC_CMD_VIEW_CHANNEL   0xACu
#define PSOC_VIEW_CHANNEL_NONE  0xFFu

#define PSOC_CMD_SD_READ_BATCH  0xBFu  /* Reservado, 2 parametros; ack 0xEE. */

void psoc_hw_start_analog(uint8 pga_code, uint8 pgavdac_code, uint8 pgaout_code);
void psoc_hw_set_pga(uint8 code);
void psoc_hw_set_pgavdac(uint8 code);
void psoc_hw_set_pgaout(uint8 code);
uint8 psoc_hw_get_pga_code(void);
uint8 psoc_hw_get_pgaout_code(void);
uint16 psoc_hw_pga_gain_x1000(void);
uint16 psoc_hw_pgaout_gain_x1000(void);

/* ==========================================================================
 * Enlace PSoC -> ESP32 (I2C maestro)
 * --------------------------------------------------------------------------
 * En la placa nueva la UART quedó SOLO como RX: el ESP manda comandos por
 * UART y el PSoC contesta/streamea por I2C, donde el PSoC es maestro y el
 * ESP esclavo. Se hizo así porque la UART a 115200 era el cuello de botella
 * del stream de muestras.
 *
 * Toda la salida del firmware (pings, acks, diagnóstico y frames de captura)
 * pasa por psoc_link_put_array(), que reemplaza al viejo UART_PutArray().
 * ========================================================================== */
#ifndef PSOC_LINK_I2C_ADDR
#define PSOC_LINK_I2C_ADDR      0x42u   /* dirección del ESP32 como esclavo I2C */
#endif
/* Frame vivo: cabecera + muestras + dos anclas uint32 + CRC. */
#define PSOC_LINK_MAX_FRAME     103u

void  psoc_link_start(void);
void  psoc_link_put_array(const uint8 *buf, uint16 len);
void  psoc_link_wait_idle(void);
uint8 psoc_link_last_ok(void);

/* Compatibilidad para el servo legacy de calibracion. La calibracion activa
 * usa Timer_1 (modo CAL_TICK, nunca concurrente con los pings) y los helpers
 * de abajo, no un tick periodico de sistema. Timer_3 es el watchdog de
 * captura dedicado (ver mapa de timers en main.c). */
uint32 psoc_now_ticks(void);

void psoc_cal_timer_start(uint32 progress_ms, uint32 watchdog_ms);
void psoc_cal_timer_stop(void);
uint8 psoc_cal_timer_take_progress_due(void);
uint8 psoc_cal_timer_take_watchdog_due(void);

/* Selecciona la ruta de DMA que deja pasar superMaquina: raw directo a RAM
 * (use_filter=0) o ADC->Filter + Filter->RAM (use_filter=1). Con la maquina
 * deshabilitada actua como bypass para calibracion/diagnostico. */
void dma_route_select(uint8 use_filter);

#endif
