# Hallazgos del benchmark MASW

Se van registrando a medida que aparecen, con la evidencia que los sostiene.

## 1. Trampas de la metrica de profundidad (cuatro caras del mismo problema)

El criterio "no premiar profundidad sin soporte" fue el mas dificil de
implementar bien. La misma trampa aparecio cuatro veces con distinta cara, y
en todos los casos el buscador la encontro y la exploto:

1. **HRLRT pegado al tope de la grilla.** Declaraba lambda = 50 m y 18,8 m de
   profundidad con la cresta clavada en c_max = 300 m/s a 6 Hz. Se corrige
   midiendo `lambda_max_sop`, que ignora los puntos saturados contra cualquier
   borde: cae a 12,9 m.
2. **SST y MOPA liderando por longitud de onda aparente.** Son las dos peores
   en exactitud contra verdad conocida (-20,8 y +12,1 m/s de sesgo) y aun asi
   encabezaban "profundidad confiable". Se corrige con un prior de exactitud
   medido sobre un sintetico dispersivo.
3. **Puntos apoyados sobre el limite de aliasing.** El picker no los elige: los
   pone la mascara. Invertirlos obliga a ajustar una rama que crece con la
   frecuencia y el desajuste se disparaba a 57-71 %.
4. **La apertura equivocada en la mascara.** El pipeline ganador de la primera
   busqueda completa declaraba 19,9 m de profundidad y lambda de 39,9 m usando
   un tendido de 20 m, cuando el limite es 1,5*L = 30 m. La mascara usaba la
   apertura global fija de 40 m. Invalido todo ese ranking.
5. **El picker simple montando el limite de resolucion.** Sobre el sub-arreglo
   cercano (L = 20 m) declaraba lambda soportada de EXACTAMENTE 30,0 m. La
   profundidad de 15,0 m era el borde de la mascara, no una medicion.
6. **Maximo contra media en el mismo limite.** `lambda_max_sop` es un MAXIMO
   sobre los puntos de la cresta, asi que un solo punto apoyado en el borde lo
   fija; la penalizacion `pegado_lambda` es una MEDIA, asi que con un unico
   punto no se dispara. Los otros dos bordes ya tenian margen y este no. Con
   margen (lambda <= 0,97*1,5*L) el ganador pasa de 30,0 a 28,0 m y todos los
   `pegado_lambda` quedan en cero.

**Conclusion metodologica**: la busqueda combinatoria funciono como un
adversario. Cada vez que la funcion objetivo tenia un agujero, lo encontro y lo
exploto, y eso lo hizo visible. Los metodos en si andubieron casi todos a la
primera; la enorme mayoria de los errores estuvo en la METRICA y en como se
presentan los resultados, no en los algoritmos.

## 2. La inversion necesita monotonia (medido, no supuesto)

Con verdad conocida (3 capas) y 2 % de ruido, 6 semillas:

| configuracion | error Vs | CV entre semillas |
|---|---|---|
| libre | 107,5 % | 26,5 % |
| **Vs monotono, espesores libres** | **5,2 %** | **0,5 %** |
| h geometrico | 73,4 % | 95,5 % |
| monotono + h geometrico | 10,6 % | 0,0 % |

La inversion libre converge de forma CONSISTENTE a un perfil equivocado
(Vs = 557 m/s en superficie). La monotonia es un supuesto declarado: si el
sitio tuviera una inversion de velocidad real, la esconderia.

Ademas el desajuste debe ir en RELATIVO: en absoluto los puntos de baja
frecuencia, donde c es dos o tres veces mayor, se llevan todo el peso.

## 3. Los modos superiores si reducen la ambiguedad

| variante | error Vs | CV entre semillas | tiempo |
|---|---|---|---|
| fundamental | 11,9 % | 1,9 % | 19 s |
| **multimodal 0+1** | **5,4 %** | **0,5 %** | 46 s |

## 4. La fusion multi-apertura NO ayuda

| configuracion (park) | L [m] | lambda_sop | z_sop | misfit |
|---|---|---|---|---|
| solo cercana (10-30 m) | 20 | 14,7 | 7,3 | 8,28 % |
| **solo lejana (26-50 m)** | 24 | **26,3** | **13,2** | **2,32 %** |
| completa (10-50 m) | 40 | 20,0 | 10,0 | 2,83 % |
| fusion pesada | 40 | 21,0 | 10,5 | 8,67 % |
| fusion producto | 40 | 20,8 | 10,4 | 6,91 % |

La fusion sube marginalmente lambda pero EMPEORA el desajuste por un factor 3.
Resultado negativo limpio.

Lo que si aporta: **el sub-arreglo lejano solo da la mayor profundidad
confiable de todo el benchmark (13,2 m)**, contra 10,0 m del arreglo completo.
Los offsets lejanos capturan longitudes de onda largas con menos contaminacion
de campo cercano y de modos superiores.

## 4-bis. Barrido sistematico de sub-arreglos (26 combinaciones)

Con la etapa `apertura` barrida por (offset inicial, longitud) en vez de cuatro
opciones fijas. Sin saturacion en ninguno de los mejores (pegado_lambda y
pegado_tope en cero).

| sub-arreglo | L [m] | z con lambda<=1,5L | z con lambda<=L | misfit | energia curva |
|---|---|---|---|---|---|
| 22-42 | 20 | **14,0** | 9,9 | 1,10 % | 0,665 |
| 22-46 | 24 | 13,2 | 11,6 | 1,36 % | 0,666 |
| 26-50 | 24 | 13,2 | 11,2 | 2,32 % | 0,613 |
| **18-46** | 28 | **11,8** | **11,8** | 2,87 % | 0,664 |
| 10-50 (completo) | 40 | 10,0 | - | 2,83 % | - |

Dos lecturas distintas segun el criterio:

- Por la convencion PERMISIVA (lambda <= 1,5L), gana 22-42 m con 14,0 m.
- Por la CONSERVADORA (lambda <= L), gana 18-46 m con 11,8 m.

**18-46 m es el defendible**: da el mismo numero con las dos convenciones, o
sea su lambda maxima no depende de que regla se adopte. 22-42 m llega mas hondo
pero solo con la regla permisiva; con la conservadora cae a 9,9 m.

El patron es claro y consistente: los sub-arreglos MEDIO-LEJANOS (empezando
entre 18 y 26 m) superan tanto al arreglo completo como a los cercanos. Ganan
entre 2 y 4 m de profundidad confiable sobre el completo, con misfit igual o
mejor. La explicacion fisica: los offsets lejanos capturan longitudes de onda
largas con menos contaminacion de campo cercano y de modos superiores, y
recortar los cercanos elimina esa contaminacion sin perder apertura util.

## 5. Interaccion transformada x apertura

Cada transformada prefiere una apertura distinta y colapsa en la otra:

| | cercana (L=20) | lejana (L=24) | completa (L=40) |
|---|---|---|---|
| park | 7,3 m / 8,28 % | **13,2 m / 2,32 %** | 10,0 m / 2,83 % |
| cwt_stockwell | **11,0 m / 2,89 %** | 4,5 m / 23,6 % | 4,3 m / 27,2 % |

No hay un ganador absoluto de transformada: depende de la apertura.

## 5-bis. Interacciones medidas (etapa 2, 70 configuraciones)

