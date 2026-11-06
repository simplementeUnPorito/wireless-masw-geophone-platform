# Plan de la última adquisición MASW

Documento de planificación cuantitativa para la campaña final. Todas las
cuentas están hechas a la vista. Lo que es estimación se marca como tal y se
dice sobre qué base se estimó. Lo que no se sabe está en §11 con la forma
concreta de medirlo.

Reproducibilidad de las cuentas: los números de este documento salen de
aritmética elemental que se muestra en cada tabla, más dos cálculos sobre el
dataset existente (§1.3 cadencia de campo, a partir de los timestamps de las
carpetas de `data/raw/Canchita`).

---

## 0. La tesis del documento, en una frase

**Hoy la apertura sobra y lo que falta es energía a baja frecuencia.** Todo el
plan se ordena a partir de eso: primero se mide si existe señal utilizable
debajo de 8 Hz, y recién después se decide la geometría. Alargar el tendido sin
ganar bajas frecuencias no aporta un solo metro de profundidad.

---

## 1. De dónde se parte

### 1.1 Geometría y resultado actuales

| dato | valor |
|---|---|
| arreglo | sintetizado moviendo un solo geófono |
| dx | 2 m |
| offsets | 10 a 50 m, 21 posiciones |
| apertura L | 40 m |
| golpes totales | 607 (≈ 28,9 por offset) |
| banda útil real | 10–50 Hz (verificada por 5 caminos) |
| mejor z confiable | ≈ 11 m (soporte de longitud de onda) |
| Vs30 | no alcanzable |

### 1.2 El hallazgo que reordena las prioridades

De HALLAZGOS §10.1, la longitud de onda **efectivamente invertida** en los tres
finalistas, contra el techo que le permitía la máscara (`metrics.resolvable_mask`
usa λ ≤ 1,5·L):

| sub-arreglo | L [m] | λ techo perm. = 1,5·L | λ real invertida | uso del techo |
|---|---|---|---|---|
| park 22–42 | 20 | 30,0 | 21,5 | 72 % |
| cwt_stockwell 22–46 | 24 | 36,0 | 22,0 | 61 % |
| cwt_stockwell 18–50 | 32 | 48,0 | 20,4 | 43 % |

λ real se queda en 20–22 m **cualquiera sea L** (20, 24 o 32 m). Si la apertura
fuese el cuello de botella, λ crecería con L. No crece.

La cuenta directa: para sostener λ = 22 m alcanza con

    L ≥ 22 / 1,5 = 14,7 m   (convención permisiva)
    L ≥ 22 / 1,0 = 22,0 m   (convención conservadora)

y el tendido tiene L = 40 m. O sea que hay **2,7× de apertura de sobra** con la
regla permisiva y **1,8×** con la conservadora.

**Consecuencia**: λ = c(f)/f está limitada por f_min, no por L. Con c ≈ 170 m/s
a 7 Hz, λ = 170/7 = 24,3 m → z = 12,1 m, que es exactamente el orden del ~11 m
medido. El dato dice que el arreglo está trabajando contra el límite de
frecuencia baja, no contra el de apertura.

Esto **no** contradice el punto 8 de HALLAZGOS ("el cuello de botella sigue
siendo dx"): dx es el cuello de botella del extremo ALTO de la banda (aliasing
a ~21 Hz). f_min es el cuello de botella del extremo BAJO, que es el que fija la
profundidad. Son dos cuellos distintos y hay que atacarlos por separado.

### 1.3 Cuánto cuesta realmente un dato de campo (medido)

Se extrajeron los timestamps de las carpetas `muestraNN_M_AAAAMMDD_HHMMSS` de
`data/raw/Canchita` (NN = offset, M = número de golpes) y se midió el intervalo
entre carpetas consecutivas del mismo día, descartando intervalos < 1 min
(carpetas duplicadas por exportación) y > 25 min (pausas). Quedaron 25 pares,
368 golpes, 4,96 h.

| estadístico | valor |
|---|---|
| tiempo total / golpe (bruto) | 48,5 s |
| mediana de dt por offset | 12,2 min |
| dt mediana con N ≥ 18 golpes (11 casos, N mediana 20) | 12,18 min |
| dt mediana con N < 18 golpes (14 casos, N mediana 10) | 12,33 min |
| regresión dt = n·t_golpe + t_offset | t_golpe = 3,1 s, t_offset = 669 s |
| **R² de esa regresión** | **0,005** |

**El número de golpes no explica nada del tiempo de campo.** Duplicar los
golpes de 10 a 20 no cambia la mediana del tiempo por offset (12,33 → 12,18
min). El costo está en el offset: mover y replantar el geófono, rearmar,
esperar la autocalibración, verificar.

Modelo de planificación que se usa en todo este documento, con el costo por
golpe acotado hacia arriba (si t_golpe fuera 30 s, 20 golpes costarían 10 min y
el bin de N=20 estaría 10 min por encima del de N=10; no lo está):

    T ≈ N_offsets × (720 s + n × t_golpe)
    t_golpe ≈ 5 s   con martillo (golpe + registro + transferencia)
    t_golpe ≈ 30 s  con peso caído (izar + soltar + recuperar)   [ESTIMACIÓN]

Caveat honesto: los offsets con pocos golpes vienen sobre todo de la sesión del
07/07, que fue la más accidentada (muchas carpetas abortadas). Eso sesga hacia
arriba el tiempo de los N bajos y podría estar enmascarando un t_golpe real algo
mayor. La cota superior de t_golpe ≪ 30 s sigue siendo firme.

**Corolario operativo, que es contraintuitivo**: los golpes son casi gratis y
los offsets son caros. La palanca de tiempo NO es recortar golpes; es recortar
offsets.

### 1.4 Instrumental (verificado en el repo)

| elemento | dato | fuente |
|---|---|---|
| geófono | SM-24, f_n = 4,5 Hz | bitácora 2026-04-17 |
| acondicionamiento GEO | Geófono → **HPF** → PGAgain (0–24 dB) → ADC ΔΣ 18 bit | `AcondicionamientoAnalogico.cydsn/README.md` |
| HPF, corte de diseño | **6,5 Hz** | bitácora 2026-04-17/18 — **VERIFICAR en la placa actual** |
| acondicionamiento HAMMER | PGA + Opa_ref_PGA → Opa_LP → ADC — **sin HPF** | mismo README |
| fs | 2929 Hz (dataset Canchita), 1020 Hz (firmware nuevo), 2604 Hz nativo | `metadata.json`, README |
| largo de registro | 3,0 s en Canchita; `max_buf_secs` = 10; 27,6 s validado con encadenado a SD | `metadata.json`, memoria del proyecto |
| notch | 50 Hz | `metadata.json` |
| **receptores simultáneos** | **1 GEO (`geo1_s2`) + 1 HAMMER (`hammer_s1`)**, `n_slaves` = 2 | `metadata.json` |
| puntas de martillo | TLD086D20: gris 170 Hz, marrón 250 Hz, roja 650 Hz, negra 1600 Hz (−3 dB) | `analisis_modelo.m:47` |

Dos consecuencias que aparecen ya acá y se desarrollan abajo:

- Hay **un solo receptor**. ReMi, ESAC y SPAC clásico requieren registro
  simultáneo en varios receptores y por lo tanto **son imposibles hoy** (§7.3).
- Las cuatro puntas tienen su corte por encima de 170 Hz, o sea **muy afuera**
  de la banda 3–50 Hz. La elección de punta es irrelevante para bajas
  frecuencias (§9.1).

---

## 2. La cuenta de profundidad

Criterio: `inversion.profundidad_confiable` devuelve `lambda_max / 2` como
soporte físico, y `metrics.resolvable_mask` acota λ ≤ 1,5·L. Combinando:

    z_max = λ_max / 2        y        λ_max = k · L,  con k = 1,5 (permisiva) o k = 1,0 (conservadora)
    ⇒ L_requerida = 2 · z / k

| z objetivo [m] | L mínima, k = 1,5 [m] | L mínima, k = 1,0 [m] |
|---|---|---|
| 10 | 13,3 | 20,0 |
| **15** | **20,0** | **30,0** |
| **20** | **26,7** | **40,0** |
| 25 | 33,3 | 50,0 |
| **30** | **40,0** | **60,0** |
| **40** | **53,3** | **80,0** |
| 80 | 106,7 | 160,0 |

