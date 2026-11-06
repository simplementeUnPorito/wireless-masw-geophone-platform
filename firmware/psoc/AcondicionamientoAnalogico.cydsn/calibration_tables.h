#ifndef CALIBRATION_TABLES_H
#define CALIBRATION_TABLES_H

#include "calibration.h"
#include "filter_coeffs.h"
/* PSOC_ADC_NATIVE_FS_HZ: la espera de planta se pide en milisegundos y se
 * convierte a muestras, asi que hace falta la Fs. */
#include "psoc_adc.h"

#if PSOC_HW_CLASS != PSOC_HW_GEO
#error "calibration_tables.h es solo GEO"
#endif

/* Agregador de calibracion activo.
 *
 * La calibracion vigente es PI-only: el PI lee el DC desde el Filter de
 * hardware cargado con FIR_calibration.h, y al cerrar cada etapa puede probar
 * un unico LSB de VDAC para quedarse con el lado que mejore el error. Los
 * parametros ajustables viven por etapa en:
 *   - calibration_tables_geo_pga.h
 *   - calibration_tables_geo_bp.h
 *   - calibration_tables_geo_sum.h
 *   - calibration_tables_geo_lp.h
 *
 * La busqueda binaria y el servo lento se borraron: el PI es el unico
 * algoritmo. */

#ifndef CAL_TARGET_1V_COUNTS
#define CAL_TARGET_1V_COUNTS 52429L
#endif

/* ==========================================================================
 * LA VENTANA DONDE LA LECTURA ES DE VERDAD UNA MEDIDA DEL TAP
 *
 * El ADC no avisa cuando lo que devuelve no significa nada. Medido el
 * 2026-09-05: con la cadena contra el riel de abajo, ch3 informaba 39.190
 * cuentas de forma estable, y esas cuentas equivalen a -2,6 V contra masa, que
 * es imposible. El ADC NO estaba saturado -39.190 de 131.072 es el 30 % de su
 * rango-, asi que ningun chequeo de rango numerico lo detecta. Lo mas probable
 * es que se este violando el rango de modo comun del buffer de entrada.
 *
 * Consecuencia para el lazo: por fuera de esta ventana la realimentacion no
 * puede funcionar, no porque el actuador no tenga autoridad sino porque la
 * medida no depende del tap. Un PI ahi adentro empuja contra un numero fijo.
 * Se vio: 42 pasos del ADDER con la lectura clavada en 39.182..39.199.
 *
 * Los limites salen de la recta banco->real verificada con tester, en el unico
 * lugar donde esa recta esta anclada: 0 V contra masa y Vdda.
 *
 *     0 V   -> 880,4 mV de banco -> 880,4 mV / 19,0735 uV por cuenta = 46.158
 *     Vdda  -> 1122,7 mV de banco                                    = 58.862
 *     Vref  -> 1001,5 mV de banco                                    = 52.507
 *
 * El margen deja afuera los bordes, donde la etapa ya no transmite aunque la
 * lectura todavia signifique algo.
 * ========================================================================== */
#ifndef CAL_VENTANA_MIN_COUNTS
#define CAL_VENTANA_MIN_COUNTS 46158L
#endif
#ifndef CAL_VENTANA_MAX_COUNTS
#define CAL_VENTANA_MAX_COUNTS 58862L
#endif
/* 25 mV de banco, el mismo margen que usa el banco desde Python. */
#ifndef CAL_VENTANA_MARGEN_COUNTS
#define CAL_VENTANA_MARGEN_COUNTS 1311L
#endif

#ifndef CAL_TARGET_1V5_COUNTS
#define CAL_TARGET_1V5_COUNTS 78644L
#endif