Residuo = efecto observado del par menos la suma de los efectos individuales.
Positivo es sinergia, negativo antagonismo.

| par | sinergia | antagonismo |
|---|---|---|
| transformada x blanqueo | park + water_1pct (+1,16) | cwt_stockwell + water_1pct (-3,19) |
| transformada x stack | cwt + median (+2,73), park + mean (+1,65) | park + median (-2,33), cwt + mean (-1,18) |
| transformada x apertura | park + completa (+5,82), cwt + cercana (+3,37) | park + cercana (-3,98) |
| picker x transformada | kalman + cwt (+5,51), dp + park (+1,38) | **kalman + park (-9,72)**, dp + cwt (-7,48) |
| polaridad x transformada | conf + cwt (+3,08) | conf + park (-3,68) |

**La conclusion central del benchmark es esta: no hay un metodo mejor en
ninguna etapa por si solo. La eleccion correcta depende de que hay en las
otras etapas.**

Ejemplos concretos, todos medidos:

- El blanqueo espectral AYUDA a park y PERJUDICA a la CWT. Tiene sentido: park
  usa solo la fase y el blanqueo le limpia el espectro sin costo, mientras que
  la CWT usa amplitud local para pesar la coherencia y el blanqueo se la
  destruye.
- El picker tiene que emparejarse con la transformada. kalman + park es el peor
  par de todo el benchmark (-9,72) y kalman + cwt es de los mejores (+5,51).
  Un ranking de pickers a transformada fija es enganoso.
- park rinde en el arreglo completo y la CWT en el cercano, y cada una colapsa
  en la apertura de la otra.

## 5-ter. Cuidado con el bootstrap del picker Kalman

Kalman gana varias configuraciones con un desvio de bootstrap excelente (0,2 a
0,4 m/s contra 63-173 m/s que habia dado antes). Medida la energia de la imagen
normalizada A LO LARGO de la curva elegida, sobre el mismo gather:

    simple 0,782 | dp 0,742 | kalman 0,665 | continuity 0,654

Kalman sigue MENOS los maximos reales de la imagen. Su bootstrap parece bueno
justamente porque devuelve casi siempre la misma curva suave, con relativa
independencia del dato: eso no es reproducibilidad por buenas razones. Por eso
`energia_curva` entra al score.

## 5-quater. La profundidad depende de la convencion de resolucion

El picker simple sobre el sub-arreglo cercano (L = 20 m) declaraba lambda
soportada de EXACTAMENTE 30,0 m, o sea 1,5*L: el borde de la mascara, no una
medicion.

Con lambda <= 1,5*L (permisiva, la habitual) el cercano da 15 m.
Con lambda <= L (conservadora) da 10 m.

Se reportan las dos. Cualquier numero de profundidad que se publique tiene que
decir cual convencion usa, porque el mismo dato sostiene dos titulares
distintos.

## 6. Auditoria de las etiquetas del usuario

Sobre 607 golpes, con arbitro independiente de ambas partes:
- 52 % de los triggers del usuario ganan, 40 % empatan, 5 % pierden contra el
  detector automatico (desfases de 4 a 39 ms).
- 30 golpes con polaridad opuesta a la referencia de su offset.
- 58 golpes con conflicto de distancia, resueltos por voto de mayoria entre
  nombre de carpeta, metadata y anotacion. Corrigio la geometria del arreglo:
  los golpes por offset pasaron de 5-59 a 20-38.

El primer arbitro estaba mal: comparaba cada golpe contra DOS referencias
distintas, asi que al cambiar el grupo mayoritario la referencia se daba vuelta
sola. Corregido con referencia de consenso unica.

## 7. Resultados negativos

- **HRLRT**: mejor contraste de todos (123) y peor sesgo. Nitidez no es exactitud.
- **Kalman como picker**: mejor suavidad aparente (0,23 contra 5,98 del DP) y
  peor desvio de bootstrap (63-173 m/s contra 3,6-6,8). Suavidad cosmetica.
- **Sparse-L1 con lam >= 0,02**: 53-89 % de la imagen en cero exacto, contraste
  1e12. Resolucion falsa. Default corregido a 0,005.
- **Fusion multi-apertura**: ver punto 4.
- **Blanqueo espectral**: efecto marginal en las pruebas hechas hasta ahora.

## 8. Sobre los 30 m para Vs30

Sigue sin ser alcanzable. La mejor profundidad confiable del benchmark es
13,2 m (sub-arreglo lejano + park). Para Vs30 haria falta lambda >= 60 m, y el
tendido de 50 m de offset maximo acota lambda a 1,5*40 = 60 m en el mejor caso
teorico, con la rama fundamental cruzando el limite de aliasing en ~21 Hz por
el espaciado de 2 m. El cuello de botella sigue siendo dx, no la cantidad de
datos ni el procesamiento.

## 9. Barrido de parametros (una vez arreglado el passthrough)

El barrido no barria: los `param_*` se registraban en la configuracion pero
nunca llegaban a la transformada, y todas las variantes daban resultados
identicos. Corregido, los resultados sobre el sub-arreglo 22-42 m:

| transformada | parametro | z (1,5L) | z (L) | misfit |
|---|---|---|---|---|
| cwt_stockwell | (no tiene) | 15,0 | 9,6 | 3,68 % |
| park | (no tiene) | 14,0 | 9,9 | **1,10 %** |
| cwt_morlet | n_cycles = 8 | 15,0 | 9,0 | 2,86 % |
| cwt_morlet | n_cycles = 6 | 15,0 | 9,7 | 3,90 % |
| cwt_morlet | n_cycles = 4 | 13,8 | 9,7 | 4,38 % |
| pws_mu1 | mu = 0,5 a 2,0 | 11,5-11,9 | ~9,8 | 1,76-2,40 % |
| sparse_l1 | lam <= 0,01 | 15,0 | 7,2-7,6 | ~9 % |
| sparse_l1 | lam = 0,02 | 4,5 | 4,5 | 17,5 % |
| fdbf | carga diagonal | 11,0 | 10,0 | 3,39 % |

Lecturas:

- **n_cycles del Morlet si importa**: 8 da mejor desajuste que 4 (2,86 % contra
  4,38 %). Mas ciclos = mejor resolucion en frecuencia, y aca conviene.
- **mu del PWS casi no importa**: entre 0,5 y 2,0 el desajuste se mueve de
  2,40 % a 1,76 %. La familia PWS es insensible a su propio exponente en este
  dato, lo que contradice la expectativa de que mu alto afila la imagen de
  forma util.
- **sparse_l1 monta el borde**: z de 15,0 m con la convencion permisiva pero
  7,2-7,6 m con la conservadora. 15,0 m es exactamente 1,5*L/2 con L = 20 m,
  o sea el limite de la mascara. Y con lam = 0,02 colapsa, confirmando el
  umbral de degeneracion medido antes.
- **La carga diagonal del FDBF no hace nada, y hay razon**: es un beamformer de
  Bartlett, A = Re(e^H R e)/(e^H e); cargar la diagonal suma una constante por
  frecuencia que la normalizacion por fila elimina. Solo importaria en un
  beamformer adaptativo (MVDR/Capon), donde hay que invertir R, y con un solo
  disparo R es de rango 1 y esa inversion no esta definida.

## 10. Lo que revelaron las figuras (y los numeros escondian)