Nota metodológica de HALLAZGOS §5-quater y §10.1: estas L son **necesarias, no
suficientes**. Con L = 40 m el tendido actual ya cumple el requisito permisivo
para z = 30 m y aun así entrega z ≈ 11 m, porque λ real no llega. Además la
implementación usa margen (λ ≤ 0,97 · 1,5 · L) para que la cresta no se apoye en
el borde de la máscara, así que la L efectiva es ~3 % mayor que la de la tabla.

### 2.1 Cruce con la frecuencia: cuánta banda baja hace falta

Datos medidos: c ≈ 170 m/s a 7 Hz, c ≈ 85 m/s a 15 Hz, meseta 80–90 m/s entre
15 y 50 Hz.

**SUPUESTO DECLARADO — extrapolación por debajo de 7 Hz.** No hay dato medido
debajo de 7 Hz. Se usan dos ramas que acotan el problema:

- **E1 (conservadora)**: c satura en 170 m/s para f < 7 Hz. Equivale a suponer
  que no hay material más rápido debajo del que ya se muestrea a 7 Hz.
- **E2 (optimista)**: la ley de potencia ajustada a los dos anclas medidas
  continúa. Con c(7) = 170 y c(15) = 85:

      n = ln(170/85) / ln(15/7) = 0,6931 / 0,7621 = 0,9095
      A = 170 · 7^0,9095 = 997,8
      c(f) = 997,8 · f^−0,9095       [chequeo: c(7) = 170,0 ; c(15) = 85,0 ✓]

Como λ = c(f)/f y c crece al bajar f, λ crece como f^−1,91, o sea **casi con el
cuadrado del período**, mucho más rápido que 1/f.

| f [Hz] | c E1 | λ E1 | z E1 | c E2 | λ E2 | z E2 |
|---|---|---|---|---|---|---|
| 10 | 122,9 | 12,3 | 6,1 | 122,9 | 12,3 | 6,1 |
| 8 | 150,6 | 18,8 | 9,4 | 150,6 | 18,8 | 9,4 |
| 7 | 170,0 | 24,3 | 12,1 | 170,0 | 24,3 | 12,1 |
| 6 | 170,0 | 28,3 | 14,2 | 195,6 | 32,6 | 16,3 |
| 5 | 170,0 | 34,0 | 17,0 | 230,9 | 46,2 | 23,1 |
| 4 | 170,0 | 42,5 | 21,2 | 282,8 | 70,7 | 35,4 |
| 3 | 170,0 | 56,7 | 28,3 | 367,4 | 122,5 | 61,2 |
| 2 | 170,0 | 85,0 | 42,5 | 531,2 | 265,6 | 132,8 |

**Cota de credibilidad de E2**: c ≈ 0,92 · Vs del semiespacio muestreado. E2 a
3 Hz pide c = 367 m/s, o sea Vs ≈ 400 m/s en profundidad. El perfil invertido
hoy da un fondo de 150–170 m/s, pero eso mismo es inconsistente con haber
medido c = 170 m/s a 7 Hz (que ya exige Vs ≥ 170/0,92 = 185 m/s). O sea: hay
material más rápido del que la inversión actual resuelve, pero cuánto más
rápido **no se sabe**. E2 se declara creíble hasta ~5 Hz y **no verificado**
debajo de eso. La verdad está entre E1 y E2.

### 2.2 Frecuencia mínima necesaria para cada objetivo

Invirtiendo: f = c/λ para E1, y f = (A/λ)^(1/(1+n)) para E2.

| λ objetivo [m] | z [m] | f necesaria E1 (c = 170) | f necesaria E2 | c implícita en E2 |
|---|---|---|---|---|
| 22 (lo que hay hoy) | 11,0 | 7,73 Hz | 7,37 Hz | 162 m/s |
| 30 | 15,0 | 5,67 Hz | 6,27 Hz | 188 m/s |
| 40 | 20,0 | 4,25 Hz | 5,39 Hz | 216 m/s |
| 50 | 25,0 | 3,40 Hz | 4,80 Hz | 240 m/s |
| **60 (Vs30)** | **30,0** | **2,83 Hz** | **4,36 Hz** | 262 m/s |
| 80 | 40,0 | 2,12 Hz | 3,75 Hz | 300 m/s |
| 160 | 80,0 | 1,06 Hz | 2,61 Hz | 417 m/s |

**Respuesta directa a la pregunta del enunciado**: para λ = 60 m hacen falta
entre **2,8 y 4,4 Hz**, con c entre 170 y 262 m/s. Y en paralelo, L ≥ 40 m
(permisiva) o ≥ 60 m (conservadora).

---

## 3. Presupuesto de enlace a baja frecuencia

Esta es la cuenta central del plan: cuántos dB faltan y de dónde salen.

### 3.1 Costo de la cadena analógica

Modelo declarado: SM-24 con f_n = 4,5 Hz y amortiguamiento ζ = 0,7 (**SUPUESTO
— el ζ real depende del shunt, verificar**), en serie con el HPF RC de diseño de
1 polo a 6,5 Hz. Respuesta relativa a la banda plana:

    |H_geo(f)| = r² / √((1−r²)² + (2ζr)²),  r = f/4,5
    |H_hp(f)|  = (f/6,5) / √(1 + (f/6,5)²)

| f [Hz] | geófono [dB] | HPF [dB] | **total [dB]** |
|---|---|---|---|
| 3 | −7,76 | −7,55 | **−15,32** |
| 4 | −4,07 | −5,61 | **−9,68** |
| 5 | −2,11 | −4,30 | **−6,40** |
| 6 | −1,12 | −3,37 | **−4,49** |
| 8 | −0,36 | −2,20 | **−2,57** |
| 10 | −0,14 | −1,53 | **−1,67** |
| 15 | −0,02 | −0,75 | **−0,77** |

Lectura: **el HPF de 6,5 Hz cuesta más que el geófono en toda la banda que
interesa**. Es la pieza del sistema que más directamente se opone al objetivo, y
es la más barata de cambiar (dos componentes pasivos). Bajar ese corte a ~2 Hz
recupera 4,3 dB a 5 Hz y 7,6 dB a 3 Hz sin tocar nada más.

Está a la vista que el número anterior es de DISEÑO. **Verificarlo en la placa
actual es la tarea 0 del plan** (§11, U1).

### 3.2 Presupuesto completo

Referencia 0 dB = respuesta en la banda plana, con un golpe de mazo actual y
**sin apilar**.

| término | a 5 Hz | a 3 Hz | base del número |
|---|---|---|---|
| cadena analógica | −6,4 dB | −15,3 dB | §3.1, DISEÑO — verificar |
| fuente: peso 40 kg / 2 m vs mazo | +14,0 dB | +14,0 dB | §9.2, momento |
| apilado n = 16 | +12,0 dB | +12,0 dB | 10·log₁₀(16) |
| jitter 1,46 ms | −0,00 dB | −0,00 dB | §8.2 |
| **saldo vs. banda plana sin apilar** | **+19,6 dB** | **+10,7 dB** | suma |

Es decir: con la fuente mejorada y 16 apilados, a 5 Hz se está ~20 dB **por
encima** del nivel de referencia de la banda plana de un golpe suelto, y a 3 Hz
todavía ~11 dB por encima. Eso hace plausible el objetivo de 5 Hz y deja 3 Hz en
el borde. Lo que la cuenta **no** incluye es el piso de ruido ambiental a esas
frecuencias, que es exactamente lo que mide la prueba T1 de §7.1 y que crece al
bajar f (microsismos, viento, tráfico).

Filtro inverso: el repo tiene el camino de compensación determinística
(`filtroInversoPrueba.m`, y el manejo declarado del pasa-altos sub-10 Hz de
`kalman_deconv`). Es legítimo **por encima del piso de ruido y no antes**:
amplifica señal y ruido por igual. Necesita el arreglo de la fuente y del HPF
primero; no los reemplaza.

---

