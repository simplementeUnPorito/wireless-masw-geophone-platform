# CWT-Morlet vs FFT/Park — prueba exploratoria sobre Canchita

Prueba **offline**, solo para ver si conviene. **No se toco una sola linea de
`geophone_scope/`**: todo vive en `tmp/cwt_exp/`. La ruta FFT/Park de la app
queda intacta por construccion.

## Datos

Gather real ya construido por la propia UI, leido de
`data/processed/Canchita/field_review_masw_state.npz`
(`masw_time` / `masw_distances` / `masw_matrix`): alineado por martillo,
apilado por distancia, interpolado a base comun. No se duplico nada de la
logica de alineacion ni de QC; solo se aplico `common_finite_window(..., t_min=0)`
igual que hace `set_group_data`.

- 21 canales, **10 a 50 m**, dx = 2 m, apertura 40 m (arreglo completo).
- Registro comun sin NaN desde t=0: 9448 muestras (0 a 9,26 s), fs = 1020 Hz.
- Grillas: c 30-300 m/s (FFT paso 0,1 m/s como la app; CWT paso 1 m/s), f 8-50 Hz.
- CWT con los parametros recomendados: n_cycles 6, n_sigma 4, f_step 1 Hz,
  top_energy_fraction 0,15, percentil 95, normalizacion `frequency_max`.

## Validacion previa (Tests 2 y 3 del design notes)

Ricker propagandose a 120 m/s con nuestra geometria y fs: ambas rutas devuelven
**120,0 m/s** en 20-50 Hz. La implementacion de referencia esta bien portada.

## Resultado

| ruta | banda | cresta [m/s] | IQR [m/s] | contraste |
|---|---|---|---|---|
| FFT / Park | 10-20 Hz | 81,8 | **46,0** | 0,53 |
| FFT / Park | 20-35 Hz | 73,3 | 11,1 | 0,60 |
| FFT / Park | 35-50 Hz | 80,4 | **27,9** | 0,59 |
| CWT / Morlet | 10-20 Hz | 84,0 | **1,5** | 0,32 |
| CWT / Morlet | 20-35 Hz | 79,5 | 13,2 | 0,30 |
| CWT / Morlet | 35-50 Hz | 79,0 | **0,0** | 0,30 |

IQR = dispersion de la cresta dentro de la banda (menor = cresta mas estable).
Contraste = 1 - media/max por fila.

Ojo con el IQR: la CWT corrio con paso de c de 1 m/s y la FFT con 0,1 m/s. La
caida de 46 a 1,5 m/s en 10-20 Hz sobrevive de sobra a esa asimetria, pero el
0,0 de 35-50 Hz refleja en parte la grilla gruesa mas una imagen muy suavizada
(un mapa suave tiene argmax estable casi por construccion). Lo que sostiene el
argumento no es el 0,0 sino que ambas rutas coinciden en el valor (79 vs 80 m/s).

**Las dos rutas coinciden en la rama principal (73 a 80 m/s).** La diferencia
esta en la calidad de la imagen, no en la respuesta.

- **A favor de la CWT:** la cresta es mucho mas estable fuera de 20-35 Hz.
  En 10-20 Hz el IQR cae de 46 a 1,5 m/s y en 35-50 Hz de 27,9 a 0. La imagen
  FFT esta llena de franjas de interferencia y el argmax salta entre lobulos
  laterales; la CWT da una banda continua y suave en toda la banda 8-50 Hz.
- **En contra de la CWT:** rango dinamico pobre. El piso de la imagen es 0,21 y
  el pico 0,29. Ese 0,21 es exactamente 1/sqrt(21), el suelo estadistico de una
  suma de 21 fasores de fase aleatoria: **no es un bug, es el suelo teorico**.
  Al normalizar por fila el fondo queda en 0,75 y la imagen se ve lavada.
  Se corrige en display restando el piso por fila (tercer panel de la figura);
  el argmax no cambia.
- **Costo: 201 s contra 0,8 s, x238.** Con paso de c 10 veces mas grueso que el
  de la FFT.

### Por que pasa esto

La FFT/Park usa un fasor por (frecuencia, canal), sin promediado temporal: el
valor fluctua fuerte, lo que da mucho moteado y contraste alto, pero tambien una
cresta que salta. La CWT promedia la coherencia sobre ~1400 muestras temporales,
lo que suprime la fluctuacion: imagen suave y cresta estable, pero el piso
converge a su valor esperado 1/sqrt(N) en vez de bajar a casi cero. Es un canje
de **rango dinamico por estabilidad**.

## Hipotesis descartadas en el camino

- *Saturacion de amplitud por el registro largo*: falso, solo se satura el 5 % y
  la seleccion del 15 % temporal mas energetico cae donde esta la energia
  (mediana ~0,8 s). Ojo: eso vale hasta ~35 Hz; a 40 Hz las muestras
  seleccionadas se reparten por todo el registro (0 a 9,26 s) aunque la mediana
  siga en 0,76 s.
- *Participacion escasa de canales en c equivocada* (la trampa del §12 del
  design notes, resurgiendo dentro del score): falso, N efectivo es ~18 de 21 a
  **toda** velocidad.
- *Que la ganancia sea solo gateo temporal implicito*: la FFT restringida a
  0-1,5 s da practicamente lo mismo que la FFT completa (72,5 contra 73,3 m/s,
  IQR igual). El registro largo no es lo que ensucia la imagen FFT.

## Sobre el 62-64 m/s del design notes

No aplica a este gather. Ese numero salio de un arreglo de ~10 a 34 m a
fs 2929 Hz; aca es 10 a 50 m a 1020 Hz. No se uso como criterio.

## Archivos

- `sanity_synthetic.py` — Tests 2 y 3 (120 m/s).
- `compare_canchita.py` — comparacion principal.
- `figura_final.py` — figura de 3 paneles desde `resultados.npz`.
- `comparacion_final.png`, `fft_vs_cwt_canchita.png`, `resultados.npz`, `log.txt`.