Dos correcciones importantes salieron recien al DIBUJAR los resultados. Los
numeros por si solos no las mostraban.

### 10.1 La profundidad estaba sobreestimada un 30 %

El panel de c(f) contra longitud de onda mostro que los puntos efectivamente
invertidos llegan a lambda ~ 22 m, no a 30 m. La causa: `lambda_max_sop` se
calculaba sobre TODOS los puntos sanos de la cresta, incluidos los que despues
quedaban fuera del tramo contiguo que alimenta la inversion.

Se reportaba profundidad derivada de una longitud de onda que nunca entro al
modelo. Corregido, calculando lambda sobre los puntos invertidos:

| pipeline | lambda usada | lambda que se reportaba | z corregida | misfit |
|---|---|---|---|---|
| cwt_stockwell 18-50 | 20,4 | 29,8 | **10,2** | 3,98 % |
| cwt_stockwell 22-46 | 22,0 | 31,8 | **11,0** | 3,95 % |
| park 22-42 | 21,5 | 28,0 | **10,8** | 1,34 % |

Es la octava cara de la misma trampa, y la mas costosa: el titular pasa de
14,9 m a ~11 m.

### 10.2 El perfil Vs(z) esta MUCHO peor restringido de lo que sugerian los CV

El panel de incertidumbre contra profundidad muestra que la dispersion de Vs
entre semillas de inversion es de **25 % a 190 %** en casi todo el rango, para
los cinco finalistas. Los perfiles van de 0 a 700 m/s en superficie.

Eso convive mal con los `vs_cv_med` de 0,5 a 1,7 % que reportaban las corridas:
esos valores salian de configuraciones puntuales y no representan al conjunto.

**Consecuencia para el titular**: los ~11 m son SOPORTE DE LONGITUD DE ONDA, no
"Vs conocido hasta 11 m". Dentro de ese rango el perfil sigue mal determinado.
Lo que el dato sostiene con confianza es la CURVA c(f), que es muy consistente
entre pipelines (ver la figura de curvas: los cinco finalistas coinciden dentro
de pocos m/s entre 8 y 19 Hz). El paso de c(f) a Vs(z) es el eslabon debil.

Para tesis o paper, lo defendible es reportar c(f) con su banda de bootstrap y
un perfil Vs(z) con la banda de incertidumbre COMPLETA a la vista, no un perfil
unico.

## 11. La NOVENA cara: el score y la metrica endurecida eran dos caminos distintos

Auditoria adversarial del 2026-08-23 (`cache/auditoria_adversarial.txt`), con
arbitro independiente. Encontro una explotacion **viva en el ranking** y la
demostro corriendo sobre el dato real, no en teoria:

| pipeline (mismo gather, misma transformada) | n puntos | banda | z | misfit | energia | **score** |
|---|---|---|---|---|---|---|
| honesto, dp, apertura completa | 17 | 8,0-16,0 Hz | 8,81 | 2,83 % | 0,661 | **5,99** |
| picker que inventa 6 puntos en 8-10,5 Hz | 6 | 8,0-10,5 Hz | 18,56 | **0,063 %** | 0,640 | **16,45** |

Gana **+10,5 puntos inventando seis numeros**. Y el desajuste no sube: BAJA a
0,063 %, porque seis puntos casi planos en una banda de 2,5 Hz los ajusta
cualquier semiespacio rigido.

### 11.1 Causa raiz: dos rutas paralelas para la misma cantidad

Los parches de las caras 1 a 8 se fueron aplicando a la metrica que se
**reporta** y no a la que **alimenta el score**:

```
sano  ---> lambda_max_sop   (tres bordes con margen)   REPORTADA, el score no la lee
m_inv ---> lam_usada ---> z_soporte ---> z_confiable   ALIMENTA EL SCORE, sin filtros
```

`puntos_invertibles` solo filtraba aliasing y el borde de resolucion **sin
margen**. El endurecimiento de la sexta cara era, respecto del ranking, codigo
muerto. En el cache habia **20 filas con z exactamente igual a 1,5·L/2**, y eran
las de score mas alto de todo el benchmark, incluido el primer puesto del
barrido fino (score 12,49, z = 15,00 con L = 20).

### 11.2 El diagnostico estructural, que es lo que importa

> Todo lo que se **premia** es un MAXIMO (z = max de lambda sobre los puntos
> invertidos). Todo lo que lo **vigila** era una MEDIA sobre la curva entera
> (`pegado_alias`, `pegado_lambda`, `energia_curva`). Una media nunca detecta un
> maximo fijado por un solo punto: con 1 punto de 89 da 0,011 y ningun umbral se
> dispara.

Es la misma asimetria de la sexta cara, resucitada un nivel mas abajo. Mientras
la cantidad premiada y la que la vigila esten en escalas distintas, cada parche
puntual **mueve el agujero de lugar en vez de cerrarlo**. Por eso ahora la
vigilancia es una propiedad DEL PUNTO que fija el maximo (`borde_del_max`,
`caida_sin_el_max`), no un promedio.

### 11.3 Otros seis agujeros medidos en la misma auditoria

- **`energia_curva` premia lo que la primera cara quiso matar.** Medido sobre el
  mismo gather: una curva **pegada al tope de la grilla** le gana a una curva
  aleatoria en **9 de 10 transformadas** (en sparse_l1, 0,505 contra 0,219). Y
  el umbral absoluto de 0,70 no es comparable entre transformadas: una curva
  aleatoria saca 0,42 en park y **0,637 en music**, o sea que en music el ruido
  puro queda a 0,063 del umbral. Al reves, el dp legitimo en park saca 0,661 y
  **paga castigo**. Corregido con `energia_norm` (estandarizada contra curva
  aleatoria y `pick_simple` sobre la MISMA imagen) y `energia_rama` (fraccion de
  filas en que la curva cae dentro del lobulo a media altura del pico).
- **`boot_std` premiaba la saturacion.** 22 filas con **cero exacto**, todas con
  24-49 % de sus puntos clavados en la linea de aliasing: el desvio nulo venia de
  que la curva es una funcion deterministica de la geometria (c = 2·dx·f), no del
  dato. En la tier list de estabilidad quedaban tier S.
- **1 m de profundidad compraba 2,86 puntos porcentuales de desajuste**, sin
  techo ni umbral de rechazo. z entraba 1:1 y el misfit con peso 0,35.
- **El misfit no era comparable entre configuraciones.** Sobre 404 filas,
  `corr(n_puntos_inv, misfit) = +0,50` y `corr(span_f, misfit) = +0,50`: la mitad
  de la varianza del misfit la explicaba cuantos puntos habia y que tan ancha era
  la banda, no que tan bien anda el metodo. Medido sobre el mismo tramo: los 6
  puntos de mayor frecuencia dan 0,388 % contra 2,826 % del tramo completo, **7
  veces mejor sin que mejore nada**.
- **`sesgo_transformadas` recorria dos de los tres registros.** `sparse_l1` y
  `music` no tenian entrada, `sesgo_prior` devolvia NaN y el score las **eximia**
  del unico control de exactitud que tiene: hasta 12,5 puntos de ventaja frente a
  sst. Y sparse_l1 es justamente la que la seccion 7 marca como resolucion falsa.