## 4. Escenario A — PROFUNDO (20–80 m)

### 4.1 ¿Es posible con martillo?

| objetivo | z [m] | λ [m] | f mín. E1 | f mín. E2 | L mín. perm. | L mín. cons. | veredicto |
|---|---|---|---|---|---|---|---|
| A-viable | 20 | 40 | 4,25 Hz | 5,39 Hz | 26,7 m | 40 m | **plausible** |
| A-estirado | 25 | 50 | 3,40 Hz | 4,80 Hz | 33,3 m | 50 m | plausible con peso caído |
| Vs30 | 30 | 60 | 2,83 Hz | 4,36 Hz | 40,0 m | 60 m | **al límite, no comprometer** |
| A-nominal | 40 | 80 | 2,12 Hz | 3,75 Hz | 53,3 m | 80 m | improbable |
| A-nominal | 80 | 160 | 1,06 Hz | 2,61 Hz | 106,7 m | 160 m | **descartado** |

**Los 80 m se descartan por tres razones independientes, cualquiera de ellas
suficiente:**

1. Frecuencia: hace falta 1,1–2,6 Hz. La cadena analógica ya cuesta −15,3 dB a
   3 Hz con el HPF de diseño; a 1 Hz el geófono SM-24 solo (sin HPF) aporta
   20·log₁₀[(1/4,5)²/√((1−(1/4,5)²)²+(2·0,7/4,5)²)] ≈ −26 dB. No hay apilado
   razonable que compense eso (26 dB ⇒ N = 400 golpes por offset).
2. Apertura: L ≥ 107 m (permisiva) o 160 m (conservadora). Con dx = 4 m eso son
   27 a 41 offsets → 5,4 a 8,2 h **solo de mudanza**, sin contar golpes.
3. Fuente: un impulso de martillo o de peso caído no tiene el momento necesario.
   Ver §9.2: llegar a 1–2 Hz con relación señal-ruido usable es territorio de
   vibrador o de método pasivo, no de fuente impulsiva liviana.

**Lo defendible es apuntar a z = 20–25 m**, o sea duplicar lo logrado. Vs30
queda declarado como fuera de alcance salvo que la validación de §7 devuelva
energía coherente a 3 Hz, cosa que sería un resultado en sí mismo.

### 4.2 Diseño de la línea profunda (línea P)

Idea de diseño, y es el punto no obvio: **la línea profunda no necesita la banda
alta**, porque solo va a picar entre 3 y 10 Hz, donde λ ≥ 17 m. Entonces puede
usar un dx **más grueso** que el actual, y eso divide por dos la cantidad de
offsets para la misma apertura, que es donde está el costo (§1.3).

Con dx = 4 m: λ_min = 2·dx = 8 m; el aliasing entra a c/8, o sea 10,6 Hz con
c = 85 m/s y 18,8 Hz con c = 150 m/s. La banda objetivo 3–10 Hz está entera del
lado sano.

| parámetro | línea P (completa) | línea P (medio día) |
|---|---|---|
| dx | 4 m | 4 m |
| offset mínimo | 20 m | 28 m |
| offset máximo | 76 m | 72 m |
| N offsets | 15 | 12 |
| apertura L | 56 m | 44 m |
| λ resoluble | 8 a 84 m (perm) / 56 m (cons) | 8 a 66 m (perm) / 44 m (cons) |
| z techo del arreglo | 42 m (perm) / 28 m (cons) | 33 m (perm) / 22 m (cons) |
| fuente | peso caído | peso caído |
| golpes por offset | 16 hasta 40 m, 24 desde 44 m (§8.3) | 12 |
| **tiempo** | 6·(720+16·30) + 9·(720+24·30) = 20160 s = **5,6 h** | 12·(720+12·30)/3600 = **3,6 h** |

**Condición obligatoria de proceso**: pasabajos anti-alias a 12–15 Hz **antes**
de la transformada. Con dx = 4 m la energía de 20–50 Hz (λ = 1,7 a 4,3 m) está
severamente aliaseada y se pliega sobre la zona de interés. Sin ese filtro la
línea P es basura interpretable, que es peor que ninguna línea.

**Condición obligatoria de código**: `metrics.resolvable_mask(fgrid, cgrid, dx,
aperture)` toma `dx` escalar. Hay que llamarla con **dx = 4** y **aperture = 56**
para la línea P, y con los valores propios de cada sub-arreglo en los demás
casos. Pasarle el dx global de 2 m declararía resolubles puntos que están
aliaseados — sería la novena cara de la trampa de la métrica que HALLAZGOS §1
documenta ocho veces.

### 4.3 Lo que la línea P entrega, según cómo salga la validación

| resultado de la validación (§7) | λ_max alcanzada | z confiable perm. | z cons. | ganancia vs. hoy |
|---|---|---|---|---|
| f_min = 7,5 Hz (no mejora) | 22 m | 11 m | 11 m | **0 m** |
| f_min = 6 Hz | 28–33 m | 14–16 m | 14–16 m | +3 a +5 m |
| f_min = 5 Hz | 34–46 m | 17–23 m | 17–22 m | **+6 a +12 m** |
| f_min = 4 Hz | 43–71 m | 21–35 m | 21–22 m (tope L=44) | +10 a +24 m |
| f_min = 3 Hz | 57–122 m | 28–42 m (tope L=56) | 22–28 m | Vs30 al alcance |

En las filas de f_min ≤ 4 m la columna conservadora se topa contra la apertura,
no contra la frecuencia: ahí y solo ahí conviene alargar el tendido. Por eso el
diseño lleva 76 m de offset máximo en la versión completa: es la reserva de
apertura para el caso bueno.

---

## 5. Escenario B — SUPERFICIAL / ALTA RESOLUCIÓN (2–25 m, dx ≈ 1 m)

### 5.1 Qué parte de B es nueva y qué parte ya está hecha

El rango 2–25 m **ya está cubierto en su mitad superior** por el dataset actual:
λ_min = 2·dx = 4 m → z_min = 2 m, y λ_max real 22 m → z ≈ 11 m. Rehacerlo con
dx = 1 m no agrega profundidad (§6). Lo que **sí** falta y no existe en ningún
dato:

- **offsets menores a 10 m**: el dataset arranca en 10 m. No hay una sola traza
  más cerca.
- **z < 2 m**: con dx = 2 m es inaccesible por construcción.

Y hay una razón de peso para ir a buscarlo: HALLAZGOS §10.2 mide que la
dispersión de Vs entre semillas de inversión es de **25 % a 190 %**, con perfiles
que van de 0 a 700 m/s **en superficie**. La capa somera es la peor determinada
de todas, y es justamente la que restringe (o desestabiliza) la inversión del
resto. Fijar la parte somera con dato propio es la forma más barata de mejorar
el perfil profundo.

### 5.2 Diseño de la línea somera (línea N)

| parámetro | línea N |
|---|---|
| dx | 1 m |
| offset mínimo | 3 m |
| offset máximo | 13 m |
| N offsets | 11 |
| apertura L | 10 m |
| λ resoluble | 2 a 15 m (perm) / 10 m (cons) |
| z cubierta | 1 a 7,5 m (perm) / 5 m (cons) |
| f_alias | 42,5 Hz con c = 85; 60 Hz con c = 120 |
| fuente | martillo, punta dura, misma placa |
| golpes por offset | 26 de campo ≈ 20 útiles tras QC |
| **tiempo** | 11·(720+26·5)/3600 = **2,6 h** |

Salvedad de campo cercano: a 3 m de offset y 40 Hz, x/λ = 3/2,1 = 1,4 longitudes
de onda; a 3 m y 15 Hz, x/λ = 3/5,7 = 0,53. Por debajo de ~1 longitud de onda la
onda superficial no está desarrollada y la imagen de dispersión se sesga. Regla
práctica: **descartar de la línea N los puntos con x < λ**, es decir usar los
offsets cortos solo para f alta. La máscara de `resolvable_mask` no impone esto;
hay que agregarlo o filtrarlo a mano al armar la curva.

### 5.3 A vs B, cara a cara