/* ==========================================================================
 * Conversiones entre dominios. TODO EN ENTEROS.
 * --------------------------------------------------------------------------
 * Hay tres dominios distintos y confundirlos es el error clasico: 127 codigos
 * de IDAC no son 127 counts de ADC ni 127 uV. Las conversiones se hacen SIEMPRE
 * con estas macros y en int64, nunca con un cociente precalculado: uV por count
 * da 19,073 y redondearlo a 19 mete un 0,4 % de error sistematico en el lazo.
 *
 *   codigo de IDAC  ->  uV en la referencia   : x CAL_IDAC_UV_PER_LSB
 *   count de ADC    ->  uV en el tap          : x CAL_ADC_SPAN_UV / CAL_ADC_LEVELS
 *   count de ADC    ->  codigo de IDAC        : las dos de arriba encadenadas
 *
 * Numeros de ESTA placa, medidos, no del datasheet de la portadora JitX:
 *   IDAC8 en 0..31,875 uA con 1/8 uA por bit sobre R = 15 kOhm
 *   -> 125 nA x 15 kOhm = 1875 uV por codigo.
 *   Con polaridad, el rango util es +-255 codigos = +-478 mV de autoridad.
 * ========================================================================== */
#ifndef CAL_IDAC_UV_PER_LSB
#define CAL_IDAC_UV_PER_LSB 1875L
#endif

/* Span del ADC en uV. Se guarda en uV y no en mV para no perder resolucion al
 * dividir por los 262144 niveles. */
#ifndef CAL_ADC_SPAN_UV
#define CAL_ADC_SPAN_UV 5000000L
#endif

#ifndef CAL_ADC_LEVELS
#define CAL_ADC_LEVELS 262144L
#endif

/* Denominador de la conversion count -> codigo de IDAC. Se deja como macro para
 * que quede a la vista que son las dos conversiones encadenadas y no un numero
 * magico: 262144 x 1875 = 491.520.000, o sea 98,304 counts por codigo. */
#define CAL_COUNTS_PER_IDAC_CODE_NUM (CAL_ADC_LEVELS * CAL_IDAC_UV_PER_LSB)
#define CAL_COUNTS_PER_IDAC_CODE_DEN (CAL_ADC_SPAN_UV)

/* Cuantos counts vale un milivoltio en el tap: para los objetivos de las
 * etapas, que se escriben en mV porque asi se piensan. */
#define CAL_COUNTS_PER_MV ((CAL_ADC_LEVELS * 1000L) / CAL_ADC_SPAN_UV)

/* Salida diferencial signed de 18 bits: -2^17 .. 2^17-1. */
#ifndef CAL_ADC_SIGNED_MIN_COUNTS
#define CAL_ADC_SIGNED_MIN_COUNTS (-(CAL_ADC_LEVELS / 2L))
#endif

#ifndef CAL_ADC_SIGNED_MAX_COUNTS
#define CAL_ADC_SIGNED_MAX_COUNTS ((CAL_ADC_LEVELS / 2L) - 1L)
#endif

/* Rango con signo del IDAC. Sale de psoc_hw.h para que haya una sola verdad. */
#define CAL_IDAC_SIGNED_MAX ((int16)PSOC_IDAC_SIGNED_MAX)

/* Definir esta macro (o pasarla por flag de compilador) fuerza Delta_i=1 en
 * todas las etapas, saltandose el margen de banda muerta de abajo. Uso: test
 * A1 de la revision (distinguir banda-muerta vs velocidad de convergencia).
 * Dejar comentado en builds normales. */
/* #define CAL_PI_FORCE_MIN_DEADBAND */

#ifndef CAL_PI_DEADBAND_MIN_COUNTS
#define CAL_PI_DEADBAND_MIN_COUNTS 1L
#endif

/* El FIR de calibracion tiene ganancia DC uno y 128 taps. Tras cambiar AMux o
 * DAC hacen falta exactamente N muestras nuevas antes de realimentar otra
 * correccion. Esperar 512/2048 muestras solo repetia informacion ya asentada;
 * corregir antes de N mezcla dos codigos distintos y vuelve oscilatorio al PI. */
#ifndef CAL_PI_FIR_SETTLE_SAMPLES
#define CAL_PI_FIR_SETTLE_SAMPLES FILTER_FIR_NTAPS
#endif