- **Falso NEGATIVO en la seleccion de tramo.** El minimo de tramo era 4 pero el
  gate de inversion es 6: un tramo espurio de 5 puntos ganaba la seleccion (el
  criterio es *mayor lambda*, o sea exactamente la cantidad premiada) y despues
  mataba la configuracion entera. La busqueda estaba **tirando pipelines buenos**.

### 11.4 Un resultado negativo verificado, que conviene no olvidar

La penalizacion `penal = 1 + 2·(1 - m/pedidos)` de `_misfit` **NO es
explotable**: el denominador son los puntos que uno pidio, no el largo del
vector, asi que pedir menos puntos no la baja. Se verifico leyendo el codigo y
comprobandolo contra los CSV.

Tampoco se encontro ninguna metrica de `image_metrics` que mejore
monotonamente al achicar la mascara, ni ninguna metrica de imagen que entre al
score: el dano de esa familia queda acotado a las figuras y a las tier lists.

### 11.5 Consecuencia sobre lo ya publicado

**Todo ranking anterior a este commit hay que releerlo.** Las 20 filas con z en
el borde encabezaban las tablas, y los tres primeros puestos de la etapa 2 eran
Kalman ganando por z con 43-68 % de sus puntos apoyados en la linea de aliasing.
Los numeros de HALLAZGOS 4-bis y 9 salen de ese ranking.

Lo que **no** cambia: la seccion 10 (la profundidad de ~11 m ya salia de las
lambdas efectivamente invertidas) y la seccion 2 (monotonia), que se midieron
contra verdad conocida y no dependen del score.

## 12. DP + Kalman + RTS: la respuesta es NO, salvo en un regimen concreto

Banco de 276 configuraciones x 6 regimenes sinteticos con verdad conocida x 3
semillas (`bench_pickers.py`), con PRESUPUESTO PAREJO: `lam` y `max_jump` son
parametros del DP y el DP esta adentro de las tres variantes hibridas, asi que
todas heredan la misma grilla de continuidad. Sin eso las hibridas corrian con
`max_jump`=30 mientras el mejor DP usaba 15 y perdian por el sub-barrido, no
por el Kalman: en la primera corrida daban err_pond 8-10 contra 2,36 del DP.

Criterio: `err_pond` = RMSE / sqrt(cobertura), para que censurar los puntos
dificiles no sea una forma de ganar.

| familia | err_pond medio | **peor regimen** | cobertura | energia | inventa en el hueco |
|---|---|---|---|---|---|
| **kf_prior_dp** | **2,29** | **4,44** | 0,99 | 0,973 | **0 %** |
| dp_censurado | 2,31 | 6,87 | 0,99 | 0,978 | **0 %** |
| dp (baseline) | 2,34 | 6,87 | 1,00 | 0,976 | 100 % |
| dp_kf_rts | 3,09 | 7,10 | 1,00 | 0,910 | 100 % |
| dp_multipico | 7,92 | 34,46 | 0,99 | 0,987 | 0 % |
| kalman_viejo | 6,41 | 8,49 | 1,00 | 0,798 | 100 % |

Por regimen (err_pond de la mejor configuracion de cada familia):

| familia | limpio | ruido alto | modo fuerte | hueco | piso alto | **cruce** |
|---|---|---|---|---|---|---|
| dp | 1,17 | 2,17 | 1,29 | 1,24 | 1,29 | **6,87** |
| kf_prior_dp | 1,93 | 2,43 | 1,83 | 1,86 | 1,24 | **4,44** |
| dp_kf_rts | 1,34 | 2,59 | 1,57 | 1,68 | 4,24 | 7,10 |

### 12.1 Lo que contesta el banco

- **DP -> Kalman -> RTS (la variante B, la que se pedia) NO supera al DP.**
  err_pond 3,09 contra 2,34, peor en cinco de los seis regimenes, y ademas
  baja la energia sobre la curva de 0,976 a 0,910. El suavizado posterior
  solo puede alejar la curva de los maximos: no tiene forma de agregar
  informacion. Resultado negativo limpio.
- **El KALMAN COMO PRIOR DENTRO DEL DP (variante C) si aporta, y en un solo
  lugar: el CRUCE de modos.** Ahi el DP pasa de 6,87 a 4,44, un 35 % de mejora
  en el peor caso. Tiene sentido fisico: cuando dos ramas casi se tocan la
  energia sola no alcanza para decidir, y la prediccion del filtro aporta la
  informacion que falta. En los demas regimenes el prior EMPEORA levemente
  (1,17 -> 1,93 en limpio): el precio de meter un modelo donde el dato ya
  alcanzaba.
- **El multi-pico colapsa con un modo superior fuerte** (34,46): el trellis de
  picos se engancha al modo 1 y no vuelve. Resultado negativo.
- **El Kalman viejo es el peor de todos** (6,41 contra 2,34), lo que confirma
  la seccion 5-ter por un camino independiente y con verdad conocida.

### 12.2 El hallazgo que no se buscaba: el DP inventa curva

**El DP entrega curva en el 100 % de las frecuencias de un hueco donde solo hay
ruido de amplitud 1e-6.** No es un defecto del Kalman: es del picker principal
del benchmark, y estaba invisible porque ninguna metrica lo miraba.

En el banco sintetico, la censura por pico/fondo lo arregla **sin costo**:
`dp_censurado` da err_pond
2,31 contra 2,34 del DP (dentro del ruido) y pasa de 100 % a 0 % de puntos
inventados. Es lo mas barato que se puede agregar al pipeline.

Ojo con COMO se censura, porque la primera version no funcionaba: la energia
normalizada POR FILA es ciega a filas de puro ruido, porque su propio maximo la
normaliza a ~1. Un hueco de amplitud 1e-6 daba `e_cresta` ~ 1 y el umbral
`e_min` no lo tocaba. Hace falta el criterio ABSOLUTO pico/fondo, que es
invariante de escala pero si distingue ruido (~2) de rama coherente (10 a 100).
Es la misma leccion que la novena cara: normalizar por lo local esconde
exactamente lo que se quiere detectar.

### 12.3 Recomendacion, corregida por la ablacion sobre dato real

En verdad sintetica, **`dp_censurado`** sigue siendo el control mas barato para
dejar de inventar puntos. Pero no se transporta automaticamente como picker
principal. Sobre las mismas 16 bases Park y los mismos tres stacks, el DP tuvo
**25/48** ejecuciones admisibles y la version censurada **18/48**: no rescato
ninguna y perdio siete. El misfit mediano bajo apenas 0,19 puntos, sin evidencia
pareada (`p=0,252`), a costa de 0,079 de cobertura mediana.

Por eso el pipeline real principal queda en **Park + DP**, y la curva censurada
con `snr_min` calibrado se dibuja como **QC obligatorio**: identifica las filas
que el DP llenaria aunque no tengan soporte, pero no sustituye silenciosamente
la curva ni entra a la inversion hasta que la configuracion concreta preserve
los gates. Donde haya cruce de modos sospechado, `kf_prior_dp` sigue siendo una
hipotesis util en sinteticos, no un default real. **`dp_kf_rts` y
`dp_multipico` se descartan** con evidencia.

## 13. La DECIMA cara, creada la misma noche que se cerro la novena

El arnes adversarial (`adversarial.py`) encontro que **los pickers con censura
que se agregaron para que el DP dejara de inventar curva se pueden dar vuelta y
usar para GANAR**.