| | **A — profundo** | **B — superficial** |
|---|---|---|
| objetivo declarado | 20–80 m | 2–25 m |
| objetivo alcanzable | **20–25 m** (80 m descartado, §4.1) | **1–7,5 m** nuevo; 2–11 m ya existe |
| dx | **4 m** | 1 m |
| apertura mínima | 26,7 m (perm) / 40 m (cons) para z = 20 | 10 m |
| offset mínimo | 20 m | 3 m |
| offset máximo | 76 m | 13 m |
| N offsets | 15 | 11 |
| f mínima requerida | **4,3–5,4 Hz** | ninguna nueva (usa 15–50 Hz) |
| f máxima aprovechable | ~10 Hz (limitada por dx = 4) | 42–60 Hz |
| golpes por offset | 16–24 (peso caído) | 26 (martillo) |
| golpes totales | ~290 | 286 |
| tiempo de campo | **5,6 h** | **2,6 h** |
| ¿posible con martillo? | solo hasta ~6 Hz; para 4–5 Hz hace falta peso caído | sí, tal cual está |
| riesgo | alto: depende de que exista energía < 6 Hz | bajo: banda ya verificada |
| valor si sale | +6 a +12 m de profundidad confiable | cierra el rango 0–2 m y estabiliza la inversión |
| valor si no sale | resultado negativo limpio y publicable | igual sale |

**Recomendación**: hacer las dos, en ese orden de prioridad — pero con la
validación de §7 **antes** de comprometer las 5,6 h de la línea P. Total: 5,6 h
(línea P con n escalonado, que ya incluye los 8 offsets de la prueba T2) +
2,6 h (línea N) + ~0,4 h (T1) + ~0,5 h de armado + ~0,6 h de proceso en el campo
≈ **9,7 h**, o sea **dos medias jornadas**, no una. La versión de medio día está en §13 y es otra cosa: es solo la
validación.

---

## 6. dx = 1 m contra dx = 2 m: el beneficio real

### 6.1 Qué mueve dx y qué no

dx entra en un solo lugar del criterio: `resolvable_mask` exige λ ≥ 2·dx. No
aparece en `profundidad_confiable`, que es `lambda_max/2`, ni en el techo
1,5·L. Formalmente:

    z_min = λ_min / 2 = dx           ← lo único que dx controla
    z_max = min(1,5·L, c(f_min)/f_min) / 2   ← dx NO aparece

| dx [m] | λ_min [m] | z_min [m] | f_alias con c = 85 | f_alias con c = 120 |
|---|---|---|---|---|
| 0,5 | 1,0 | 0,5 | 85,0 Hz | 120,0 Hz |
| **1,0** | 2,0 | **1,0** | **42,5 Hz** | 60,0 Hz |
| **2,0** | 4,0 | **2,0** | **21,2 Hz** | 30,0 Hz |
| 4,0 | 8,0 | 4,0 | 10,6 Hz | 15,0 Hz |

Confirma los ~21 y ~42 Hz del enunciado con c = 85 m/s (la meseta medida).

### 6.2 Entonces, ¿para qué sirve dx = 1 m?

**Para profundidad: no sirve. Cero metros.** Es la respuesta corta y es exacta.

Sirve para cuatro cosas, todas reales pero todas del lado alto de la banda:

1. **Legitima la mitad superior de la banda útil.** INFORME §4 dice que por
   encima de ~21–30 Hz "la curva solo se sostiene por continuidad de fase". La
   banda medida es 10–50 Hz; con dx = 2 m, **la mitad de esa banda (21–50 Hz)
   está formalmente aliaseada**. Con dx = 1 m pasa a estar resuelta hasta 42,5
   Hz. Eso no es cosmético: HALLAZGOS §1.3 documenta que invertir puntos
   apoyados en el límite de aliasing dispara el desajuste a 57–71 %.
2. **Baja z_min de 2 m a 1 m.**
3. **Duplica trazas para la misma L**: +3 dB de ganancia de arreglo
   (10·log₁₀ 2) y lóbulos laterales espaciales más bajos.
4. **Separa modos superiores a f alta**, que según HALLAZGOS §3 bajan el error
   de Vs de 11,9 % a 5,4 %.

### 6.3 ¿Vale el doble de tiempo?

Con el costo medido de 12 min por offset (§1.3), para la misma apertura:

| L [m] | offsets con dx = 2 | offsets con dx = 1 | T con dx=2 (n=20) | T con dx=1 (n=20) | sobrecosto |
|---|---|---|---|---|---|
| 10 | 6 | 11 | 1,4 h | 2,5 h | +1,1 h |
| 28 | 15 | 29 | 3,4 h | 6,6 h | +3,2 h |
| 40 | 21 | 41 | 4,8 h | 9,3 h | **+4,5 h** |
| 56 | 15 (dx=4) | 57 | 3,4 h | 13,0 h | +9,6 h |

**Recomendación clara, en tres partes:**

- **Línea profunda: dx = 4 m, no 2 y menos aún 1.** Va en el sentido contrario
  al pedido y es lo correcto: la línea P solo pica ≤ 10 Hz, donde λ ≥ 17 m ≫
  2·dx = 8 m, así que el aliasing no la toca; y ahorra la mitad de los offsets,
  que es donde está todo el costo. Ver la condición de pasabajos de §4.2.
- **Línea somera: dx = 1 m, y solo ahí.** Con L = 10 m son 11 offsets y 1,1 h de
  sobrecosto contra dx = 2 m. Es el único lugar donde dx = 1 m compra algo que
  no se puede comprar de otra forma (z < 2 m y 21–42 Hz resueltos), y es barato.
- **No repetir el tendido de 40 m con dx = 1 m.** Costaría +4,5 h para ganar
  0 m de profundidad. Es el peor uso posible del tiempo de campo disponible.

---

## 7. Cómo validar la banda 3–8 Hz

Esta sección es la que **habilita o cancela** las 5 h de la línea P. Se hace
primero, y ocupa medio día contando el banco.

### 7.1 Tarea 0 (banco, ~1 h): caracterizar la cadena

Sin esto, todos los dB de §3.1 son de diseño. Procedimiento:

1. Inyectar tonos de amplitud conocida a 2, 3, 4, 5, 6, 8, 10 y 15 Hz en la
   entrada del canal GEO, a través de una red que emule la impedancia de salida
   del SM-24 (si no, el RC ve otra fuente y el corte se corre). La rama
   `cambios-hardware` tiene IDAC disponible; alternativamente generador externo.
2. Medir la amplitud de salida en cuentas de ADC con el PGA en una ganancia fija
   conocida, con registros de ≥ 8 s por tono.
3. Producir una tabla dB vs f y superponerla con la predicción de §3.1.

Salida esperada: el corte real y su orden. **Si el corte sigue en 6,5 Hz, bajarlo
a ~2 Hz es la modificación de mayor retorno por peso de todo el plan** (+4,3 dB a
5 Hz, +7,6 dB a 3 Hz, dos componentes pasivos). Contraindicación a chequear: con
el corte más bajo entra más deriva térmica y más ruido 1/f, y el PGA puede
saturar; verificar el rango dinámico antes de comprometerse.

### 7.2 Prueba activa T1 (campo, ~40 min): ¿hay energía a 5 Hz?

- **Geometría**: un solo offset, x = 40 m.
- **Registro**: 8 s post-trigger + 1 s pre-trigger, fs 2929 Hz. Δf = 1/8 =
  **0,125 Hz**, o sea 40 líneas espectrales entre 3 y 8 Hz. `max_buf_secs` = 10
  ya lo permite; el encadenado a SD llega a 27,6 s si hiciera falta más.
  Justificación del largo: a 5 Hz un registro de 8 s contiene 40 ciclos, y el
  tren completo a 40 m con velocidad de grupo ~60 m/s llega en 0,67 s, así que
  8 s cubren tren + cola con margen.
- **Adquisición**: 20 golpes de mazo + 20 de peso caído, en el mismo punto y
  con la misma placa. Grabar además **un registro sin fuente** del mismo largo.
- **Procesamiento**: espectro de amplitud apilado de la ventana de señal contra
  el de la ventana de ruido (mismo largo, misma ventana de apodización).
- **Criterio 1 (necesario)**: SNR ≥ 6 dB en la banda de 1/3 de octava centrada
  en 5 Hz, después de apilar.