/* Limitador de pendiente del PI, en codigos por muestra. CERO = sin limite,
 * que es el valor correcto y el que se usa.
 *
 * Estaba en 1, y eso no era una proteccion sino un bug: con un solo codigo por
 * muestra el PI nunca aplicaba su propia ley de control, la dominaba el
 * limitador. Una etapa que necesitaba moverse 84 codigos tardaba 84 muestras
 * como piso aunque el PI pidiera llegar de una, y encima la integral seguia
 * cargando mientras tanto. Se deja la macro por si alguna etapa alguna vez
 * necesita limitar la pendiente de verdad, pero el default es no limitar. */
#ifndef CAL_PI_MAX_DAC_STEP_PER_SAMPLE
#define CAL_PI_MAX_DAC_STEP_PER_SAMPLE 0u
#endif

#ifndef CAL_PI_INTEGRAL_LIMIT
#define CAL_PI_INTEGRAL_LIMIT 8000000L
#endif

/* -------------------------------------------------------------------------
 * ESPERA DE LA PLANTA. Concepto nuevo, no es un ajuste de CAL_PI_SETTLE_*.
 *
 * CAL_PI_SETTLE_SAMPLES_* vacia el FIR y son 128 muestras: ese numero siempre
 * estuvo BIEN. Lo que faltaba es esperar a que la CADENA ANALOGICA se asiente
 * despues de que una etapa de aguas arriba movio su referencia.
 *
 * El polo lento tiene nombre: C1 = 680 uF contra R4 = 43 k en la entrada del
 * pasabanda. tau = 29,2 s del esquematico, 31,3 s medidos en la placa el
 * 2026-09-03 (docs/hardware_recuperacion_saturacion_2026-09-03.txt). A 2604 Hz
 * eso son ~81.500 muestras, que es por lo que los campos tuvieron que pasar de
 * uint16 a uint32: en 16 bits no entra ni un tau. */
/* --- LOS DOS NUMEROS QUE ELIAS PIDIO PODER CAMBIAR, LOS DOS uint16 ---------
 *
 * Pedido textual del 2026-09-05: "Deja el codigo para que pueda cambiar la tau
 * como un define un unsigned uint16, pero por ahora usa 2 tau".
 *
 * Por eso tau se expresa en MILISEGUNDOS y no en muestras: 29.500 ms entra
 * comodo en uint16 (techo 65.535), mientras que en muestras son 76.818 y no
 * entra. Las muestras se calculan en uint32 en tiempo de ejecucion, que es
 * donde tienen que estar. */

#ifndef CAL_PI_TAU_MS
/* 29,5 s MEDIDOS. El tau salio de TRES caminos independientes que coinciden:
 *   R4*C1 = 43k x 680 uF = 29,2 s del esquematico;
 *   31,3 s del decaimiento tras saturar (2026-09-03);
 *   26,4 a 33,4 s, media 29,5 s, en los seis pares (etapa, tap) de la matriz de
 *   acople (2026-09-04).
 * Se usa el de la matriz por ser el mas directo. Ver docs/MEDICIONES_2026-09-04.md
 *
 * OJO: es el tau de BANCO, a ~19 C. C1 es un electrolitico y en campo la
 * temperatura va de 8 a 32 C en la misma semana (medido con Open-Meteo el
 * 2026-09-05), asi que este numero NO sirve como constante fija de campo. Por
 * eso existe la automedicion: el nodo mide su propio tau y pisa esta variable.
 * La decision de Elias fue explicita: NO corregir por temperatura, sino medir
 * tau y ajustar con lo medido. */
#define CAL_PI_TAU_MS 29500u
#endif

#ifndef CAL_PI_PLANT_SETTLE_TAU_X10
/* Multiplicador de tau, en decimas, para poder pedir 0,5 tau o 2,5 tau sin
 * flotante. CERO = sin espera de planta, que era el comportamiento hasta el
 * 2026-09-04.
 *
 * EN 20 (= 2 tau) POR DECISION DE ELIAS del 2026-09-05: "2tau y 20mV es lo
 * maximo que aceptamos pero si llegamos a mejores rangos maravilloso". O sea
 * que 2 tau es el TECHO del presupuesto de tiempo, no un objetivo; si una
 * estrategia consigue el error pedido con menos, mejor.
 *
 * Lo que da el modelo ya calibrado contra la placa, con el lazo secuencial:
 *     sin esperar  17,5 mV en 2 s      <- reproduce los -18 mV observados
 *     1 tau         2,09 mV en 119 s
 *     2 tau         0,47 mV en 237 s
 * De 2 tau en adelante no mejora. */
