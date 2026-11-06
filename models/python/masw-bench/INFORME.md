# Benchmark del pipeline MASW — qué mejoró de verdad y qué no

Trabajo sobre `data/raw/Canchita` (607 golpes, 21 offsets de 10 a 50 m, dx = 2 m).
**El baseline queda intacto**: `imaging.park` llama a
`geophone_scope.masw_dispersion.phase_shift_dispersion_image`, no la
reimplementa, y no se modificó nada dentro de `geophone_scope/`.

Todo es configurable por bloque y se puede activar o desactivar.

---

## Resumen ejecutivo

| bloque | qué gana | evidencia |
|---|---|---|
| Corrección de distancias | geometría correcta del arreglo | 58 golpes mal asignados |
| QC sin umbral de SNR | conserva la apertura completa | rechazo 63 % → 22 % |
| Alineación fina | marginal | jitter 0,3–13 ms según offset |
| Apilado | marginal sobre imagen Park | Park usa solo fase |
| Mute | marginal | mejora suavidad, no reproducibilidad |
| **`pws_mu1` (imaging)** | **pico/fondo 2,5 → 6,6; cresta 9 → 7 m/s** | métricas + sintético |
| **Picker DP** | **desvío bootstrap 73 → 3,8 m/s** | bootstrap |
| Polaridad entre offsets | reproducibilidad 5,7 → 1,3 m/s | control 12/12 + sintético |
| HRLRT | **rechazado** | sesgo +10,6 m/s, máx 177 |
| Kalman | **rechazado** | desvío bootstrap 63–173 m/s |

---

## 1. Hallazgos de datos (corrigen el dato, no solo lo miden)

### 1.1 Distancias mal asignadas — 58 golpes en 5 carpetas

`discover_dataset` leía 30 m donde el nombre de carpeta y la anotación del
usuario decían 26 o 28 m. Se resuelve por **voto de mayoría** entre tres
fuentes (nombre de carpeta, metadata, anotación). En 5 carpetas gana
nombre+anotación; en `muestras34metros_` gana nombre+metadata y la anotación
es la que discrepa.

Efecto: los golpes por offset pasaron de 5–59 a **20–38**. El bin de 30 m
absorbía golpes de 26 y 28 m, o sea la geometría del arreglo estaba deformada.

### 1.2 El QC no debe rejar por SNR absoluto

Primer intento: umbral de 3 dB. Rechazaba el 63 % y **eliminaba por completo
los offsets de 42 a 50 m**, o sea la apertura del tendido.

Medición: a 42–50 m el SNR de banda ancha es ~0 dB **pero la correlación con
la referencia del offset sigue en 0,5–0,6**. Hay señal repetible enterrada en
ruido, que es exactamente el régimen donde apilar sirve (mejora ~√N).

El SNR se mide, se reporta y lo usan los apilados ponderados, pero no es reja.
Se rechaza por: cobertura incompleta, saturación, correlación casi nula, y
outliers robustos por MAD **dentro** del offset. Rechazo final: 22 % (preset
core), 6,6 % (preset largo).

### 1.3 Procedencia de la validación

Las anotaciones del usuario son autoridad para trigger y polaridad
(`geo_flip`). Cada golpe queda etiquetado: **423 `usuario`, 184 `software`**,
9 rechazados por el usuario y respetados. Se usa todo; el tag permite separar
en el análisis sin descartar dato.

---

## 2. Lo que NO mejoró (resultados negativos, documentados)

### 2.1 HRLRT — afila mucho y corre la cresta

Sobre sintético dispersivo con `c(f) = 70 + 900/f`:

| método | error medio | error abs máx | pico/fondo |
|---|---|---|---|
| park | −0,0 | 4,3 | 11,9 |
| cwt_stockwell | −1,2 | 5,0 | 10,3 |
| pws_mu1 | −1,6 | 30,2 | 71,4 |
| **hrlrt** | **+10,6** | **177,1** | **123,2** |

HRLRT da el mejor contraste de todos y el peor sesgo. Es el riesgo exacto que
había que verificar: **nitidez no es exactitud**. No se recomienda.

En el camino se encontró y corrigió un error de signo propio: el kernel de
Radon debe ser `exp(-i·ω·x·p)`; con el signo invertido la imagen enfoca en
112 m/s en vez de 90.

### 2.2 Kalman — suavidad cosmética

| picker | suavidad | desvío bootstrap |
|---|---|---|
| simple | 99,91 | — |
| continuity | 15,45 | — |
| **dp** | 5,98 | **3,6–6,8 m/s** |
| kalman | **0,23** | **63–173 m/s** |

El Kalman parecía el mejor picker por lejos (suavidad 0,23). Su desvío de
bootstrap lo desmiente: suaviza a través del ruido y aterriza en cualquier
lado. Es literalmente el caso que el criterio anticipaba — cresta finísima que
cambia radicalmente al quitar golpes. **Rechazado.**

### 2.3 CWT — no reproduce el resultado visual en este pipeline

Con QC y alineación aplicados, sobre el mismo gather:

| método | c(12–30 Hz) | desvío bootstrap | pico/fondo | runtime |
|---|---|---|---|---|
| park | 87,0 | 3,58 | 2,5 | 0,03 s |
| **pws_mu1** | 97,0 | **3,76** | **6,6** | 0,04 s |
| pws_mu2 | 96,0 | 6,59 | 14,7 | 0,04 s |
| cwt_stockwell | 89,0 | **18,03** | 1,8 | **554 s** |