- **Criterio 2 (el que separa señal de ruido coherente)**: apilar 2, 4, 8 y 16
  golpes y verificar que la SNR sube **como 10·log₁₀ N** (+3,0 dB por
  duplicación). El ruido correlacionado con el trigger — diafonía, transitorio de
  alimentación, rebote de la placa — **apila igual de bien que la señal** y por
  eso el espectro por sí solo no lo distingue. Si la curva se aplana antes de
  N = 16, lo que se está apilando no es movimiento del terreno.
- **Comparación mazo vs peso**: la diferencia medida en dB a 5 Hz contra la
  predicción de +14,0 dB de §9.2 valida (o corrige) el modelo de momento y de
  paso mide el coeficiente de restitución.

### 7.3 Prueba activa T2 (campo, ~2,7 h): ¿la energía es coherente entre offsets?

T1 dice si hay energía. **T2 dice si es una onda superficial**, que es la
pregunta que importa. Es la prueba decisiva.

- **Geometría**: 8 offsets, x = 24 a 52 m con dx = 4 m (L = 28 m). Son las
  primeras 8 posiciones de la línea P, así que si el resultado es positivo no se
  tira nada.
- **Adquisición**: 12 pesos caídos por offset, registros de 8 s.
- **Procesamiento**: pasabajos a 12 Hz, imagen de dispersión restringida a
  2–10 Hz, `resolvable_mask(f, c, dx=4, aperture=28)`, picker `dp` (el validado
  por bootstrap en INFORME §2.2).
- **Criterios de GO/NO-GO, los tres deben cumplirse:**
  1. La cresta **no** está saturada: ni contra c_max de la grilla, ni contra el
     borde de la máscara. En términos del benchmark, `pegado_tope` y
     `pegado_lambda` en cero. Es literalmente la trampa que HALLAZGOS §1
     documenta cuatro veces: una cresta clavada en un borde es perfectamente
     reproducible y no significa nada.
  2. Desvío de bootstrap (leave-one-out sobre golpes, `bootstrap.py`) de c a
     5 Hz **< 10 %**.
  3. **Continuidad con lo ya medido**: la rama de 2–10 Hz tiene que empalmar con
     la rama conocida de 10–50 Hz en la zona de solape 8–12 Hz, dentro del
     desvío de bootstrap, y c tiene que crecer monótonamente al bajar f. Un
     salto en el empalme dice que se está picando un modo superior o un
     artefacto, no la continuación del fundamental.

**Decisión**: los tres criterios OK → se ejecuta la línea P completa. Alguno
falla → se cancela la línea P, se hace la línea N, y el resultado negativo se
reporta con las cuentas de §2.2 como demostración de que el límite es físico y
no de procesamiento.

### 7.4 Prueba pasiva — y por qué hoy no se puede hacer la buena

**ReMi, ESAC y SPAC clásico requieren registro SIMULTÁNEO en varios
receptores.** El ruido ambiental no es repetible, así que la síntesis del
arreglo moviendo un geófono — que es lo que hace posible toda la geometría
activa de este plan — **no funciona en absoluto** para métodos pasivos. Y
`metadata.json` confirma `n_slaves = 2`: un GEO y un HAMMER. Con un solo
receptor, las alternativas son estas y en este orden:

**(a) PSD de estación única — 30 min, hacible hoy, informativa pero no
concluyente.** Registrar 30 min de ruido ambiental con el geófono plantado en el
sitio, en encadenado a SD (27,6 s validados por registro → ~65 registros).
Procesar con Welch, ventanas de 27,6 s con 50 % de solape, y comparar contra la
curva de ruido del propio sistema medida con el geófono desconectado y la
entrada terminada en su impedancia. Responde **"¿existe energía ambiental entre
3 y 8 Hz por encima del ruido del instrumento?"**, que es condición necesaria
para cualquier método pasivo posterior. **No** da velocidad de fase: un solo
canal no tiene información de número de onda.

**(b) SPAC de dos estaciones — requiere construir un segundo nodo GEO.** Es la
opción que sí daría c(f) a baja frecuencia. Con dos verticales separados r, se
estima la coherencia del espectro cruzado y se ajusta

    Re[γ(f)] = J₀(2π f r / c(f))

El rango útil del argumento va de ~0,5 (por debajo, J₀ ≈ 1 y no discrimina) al
primer cero, 2,405 (más allá hay ambigüedad de rama):

| f [Hz] | c = 170 m/s | c = 230 m/s |
|---|---|---|
| 3 | r útil 4,5 a 21,7 m | 6,1 a 29,3 m |
| 5 | r útil 2,7 a 13,0 m | 3,7 a 17,6 m |
| 8 | r útil 1,7 a 8,1 m | 2,3 a 11,0 m |
| 12 | r útil 1,1 a 5,4 m | 1,5 a 7,3 m |

Protocolo: separaciones r = 4, 8, 12 y 20 m (cubren 3–12 Hz con solape).
≥ 30 ventanas de 27,6 s por separación = **14 min de registro neto**, más
plantado y sincronización ⇒ ~30 min por separación, ~2 h las cuatro.
Sincronización: la existente por ESP-NOW; el error de sincronismo entre nodos
entra directamente como error de fase, así que hay que medirlo (a 5 Hz, 1 ms de
desfase son 1,8° — tolerable; 20 ms son 36° — no).

Hardware: el nodo HAMMER tiene cadena PGA + Opa_LP **sin HPF** (README del
PSoC), así que en principio podría alojar un segundo SM-24 y encima con mejor
respuesta baja que el canal GEO. Hay que verificar antes de contar con ello: la
impedancia de entrada de esa etapa cambia el amortiguamiento del geófono, y la
ganancia y el rango están dimensionados para el trigger, no para un sismómetro.
Es una prueba de banco de 1 h.

**(c) HVSR**: descartado, necesita un sensor de tres componentes.

---

## 8. Golpes por offset

### 8.1 La cuenta de apilado

Ganancia de SNR = 10·log₁₀(N) dB (amplitud √N, potencia N):

| N | ganancia [dB] | marginal [dB/golpe] |
|---|---|---|
| 4 | 6,0 | 1,086 |
| 8 | 9,0 | 0,543 |
| 12 | 10,8 | 0,362 |
| 16 | 12,0 | 0,271 |
| 20 | 13,0 | 0,217 |
| **29 (actual)** | **14,6** | **0,150** |
| 36 | 15,6 | 0,121 |
| 48 | 16,8 | 0,090 |
| 58 | 17,6 | 0,075 |
| 116 | 20,6 | 0,037 |

El retorno decreciente empieza temprano: entre N = 8 y N = 16 se ganan 3,0 dB
con 8 golpes; entre N = 29 y N = 58, los mismos 3,0 dB cuestan 29 golpes.

### 8.2 El jitter no es el techo (y se puede probar)

Un jitter de alineación gaussiano de desvío σ actúa como un pasabajos sobre el
apilado, con función de transferencia igual a la función característica de la
gaussiana:

    |H(f)| = exp(−2π² f² σ²)

Con el σ medido de 1,46 ms:

| f [Hz] | 10 | 20 | 30 | 42 | 50 | 91 |
|---|---|---|---|---|---|---|
| pérdida [dB] | −0,04 | −0,15 | −0,33 | −0,64 | **−0,91** | −3,03 |

El punto de −3 dB está en **90,8 Hz**, o sea casi el doble del extremo alto de
la banda útil. **El jitter medido no limita el apilado en ninguna parte de la
banda de trabajo**, y menos aún en la banda de 3–8 Hz que es el objetivo (−0,02
dB a 8 Hz). Cualquier techo que se observe al apilar es ruido coherente o falta
de repetibilidad de la fuente, no jitter.

Presupuesto de jitter, útil cuando cambie el trigger (§9.3): σ para no perder
más de 1 dB —

| banda a preservar | σ máximo admisible |
|---|---|
| hasta 8 Hz | 9,55 ms |
| hasta 15 Hz | 5,09 ms |
| hasta 25 Hz | 3,05 ms |
| hasta 50 Hz | 1,53 ms |