#define CAL_PI_PLANT_SETTLE_TAU_X10 20u
#endif

/* Muestras que dura un tau, derivadas del tau en ms. En uint32 porque a 2604 Hz
 * un tau son ~76.818 muestras y en uint16 no entra: ese fue exactamente el bug
 * silencioso que se arreglo el 2026-09-04. */
#ifndef CAL_PI_STEP_SETTLE_TAU_X10
/* ESPERA DESPUES DE CADA PASO DEL LAZO, en decimas de tau. 10 = 1 tau.
 *
 * Es distinta de CAL_PI_PLANT_SETTLE_TAU_X10: aquella se paga una vez al entrar
 * a la etapa, esta despues de cada movimiento de la referencia. Sin ella el
 * lazo vuelve a medir 30 ms despues de mover -cuando la cadena todavia no
 * reacciono- y se va al riel; medido el 2026-09-05.
 *
 * Un tau deja el 37 % del transitorio sin ver, y esta bien: lo ve el paso
 * siguiente. Es lo mismo que hace el procedimiento desde la PC, que converge.
 */
#define CAL_PI_STEP_SETTLE_TAU_X10 10u
#endif

#define CAL_PI_TAU_SAMPLES_FROM_MS(ms)     (((uint32)(ms) * (uint32)PSOC_ADC_NATIVE_FS_HZ) / 1000UL)

#ifndef CAL_PI_TAU_SAMPLES
#define CAL_PI_TAU_SAMPLES CAL_PI_TAU_SAMPLES_FROM_MS(CAL_PI_TAU_MS)
#endif

#ifndef CAL_PI_PLANT_SETTLE_SAMPLES_DEFAULT
/* Se divide ANTES de multiplicar para no desbordar: 76.818/10 x 20 = 153.636.
 * Al reves serian 1,5 millones, que entra igual, pero la forma dividida es la
 * que sigue entrando si alguien sube el multiplicador a 10 tau. */
#define CAL_PI_PLANT_SETTLE_SAMPLES_DEFAULT     ((CAL_PI_TAU_SAMPLES / 10UL) * (uint32)CAL_PI_PLANT_SETTLE_TAU_X10)
#endif

#ifndef CAL_PI_LOCK_N_MAX
#define CAL_PI_LOCK_N_MAX 4096u
#endif

#ifndef CAL_PI_DEFAULT_TIMEOUT_SAMPLES
#define CAL_PI_DEFAULT_TIMEOUT_SAMPLES 30000u
#endif

/* 10 ms/tick; se deja alto para que el timeout real lo maneje el PI por etapa
 * y no el watchdog global del firmware.
 *
 * 150.000 ticks = 1500 s. Con las esperas correctas y las dos pasadas que pide
 * la secuencia LP-ADDER-LP, una calibracion honesta son ~950 s nominales. Este watchdog tiene que atajar una calibracion COLGADA, no una que
 * espera lo que la fisica pide. Con tau = 30 s esta cadena no se puede calibrar
 * en menos de varios minutos: es un resultado, no un defecto. */
#ifndef CAL_WATCHDOG_TICKS
#define CAL_WATCHDOG_TICKS 150000UL
#endif

#include "calibration_tables_geo_pga.h"
#include "calibration_tables_geo_bp.h"
#include "calibration_tables_geo_sum.h"
#include "calibration_tables_geo_lp.h"

#ifndef CAL_ADC_CAPTURE_CHANNEL
#define CAL_ADC_CAPTURE_CHANNEL PSOC_AMUX_CH_LP
#endif

#if !defined(VDAC_ref_PGA_DEFAULT_DATA)
    #error "AnalogGeo requiere el componente VDAC_ref_PGA."
#endif
#if !defined(VDAC_Ref_Sum_DEFAULT_DATA)
    #error "AnalogGeo requiere el componente VDAC_Ref_Sum."
#endif
#if !defined(VDAC_ref_LP_DEFAULT_DATA)
    #error "AnalogGeo requiere el componente VDAC_ref_LP."
