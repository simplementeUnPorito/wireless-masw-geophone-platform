# Leva–martillo con suelta y caída libre

Simulación del martillo sísmico accionado por leva: la leva levanta el balancín,
lo **suelta** y el mazo cae **libre** hasta golpear el yunque.

```
python leva_martillo.py                  # simula, dibuja y anima
python leva_martillo.py --sin-animacion  # solo reporte + curvas (más rápido)
python actualizar_excel.py <ruta.xlsx>   # agrega las hojas de anchos/masas
```

Salidas en `salidas/`: `leva_martillo.mp4`, `leva_martillo_curvas.png` y
`perfil_leva.csv` (puntos del perfil en el marco de la leva, listos para
importar como spline en Fusion).

## El mecanismo

- Balancín rígido que pivota en `O = (0,0)`:
  - **brazo del martillo**, largo `Lh`, ángulo `θ` (positivo = mazo arriba);
  - **brazo seguidor**, a `θ + 90°`, con una **cara plana** que pasa por el pivote.
- **Leva** que gira alrededor de `C = (Lt, Ht)` y empuja esa cara plana.

La distancia del centro de la leva a la cara es

```
ρ(θ) = Lt·cos θ + Ht·sin θ
```

que es exactamente la fórmula de la hoja `Calculadora`. Es decir: **ρ es la
función de soporte de la leva**, y de ahí sale todo el perfil.

## Qué estaba mal en la forma de la leva

El perfil original es una curva cerrada continua: la cara del seguidor nunca
pierde el contacto, así que el mazo **baja acompañado** en vez de caer. Para que
caiga libre la leva tiene que apartarse. Los tres cambios:

1. **Ley de subida cicloidal.** Termina con velocidad angular nula, así la caída
   arranca desde el reposo y no hay un tirón al soltar.

2. **Perfil como intersección de semiplanos, no como envolvente suelta.** Para
   cada giro `ψ` se sabe dónde tiene que estar la cara: sobre la ley cicloidal
   durante la subida, y sobre la trayectoria de caída libre (retranqueada
   `holgura` mm) después de soltar. Cada posición define un semiplano
   `{p · m(β) ≤ h}` y la leva es la intersección de todos.

   Esto importa porque **una leva de cara plana tiene que ser convexa**: la cara
   sólo puede tocar la envolvente exterior. Un escalón "a pique" al final de la
   subida —lo intuitivo— no es realizable: la nariz sobresale y la cara la roza
   al bajar. Con la intersección, la nariz se recorta sola justo hasta donde el
   seguidor en caída le permite, y el flanco de escape sale de la propia
   trayectoria de caída.

3. **Dos lazos de convergencia.** Recortar la nariz adelanta el punto de suelta,
   y el punto de suelta define el flanco de escape (lazo interno). Y recortar la
   nariz baja la altura alcanzada, así que la consigna de subida se eleva hasta
   que la altura **real** es la pedida (lazo externo, `rho_extra`).

## Dinámica

Masas e inercias salen de los anchos y espesores (hoja `Anchos y masas`). El
balancín es un péndulo físico:

```
I_O · θ'' = τ(θ) = −g · (S_h·cos θ − S_f·sin θ)
```

El contacto es **unilateral**: la leva sólo puede empujar. Estando en contacto,
seguir a la leva exige la aceleración `θ''_leva`; la gravedad sola da `τ/I_O`.
Cuando `θ''_leva < τ/I_O` haría falta que la leva *tirara* del seguidor —
imposible— así que **ahí se suelta** y empieza la caída libre. Ése es el criterio
correcto; usar un umbral sobre la posición pega el balancín al perfil y da
resultados sin sentido (energía de impacto que no cierra con la disponible).

Control: la energía de impacto simulada coincide con la energía potencial
liberada (35,84 J vs 35,85 J con los valores por defecto).

## Ventana de velocidad de la leva

Hay un rango útil, no un valor libre:

| Condición | Límite |
|---|---|
| La nariz alcanza a apartarse del seguidor: `R·ω² > ρ'(θmax)·\|α(θmax)\|` | **> 26 rpm** |
| El seguidor no se despega solo en la subida (`N ≥ 0`) | **< 52 rpm** |
| El mazo golpea antes de que vuelva la leva | **< 59 rpm** |

Por defecto se usan **45 rpm**.

## Disposición axial (obligatoria)

La nariz de la leva barre **por encima del brazo del martillo**: proyectados
sobre el mismo plano se cruzan. Leva y seguidor comparten plano (ahí hay
contacto); el brazo del martillo va corrido en `z` al menos
`(e_leva + e_brazo)/2`. No es una opción de montaje, es una condición.

## Escala y geometrías

Los STL de `src/mecanica/cad` son prototipos impresos **1:10**. Escalados ×10
confirman la geometría de la hoja: radio máximo de la leva 373 mm (calculado
375) y radio menor ≈ 98 mm (calculado 98,1). Los espesores axiales por defecto
salen de ahí (platos de 10 mm → 100 mm).

## Parámetros

Todos en `Params` (arriba de `leva_martillo.py`), con los mismos nombres que en
el Excel. Los que más mueven el resultado: `holgura`, `psi_rise_deg`,
`n_leva_rpm`, `k_escape` (cuánto más rápido que la gravedad se retira el flanco
de escape; da margen de rpm).
