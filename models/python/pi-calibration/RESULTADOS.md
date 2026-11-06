# Sintonía del PI de autocalibración

El criterio de selección fue lexicográfico: primero mayor fracción de convergencia Monte Carlo antes de 30000 muestras; se descartaron los candidatos que saturaron el DAC en alguna corrida; después se eligió el menor percentil 95 del tiempo de convergencia, seguido por menor sobrepaso. Convergencia significa entrar en la banda y permanecer ahí 240 muestras consecutivas.

## Recomendaciones listas para firmware

| Caso | Kp num/div | Ki num/div | Converge | mediana [muestras] | p95 [muestras] | p95 sobrepaso [counts] | error final mediano [counts] |
|---|---:|---:|---:|---:|---:|---:|---:|
| Etapa 0, PGA 1x | 4/1 | 1/2 | 100.0% | 48 | 228 | 14.0 | 1.0 |
| Etapa 0, PGA 2x | 4/1 | 1/2 | 100.0% | 45 | 187 | 27.0 | 2.0 |
| Etapa 0, PGA 4x | 4/1 | 1/1 | 100.0% | 61 | 156 | 123.0 | 3.0 |
| Etapa 0, PGA 8x | 4/1 | 1/1 | 100.0% | 59 | 138 | 239.0 | 7.0 |
| Etapa 1, Vref_BP | 2/1 | 1/1 | 100.0% | 0 | 1089 | 9.0 | 4.0 |
| Etapa 2, Vref_ADDER | 2/1 | 1/1 | 100.0% | 0 | 278 | 30.0 | 12.0 |
| Etapa 3, Vref_LP | 2/1 | 1/1 | 100.0% | 0 | 122 | 45.0 | 20.0 |

```c
#define CAL_PI_KP_NUM_PGA_1X 4
#define CAL_PI_KP_DIV_PGA_1X 1
#define CAL_PI_KI_NUM_PGA_1X 1
#define CAL_PI_KI_DIV_PGA_1X 2
#define CAL_PI_KP_NUM_PGA_2X 4
#define CAL_PI_KP_DIV_PGA_2X 1
#define CAL_PI_KI_NUM_PGA_2X 1
#define CAL_PI_KI_DIV_PGA_2X 2
#define CAL_PI_KP_NUM_PGA_4X 4
#define CAL_PI_KP_DIV_PGA_4X 1
#define CAL_PI_KI_NUM_PGA_4X 1
#define CAL_PI_KI_DIV_PGA_4X 1
#define CAL_PI_KP_NUM_PGA_8X 4
#define CAL_PI_KP_DIV_PGA_8X 1
#define CAL_PI_KI_NUM_PGA_8X 1
#define CAL_PI_KI_DIV_PGA_8X 1
#define CAL_PI_KP_NUM_BP 2
#define CAL_PI_KP_DIV_BP 1
#define CAL_PI_KI_NUM_BP 1
#define CAL_PI_KI_DIV_BP 1
#define CAL_PI_KP_NUM_ADDER 2
#define CAL_PI_KP_DIV_ADDER 1
#define CAL_PI_KI_NUM_ADDER 1
#define CAL_PI_KI_DIV_ADDER 1
#define CAL_PI_KP_NUM_LP 2
#define CAL_PI_KP_DIV_LP 1
#define CAL_PI_KI_NUM_LP 1
#define CAL_PI_KI_DIV_LP 1
```

## Ajuste de la no linealidad

El ajuste usa una zona muerta con transición softplus, pendiente central libre y una compresión cuadrática suavizada. Los parámetros ajustados son zona muerta=39.57 códigos, ancho=0.25, escala central=1.1094, inicio de compresión=161.18 códigos y factor de compresión=0.4404. El RMSE contra los siete puntos crudos es 603 µV. La curva se extendió en forma impar a los códigos negativos.

![Ajuste de la no linealidad](figuras/ajuste_no_linealidad.png)

## Limitador de un código por muestra

Se aplicó a la etapa 3 una perturbación equivalente a 60 códigos, con el mismo ruido en las dos variantes. Sin limitador la entrada estable se observó a las 135 muestras; con el limitador histórico, no se observó antes de 30000 muestras. Esta prueba de gran señal moderada mide el costo que el limitador imponía cuando el PI pedía un salto legítimo; si no converge también deja visible la incompatibilidad del limitador con la sintonía rápida.

![Comparación del limitador](figuras/comparacion_limitador.png)

## Hipótesis y alcance