#endif

/* Los componentes se llaman VDAC_* y esta bien: el bloque es un IDAC8, pero
 * con la resistencia a Vref forma un DAC de TENSION hecho a mano. Eso es lo que
 * ve la etapa analogica. Lo que cambia respecto de un VDAC8 de verdad es el
 * escalon (1875 uV en vez de 16 mV) y que el signo lo da polarity_reg en vez
 * del propio codigo. El orden signo-antes-que-magnitud lo garantiza
 * psoc_hw_idac_apply_polarity(). */
static void cal_vdac_geo_pga(int16 value)
{
    VDAC_ref_PGA_SetValue(psoc_hw_idac_apply_polarity(0u, value));
}
#if defined(VDAC_ref_BP_DEFAULT_DATA) || defined(CY_DVDAC_VDAC_ref_BP_H)
static void cal_vdac_geo_bp(int16 value)
{
    VDAC_ref_BP_SetValue(psoc_hw_idac_apply_polarity(1u, value));
}
#endif
static void cal_vdac_geo_sum(int16 value)
{
    VDAC_Ref_Sum_SetValue(psoc_hw_idac_apply_polarity(2u, value));
}
static void cal_vdac_geo_lp(int16 value)
{
    VDAC_ref_LP_SetValue(psoc_hw_idac_apply_polarity(3u, value));
}

/* DOS ACTUADORES SOBRE EL MISMO TAP, y el emparejamiento NO es la diagonal.
 *
 * Medido en la placa el 2026-09-05, en uV por codigo sobre el tap final LPo
 * (antes ch3, desde el mapa de seis entradas ch4), que es el tap que se
 * captura y el unico cuyo error importa para esta secuencia:
 *
 *     ADDER -> LPo   3823        <- GRUESO: recorre toda la excursion
 *     LP    -> LPo    525        <- FINO: los ultimos milivoltios
 *     BP    -> LPo   1002        }  no son actuadores del LP:
 *     PGA   -> LPo   1026 x gan  }  son PERTURBACIONES
 *
 * EL LP NO SE PUEDE CENTRAR CON SU PROPIA REFERENCIA. A PGA x50 quedaba contra
 * el riel y ni -255 ni +255 lo sacaban de ahi, porque el ADDER le mete 7,3
 * veces mas de lo que el propio LP puede compensar. Hay que centrarlo DESDE el
 * ADDER y dejarle al LP el ajuste fino, que es donde su resolucion sirve y la
 * del ADDER -3,8 mV por codigo- no alcanzaria.
 *
 * Y LAS DE AGUAS ARRIBA HAY QUE DEJARLAS QUIETAS. A x50 un solo codigo del PGA
 * mueve el LP mas de un volt: no son actuadores, son perturbaciones. Perseguir
 * el objetivo nominal en ch0 costo 718 mV en el LP y lo mando al riel, y la
 * corrida del firmware del 2026-09-05 termino con ch0 en -2,47 V y ch2 contra
 * el riel por exactamente eso.
 *
 * El costo de no tocarlas: ch0 queda ~865 mV de Vref a x50. NO es saturacion
 * -le quedan 1,55 V hasta masa- y Elias lo acepto: "conseguí lo mejor que se
 * pueda nomás, no debe saturar y listo".
 *
 * Ver docs/MEDICIONES_2026-09-05.md, secciones 9 y 12.
 *
 * LAS CUATRO ETAPAS SIGUEN EN LA TABLA AUNQUE SOLO DOS SE CALIBREN. La tabla es
 * tambien el mapa de actuadores del instrumento de laboratorio: recortarla a dos
 * filas dejo al autotest sin poder escribir los IDAC del PGA y del BP, en
 * silencio, y cada ensayo empezaba desde un estado distinto. El campo
 * `en_secuencia` es lo que distingue "existe" de "se calibra".
 */
