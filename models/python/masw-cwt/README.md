# MASW — CWT-Morlet / S-transform vs FFT-Park

Experimento **offline** sobre el gather real de Canchita. No modifica nada de
`Tesis-interfaces-python` (`geophone_scope/`): la ruta FFT/Park de la app queda
intacta. Lee el gather ya procesado por la UI desde
`data/processed/Canchita/field_review_masw_state.npz`, asi que no duplica la
logica de alineacion por martillo, apilado por distancia ni QC de duplicados.

## Resultados

- `RESULTADOS.md` — comparacion FFT/Park vs CWT-Morlet (primera parte).
- `RESULTADOS_CURVA.md` — combinacion de campanas, mejor imagen y curva final.

## Orden de ejecucion

Los scripts encuentran la raiz del repo solos (buscan `.gitmodules` hacia arriba).

```
python sanity_synthetic.py     # Tests 2 y 3: onda a 120 m/s, ambos metodos
python compare_canchita.py     # FFT vs CWT, arreglo completo   (~4 min)
python corrida_fina.py         # grillas finas, 3 metodos       (~4 min)
python corrida_g2.py           # campana 2026-07-03 (10-36 m)   (~1 min)
python corrida_combinada.py    # combinar las dos campanas      (~2 min)
python mejor_imagen.py         # 6 imagenes -> mejor_imagen.npz (~2 min)
python curva_presentacion.py   # curva final (usa el npz, instantaneo)
```

`mejor_imagen.npz` esta versionado (1,1 MB) para poder rehacer la curva y las
figuras sin repetir las corridas caras.

## Modulos

- `tf_slant_stack.py` — Morlet y S-transform (Stockwell) con el mismo scorer.
  Desviaciones respecto del prototipo documentadas en el docstring
  (`time_decimation`, conversion de fase de la S-transform a fase local).
- `cwt_morlet_masw_reference.py` — implementacion de referencia recibida, sin tocar.

`curva_final.py` / `curva_final2.py` / `curva_final3.py` son las iteraciones del
seguidor de cresta (argmax -> continuidad -> modo fundamental con dispersion
normal). La version buena es `curva_presentacion.py`; las otras quedan porque
documentan por que hizo falta cada restriccion.
