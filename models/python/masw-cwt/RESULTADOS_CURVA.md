# Mejor imagen y curva de dispersion obtenible con lo medido — Canchita

Trabajo **offline**, en `tmp/cwt_exp/`. **No se modifico nada de `geophone_scope/`**,
asi que la app sigue comportandose igual.

## 1. Cuantos datos hay realmente

Verificado, no supuesto:

- `raw/Canchiga` (79 carpetas) y `raw/Canchita_2` (13) son **subconjuntos de
  `raw/Canchita`**: la union de las tres da 92, que es lo que tiene Canchita sola.
  Misma cancha, misma medicion, guardada por triplicado.
- `<DATA_DIR>/Canchita.zip` es la campana del 2026-07-03 (29 capturas, 10-36 m).
  Tambien esta contenida en Canchita.
- De las 92 carpetas, el gather usa 62 (4 fechas: 07-03, 07-06, 07-07, 07-08).
  De las 30 restantes, **28 estan marcadas como duplicado byte-identico** por el
  QC de la app. Quedan 2 sin usar: una captura de 50 m (ya hay 11) y
  `muestra_20260703_120505`, que no tiene distancia en el nombre.

**Conclusion: no hay mas dato independiente que sumar.** El cuello de botella no
es la cantidad de datos.

## 2. Como se combino

Dos campanas ya procesadas por la app (alineadas por martillo, apiladas por
distancia, interpoladas a base comun):

- `g1` 21 canales, 10-50 m
- `g2` 14 canales, 10-36 m  (la del ZIP)

Correlacion mediana entre ambas: 0,46 -> parcialmente independientes, hay algo
que aportar. **Cuatro distancias (12, 32, 34 y 36 m) estan invertidas en
polaridad entre campanas**; apilarlas sin corregir cancelaba senal. Se corrigio
signo por correlacion y ganancia por RMS.

Tres geometrias (`g1`, `g2`, y `c35` = las dos como canales separados con
offsets repetidos) x dos estimadores (FFT/Park y S-transform) = 6 imagenes,
llevadas a una grilla f-c comun y combinadas.

La **media aritmetica de las 6** gano por suavidad de la cresta y energia media
sobre la curva. La media geometrica da mas contraste pero angosta la cresta de
forma cosmetica y pierde apoyo.

## 3. Que dio

Curva del modo fundamental, seguida por programacion dinamica con dispersion
normal (c no creciente en f) impuesta como restriccion dura:

| f [Hz] | c [m/s] | estado |
|---|---|---|
| 10-14 | 136 | sin aliasing |
| 15 | 108 | sin aliasing |
| 18-21 | 86 | sin aliasing |
| 25 | 78 | por continuidad |
| 30-42 | 72 | por continuidad |
| 48 | 64 | por continuidad |

Suavidad 2,62 | energia media de la imagen sobre la curva 0,82.
Profundidad indicativa (lambda/2): 0,7 a 6,8 m.

## 4. El limite real: el espaciado, no la apertura

Con dx = 2 m el Nyquist espacial es lambda >= 2dx = 4 m, o sea **c >= 4f**. La
rama cae por debajo de ese limite a partir de ~21 Hz. Por encima de eso la curva
se sigue **por continuidad** (desenvolvimiento de fase en el espacio), que es
legitimo pero hay que declararlo: no es una medicion independiente punto a punto.

**Solo 10-21 Hz es estrictamente no aliaseado.** Para extender esa banda hacia
arriba habria que reducir el espaciado, no aumentar la apertura ni sumar golpes.

## 5. Decisiones tomadas y por que

- **Ventana de 2,15 s** en vez de 9,26 s: es el solapamiento comun entre las dos
  campanas. Ademas la imagen FFT mejora mucho — el registro largo solo agrega
  ruido tardio.
- **Piso de velocidad 47 m/s**: a velocidad baja el moveout de la apertura de
  40 m se come mas del 40 % del registro y el score se calcula con pocas
  muestras. Sin ese piso el seguidor caia en una banda de artefacto en ~35 m/s.
- **Normalizacion por fila con el piso restado** en todas las imagenes: sin eso
  la S-transform se ve lavada (su piso es 1/sqrt(N), el suelo estadistico de
  sumar N fasores de fase aleatoria).

## 6. Limitaciones a declarar en la presentacion

1. Las 6 imagenes **no son independientes** entre si (comparten datos), asi que
   el promedio suprime menos artefactos de lo que suprimiria con muestras
   realmente independientes.
2. La restriccion de dispersion normal es un **supuesto fisico**, no un
   resultado. Si el sitio tuviera una inversion de velocidad, la esconderia.
3. La curva por encima de 21 Hz depende de continuidad, no de medicion directa.
4. El arreglo es **sintetico**: se movieron pocos sensores entre golpes. No es
   equivalente a una adquisicion multicanal simultanea.

## 7. Archivos

- `curva_presentacion.py` -> `curva_presentacion.png`, `curva_final.json`
- `mejor_imagen.py` -> `mejor_imagen.npz`, `busqueda_mejor_imagen.png`
- `corrida_combinada.py`, `corrida_fina.py`, `corrida_g2.py`
- `tf_slant_stack.py` (Morlet + S-transform, copia experimental)
- `RESULTADOS.md` (comparacion FFT vs CWT, primera parte del trabajo)