- Se ejecutaron 500 corridas por cada uno de los 120 pares Kp-Ki y por cada caso. La semilla es fija para hacer el resultado reproducible.
- El datasheet oficial del CY8C58LP no publica un offset típico tabulado: garantiza 2 mV máximos entre −40 y 70 °C, 2,5 mV en el rango completo, y una deriva máxima de ±30 µV/°C ([Infineon](https://www.infineon.com/assets/row/public/documents/30/49/infineon-psoc-5lp-cy8c58lp-datasheet-datasheet-en.pdf)). Se sorteó uniformemente ±2 mV, una hipótesis conservadora, y una deriva final uniforme de ±150 µV de entrada, equivalente a una excursión térmica de ±5 °C al peor coeficiente.
- Se modeló un operacional efectivo por etapa. En la etapa 0 su offset se multiplica por 1/2/4/8 según el PGA; en las demás, por la ganancia referencia-a-tap suministrada, porque no se informó la ganancia de ruido de cada topología. Ésta es la hipótesis que más conviene reemplazar si se dispone del esquema de ganancias de ruido.
- La ganancia de planta varía 3% RMS entre placas virtuales. La no linealidad ajustada del IDAC se aplica a todas las etapas y se escala por los µV/código medidos de cada una.
- El filtro tiene τ=30 muestras y el ruido blanco posterior al filtro es 19 µV RMS. El ADC se cuantiza a 19.073 µV/count.
- Como no se especificó una banda muerta numérica, se usó para cada caso medio del mayor salto de salida entre códigos enteros más 3σ de ruido. Esto evita exigir al PI un error menor que la resolución física del actuador. Los valores resultantes fueron:

| Caso | banda [counts] | banda en error_dac |
|---|---:|---:|
| Etapa 0, PGA 1x | ±5 | ±0.05086 |
| Etapa 0, PGA 2x | ±7 | ±0.07121 |
| Etapa 0, PGA 4x | ±10 | ±0.10173 |
| Etapa 0, PGA 8x | ±17 | ±0.17293 |
| Etapa 1, Vref_BP | ±9 | ±0.09155 |
| Etapa 2, Vref_ADDER | ±26 | ±0.26449 |
| Etapa 3, Vref_LP | ±39 | ±0.39673 |

- La planta analógica fuera del FIR se considera instantánea. El comando se redondea al entero más cercano y se satura en ±255; la integral se congela dentro de banda y usa anti-windup condicional.
- La generación completa tardó 348.1 s en esta máquina.

## Figuras del barrido y trazas

### Etapa 0, PGA 1x

![Mapa Etapa 0, PGA 1x](figuras/mapa_stage0_pga1.png)

![Traza Etapa 0, PGA 1x](figuras/traza_stage0_pga1.png)

### Etapa 0, PGA 2x

![Mapa Etapa 0, PGA 2x](figuras/mapa_stage0_pga2.png)

![Traza Etapa 0, PGA 2x](figuras/traza_stage0_pga2.png)

### Etapa 0, PGA 4x

![Mapa Etapa 0, PGA 4x](figuras/mapa_stage0_pga4.png)

![Traza Etapa 0, PGA 4x](figuras/traza_stage0_pga4.png)

### Etapa 0, PGA 8x

![Mapa Etapa 0, PGA 8x](figuras/mapa_stage0_pga8.png)

![Traza Etapa 0, PGA 8x](figuras/traza_stage0_pga8.png)

### Etapa 1, Vref_BP

![Mapa Etapa 1, Vref_BP](figuras/mapa_stage1_bp.png)

![Traza Etapa 1, Vref_BP](figuras/traza_stage1_bp.png)

### Etapa 2, Vref_ADDER

![Mapa Etapa 2, Vref_ADDER](figuras/mapa_stage2_adder.png)

![Traza Etapa 2, Vref_ADDER](figuras/traza_stage2_adder.png)

### Etapa 3, Vref_LP

![Mapa Etapa 3, Vref_LP](figuras/mapa_stage3_lp.png)

![Traza Etapa 3, Vref_LP](figuras/traza_stage3_lp.png)

## Robustez frente a la constante del filtro, y qué se grabó al final

`simular_pi.py` fija `FILTER_TAU_SAMPLES = 30`, y ese 30 es una **suposición**:
el firmware lee muestras ya filtradas por el FIR de hardware y su respuesta
efectiva no se midió. Una sintonía que sólo converge con ese τ no sirve para
grabarla en un firmware que además no se puede probar en la placa. `robustez_tau.py`
barre τ ∈ {10, 30, 100, 300} y se queda sólo con lo que converge con todos.

Hacía falta también porque en este PI **Kp = 1 es deadbeat**: el error ya viene
expresado en códigos suponiendo ganancia unitaria y el término se divide por la
ganancia de la etapa, así que `Kp = 4` pide cuatro veces la corrección que anula
el error de un saque. Con un lazo que tiene retardo de filtro eso es candidato a
oscilar, y aceptarlo sin verificarlo hubiera sido negligente.

**Resultado: aguanta.** Las cuatro combinaciones de la etapa 0 convergen el
100 % con los cuatro τ, y `Kp=4, Ki=1/2` es además la más rápida en el peor τ
(mediana 577 a 648 muestras contra 1268 a 1440 del deadbeat con `Ki=1/4`). No
oscila porque el PI es **posicional respecto de una base fija**, no incremental:
un P alto da transitorio pero no se compone consigo mismo.

Las etapas 1 a 3 convergen en 0 muestras con cualquier candidato y cualquier τ,
porque su banda muerta es ancha y el punto de partida ya cae adentro. Ahí el
barrido de τ no discrimina nada y su "elegido" es simplemente el primero de la
lista: **no hay que leerlo como una preferencia.** Para esas etapas manda la
grilla con perturbación real de la sección anterior.

Lo que quedó grabado en las tablas del firmware:

| Etapa | Kp | Ki | De dónde sale |
|---|---:|---:|---|
| `GEO_PGA`, `HAMMER_PGA` | 4/1 | 1/2 | Las dos corridas coinciden; robusta con todos los τ y la más rápida en el peor caso. |
| `GEO_BP`, `GEO_SUM`, `GEO_LP`, `HAMMER_LP` | 2/1 | 1/1 | Grilla con perturbación real; el barrido de τ no discrimina estas etapas. |

Sin verificar en la placa: el KitProg se desconectó y el PSoC no se pudo grabar.