| picker (park, 22-42, dato real) | cobertura | z_sop_15L | score ANTES del gate |
|---|---|---|---|
| dp | 1,00 | 10,75 | 5,83 |
| **dp_censurado con e_min = 0,75** | **0,43** | 9,88 | **7,55  (+29,5 %)** |

Todo mejora cuando se tiran los puntos dificiles: el desajuste baja, el
bootstrap baja, la energia sube. Lo unico que empeora es la cobertura, y la
cobertura no estaba en el score.

**La leccion, que ya es un patron y conviene tratarlo como tal: cada control
nuevo que se agrega es una palanca nueva.** La censura es correcta como
comportamiento y explotable como metrica, y las dos cosas son ciertas a la vez.
No hay forma de agregar un control sin agregar tambien la obligacion de
vigilarlo.

Corregido con un gate de cobertura (< 0,70 descalifica) mas castigo progresivo
por debajo de 0,90. Verificado: la trampa pasa de 7,55 a -1000 y el DP honesto
queda intacto con cobertura 1,00.

### 13.1 Efecto colateral: el umbral de censura NO es transportable

Al poner el gate salio otra cosa. `snr_min = 3,0`, que sobre los sinteticos del
banco de pickers no censuraba practicamente nada y daba el mejor resultado de
su familia, sobre el dato REAL de park deja **cobertura 0,08**: censura el 92 %
de la banda.

Es el mismo problema que la auditoria encontro con el umbral 0,70 de
`energia_curva`: un umbral absoluto sobre una cantidad cuya escala depende de
la transformada y del dato. Los sinteticos del banco tienen un piso de ruido
uniforme y controlado; el dato real no. **El umbral de censura hay que
calibrarlo por transformada sobre el dato real, no heredarlo del sintetico.**

Consecuencia practica: `dp_censurado` solo puede usarse con `snr_min` calibrado,
nunca con el 3,0 sintetico, y primero como QC. La ablacion final de la seccion
21 demuestra por que: incluso bien calibrada, la censura cambia la cresta y
puede perder ejecuciones que el DP mantenia admisibles. Con `e_min = 0,50` la
cobertura queda en 0,72, apenas por encima del gate; no es un default defendible.

## 14. Que sobrevive a los ataques y que no

Siete ataques sobre el pipeline completo (`adversarial.py --rapido`, park).

**SOBREVIVE — c(f) es una propiedad del dato, no del metodo:**

| ataque | dispersion mediana en 12-30 Hz |
|---|---|
| cambiar la transformada (park, cwt_stockwell, cwt_morlet, fdbf) | **2,28 m/s** |
| cambiar el picker (7 pickers distintos) | **1,89 m/s** |

Dos resultados negativos verificados y son los mas importantes del benchmark:
sobre c ~ 85-170 m/s, una dispersion de 2 m/s entre metodos completamente
distintos dice que la curva la pone el dato.

**NO SOBREVIVE — Vs(z) es el eslabon debil, ahora cuantificado:**

| ataque | efecto |
|---|---|
| ruido de 2 a 10 m/s sobre c(f) | Vs se mueve hasta **39,4 %** |
| cambiar solo la semilla de la inversion | CV de Vs **17,2 %** |
| quitar los offsets 32 y 40 m | c(f) se mueve **29,76 m/s** RMS |
| quitar el 75 % de los golpes | z_sop_15L cambia **29,7 %** |

Notar la asimetria: cambiar de transformada mueve c(f) 2,28 m/s, pero quitar
DOS offsets la mueve 29,76 m/s. **La geometria pesa trece veces mas que el
procesamiento.** Es coherente con todo lo demas del benchmark y con el plan de
mediciones: lo que falta es dato, no algoritmo.

### 14.1 El precio del supuesto de monotonia, medido

Con verdad conocida y tres perfiles sinteticos:

| perfil verdadero | error de Vs |
|---|---|
| gradiente suave | 7,2 % |
| contraste fuerte a 5 m | 13,5 % |
| **inversion de velocidad (capa blanda debajo de una rigida)** | **39,5 %** |

Y el numero que hay que escribir en la tesis: **la monotonia oculto el 100 % del
contraste invertido**. No lo atenua: lo borra. La seccion 2 dice que sin
monotonia la inversion converge de forma consistente a un perfil equivocado
(107 % de error), asi que el supuesto sigue siendo la opcion correcta; pero su
costo ya no es una advertencia cualitativa, es 39,5 % de error y ceguera total
a una inversion de velocidad real.

## 15. Vs(z): de donde viene la incertidumbre, medido y separado

> **LEER ANTES: VER LA CORRECCION DE LA SECCION 16.** La comparacion de CV
> entre distinto numero de capas que aparece mas abajo NO es valida: el CV
> mediano sobre la profundidad esta sesgado por construccion hacia los
> modelos con menos capas. La conclusion (tres capas) se sostiene, pero por
> el criterio `%dato`, no por el CV.

52 configuraciones de inversion sobre las curvas de bootstrap del dato REAL
(`correr_inversion.py`, 197 min). Para cada una se corre la grilla completa
24 curvas de bootstrap x 5 semillas = 120 inversiones, y la varianza se
descompone por ANOVA en dos fuentes que hasta ahora se median mezcladas:

- **ruido del dato**: fijada la semilla, cuanto se mueve Vs entre remuestreos.
- **no unicidad**: fijado el remuestreo, cuanto se mueve entre semillas.

La columna `%dato` es la fraccion de la varianza que viene del dato.

### 15.1 El resultado principal: con 5 capas, la mitad de la incertidumbre es el OPTIMIZADOR

| pipeline | configuracion | misfit % | CV % | z_inf [m] | **% dato** |
|---|---|---|---|---|---|
| park 22-42 | **capas = 3 monotono** | 1,66 | **3,0** | 10,8 | **100** |
| park 22-42 | capas = 4 monotono | 1,33 | 7,8 | 10,8 | 52 |
| park 22-42 | capas = 5 monotono | 1,64 | 8,1 | 10,8 | 56 |
| park 22-42 | capas = 7 monotono | 3,62 | 10,0 | 10,8 | 53 |
| park 22-42 | capas = 5 LIBRE | 2,05 | **69,0** | - | 46 |
| cwt_stockwell 22-46 | capas = 3 monotono | 3,90 | 36,8 | 11,0 | 100 |
| cwt_stockwell 22-46 | capas = 5 monotono | 4,20 | 64,9 | 11,0 | 52 |
| cwt_stockwell 22-46 | **M0+M1 capas = 5** | 6,96 | **24,0** | 11,0 | **88** |
| cwt_stockwell 22-46 | M0+M1+M2 capas = 6 | 11,58 | 18,0 | 11,0 | 89 |

**Con 3 capas el 100 % de la incertidumbre de Vs(z) viene del dato. Con 4 o mas
capas, la mitad viene del optimizador.** Es la explicacion de la contradiccion
que reporta la seccion 10.2 (CV de 0,5-1,7 % en las corridas contra 25-190 %
al dibujar): los dos numeros median cosas distintas y ninguno decia cual.

El `n_capas` por defecto del benchmark era 5. Con el dato que hay, **tres capas
es lo defendible**: mismo misfit (1,66 contra 1,64 %), la misma profundidad
informativa, CV de 3,0 % en vez de 8,1 %, y toda la incertidumbre atribuible al
dato en vez de a la evolucion diferencial. No es que tres capas describan mejor
el subsuelo: es que **el dato no sostiene mas de tres**.