O sea: la línea P (≤ 10 Hz) tolera casi 10 ms de jitter, y la línea N (hasta
50 Hz) exige mantenerse en el 1,5 ms actual.

### 8.3 Cuántos golpes, entonces

Con los tres insumos —retorno decreciente (§8.1), jitter no vinculante (§8.2) y
sobre todo el hecho medido de que **los golpes son casi gratis y los offsets no**
(§1.3)— la conclusión no es la habitual:

- El argumento clásico "no pases de N porque el retorno decrece" **no es el
  vinculante acá**. Con t_golpe ≈ 5 s, pasar de 20 a 40 golpes cuesta 100 s
  sobre un overhead de 720 s por offset: **+14 % de tiempo por +3 dB**. Es
  barato.
- Lo que sí acota es que **más golpes no compran profundidad**, solo limpian una
  cresta. Y que el residuo que queda después de apilar es coherente (error de
  posición del golpe, acoplamiento, diafonía con el trigger) y **no baja con N**.
- Hay que descontar el QC: el rechazo medido es 22 % (preset core), así que
  **n_campo = n_útil / 0,78**.

**Recomendación:**

| tramo | fuente | n útil | n de campo (÷0,78) | ganancia | justificación |
|---|---|---|---|---|---|
| línea N, x = 3–13 m | martillo | 20 | 26 | 13,0 dB | SNR alta de por sí |
| línea P, x = 20–40 m | peso caído | 16 | 21 | 12,0 dB | SNR intermedia |
| línea P, x = 44–76 m | peso caído | 24 | 31 | 13,8 dB | ahí el SNR de banda ancha es ~0 dB (INFORME §1.2) |

Comparación con lo actual: bajar de 29 a 16 golpes cuesta 10·log₁₀(16/29) =
**−2,6 dB**, y la fuente nueva aporta **+14,0 dB**. Saldo **+11,4 dB** con la
mitad de los golpes. Con 12 golpes el saldo sigue siendo **+10,2 dB**.

**Dónde está el retorno decreciente real**: no en N, sino en el offset. Cada
golpe adicional en un offset da 0,15 dB (a N = 29); cada offset adicional en la
línea P cuesta 12 min y puede dar metros de profundidad. La comparación no
tiene vuelta.

---

## 9. Fuente, martillo, trigger

### 9.1 Punta: la elección es irrelevante para bajas frecuencias

Las cuatro puntas TLD086D20 caracterizadas, con su corte de −3 dB leído del
datasheet, modeladas como un polo simple |H| = 1/√(1+(f/f_c)²):

| punta | f_c | 5 Hz | 10 Hz | 25 Hz | 50 Hz |
|---|---|---|---|---|---|
| gris (Very Soft) | 170 Hz | −0,00 dB | −0,02 dB | −0,09 dB | −0,36 dB |
| marrón (Soft) | 250 Hz | −0,00 | −0,01 | −0,04 | −0,17 |
| roja (Medium) | 650 Hz | −0,00 | −0,00 | −0,01 | −0,03 |
| negra (Med/Hard) | 1600 Hz | −0,00 | −0,00 | −0,00 | −0,00 |

**Las cuatro están dentro de 0,4 dB de plano en toda la banda 5–50 Hz.** La
punta no puede agregar ni quitar nada abajo de 50 Hz.

Esto contradice la creencia de campo de que "punta blanda para bajas
frecuencias". La creencia describe el contenido **relativo**: una punta blanda
recorta las altas y por eso el espectro *parece* más grave. No agrega energía
baja en términos absolutos, porque la meseta de baja frecuencia del espectro de
fuerza la fija el **impulso**, no la rigidez del contacto (§9.2).

**Recomendación**: usar **la punta más dura que la placa tolere sin dañarse**
(roja o negra). Razón: contacto más corto ⇒ flanco de trigger más definido ⇒
menor jitter, que es lo único que la punta afecta en esta banda (§8.2). Y
registrar en la anotación qué punta se usó, para poder verificarlo después.

### 9.2 La fuente: lo que importa es el momento, no la energía

Para una fuerza impulsiva sobre el terreno, el espectro de fuerza en el límite
de baja frecuencia vale el impulso total:

    F(ω → 0) = ∫ F dt = m · v · (1 + e)

con e el coeficiente de restitución. O sea: **la amplitud a baja frecuencia
escala con el momento m·v, no con la energía ½mv².** Ese es el motivo físico por
el cual un peso pesado y lento le gana a un mazo liviano y rápido, aun a igual
energía cinética.

| fuente | v [m/s] | p = m·v [kg·m/s] | E [J] | dB vs. base |
|---|---|---|---|---|
| **mazo 5 kg a 10 m/s (base, ESTIMACIÓN)** | 10,00 | 50,0 | 250 | 0,0 |
| mazo 8 kg a 10 m/s | 10,00 | 80,0 | 400 | +4,1 |
| peso 10 kg caído de 1,0 m | 4,43 | 44,3 | 98 | −1,1 |
| peso 20 kg caído de 1,5 m | 5,42 | 108,5 | 294 | +6,7 |
| **peso 40 kg caído de 2,0 m** | 6,26 | **250,6** | 785 | **+14,0** |
| peso 60 kg caído de 2,0 m | 6,26 | 375,9 | 1177 | +17,5 |

(v de caída libre = √(2gh), g = 9,81 m/s². El término (1+e) se omite porque es
común a todas las filas y por lo tanto no afecta las diferencias en dB; en
absoluto agrega hasta +6 dB si el rebote es elástico.)

Mirar la columna de energía: el peso de 20 kg desde 1,5 m tiene **la misma
energía** que el mazo de 5 kg (294 vs 250 J) y sin embargo **2,2× el momento**
(+6,7 dB). La energía es la variable equivocada para este problema.

**La comparación que cierra la discusión**: +14,0 dB por cambiar la fuente
equivale a **N = 10^(14/10) = 25 veces más golpes**, o sea pasar de 16 a 400
golpes por offset. A 5 s por golpe serían 33 min por offset, contra 12 min de
overhead — y encima con la fatiga del operador degradando la repetibilidad, que
es lo que sí pone un techo al apilado.

**Recomendación de fuente:**

1. **Peso caído de 30–40 kg desde 1,5–2,0 m para la línea P.** Guía vertical
   simple (tubo o dos varillas) para que el punto de impacto se repita: la
   repetibilidad de la posición del golpe es ruido coherente y no apila.
2. **Placa de golpeo**: sí, obligatoria. Chapa de acero de ~30×30 cm y 15–25 mm,
   asentada sobre terreno nivelado y humedecido. Cumple tres funciones: evita
   que el impulso se pierda en deformación plástica local (que es pérdida directa
   de F(ω→0)), da un contacto repetible para el trigger, y protege el suelo del
   cráter que arruinaría los golpes siguientes. Vigilar que la placa esté bien
   acoplada: una placa suelta resuena y mete su propia frecuencia.
3. **Mazo para la línea N**, donde la banda de interés es 15–50 Hz y el SNR ya
   es holgado. No hace falta complicar.
4. Registrar en la anotación **masa y altura de caída de cada serie**, para poder
   normalizar después y para que la comparación mazo/peso de T1 sea cuantitativa.

### 9.3 Trigger

El peso caído **rompe el trigger montado en el mazo**. Sin trigger no hay tiempo
cero y todo el pipeline de alineación se cae. Solución y verificación:

1. **Piezo o contacto de cierre montado en la placa**, entrando por la entrada
   del nodo HAMMER, que ya tiene PGA + Opa_LP y detección de trigger implementada
   (`detect_hammer_trigger` en `field_review_data`). No requiere firmware nuevo.
2. **Volver a medir el jitter** después del cambio: `build_gathers.py` ya lo
   reporta por offset. Presupuesto de §8.2: **σ ≤ 9,5 ms** para la línea P
   (banda ≤ 8 Hz) y **σ ≤ 1,5 ms** para la línea N (banda hasta 50 Hz).
3. La alineación fina sub-muestra de `prep.py` (acotada a 20 ms) absorbe el
   residuo, como ya lo hace hoy. No reemplaza al trigger, lo limpia.