La CWT es **menos reproducible** que Park y `pws_mu1`, y 4 órdenes de magnitud
más lenta. **Se conserva** como rama de comparación, como se pidió, pero por
estas métricas no es la recomendada para este dataset.

Salvedad honesta: `pico/fondo` y `fwhm` **no son directamente comparables**
para la CWT, porque su salida es una coherencia con piso 1/√N (ver
`../masw_cwt/RESULTADOS.md`), no una amplitud. El desvío de bootstrap sí es
comparable, porque mide la reproducibilidad de la curva y es independiente de
la normalización.

### 2.4 Apilado y mute — aporte marginal

Los apilados casi no cambian la imagen Park, y tiene sentido: Park usa solo la
fase y descarta la amplitud. Sobre `pws_mu1` la diferencia entre `mean`,
`median`, `trimmed20`, `corr_w` y `pws1` está en el ruido (desvío bootstrap
4,6–6,8). El mute mejora la suavidad de la cresta pero no la reproducibilidad.

---

## 3. Polaridad entre offsets

`prep.polarity_signs` homogeneiza dentro de cada offset. Faltaba el otro
nivel: un offset entero invertido respecto de sus vecinos.

**Primer intento fallido, documentado en el código:** corregir el moveout x/c
y correlacionar cada offset con la mediana. El test de control (inyectar
inversiones conocidas) lo rechaza: con inversiones en 14/30/44 detectaba
10/12/16/34/44/46/48. Dos razones — en un medio dispersivo la forma de onda
cambia con la distancia, y elegir signos que maximizan coherencia para después
medir coherencia es **circular** (la métrica mejora siempre).

**Método correcto:** una inversión es un desfase de π **constante en
frecuencia**; un error de tiempo da un desfase que crece con ω. Se ajusta el
espectro cruzado de offsets contiguos, `C(f) = U_{j+1}·conj(U_j)`, con una
recta en ω ponderada por |C|; la ordenada al origen vale 0 o π. **Control:
12/12 correctos.**

Sobre datos reales la confianza es baja (media 0,30) y la mitad de los pares
contiguos son dudosos, casi todos en offsets lejanos con SNR ~0 dB. La
validación se hizo con métricas independientes:

- **bootstrap** (no es lo que el detector optimiza): desvío 5,70 → 1,30 m/s.
- **sintético con verdad conocida**: la corrección converge siempre al mismo
  resultado (error medio −4,54, máx 19,00) sin importar qué inversiones se
  inyecten, y ese resultado coincide con la referencia sin inversiones
  (−4,09 / 19,00).

**Caveat que hay que declarar:** al corregir, c(12–30 Hz) pasa de 97 a 120 m/s,
y el 24 % de los puntos queda pegado al límite de aliasing (contra 5 % sin
corregir). Parte de la mejora de reproducibilidad **es artefacto de
saturación** contra ese borde — una cresta pegada al límite es perfectamente
reproducible sin significar nada. El 76 % restante no lo es.

---

## 4. Límite físico del arreglo

Con dx = 2 m el Nyquist espacial exige λ ≥ 2·dx = 4 m, o sea **c ≥ 4·f**. La
rama fundamental (~85–120 m/s) cruza ese límite alrededor de 21–30 Hz. Por
encima, la curva solo se sostiene por continuidad de fase.

Profundidad de investigación: acotada por λmax ≈ apertura a 1,5·apertura =
40 a 60 m, o sea 20 a 30 m **en el mejor caso teórico**. La curva medida llega
a λ ≈ 10 m (profundidad ~5 m). **Vs30 no es alcanzable con esta geometría**;
no es cuestión de procesamiento. Para ampliar la banda hay que reducir el
espaciado, no alargar el tendido ni dar más golpes.

---

## 5. Pipeline recomendado

```
alineación   : trigger + fina sub-muestra (mismo offset, acotada a 20 ms)
QC           : cobertura + saturación + correlación + MAD dentro del offset
               (sin umbral de SNR absoluto)
polaridad    : dentro del offset siempre; entre offsets solo con conf >= 0.4
               y declarando el caveat de saturación
apilado      : mean (los robustos no aportan de forma medible)
mute         : pre-trigger
imaging      : pws_mu1
picker       : dp
```

Defendible para tesis o paper: la corrección de distancias, el criterio de QC,
el picker DP con validación por bootstrap, `pws_mu1` como imaging, y los dos
resultados negativos (HRLRT y Kalman) — que son aportes en sí mismos porque
documentan trampas concretas con evidencia.

---

## 6. Archivos

| archivo | bloque |
|---|---|
| `shots.py` | carga por golpe, anotaciones, corrección de distancia |
| `prep.py` | remuestreo, QC, alineación fina |
| `stacks.py` | 8 apilados |
| `mute.py` | soft mute con taper |
| `imaging.py` | park / cwt / pws / hrlrt |
| `metrics.py` | métricas de imagen |
| `picking.py` | 4 pickers |
| `bootstrap.py` | reproducibilidad y leave-one-out |
| `polaridad.py` | polaridad entre offsets + test de control |
| `test_sintetico.py` | verificación con verdad conocida |
| `run_bench.py` | ablation |
| `figuras.py` | figuras comparativas |

Salidas en `cache/` (`bench.csv`, `boot.csv`, `qc_shots_*.csv`) y `figuras/`.