### 15.2 Los modos superiores compran certidumbre, no exactitud

En cwt_stockwell 22-46, M0+M1 baja el CV de 64,9 % a 24,0 % y sube `%dato` de
52 a 88, **a cambio de subir el misfit de 4,20 a 6,96 %**. En park 22-42, donde
el fundamental ya esta bien restringido (CV 8,1 %), el multimodo no aporta
(9,5 %) y el misfit sube de 1,64 a 4,57 %.

O sea: los modos superiores sirven donde el fundamental solo es ambiguo, y
molestan donde no lo es. Es consistente con la seccion 3 pero con el signo
matizado: lo que reducen es la NO UNICIDAD, no el error de ajuste. M0+M1+M2
lleva el CV mas abajo todavia (15,7-18,0 %) pero con misfit de 9,7-11,6 %, que
esta por encima del umbral de rechazo: **el modo 2 no es identificable en este
dato**.

### 15.3 Resultados negativos

- **La regularizacion de Occam sobre la curvatura NO ayuda.** lam_reg = 0,2
  sube el CV de 8,1 a 12,4 %; lam_reg = 1,0 lo lleva a 22,8 %; lam_reg = 5,0 a
  42,5 % y ademas baja la profundidad informativa de 10,8 a 8,2 m. Con la
  monotonia ya impuesta, agregar suavidad sobre-restringe: el optimizador gasta
  grados de libertad en aplanar el perfil en vez de ajustar la curva.
- **La inversion LIBRE no es informativa en ningun punto.** CV de 58,4 a 69,0 %
  y `z_informativa` indefinida: la banda de datos nunca llega a ser mas angosta
  que la banda a priori del optimizador. Confirma la seccion 2 por un camino
  independiente y mucho mas fuerte: no es solo que converja a un perfil
  equivocado, es que **no restringe nada**.

### 15.4 Cuidado con como leer `z_informativa`

Da 10,1-11,0 m en TODAS las configuraciones que la tienen definida, y esos son
exactamente los valores de lambda_max/2 de cada pipeline. La metrica esta
**censurada por arriba**: la grilla de consulta llega hasta el soporte de
longitud de onda, asi que 11,0 m significa "la banda es mas angosta que la a
priori en todo el rango que se pudo preguntar", no "hasta 11 m si y despues no".

La lectura correcta es positiva y mas fuerte de lo que sugeria la seccion 10.2:
**dentro del soporte de longitud de onda, el dato SI restringe el perfil**. Lo
que la seccion 10.2 vio como dispersion enorme era, en buena parte, la mitad de
la varianza que aporta el optimizador con 5 capas y que con 3 desaparece.

## 16. CORRECCION a la seccion 15: el CV entre distinto numero de capas NO es comparable

La seccion 15.1 concluyo que "tres capas es lo defendible" apoyandose en que el
CV de Vs baja de 8,1 % (5 capas) a 3,0 % (3 capas). **Esa justificacion esta
mal**, y la delato la figura de bandas al dibujarla.

### 16.1 La evidencia

| configuracion (park 22-42) | std mediana | std p90 | std maxima | CV mediano |
|---|---|---|---|---|
| **capas = 3** | **5,31** | **5,31** | 43,16 | 0,030 |
| capas = 4 | 13,54 | 26,90 | 36,69 | 0,078 |
| capas = 5 | 12,73 | 22,46 | 32,86 | 0,081 |
| capas = 7 | 16,57 | 23,03 | 45,92 | 0,100 |

Mirar la fila de 3 capas: **la mediana y el percentil 90 son el MISMO numero
(5,31)**. Eso solo puede pasar si al menos el 40 % del rango de profundidad
tiene un desvio identico, y solo puede tener un desvio identico si tiene un
mismo valor de Vs. Con 3 capas monotonas sobre 11 m, el perfil que sale es un
escalon: ~78 m/s hasta 2,4 m y ~178 m/s de ahi hasta el fondo.

**El CV mediano sobre la profundidad esta sesgado por construccion hacia los
modelos con menos capas**, porque promedia sobre un perfil que tiene menos
valores distintos. No mide cuanto restringe el dato: mide cuantos numeros
libres tiene el modelo. Comparar CV entre modelos con distinto numero de
parametros es comparar rigideces, no ajustes.

Es la misma familia de error que las diez caras anteriores: **un estadistico
resumen (la mediana sobre la profundidad) escondiendo una estructura
concentrada** (todo el desvio vive en la interfaz, donde salta a 43 m/s).

### 16.2 Lo que SI se sostiene de la seccion 15

La descomposicion `%dato` es una razon DENTRO del mismo modelo (varianza entre
remuestreos sobre varianza total), asi que no la afecta este sesgo:

| capas | % de la varianza que viene del dato |
|---|---|
| 3 | 100 |
| 4 | 52 |
| 5 | 56 |
| 7 | 53 |

Eso sigue diciendo algo real y es el argumento que hay que usar: **a partir de
la cuarta capa, la mitad de la dispersion de Vs(z) la aporta el optimizador y
no el dato**. O sea que las capas extra no las esta determinando la medicion.
La conclusion practica ("el dato no sostiene mas de tres capas") sobrevive; lo
que no sobrevive es la via por la que se la habia justificado.

### 16.3 Donde vive realmente la incertidumbre

Fraccion de la varianza total de Vs por tramo de profundidad:

| tramo | % del rango | **3 capas** | **5 capas** |
|---|---|---|---|
| 0-2 m | 18 % | 0,2 % | 2,4 % |
| **2-3 m (la interfaz)** | 10 % | **37,8 %** | **22,5 %** |
| 3-6 m | 26 % | 7,1 % | 10,1 % |
| **6-11 m (el fondo)** | 46 % | **54,9 %** | **64,9 %** |

Con los dos modelos, mas del 85 % de la incertidumbre se concentra en dos
lugares: **la interfaz y el tramo profundo**. Los primeros 2 m estan
practicamente determinados (0,2-2,4 % de la varianza en el 18 % del rango).

Es fisicamente esperable y conviene reportarlo asi en vez de con un CV unico:
la onda superficial resuelve bien la parte somera, resuelve mal donde el perfil
cambia, y pierde resolucion con la profundidad. Un numero unico de "CV de Vs"
promedia esas tres cosas y no describe ninguna.

### 16.4 Que hay que reportar entonces

- **No** un CV unico, ni una comparacion de CV entre modelos de distinto
  numero de capas.
- **Si** la banda por percentiles contra profundidad, con las dos componentes
  (dato y no unicidad) dibujadas por separado, y con la fraccion de varianza
  por tramo.
- Y al elegir el numero de capas, el criterio es `%dato`, no el CV.

## 17. El coeficiente de Poisson fijo es un supuesto MUCHO mas caro de lo que parece

Salio de contrastar contra el estudio hidrogeologico del campus (SEV, julio
2023), que ubica el nivel freatico entre 10 y 30 m. Eso obliga a preguntarse si
nu = 0,35 vale por encima y por debajo del freatico, y al medirlo aparecio algo
mas grande que la pregunta original.

### 17.1 En semiespacio homogeneo, nu casi no importa. En medio estratificado, si