4. Alternativa si el piezo falla: disparo por umbral sobre la propia traza del
   geófono más alineación fina. Degrada el jitter pero para ≤ 10 Hz sigue dentro
   del presupuesto. **Es plan B, no plan A**, porque introduce circularidad
   (alinear con el dato que después se va a medir).

---

## 10. Qué offsets se pueden omitir

### 10.1 La evidencia

HALLAZGOS §4-bis, barrido de 26 sub-arreglos, sin saturación en ninguno de los
mejores:

| sub-arreglo | L [m] | z (λ ≤ 1,5L) | z (λ ≤ L) | misfit |
|---|---|---|---|---|
| 22–42 | 20 | **14,0** | 9,9 | **1,10 %** |
| 22–46 | 24 | 13,2 | 11,6 | 1,36 % |
| 26–50 | 24 | 13,2 | 11,2 | 2,32 % |
| **18–46** | 28 | 11,8 | **11,8** | 2,87 % |
| **10–50 (completo)** | 40 | **10,0** | — | 2,83 % |

Todos los sub-arreglos que arrancan en 18–26 m le ganan al completo. El completo
solo se diferencia de ellos en que **incluye los offsets de 10 a 16 m**. La
inferencia es directa: esos offsets no aportan, contaminan.

Razón física: a 10 m de offset, la onda superficial todavía no está desarrollada
para las frecuencias bajas (a 8 Hz, λ = 18,8 m, o sea x/λ = 0,53 — medio ciclo,
campo cercano puro), y ahí dominan la onda de cuerpo directa y los modos
superiores. Al mezclarlos en una sola apertura, ensucian toda la imagen.

### 10.2 El ahorro, cuantificado

| qué se omite | offsets | golpes liberados (a 29 c/u) | % de 607 | tiempo liberado (12 min c/u) |
|---|---|---|---|---|
| 10, 12, 14, 16 | 4 | 116 | 19,1 % | **49 min** |
| 10, 12, 14, 16, 18 | 5 | 145 | 23,9 % | **61 min** |

Un poco menos de lo que la intuición sugiere, porque el ahorro real está en los
offsets (12 min cada uno) y no en los golpes (5 s cada uno).

### 10.3 La recomendación, con su matiz

**Sí: omitir 10–16 m de la línea profunda.** La línea P arranca en 20 m
justamente por esto.

**Pero no confundir "omitir de esa apertura" con "no medir".** El hallazgo dice
que los offsets cercanos **mezclados en la misma apertura** perjudican; no dice
que no contengan información. Procesados como **sub-arreglo aparte** (línea N,
§5.2, con su propio dx, su propia L y su propia máscara) aportan justamente la
parte somera, que HALLAZGOS §10.2 identifica como la peor determinada del perfil
(CV de Vs de 25 % a 190 %). Son dos objetivos distintos y por lo tanto dos
arreglos distintos, no uno solo mal mezclado.

**Reinversión del ahorro**: no en más golpes (§8.3), sino en offsets **más allá
de 50 m** — pero **solo si** la validación de §7 sale positiva. Si f_min sigue
en 7,5 Hz, λ_max se queda en 22 m y ahí L ≥ 14,7 m (perm) / 22 m (cons) ya
alcanza: alargar el tendido no aporta nada y el ahorro debe ir a la línea N.
Esa condicionalidad es el nudo del árbol de decisión de §12.

---

## 11. Lo que no se sabe, y cómo medirlo

| # | incógnita | por qué importa | cómo se mide | costo |
|---|---|---|---|---|
| U1 | **Corte y orden reales del HPF** en la placa actual (diseño: 6,5 Hz) | domina el presupuesto de §3.1: −4,3 dB a 5 Hz, −7,6 dB a 3 Hz | tonos conocidos 2–15 Hz por la entrada GEO (§7.1) | 1 h de banco |
| U2 | **Momento real del golpe actual** (m y v del mazo) | los +14,0 dB de §9.2 son relativos a una ESTIMACIÓN de 5 kg a 10 m/s | pesar el mazo; filmar a 120 fps para v; o directamente comparar espectros mazo vs peso en T1 | incluido en T1 |
| U3 | **ζ real del SM-24** con el shunt actual | mueve la respuesta cerca de 4,5 Hz; se supuso 0,7 | barrido de frecuencia del mismo banco de U1 | incluido en U1 |
| U4 | **c(f) debajo de 7 Hz** | es TODO el escenario A: E1 y E2 difieren en un factor 2 en z a 4 Hz | pruebas T1 y T2 (§7.2, §7.3) | 2 h de campo |
| U5 | **¿Se puede construir un 2º nodo GEO?** | sin él no hay ningún método pasivo con información de número de onda | probar si la cadena HAMMER (sin HPF) admite un SM-24; verificar impedancia de entrada y ganancia | 1 h de banco |
| U6 | **Coeficiente de restitución e de la placa** | el impulso es m·v·(1+e); hasta +6 dB en juego | comparar espectros de placa sobre suelo seco vs húmedo vs sin placa, en T1 | incluido en T1 |
| U7 | **Piso de ruido ambiental 3–8 Hz en el sitio** | §3.2 da el saldo de señal pero no contra qué piso compite | registro pasivo de 30 min (§7.4a) | 30 min |
| U8 | **t_golpe con peso caído** | los 30 s son ESTIMACIÓN; toda la tabla de tiempos depende | cronometrar los primeros 20 ciclos en T1 | incluido en T1 |
| U9 | **Sincronismo entre nodos ESP-NOW** en μs | si se hace SPAC, entra directo como error de fase | inyectar el mismo tono a ambos nodos y medir el desfase | 1 h, solo si U5 sale bien |

Nota de código: el notch de 50 Hz declarado en `metadata.json` recorta la
frecuencia superior de la banda útil. El límite de 50 Hz es en parte
**instrumental, no físico**. Si alguna vez interesa la banda alta, ese notch hay
que revisarlo (y con dx = 1 m tendría sentido hacerlo).

---

## 12. Checklist de campo

### Antes de salir (banco, ~3 h)

- [ ] **U1** — Caracterizar la cadena GEO con tonos de 2 a 15 Hz. Tabla dB vs f.
- [ ] Si el corte está en 6,5 Hz: **bajarlo a ~2 Hz**, volver a medir, y
      verificar que el PGA no sature ni derive (§7.1).
- [ ] **U5** — Probar si el canal HAMMER admite un SM-24 (impedancia, ganancia).
- [ ] Fabricar/montar: placa de acero, guía vertical del peso, piezo de trigger.
- [ ] Pesar el mazo y el peso; medir la altura de caída (**U2**).
- [ ] Configurar registro de **8 s post-trigger + 1 s pre-trigger** y verificar
      que el encadenado a SD funciona a ese largo.
- [ ] Verificar que la autocalibración PI corre y converge antes de cada serie
      (es parte del overhead de 12 min; cronometrarla para ver si se puede
      recortar — es la palanca de tiempo más grande de todo el plan).
- [ ] Cargar baterías. Marcar la cinta métrica cada metro entre 3 y 13 m y cada
      4 m entre 20 y 76 m.

### Día de campo — bloque 1: validación (obligatorio, ~3,9 h con armado y proceso)

- [ ] Plantar el geófono en x = 40 m. Placa a 0 m, bien asentada y humedecida.
- [ ] **Registro pasivo de 30 min** (U7) mientras se arma el resto. Sin fuente,
      encadenado a SD.
- [ ] Registro de ruido de 8 s **sin fuente y con la fuente presente pero sin
      golpear** (para separar ruido del sitio de ruido del sistema).
- [ ] **T1**: 20 golpes de mazo, después 20 pesos caídos. Cronometrar el ciclo
      del peso (U8).
- [ ] **Procesar T1 en el campo**: SNR a 5 Hz ≥ 6 dB, y verificar que sube
      +3,0 dB por cada duplicación de N (2→4→8→16). Si se aplana: es ruido
      coherente, revisar cableado y masa antes de seguir.
- [ ] **T2**: 8 offsets, x = 24 a 52 m, dx = 4 m, 12 pesos caídos cada uno.
- [ ] **Procesar T2 en el campo**: pasabajos 12 Hz, imagen 2–10 Hz, máscara con
      dx = 4 y L = 28. Chequear los tres criterios de §7.3.