static const PsocCalStage g_psoc_cal_stages[] = {
    /* Presentes para el instrumento, FUERA de la secuencia: a x50 un solo
     * codigo de estas mueve el LP mas de un volt. */
    { "GEO_PGA",    PSOC_AMUX_CH_PGA, CAL_TARGET_COUNTS_GEO_PGA, CAL_DIRECTION_GEO_PGA, CAL_DAC_CENTER_GEO_PGA, CAL_DAC_MAX_CHANGE_GEO_PGA, CAL_DAC_MAX_CHANGE_NEG_GEO_PGA, cal_vdac_geo_pga, 0u, 0u },
#if defined(VDAC_ref_BP_DEFAULT_DATA) || defined(CY_DVDAC_VDAC_ref_BP_H)
    { "GEO_BP",     PSOC_AMUX_CH_BP, CAL_TARGET_COUNTS_GEO_BP,  CAL_DIRECTION_GEO_BP,  CAL_DAC_CENTER_GEO_BP,  CAL_DAC_MAX_CHANGE_GEO_BP, CAL_DAC_MAX_CHANGE_NEG_GEO_BP,  cal_vdac_geo_bp,  0u, 0u },
#endif
    /* EL ADDER PRIMERO, y ahora se sabe por que puede.
     *
     * Estuvo un rato al reves, sobre una conclusion mia equivocada. La historia
     * completa vale la pena porque el error fue de metodo, no de calculo:
     *
     *   1. La trayectoria del lazo mostro 42 pasos del ADDER sin que el tap del
     *      LP se moviera, y conclui que la saturacion del LP cortaba el camino.
     *   2. Un ensayo en lazo abierto lo confirmo hasta -128: el propio tap del
     *      ADDER recorrio 1,73 V y el del LP no se movio nada. Y el LP a rango
     *      completo, +255, tampoco se sacaba a si mismo.
     *   3. Pero -128 no era un limite fisico: era CAL_DAC_MAX_CHANGE_GEO_SUM.
     *      Extendiendo el barrido, a -144 el tap del LP se movio por primera
     *      vez -de 748,0 a 765,6 de banco-, y el procedimiento desde la PC que
     *      SI centra la cadena usa -191.
     *
     * O sea: el LP esta saturado y NO responde nada hasta que la contribucion
     * del ADDER cruza un umbral cerca de -135 codigos; de ahi en adelante
     * responde. El firmware se quedaba un paso corto de ese umbral por un clamp
     * simetrico que nadie habia pedido. La leccion es la de siempre en este
     * proyecto: un limite del instrumento se estaba leyendo como un limite del
     * mundo.
     *
     * Con el lado negativo abierto y el rescate en lazo abierto, el orden
     * natural vuelve a ser el correcto: el ADDER recorre la excursion y el LP
     * hace los ultimos milivolts, donde su resolucion de 525 uV por codigo sirve
     * y los 3823 del ADDER no alcanzarian. */
    /* TODO(cal-bp-guard-opa-sum): en una estrategia futura, optimizar BPo
     * (PSOC_AMUX_CH_BP) y usar OPA_SUMo (PSOC_AMUX_CH_OPA_SUM) como restriccion
     * anti-saturacion antes de aceptar el paso hacia SUMo. Por ahora se
     * conserva exactamente la secuencia validada y solo se desplaza LPo. */
    { "GEO_SUM_LP", PSOC_AMUX_CH_LP, CAL_TARGET_COUNTS_GEO_LP,  CAL_DIRECTION_GEO_SUM, CAL_DAC_CENTER_GEO_SUM, CAL_DAC_MAX_CHANGE_GEO_SUM, CAL_DAC_MAX_CHANGE_NEG_GEO_SUM, cal_vdac_geo_sum, 1u, 0u },
    { "GEO_LP",     PSOC_AMUX_CH_LP, CAL_TARGET_COUNTS_GEO_LP,  CAL_DIRECTION_GEO_LP,  CAL_DAC_CENTER_GEO_LP,  CAL_DAC_MAX_CHANGE_GEO_LP, CAL_DAC_MAX_CHANGE_NEG_GEO_LP,  cal_vdac_geo_lp,  1u, 1u },
};

#define PSOC_CAL_STAGE_COUNT ((uint8)(sizeof(g_psoc_cal_stages) / sizeof(g_psoc_cal_stages[0])))

#endif