La regla de bolsillo que se cita siempre es que la velocidad de Rayleigh
depende de Vs y muy debilmente de nu. Para un SEMIESPACIO es cierto:

| nu | c_R/Vs (disba) | c_R/Vs (Viktorov analitico) | dif |
|---|---|---|---|
| 0,25 | 0,9194 | 0,9200 | −0,07 % |
| 0,35 | 0,9350 | 0,9348 | +0,02 % |
| 0,49 | 0,9541 | 0,9522 | +0,20 % |

Entre nu = 0,25 y 0,49 la razon se mueve **3,8 %**. Y de paso queda validado
`disba` contra la formula analitica: coincide dentro del 0,2 %.

Pero sobre un perfil ESTRATIFICADO como el del sitio (78 m/s hasta 2,4 m, luego
150 y 190 m/s) el efecto es de otro orden:

| nu | c(10 Hz) | c(15 Hz) | desvio medio respecto de nu=0,25 |
|---|---|---|---|
| 0,25 | 119,3 | 86,3 | 0,00 % |
| 0,30 | 127,3 | 89,5 | 4,44 % |
| **0,35** (el que usamos) | **135,5** | **93,2** | **9,21 %** |
| 0,40 | 143,5 | 97,3 | 14,14 % |
| 0,45 | 150,7 | 101,9 | 19,00 % |
| 0,49 | 155,7 | 105,8 | 22,69 % |

**Cinco veces mas sensible que el semiespacio.** En un medio con contraste
fuerte la funcion secular de Rayleigh depende de Vp de cada capa, no solo de
Vs, y la regla de bolsillo deja de aplicar.

### 17.2 Una hipotesis propia que resulto FALSA

La primera explicacion que se me ocurrio fue el acoplamiento de densidad:
`rho_de_vp(vp_de_vs(vs, nu))` hace que rho dependa de nu, y entre nu = 0,25 y
0,49 la densidad pasa de 1,245 a 1,773 g/cm3, un 42 % de cambio que ademas es
poco fisico.

Se midio fijando rho en 1,9 g/cm3 para todas las capas:

| nu | con rho atada a nu | con rho FIJA |
|---|---|---|
| 0,49 | 22,69 % | **21,12 %** |

El acoplamiento de densidad explica **1,6 puntos de 22,7**. La hipotesis era
falsa: el efecto es del Vp en la funcion secular, no de la densidad. Queda
anotado porque la explicacion equivocada era la comoda y la plausible.

### 17.3 La consecuencia incomoda: el misfit que reportamos esta por debajo del error del modelo

Los mejores pipelines ajustan la curva con un desajuste de **1,1 a 1,6 %**.
Equivocarse en nu por ±0,10 mueve la curva teorica **~9 %**.

O sea que **se esta ajustando a un 1 % una curva cuyo modelo directo tiene una
incertidumbre sistematica del orden del 9 %**. El misfit bajo no significa que
el perfil sea correcto: significa que el optimizador encontro un Vs(z) que
reproduce la curva CON EL nu QUE LE IMPUSIMOS. Cualquier ranking que ordene
configuraciones por decimas de punto de misfit esta ordenando ruido frente a
este sesgo.

### 17.4 Donde pega el error, medido

Se genero la curva con `nu_real` y se invirtio con `nu = 0,35`, tres capas:

| nu real | Vs superficial | error | Vs profunda | error |
|---|---|---|---|---|
| 0,25 | 77,2 | −1,0 % | 201,3 | +6,0 % |
| 0,30 | 78,2 | +0,2 % | 211,2 | +11,1 % |
| 0,35 (correcto) | 79,1 | +1,4 % | 221,3 | **+16,5 %** |
| 0,40 | 80,0 | +2,6 % | 228,5 | +20,3 % |
| 0,45 | 81,0 | +3,8 % | 235,0 | +23,7 % |

Dos lecturas:

- **La Vs somera es robusta a nu** (−1 % a +3,8 %). El valor de ~78 m/s de la
  capa superior no se cae si nu esta mal.
- **La Vs profunda no lo es** (+6 % a +24 %). Y notar la fila del medio: aun
  con el nu CORRECTO el error de la capa profunda es +16,5 %. Ese piso no es de
  nu: es la no unicidad que ya reporta la seccion 16, que concentra el 55-65 %
  de la varianza en el tramo 6-11 m. nu la empeora, no la causa.

### 17.5 Que hacer

1. **Reportar Vs(z) con una banda que incluya la incertidumbre de nu**, no con
   un nu unico. Concretamente: invertir con nu en 0,25, 0,35 y 0,45 y publicar
   la envolvente. Es barato y es honesto.
2. **No ordenar configuraciones por decimas de misfit.** Con un sesgo de modelo
   del 9 %, la diferencia entre un misfit de 1,1 % y uno de 1,6 % no significa
   nada. El ranking de la seccion 1.1 del informe hay que leerlo como "estas
   diez son equivalentes" y no como un orden.
3. **La Vs somera (0-2,4 m) es lo defendible**: es robusta a nu, es donde la
   seccion 16 mide que la incertidumbre es minima, y es donde el SEV describe
   una unidad clara (suelo residual seco y compactado).
4. Sobre el freatico entre 10 y 30 m: el rango empieza en el borde de nuestro
   soporte (~11 m) y se extiende por debajo. No alcanza para declarar saturada o
   no saturada la ultima capa, ni para elegir nu. La tabla 17.4 da el signo de
   escenarios sinteticos, no una correccion aplicable al sitio.

## 18. `snr_min` calibrado sobre dato real: 3,0 no era transportable

La seccion 13 habia dejado el pendiente explicito: `snr_min=3,0` gano en el
banco sintetico pero sobre Park real borraba el 92 % de la banda. Se cerro sin
usar score, misfit de inversion ni profundidad, porque las tres metricas mejoran
artificialmente al borrar puntos dificiles.

### 18.1 Metodo anti-sesgo

Se dividieron los golpes reales cuatro veces en mitades disjuntas. Una frecuencia
tiene soporte cuando el DP encuentra la misma cresta en ambas mitades dentro de
media FWHM combinada, con soporte en al menos 3/4 particiones. El umbral es el
percentil 5 del pico/fondo en esas frecuencias, limitado de antemano para
conservar al menos 90 % de las 75 filas resolubles.

| transformada | `snr_min` real | cobertura | IC95 por bloques | cobertura con 3,0 |
|---|---:|---:|---:|---:|
| **park** | **1,283771** | **0,933** | 1,270-1,341 | 0,08 |
| cwt_stockwell | 1,191135 | 0,907 | 1,150-1,256 | 0,00 |
| cwt_morlet (4 ciclos) | 1,065349 | 0,947 | 1,042-1,184 | 0,00 |
| cwt_morlet (6 ciclos) | 1,179352 | 0,907 | 1,131-1,252 | 0,00 |
| cwt_morlet (8 ciclos) | 1,189000 | 0,907 | 1,100-1,257 | 0,04 |
| cwt_morlet (10 ciclos) | 1,138859 | 0,907 | 1,098-1,215 | 0,067 |

Los umbrales **dependen de la transformada y de su parametrizacion efectiva**:
en Morlet, reciclar el valor de 6 ciclos para 4/8/10 habria mezclado escalas de
contraste distintas. El default de `dp_censurado`
queda en cero (sin gate) y el llamador tiene que pasar el valor calibrado de
forma explicita; asi un numero sintetico no vuelve a filtrarse silenciosamente
al dato real.