### Bloque 2A — si T2 da GO (~2,7 h)

- [ ] Completar la línea P: agregar x = 20, 56, 60, 64, 68, 72, 76 m (los de 24
      a 52 ya están de T2). Son 7 offsets nuevos → L = 56 m, 15 en total.
- [ ] 16 pesos caídos por offset hasta 40 m; **24 a partir de 44 m**.
      Cuenta: 1·(720+16·30) + 6·(720+24·30) = 1200 + 8640 = 9840 s = **2,73 h**.
- [ ] **Completar los offsets de T2 hasta el n de §8.3**: T2 los dejó con 12
      golpes, así que faltan +4 en x = 24–40 m (5 offsets) y +12 en x = 44–52 m
      (3 offsets). Sin mudanza de por medio: (5·4 + 3·12)·30 s = 1680 s =
      **28 min**. Si se decide no hacerlo, dejar constancia de que esos offsets
      quedan con n = 12 y de que eso les cuesta 10·log₁₀(16/12) = 1,2 dB
      respecto del resto de la línea (2,6 dB en el tramo de 44–52 m).
- [ ] Anotar por serie: masa, altura, punta, número de golpes, incidencias.

### Bloque 2B — si T2 da NO-GO (~2,6 h)

- [ ] Cancelar la línea P. Documentar cuál de los tres criterios falló y con qué
      número: es un resultado negativo publicable y hay que reportarlo con las
      cuentas de §2.2.
- [ ] Ejecutar directamente la línea N.

### Bloque 3 — línea N (~2,6 h, hacerla siempre)

- [ ] Plantar la placa en 0. Offsets x = 3, 4, 5, …, 13 m (11 posiciones,
      dx = 1 m).
- [ ] Mazo, punta dura, 26 golpes de campo por offset (≈ 20 útiles tras QC).
- [ ] Verificar el jitter: **σ ≤ 1,5 ms** (§8.2). Si se pasa, revisar el trigger
      antes de seguir.

### Al cerrar

- [ ] Repetir **un** offset ya medido al final del día (control de deriva:
      batería, acoplamiento, humedad del suelo, temperatura).
- [ ] Fotografiar el tendido y anotar coordenadas de los extremos.
- [ ] Volcar todo y verificar la integridad antes de levantar el equipo.

### Procesamiento — condiciones que NO son opcionales

- [ ] Pasabajos a 12–15 Hz en la línea P **antes** de la transformada (§4.2).
- [ ] `resolvable_mask` con el (dx, L) **propio de cada línea**: (4; 56) para P,
      (1; 10) para N, (2; 28) para el sub-arreglo 18–46 del dataset viejo.
      Pasar el dx global sería la trampa nº 9 de HALLAZGOS §1.
- [ ] En la línea N, descartar los puntos con **x < λ** (campo cercano, §5.2).
- [ ] Reportar z con **las dos convenciones** (λ ≤ 1,5L y λ ≤ L), como exige
      HALLAZGOS §5-quater.
- [ ] Reportar Vs(z) con **la banda de incertidumbre completa**, nunca un perfil
      único (HALLAZGOS §10.2).
- [ ] Incluir en esa banda escenarios de **ν por capa** y declarar el basal
      ν=0,35; hasta medir Vp, ν(z) no está identificado (HALLAZGOS §19).
- [ ] Declarar el supuesto de monotonía de Vs de `inversion.invertir`.

---

## 13. Si sólo tenés medio día

Con medio día **no alcanza para adquirir un arreglo nuevo completo**, y forzarlo
produce un arreglo a medias que no responde nada. La cuenta lo dice: la línea P
más chica que sirve (12 offsets) son 3,6 h **de adquisición sola**, sin armado
ni proceso.

Entonces medio día se dedica entero a **responder si existe la baja frecuencia**,
que es la pregunta que hoy bloquea todas las demás decisiones. Es el mejor uso
posible de 4 h porque, salga como salga, decide la campaña completa.

| # | actividad | duración | qué contesta |
|---|---|---|---|
| 0 | Armado, plantado, calibración, cinta métrica | 30 min | — |
| 1 | Ruido pasivo 30 min (en paralelo con el armado) | 0 min netos | ¿hay energía ambiental 3–8 Hz? (U7) |
| 2 | **T1** en x = 40 m: 20 mazo + 20 peso caído, registros de 8 s | 25 min | ¿hay energía a 5 Hz? ¿sube como 10·log₁₀N? |
| 3 | Proceso de T1 en el campo | 15 min | GO/NO-GO parcial; si no sube como √N, abortar y depurar el cableado |
| 4 | **T2**: 8 offsets, x = 24…52 m, dx = 4 m, 12 pesos caídos c/u | 2 h 25 min | ¿la energía es una onda superficial coherente? |
| 5 | Proceso de T2 en el campo (3 criterios de §7.3) | 20 min | **GO/NO-GO de la línea P completa** |
| | **total** | **3 h 55 min** | |

Cuentas, con el modelo medido de §1.3, T = N_off × (720 s + n·t_golpe), con
t_golpe = 30 s para peso caído y 5 s para mazo:

- Paso 2: 1 × (720 + 20·5 + 20·30) = 1420 s = **24 min**.
- Paso 4: 8 × (720 + 12·30) = 8 × 1080 = 8640 s = **2,40 h**.

Si sobrara tiempo (por ejemplo si el overhead por offset resulta menor a los
12 min medidos), la extensión de mayor valor es **x = 56, 60, 64, 68, 72 m**,
5 offsets × 1080 s = **1,50 h**, que lleva la apertura de 28 a 48 m — pero solo
tiene sentido **después** de que T2 haya dado GO, nunca antes.

**Lo que NO hay que hacer con medio día:**

- Repetir el tendido de 10–50 m con dx = 1 m: cuesta 9,3 h (§6.3) y aporta
  **cero metros** de profundidad.
- Adquirir media línea P sin haber corrido T1/T2: si la baja frecuencia no
  existe, son 3,6 h que devuelven exactamente los mismos 11 m que ya se tienen.
- Empezar por la línea N: es la parte segura y de menor riesgo, así que es
  justamente la que puede esperar.

---

## 14. Resumen de decisiones

| decisión | valor | por qué |
|---|---|---|
| Objetivo de profundidad | **20–25 m**, no 80 m | 80 m pide 1,1–2,6 Hz y L ≥ 107 m (§4.1) |
| Vs30 | **no se compromete** | pide 2,8–4,4 Hz y L ≥ 40–60 m; solo si T2 llega a 3 Hz |
| dx línea profunda | **4 m** | solo pica ≤ 10 Hz; ahorra la mitad de los offsets |
| dx línea somera | **1 m** | única forma de llegar a z < 2 m y resolver 21–42 Hz |
| dx = 1 m en el tendido largo | **descartado** | +4,5 h por 0 m de profundidad |
| Offsets 10–16 m | **omitidos** de la línea profunda | 18–46 le gana a 10–50; ahorra 49 min |
| Offsets < 10 m | **agregados** como línea aparte | la capa somera es la peor determinada (CV 25–190 %) |
| Golpes por offset | **16–24 útiles** (÷0,78 en campo) | golpes casi gratis, offsets caros (R² = 0,005) |
| Fuente | **peso 30–40 kg desde 1,5–2 m** | +14 dB = 25× los golpes, por momento no energía |
| Punta de martillo | **la más dura** | las cuatro son planas a ±0,4 dB debajo de 50 Hz |
| Placa | **sí**, acero 30×30 cm | conserva impulso y da trigger repetible |
| Trigger | **piezo en la placa** → nodo HAMMER | el peso caído rompe el trigger del mazo |
| Largo de registro | **8 s + 1 s de pre-trigger** | Δf = 0,125 Hz; ya soportado |
| Métodos pasivos | **solo PSD de 1 estación**, salvo que se construya un 2º nodo | ReMi/ESAC/SPAC exigen registro simultáneo |
| Primera tarea del plan | **caracterizar el HPF y bajarlo a ~2 Hz** | cuesta más que el geófono en toda la banda de interés |