### 18.2 Hallazgo lateral: el problema de los hibridos no era `snr_min`

Incluso con `snr_min=0`, los hibridos pierden cobertura por un gate independiente
cuando R llega cerca de `Rmax`:

| picker (park) | cobertura sin gate SNR |
|---|---:|
| dp_censurado | 1,000 |
| dp_kf_rts | 0,427 |
| dp_multipico | 0,280 |
| kf_prior_dp | 0,187 |

En las dos CWT queda entre 0,05 y 0,27. Con el piso predeclarado de 0,90, los
hibridos **no son admisibles sobre dato real** hasta recalibrar o retirar el gate
de R. Ajustar `snr_min` para salvarlos habria confundido dos censuras distintas.

## 19. Nu por capa: la envolvente real confirma que el daño vive en profundidad

`inversion.py` aceptaba un unico nu escalar, de modo que no podia representar un
semiespacio potencialmente saturado sin cambiar tambien las capas someras. Ahora
acepta un valor por capa y lo registra en la salida. Se invirtio la misma curva
Park 22-42 con tres capas monotonas, cinco escenarios y seis semillas cada uno:

| escenario nu (capa 1/2/3) | misfit | Vs (capa 1/2/3) m/s |
|---|---:|---:|
| 0,25 / 0,25 / 0,25 | 1,00 % | 77,8 / 208,0 / 277,2 |
| 0,35 / 0,35 / 0,35 | 1,32 % | 77,3 / 180,2 / 311,0 |
| 0,45 / 0,45 / 0,45 | 1,20 % | 75,9 / 165,5 / 276,3 |
| 0,25 / 0,30 / 0,49 | **0,96 %** | 77,7 / 202,2 / 233,8 |
| 0,35 / 0,35 / 0,49 | 1,32 % | 77,3 / 180,2 / 274,3 |

No es una estimacion de nu: son esquinas de sensibilidad. Pero el patron es
inequivoco. La Vs superficial se mueve apenas **1,9 m/s**, mientras la envolvente
completa tiene ancho mediano **42,5 m/s** y maximo **132,1 m/s** cerca de las
interfaces. Un semiespacio con nu alto baja la Vs profunda de 311,0 a 274,3 m/s
sin cambiar el misfit a dos decimales. El dato no elige entre esas fisicas.

La recomendacion de la seccion 17 queda implementada: reportar una envolvente de
nu y no un perfil unico. Lo que todavia falta para convertirla en incertidumbre
probabilistica es medir Vp o imponer una distribucion externa justificable de
nu(z).

## 20. La inversion sugerida por SEV no aparece en las interfaces resolubles

Se corrigio la prueba original, que comparaba solo el mejor de varios intentos
libres y podia confundir convergencia con evidencia. La version final ajusta
modelo monotono y libre en cada uno de 24 remuestreos, con cuatro semillas por
lado, e inyecta la solucion monotona como punto factible del modelo libre.

Con las interfaces observables de SEV 01 en 2,06 y 4,15 m, el misfit base fue
**0,0207 en ambos modelos** y hubo **0/24** descensos dirigidos bajo 4,15 m
(IC Wilson 95 % 0-13,8 %). El delta de misfit pareado mediano fue practicamente
cero. El dato no aporta evidencia positiva de una capa lenta, pero el empate
tampoco demuestra que la monotonia sea una propiedad del terreno.

La sensibilidad incluyendo la interfaz de 1,00 m produjo **10/24** descensos
(41,7 %; IC Wilson 95 % 24,5-61,2 %; prueba unilateral contra 50 %, p=0,846).
Esa interfaz esta fuera de la resolucion defendible de MASW y convierte el
problema en cuatro capas; que el resultado cambie es precisamente evidencia de
dependencia de la parametrizacion. La conclusion geologica se restringe por eso
a las interfaces que el metodo puede sostener.

## 21. Cierre balanceado: Park+DP gana, los hibridos no pasan el gate real

La corrida final exigio **9 familias x 16 configuraciones base x 3 stacks =
432 ejecuciones**, mas 24 incompatibilidades F-J documentadas que no consumen
presupuesto. Las cuatro familias con censura se repitieron desde cero con
`snr_min` propio de Park, Stockwell o del ancho Morlet 4/6/8/10.

| familia | admisibles / 48 | score mediano total | misfit mediano % | z15L mediana m | cobertura mediana |
|---|---:|---:|---:|---:|---:|
| **park_dp** | **25** | **-4,05** | **4,09** | **8,24** | **1,000** |
| dp_censurado (grilla mixta) | 15 | -1000 | 4,73 | 7,96 | 0,853 |
| cwt_morlet_dp | 12 | -1000 | 16,23 | 4,13 | 1,000 |
| cwt_stockwell_dp | 9 | -1000 | 23,42 | 3,93 | 1,000 |
| fj_mod | 9 | -1000 | 26,67 | 9,41 | 1,000 |
| fj | 1 | -1000 | 34,90 | 9,74 | 1,000 |
| dp_kf_rts / dp_multipico / kf_prior_dp | **0 / 0 / 0** | -1000 | 5,85 / 1,97 / 0,94 | 3,17 / 4,33 / 4,09 | 0,208 / 0,230 / 0,191 |

La comparacion mas fuerte es Park contra Stockwell: comparten exactamente los
16 contextos, y Park da 25 contra 9 admisibles, cuatro veces menos misfit y el
doble de soporte mediano. El ranking global es **exploratorio**, no bloqueado:
solo dos contextos son comunes a las nueve familias, porque las familias con
hiperparametros hacen muestreo space-filling de sus propias grillas. Presupuesto
igual elimina la ventaja por cantidad de tiros; no elimina todo confusor.

### 21.1 La ablacion que separa picker de contexto

Sobre las 48 filas Park exactamente pareadas, activar solo la censura calibrada
dio **25 -> 18 admisibles**, con **0 rescates y 7 perdidas**. La cobertura bajo
0,079 de mediana; el misfit mejoro 0,19 puntos, pero sin evidencia pareada
(`p=0,252`). Tres perdidas aparecieron porque la nueva cresta quedo apoyada en
aliasing, dos por no convergencia, una por banda demasiado corta y una por
desajuste. La censura detecta huecos sinteticos reales, pero no es monotona en
la calidad del pipeline completo.

### 21.2 El apilado no mueve la mediana, pero si tiene cola

En 144 pares, `mean-trimmed20` da delta mediano de score 0 y delta de misfit
**+0,043 puntos**; `mean-corr_w`, 0 y 0. No hay desplazamiento sistematico
convincente (Wilcoxon `p=0,060` y `p=0,485`). Pero entre los 93 pares con misfit
finito, **18** cambian mas de 2 puntos contra trimmed20 y **15** contra corr_w;
el maximo es 27,8 y 11,6 puntos. El percentil 95 absoluto es 7,07 y 6,78.

Conclusion corregida: `mean` sigue siendo el default mas simple, no porque los
tres sean intercambiables. `trimmed20` y `corr_w` deben quedar como prueba de
sensibilidad; un resultado que cambia varios puntos con el stack es inestable
a golpes atipicos aunque la mediana global sea cero.
