# Contraste con el estudio hidrogeológico independiente (SEV, UCA Santa Librada, 2023)

**Qué es este documento.** Un cotejo entre dos estudios independientes del mismo
predio, hechos con métodos distintos, por equipos distintos, con más de tres
años de diferencia. No es una validación cruzada en sentido estricto: ninguno de los dos
mide lo que mide el otro. Es un contraste de contexto que en algunos puntos
converge, en otros se contradice, y en uno concreto **le pone una advertencia
seria a un supuesto central de nuestra inversión**.

**Convención de atribución.** A lo largo del texto se distingue siempre entre:

- **[INFORME]** — lo que dice el estudio hidrogeológico, con página.
- **[NUESTRO]** — lo que dice el benchmark MASW, con archivo y sección.
- **[INFERENCIA]** — lo que deduce el autor de este documento y no está escrito
  en ninguno de los dos.

---

## 0. Los dos estudios y qué tan cerca están

### 0.1 Identificación

| | Estudio A | Estudio B |
|---|---|---|
| Título | Estudio Hidrogeológico, Facultad de Ciencias y Tecnología, UC Campus Asunción – Sede Santa Librada | Benchmark MASW (esta tesis) |
| Autor | VÍCTOR GONZÁLEZ & ASOC. S.S. | — |
| Fecha | Julio 2023 [INFORME, p. 1] | 2026 |
| Método | Sondeos Eléctricos Verticales (SEV), Schlumberger, AB/2 máx 125 m; 3 sondeos [INFORME, p. 24] | MASW activa, 21 offsets de 10 a 50 m, dx = 2 m, 607 golpes [NUESTRO, `INFORME.md`] |
| Magnitud medida | Resistividad eléctrica ρ (Ω·m) | Velocidad de fase Rayleigh c(f) → velocidad de onda de corte Vs(z) |
| Alcance en profundidad | 125 m de exploración máxima [INFORME, p. 4] | 10–11 m de soporte de longitud de onda [NUESTRO, `00_INFORME_PRINCIPAL.md` §1.1] |
| Objetivo | Ubicar un pozo de agua | Caracterizar rigidez del suelo somero |
| Software de inversión | IPI2win v3.0, MSU [INFORME, p. 24] | `disba` + evolución diferencial, monotonía impuesta |

### 0.2 Distancia entre los dos sitios — el dato que condiciona todo lo demás

**Esto hay que declararlo antes que nada: no son el mismo punto.**

- **[INFORME, pp. 24 y 26]** SEV 01 está en coordenadas UTM 21S
  **X = 435595, Y = 7198920**, y el propio informe rotula su ubicación como
  **"Sector: Cancha de Fútbol"** / "Cancha de Futbol de la UC".
- **[Enunciado de la tarea]** Nuestro sitio "Canchita" está en el plus code
  **M9F6+Q95, Asunción**.
- **[INFERENCIA — cálculo propio]** Decodificando el plus code (OLC, recuperado
  contra referencia en Asunción) da **−25,325612 ; −57,639016**. Invirtiendo la
  proyección UTM 21S WGS84 de los SEV se obtiene:

| Punto | UTM 21S (E, N) | Lat, Lon (WGS84) | Distancia a "Canchita" |
|---|---|---|---|
| **SEV 01** — Cancha de Fútbol | 435595 ; 7198920 | −25,32492 ; −57,63993 | **≈ 120 m** |
| SEV 02 — Lindero Norte, Tte. Cantaluppi | 435698 ; 7199100 | −25,32330 ; −57,63890 | ≈ 258 m |
| SEV 03 — Lindero Norte, PTP de Contables | 435872 ; 7199128 | −25,32305 ; −57,63717 | ≈ 340 m |
| FT01 — pozo tubular profundo (Contables) | 435898 ; 7199114 | −25,32318 ; −57,63691 | ≈ 344 m |

**Cadena de procedencia de ese "120 m", explícita porque es frágil:** el plus code
viene del enunciado de la tarea, no del repositorio; **nuestro repositorio no
tiene coordenadas registradas de la línea sísmica** — el ítem "Fotografiar el
tendido y anotar coordenadas de los extremos" sigue sin tildar en
`FINAL_MEASUREMENTS.md:959`. La conversión OLC y la inversión UTM son cálculo
propio de este documento. Corrobora el resultado el hecho, independiente, de que
el sector de SEV 01 es literalmente una cancha de fútbol de la UC y nuestro sitio
es una cancha.

**Consecuencia para la lectura del resto del documento:**

1. **El contraste NO es puramente regional.** A 120 m, y dentro del mismo predio,
   es razonable hablar de "el mismo perfil geológico". Es más fuerte de lo que
   se esperaba al empezar.
2. **Pero tampoco es una validación puntual.** 120 m es más que nuestra apertura
   útil (40 m) y bastante más que la profundidad que resolvemos (11 m). Un cambio
   lateral de la capa somera en 120 m es perfectamente posible en un suelo
   residual.
3. **[INFERENCIA]** Con AB/2 = 125 m, el tendido completo de SEV 01 mide **250 m
   de largo** y su modelo 1-D promedia un volumen lateral grande. No conocemos
   el azimut de ese tendido ni las coordenadas de los extremos de nuestra línea,
   así que **no se puede afirmar que uno incluya al otro**. La cifra de 120 m es
   distancia entre ubicaciones nominales, no solapamiento demostrado.
4. **Solo SEV 01 admite comparación directa.** SEV 02 y SEV 03 quedan a 258 y
   340 m, sobre el lindero norte y con cota de terreno 6 y 9 m más alta
   [INFORME, p. 30]. Para nosotros son contexto, no contraparte.

---

## 1. Por qué los dos estudios NO miden lo mismo

Esta sección es la clave para leer todas las que siguen. Si se saltea, las
coincidencias parecen más fuertes de lo que son y las discrepancias parecen
errores cuando no lo son.

### 1.1 Qué controla cada magnitud

| | **Resistividad eléctrica (SEV)** | **Velocidad de onda de corte (MASW)** |
|---|---|---|
| Mecanismo físico | Conducción iónica por el agua de poros y conducción superficial en las arcillas | Rigidez al corte del esqueleto sólido: `Vs = √(G/ρ)` |
| Sube con | Cuarzo, sequedad, cementación silícea, baja porosidad | Compactación, confinamiento, cementación, edad |
| Baja con | Agua, sales disueltas, arcilla | Suelo suelto, arcilla plástica, baja tensión efectiva |
| **Es ciego a** | Rigidez mecánica: la resistividad sola no determina compactación | El fluido no aporta rigidez de corte directamente, pero saturación y succión sí pueden cambiar tensión efectiva, densidad y Vs |
| Depende de la estación | **Sí, mucho** — y el informe lo declara | **Puede depender** en suelos no saturados; la magnitud es específica del material y del estado tensional |

### 1.2 Las dos consecuencias que hay que tener presentes

**Consecuencia A — pueden coincidir en las interfaces y no coincidir en nada
más.** Un cambio de litología (arena → arena arcillosa) cambia las dos
magnitudes y produce una interfaz en los dos métodos, aproximadamente a la
misma profundidad. En cambio, un cambio *solo de compactación* dentro de la
misma litología puede mover Vs mucho más que ρ. Un cambio de humedad mueve ρ de
forma directa y también puede mover Vs indirectamente por succión y tensión
efectiva. Por eso el contraste compara principalmente **profundidades de
interfaz**, sin tratar ninguna de las dos magnitudes como traducción de la otra.

**Consecuencia B — "resistivo" no es sinónimo de "duro".** El informe describe la
capa superficial como *"seco y muy compactado"* [INFORME, p. 29]. La parte
"seco" es una lectura legítima de una resistividad alta. La parte "muy
compactado" **no puede salir de un SEV**: el método no mide compactación. Es una
descripción geológica de campo, y hay que tratarla como tal. Volvemos sobre esto
en la sección 4, porque es donde los dos estudios se rozan más fuerte.

### 1.3 Una limitación simétrica que conviene decir de entrada

Los dos métodos son **ciegos en el primer metro**, por razones distintas:

- **[INFERENCIA]** El SEV arranca en AB/2 = 2 m [INFORME, pp. 26–28], así que la
  capa 1 de los tres modelos está apenas restringida por un solo dato. En los
  modelos publicados, el espesor de esa capa vale **exactamente 1,00 m en SEV 01
  y SEV 02, y 1,02 m en SEV 03** — un patrón que sugiere un valor sembrado por
  el operador más que resuelto por el ajuste.
- **[NUESTRO]** Nuestro extremo de alta frecuencia está acotado por el aliasing
  espacial: con dx = 2 m la rama fundamental cruza el límite en ≈ 21 Hz
  [`HALLAZGOS.md` §8]. Con c ≈ 85–100 m/s en ese extremo, λ_mín ≈ 4–5 m y la
  profundidad somera confiable es del orden de **1,5–2,5 m**.

**[INFERENCIA]** Es decir: la afirmación de nuestro informe de que "los primeros
2 m están prácticamente determinados" (0,2 % de la varianza, `HALLAZGOS.md`
§16.3) debe leerse como **"son muy reproducibles"**, no necesariamente como
"están muy resueltos". Reproducibilidad y resolución no son lo mismo cuando hay
una restricción de modelo compartida por todas las corridas.

---

## 2. Los modelos del informe hidrogeológico, capa por capa

Extraídos de las tablas de IPI2win que aparecen en las páginas 26, 27 y 28
(ρ en Ω·m, h = espesor, d = profundidad del techo/base, Alt = cota m.s.n.m.).

### 2.1 SEV 01 — Cancha de Fútbol (≈ 120 m de nuestra línea) — [INFORME, p. 26]

Cota de terreno ≈ 73 m.s.n.m.

| n | Profundidad (m) | Espesor (m) | ρ (Ω·m) | Lectura litológica [INFORME, pp. 29, 32–33] |
|---|---|---|---|---|
| 1 | 0 – 1,00 | 1,00 | **1186** | Cubierta muy resistiva. Suelo residual seco, textura cuarzosa |
| 2 | 1,00 – 2,06 | 1,06 | **15** | Muy conductiva. Por debajo de 35 Ω·m: el informe atribuye esos valores a mayor cementación arcillosa (p. 33) |
| 3 | 2,06 – 4,15 | 2,09 | **105** | Cuarzoso, resistivo. Cae en el rango "220-105-117" que el informe asigna al **suelo** (p. 29) |
| 4 | 4,15 – 24,0 | 19,9 | **24,2** | Por debajo de 35 Ω·m otra vez. El informe menciona "importante reducción de la resistividad eléctrica en los sectores del SEV 01" (p. 32) |
| 5 | 24,0 – 71,8 | 47,7 | **126** | *Nivel de interés* (marcado en azul en la sección A-B, p. 30). Rango 54–126 Ω·m = arenisca con buenas condiciones hidrogeológicas (p. 33) |
| 6 | > 71,8 | ∞ | **6,42** | Rango 4–31 Ω·m: areniscas con matriz arcillosa, bajas posibilidades (p. 29) |

**[INFORME, p. 29]** *"Longitud máxima de suelo es de 24,0 m, en el SEV 01"* — es
decir, el informe considera "suelo" a todo el paquete 0–24 m, incluidas las
capas 2 y 4 pese a que sus resistividades (15 y 24,2 Ω·m) caen dentro del rango
que él mismo asigna a la secuencia basal arcillosa (4–31 Ω·m). **[INFERENCIA]**
La correspondencia entre los rangos interpretativos de la página 29 y los
modelos numéricos de las páginas 26–28 **no es unívoca**. Es una interpretación
cualitativa, no una asignación capa por capa, y conviene no forzarla.

### 2.2 SEV 02 — Lindero Norte, Tte. Cantaluppi (≈ 258 m) — [INFORME, p. 27]

Cota ≈ 79 m.s.n.m.

| n | Profundidad (m) | Espesor (m) | ρ (Ω·m) |
|---|---|---|---|
| 1 | 0 – 1,00 | 1,00 | 220 |
| 2 | 1,00 – 13,0 | 12,0 | **36,6** |
| 3 | 13,0 – 22,7 | 9,73 | 95,8 |
| 4 | > 22,7 | ∞ | 30,8 |

**[INFORME, pp. 29, 31]** Es el sondeo con *"notable y leve reducción de
resistividad eléctrica"* respecto de SEV 01 y SEV 03 en la secuencia intermedia.

### 2.3 SEV 03 — Lindero Norte, pozo de Contables (≈ 340 m) — [INFORME, p. 28]

Cota ≈ 82 m.s.n.m. Es el sondeo **paramétrico**, es decir, el que se hizo junto a
un pozo conocido para calibrar la interpretación [INFORME, p. 24].

| n | Profundidad (m) | Espesor (m) | ρ (Ω·m) |
|---|---|---|---|
| 1 | 0 – 1,02 | 1,02 | 202 |
| 2 | 1,02 – 8,36 | 7,34 | 117 |
| 3 | 8,36 – 64,5 | 56,1 | **54,4** |
| 4 | > 64,5 | ∞ | 3,64 |

### 2.4 Estratigrafía regional de referencia — [INFORME, pp. 7–9]

| Unidad | Espesor | Descripción [INFORME] |
|---|---|---|
| Sedimentos modernos / Cuaternario | Variable | Cubren parcialmente al Grupo Asunción (p. 6) |
| **Grupo Asunción** (Cretácico) | **≈ 600 m** en total, estimación de Bartel (1994) (p. 8) | Sedimentos clásticos rojos, continentales, fluviales, de abanicos aluviales asociados a ríos entrelazados |
| ├ **Fm. Yaguarón** (superior) | El resto del Grupo | Areniscas rojas de grano medio a fino, moderada selección, **friables, con abundante matriz arcillosa y escasa cementación ferruginosa** (p. 9). Es el principal nivel productor del Acuífero Patiño (p. 10) |
| └ **Fm. Patiño** (basal) | **≈ 100 m** (p. 9) | Fanglomerados rojos con bloques de varios orígenes, matriz muy heterogénea de arenas, arenas arcillosas, limos y arcillas; **en general pobremente cementado** (p. 9) |
| Grupo Caacupé (Paleozoico) | — | Infrayace en discordancia (p. 9) |

**[INFERENCIA]** Nuestros 11 m de alcance están íntegramente dentro de la
cubierta cuaternaria / techo de la Fm. Yaguarón. No llegamos a ninguna unidad
que el informe describa como litificada. Que la Yaguarón sea descrita como
*"friable, con abundante matriz arcillosa y escasa cementación"* es coherente
con velocidades bajas, y es un punto a favor de nuestro resultado.

### 2.5 Lo que el informe NO tiene, y la tarea pedía buscar

Se revisaron las 38 páginas. **No existe en el informe:**

- **Ningún perfil de pozo con columna litológica y profundidades.** La única
  información de pozo es la tabla de la página 22 (fuente FT01: UTM 435898 /
  7199114, pozo tubular profundo, C.E. = 130 µS/cm, STD = 65 ppm, pH = 7,1),
  que **no incluye descripción litológica ni nivel estático**.
- **Ningún valor de nivel freático por SEV.** Solo la frase de rango, repetida
  literalmente en dos lugares: *"el nivel del agua se encuentra en profundidades
  (entre 10 a 30 m)"* [INFORME, pp. 29 y 32]. No hay un número por sondeo, ni
  una capa del modelo etiquetada como nivel freático. La banda azul de la
  sección A-B (p. 30) está rotulada *"Nivel de Interés"* — es el nivel acuífero
  productivo, **no** el nivel freático, y en SEV 01 va de 24 a 71,8 m.
- **Ningún ensayo geotécnico, SPT, penetrómetro ni densidad.**

**[INFERENCIA]** La ausencia del perfil de pozo es lo que más se extraña, porque
sería el único dato duro capaz de arbitrar entre los dos estudios. La página 35
recomienda perforar hasta 60 m **en las coordenadas exactas de SEV 01** y hacer
perfilaje geofísico (resistividad, potencial espontáneo, gamma natural). Si esa
perforación se ejecutó, existe hoy una columna litológica real a **120 m de
nuestra línea**. Es el primer ítem de la sección 8.

### 2.6 Limitaciones que el propio informe declara

| Limitación | Cita |
|---|---|
| **Época de escasas precipitaciones** — el informe advierte explícitamente que puede estar incidiendo en los valores de resistividad | pp. 29 y 32 (dos veces) |
| Estado del terreno: **seco** al momento de medir | p. 24 |
| Profundidad de exploración **limitada por la densa urbanización** del área; máximo 125 m alcanzados | p. 4 |
| SEV 02 y SEV 03 se midieron **sobre tendidos eléctricos trifásicos de media tensión** y SEV 01 bajo una línea de **23.000 V** | p. 24 |
| Área de proyecto pequeña: **0,186 km²** | p. 3 |

**[INFERENCIA]** Las dos primeras son las importantes para nosotros, y en un
sentido favorable: la magnitud del informe es estacional y la nuestra no lo es.
La cuarta merece mención — medir un SEV bajo una línea de media tensión es una
fuente de ruido conocida, y el informe la anota sin cuantificarla.

---

## 3. Tabla de correspondencia de interfaces

**[NUESTRO]** El perfil de 3 capas monótonas (park, sub-arreglo 22-42, picker dp)
es un escalón: **Vs ≈ 78 m/s de 0 a 2,4 m, salto a Vs ≈ 178 m/s de 2,4 m hasta
el fondo del soporte** [`HALLAZGOS.md` §16.1]. Una sola interfaz resuelta,
en **2,4 m**. Con 5 capas aparece un gradiente en vez de un escalón, con la mayor
parte del cambio entre 2 y 4 m — este último detalle proviene del enunciado de
esta tarea y **no está sostenido por ninguna tabla del repositorio**, así que se
lo trata como indicación, no como medición.

### 3.1 Interfaces dentro de nuestro rango de resolución (0–11 m)

| Sondeo | Dist. a nuestra línea | Interfaces SEV en 0–11 m | Interfaz MASW | Diferencia |
|---|---|---|---|---|
| **SEV 01** | ≈ 120 m | 1,00 m · **2,06 m** · 4,15 m | **2,4 m** | **0,34 m** contra la de 2,06 m |
| SEV 02 | ≈ 258 m | 1,00 m | 2,4 m | Ninguna interfaz comparable |
| SEV 03 | ≈ 340 m | 1,02 m · 8,36 m | 2,4 m | Ninguna interfaz comparable |

### 3.2 Lectura honesta de esa coincidencia

**Lo que sí se puede afirmar:**

- La única interfaz que resolvemos (2,4 m) coincide, dentro de **0,34 m**, con
  una interfaz real del sondeo **más cercano**, que además está en el mismo tipo
  de terreno (cancha de fútbol). Que la coincidencia se dé en SEV 01 y no en los
  otros dos es lo que uno esperaría si la interfaz somera fuera un rasgo local
  de esa parte del predio. Eso hace la coincidencia **más creíble**, no menos.

**Lo que NO se puede afirmar, y hay que decir:**

1. **SEV 01 tiene tres interfaces en los primeros 4,15 m y nosotros resolvemos
   una.** Nuestro propio informe explica por qué: *"el dato no sostiene más de
   tres capas"* [`00_INFORME_PRINCIPAL.md` §2.5]. Nuestra interfaz de 2,4 m cae
   **entre** las de 2,06 y 4,15 m. **[INFERENCIA]** Lo más probable es que sea
   una interfaz *efectiva*, que fusiona las dos, y no la contraparte mecánica de
   una sola de ellas. La coincidencia numérica con 2,06 m puede ser en parte
   casualidad.
2. **La capa de 15 Ω·m de SEV 01 está sujeta a equivalencia.** Es un conductor
   delgado (1,06 m) entre dos resistores (1186 y 105 Ω·m). En sondeos de
   corriente continua ese es el caso de libro del **principio de equivalencia**:
   lo que el dato restringe es la conductancia longitudinal `S = h/ρ ≈ 0,07 S`,
   no el par (h, ρ) por separado. **[INFERENCIA]** Un modelo con h = 2 m y
   ρ = 28 Ω·m ajustaría prácticamente igual, y movería la interfaz de 2,06 a
   3,0 m. La incertidumbre de la profundidad SEV en ese punto **no es menor que
   la nuestra**, y probablemente sea mayor. Presentar "2,06 contra 2,4 m" como
   un acuerdo de 34 cm sería sobrevender el resultado.
3. **Los dos métodos son ciegos en el primer metro** (§1.3), así que la capa
   resistiva de 1186 Ω·m no tiene ninguna posibilidad de aparecer en nuestro
   perfil, y su espesor de 1,00 m tampoco está resuelto por el SEV.

**Veredicto de esta sección: coincidencia real pero débil.** Es compatible con
que exista un contacto litológico entre 2 y 4 m bajo la cancha, y ninguno de los
dos métodos lo localiza mejor que ±1 m.

---

## 4. La primera capa: "seco y muy compactado" contra Vs ≈ 78 m/s

Este es el punto donde los dos estudios más se rozan, y no cierran del todo.

### 4.1 Qué dice cada uno

**[INFORME, pp. 29 y 31]**, textual: *"En todos los casos existe una cubierta de
suelo residual, rojizo a amarillento hasta grisáceo, **seco y muy compactado** en
el área de interés, de condición levemente arcillosa y seca, en general, son
sedimentos finos de textura cuarzosa, levemente arcillosa y poco húmeda (por
escasa lluvia)."*

**[NUESTRO]** Vs ≈ 78 m/s de 0 a 2,4 m [`HALLAZGOS.md` §16.1], con el 0,2 % de la
varianza total del perfil en el tramo 0–2 m [`HALLAZGOS.md` §16.3] — o sea, el
número más estable de todo nuestro perfil.

### 4.2 Qué permite decir la literatura, y qué no

No existe un rango universal de Vs que convierta la palabra "compactado" en un
número. A deformación pequeña, Vs depende conjuntamente de tensión efectiva,
índice de vacíos, estructura/cementación y, en suelo no saturado, succión y
grado de saturación. Ensayos controlados muestran que cambiar succión o presión
de confinamiento puede cambiar Vs aun sin cambiar la litología [Whalley et al.,
2012; Leong y Cheng, 2016; Dong y Lu, 2016; referencias al final]. Por eso se
retira la tabla de "rangos típicos" de la primera versión de este contraste: sin
una cita y sin calibración local daba una precisión que el material no sostiene.

### 4.3 Veredicto: hay una tensión descriptiva, no un arbitraje

**78 m/s describe un estrato somero muy blando en términos mecánicos**, pero por
sí solo no permite inferir densidad relativa ni refutar una observación de campo
de compactación. A la inversa, el SEV no midió rigidez y tampoco puede refutar
Vs. Las explicaciones que siguen son hipótesis abiertas, sin orden de
probabilidad:

1. **"Muy compactado" es una descripción de campo, no una salida del SEV.** El
   documento no aporta penetración, densidad ni módulo con que contrastarla.
2. **Bajo confinamiento y succión.** Los modelos empíricos de pequeña deformación
   suelen usar una potencia de la tensión efectiva del orden de 0,2–0,35, pero
   el exponente es material-dependiente. La diferencia de profundidad puede
   explicar parte del Vs bajo; no alcanza para calcular una corrección sin
   ensayos locales.
3. **Volumen promediado.** El valor 0–2,4 m incluye césped, suelo intervenido y
   la zona menos confinada del perfil.
4. **Sesgo de inversión.** La transformada `park` tiene sesgo sintético bajo
   (0,25 m/s) y cambiar de transformada mueve c(f) 2,28 m/s, pero el paso
   c(f)→Vs(z) sigue siendo el eslabón frágil y depende de los supuestos de capas,
   monotonía y ν.

**Conclusión de la sección:** se publica la discrepancia sin asignar culpable.
MASW aporta una medición mecánica somera que el SEV no aporta; verificar si el
material es realmente suelto o compacto requiere DCP/SPT, densidad o una
calicata. El resultado no debe usarse por sí solo para diseño de fundaciones.

**Caveat obligatorio:** no corresponde asignar clase de sitio NEHRP/IBC a partir
de esto. Nuestro propio informe dice que **Vs30 no es alcanzable** con este
tendido [`HALLAZGOS.md` §8]. Que los 11 m superiores estén por debajo de
180 m/s es indicativo, no clasificatorio.

---

## 5. El nivel freático entre 10 y 30 m, y qué implica para MASW

### 5.1 Qué dice el informe, exactamente

**[INFORME, pp. 29 y 32]**, textual y repetido dos veces: *"Esta situación genera
condiciones favorables para la existencia de agua del freático, pero el nivel
del agua se encuentra en profundidades (entre 10 a 30 m). Debe recordarse que
este trabajo fue realizado en una época de escasas precipitaciones, lo cual
podría estar incidiendo en los valores de resistividad."*

Confirmado: **es un rango único para toda el área, sin desagregación por SEV**
(§2.5). El propio informe lo condiciona a la sequía del momento de medición.

### 5.2 Por qué este dataset no localiza el nivel freático

El agua no aporta módulo de corte por sí misma, pero de ahí **no** se sigue que
Vs sea invariante a humedad. En suelos no saturados, mojar cambia succión,
tensión efectiva y densidad; experimentos publicados observan cambios de Vs
con saturación y confinamiento [Whalley et al., 2012; Leong y Cheng, 2016; Dong
y Lu, 2016]. La primera versión de este texto confundía "el fluido no soporta
corte" con "Vs no cambia" y afirmaba factores numéricos sin datos del sitio.

Lo que sí está respaldado aquí es geométrico: el informe ubica el freático entre
10 y 30 m [INFORME, pp. 29, 32], mientras nuestro soporte de longitud de onda
termina en **10–11 m**. La parte somera de ese rango está en el borde y el resto
queda fuera. Por eso no observar una interfaz inequívoca **no demuestra una falla
ni demuestra invisibilidad física**; significa que este tendido no tiene soporte
suficiente para localizarla. Refracción P y una medición de nivel estático son
verificaciones mucho más directas.

### 5.3 Cruce con nuestro supuesto basal ν = 0,35 — sí, hay una limitación real

**[NUESTRO]** El pipeline basal usa `nu=0.35` y deriva
`Vp = Vs·√(2(1−ν)/(1−2ν)) = 2,08·Vs`; la densidad sale de Gardner. El valor no
se ajusta al dato. La API de `inversion.py` ahora permite un escalar o un valor
por capa y lo deja trazado, pero si el llamador no aporta información externa
continúa usando 0,35. **Sigue siendo un supuesto, no un parámetro estimado.**

El experimento de `HALLAZGOS.md` §17 corrigió otra simplificación. En un
semiespacio homogéneo, `c_R/Vs` cambia 3,8 % entre ν=0,25 y 0,49 y `disba`
coincide con la fórmula de Viktorov dentro de 0,2 %. Pero en el perfil
estratificado del sitio, cambiar **el ν escalar de todas las capas** movió la
curva 22,7 %. Equivocarse en ν por 0,10 produjo un sesgo de curva del orden de
9 %, mayor que las décimas de misfit usadas para ordenar pipelines.

Eso no identifica ν(z). Para separar el cambio por profundidad se repitió la
inversión con cinco escenarios de ν por capa. La envolvente movió apenas
**1,9 m/s** la Vs superficial, pero alcanzó ancho mediano **42,5 m/s** y máximo
**132,1 m/s** cerca de interfaces; cambiar solo el semiespacio de 0,35 a 0,49
bajó su Vs de 311,0 a 274,3 m/s sin cambiar el misfit a dos decimales. La
conclusión defendible es:

- ν=0,35 es un supuesto de modelo importante, no un detalle de segundo orden;
- Vs somera fue relativamente robusta en el sintético (−1 a +3,8 %), mientras
  Vs profunda combinó sesgo de ν y no-unicidad (+6 a +24 %);
- la envolvente de ν por capa debe publicarse como sensibilidad de modelo;
- medir Vp sigue siendo necesario para convertirla en una incertidumbre
  físicamente ponderada y no solo en un conjunto de escenarios.

---

## 6. ¿Hay evidencia de una inversión de velocidad? — la sección crítica

**Por qué esta sección es la más importante del documento.** **[NUESTRO]** El
pipeline impone **monotonía creciente de Vs**, y el costo de ese supuesto está
medido contra verdad sintética conocida [`00_INFORME_PRINCIPAL.md` §2.7]:

| Perfil verdadero | Error de Vs con monotonía impuesta |
|---|---|
| Gradiente suave | 7,2 % |
| Contraste fuerte a 5 m | 13,5 % |
| **Inversión de velocidad** | **39,5 %** |

> *"La monotonía oculta el 100 % de una inversión de velocidad conocida. No la
> atenúa: la borra."*

Si el SEV da indicios de una capa blanda debajo de una rígida dentro de los
primeros 11 m, es una advertencia directa contra un resultado publicado de la
tesis.

### 6.1 La evidencia: dos de tres SEV muestran caídas de ρ dentro de nuestro rango

| Sondeo | Caída de ρ hacia abajo | Profundidad | Factor | ¿Dentro de nuestro rango 0–11 m? |
|---|---|---|---|---|
| **SEV 01** | 1186 → **15** | 1,00 m | ÷ 79 | Sí, pero en el metro ciego de los dos métodos |
| **SEV 01** | 105 → **24,2** | **4,15 m** | **÷ 4,3** | **Sí, en pleno centro de nuestro rango** |
| SEV 02 | 220 → 36,6 | 1,00 m | ÷ 6 | Sí, en el metro ciego |
| **SEV 03** | 117 → **54,4** | **8,36 m** | **÷ 2,2** | **Sí, cerca del borde inferior** |
| SEV 03 | 54,4 → 3,64 | 64,5 m | ÷ 15 | No, muy por debajo |

Y la interpretación que el propio informe le da a esos valores bajos:

- **[INFORME, p. 33]**: *"En algunos casos, en determinadas longitudes, se
  distinguen valores resistivos **menores a 35 ohm.m**, pudiendo tratarse de
  secuencias con **mayor cementación arcillosa** y, en el caso, menores
  expectativas hidrogeológicas, lo cual es atribuido a una etapa de transición
  entre sedimentos cuarzosos y arcillosos del área."*
- **[INFORME, p. 32]**: *"en la secuencia basal del suelo, se observa una
  **importante reducción de la resistividad eléctrica, en los sectores del
  SEV 01 y alrededores del mismo**"* — y SEV 01 y alrededores es, textualmente,
  donde estamos nosotros.

La capa 4 de SEV 01 (**24,2 Ω·m, de 4,15 a 24,0 m**) cae de lleno bajo ese umbral
de 35 Ω·m, e inmediatamente **debajo** de una capa cuarzosa resistiva de 105 Ω·m.
Es, en el lenguaje del propio informe, **más arcillosa debajo de menos
arcillosa**, y arranca a 4,15 m.

### 6.2 Veredicto: hay un candidato, y hay que tratarlo como advertencia seria

**A favor de que sea una inversión de velocidad real:**

1. Un aumento de contenido arcilloso **a igual profundidad** baja Vs. Las arcillas
   plásticas tienen módulo de corte menor que las arenas cuarzosas densas.
2. La transición ocurre a 4,15 m, **dentro** de la zona donde nuestro dato tiene
   sensibilidad real, no en el borde.
3. Es el sondeo más cercano (120 m) y el informe extiende el hallazgo
   explícitamente a "los alrededores del mismo" [p. 32].
4. Se repite en un segundo sondeo independiente (SEV 03, a 8,36 m), con menor
   contraste pero el mismo signo.

**En contra, y es un contrapeso de peso — hay que decirlo:**

1. **Baja resistividad NO implica baja rigidez.** Una caída de ρ ÷ 4,3 puede
   responder a agua, salinidad, arcilla o combinaciones de las tres. La humedad
   también puede modificar Vs por succión, pero no existe una conversión única
   entre ambos cambios. El signo eléctrico no demuestra una capa mecánicamente
   más blanda.
2. **El confinamiento juega en contra de la inversión.** Entre 4 y 11 m aumenta
   la tensión efectiva, y ese efecto normalmente eleva Vs. Para que
   haya inversión neta, el cambio de litología tiene que ser más fuerte que el
   efecto de confinamiento. Es posible, pero no es lo esperable por defecto.
3. **El SEV no resuelve mejor que nosotros ahí.** El modelo de IPI2win es una
   solución entre muchas equivalentes, y el paso de 105 a 24,2 Ω·m es un
   parámetro de un ajuste, no una medición directa.

### 6.3 Prueba dirigida con las interfaces del SEV

La verificación se ejecutó después de redactar la primera versión de este
contraste. Se fijaron las interfaces en **2,06 y 4,15 m**, se ajustaron modelos
monótono y libre sobre la misma curva y luego se repitió la comparación de forma
pareada sobre 24 remuestreos, con cuatro semillas por modelo. La solución
monótona se inyectó como punto factible del modelo libre para no confundir mala
convergencia con preferencia del dato.

- Curva base: misfit **0,0207** con y sin monotonía; mejora `0,0000000`.
- Bootstrap dirigido: **0 de 24** mejores perfiles libres redujeron Vs al
  cruzar específicamente 4,15 m; IC Wilson 95 % de la fracción: 0-13,8 %; la
  mejora mediana pareada fue `0,0000000`.
- Al incluir también la interfaz de 1,00 m, que MASW no resuelve de forma
  defendible, aparecieron **10/24** descensos (41,7 %; IC Wilson 95 %
  24,5-61,2 %). No constituyen mayoría ni evidencia unilateral contra 50 %
  (`p=0,846`), y coinciden con mejoras grandes solo en algunos remuestreos.
  Es una alarma de dependencia de la parametrización, no una detección.

**Veredicto defendible:** el dato sísmico **no aporta evidencia positiva** de una
inversión de velocidad en 4,15 m. El empate tampoco valida la monotonía: solo
indica que, con este dataset y esa geometría, soltar la restricción no compra un
ajuste mejor. El indicio eléctrico queda como hipótesis geológica no corroborada,
no como rasgo del perfil Vs.

### 6.4 Un punto donde los dos estudios sí encajan sin forzar nada

Vale la pena contrastarlo con el caso opuesto. Entre **4,15 y 24 m**, SEV 01 ve
**una sola unidad homogénea** (24,2 Ω·m, sin ninguna interfaz). En el mismo tramo,
nuestro modelo de 5 capas ve **Vs subiendo** de forma continua hasta ~200 m/s a
11 m. **[INFERENCIA]** Lejos de ser una contradicción, es exactamente lo que
predice §1.2: un aumento gradual de compactación **dentro de la misma litología**
sube Vs y deja ρ constante. Los dos estudios están viendo el mismo tramo de
suelo y reportando, cada uno, exactamente lo que su física le permite ver. Es la
mejor pieza de consistencia mutua del contraste, y no requirió forzar ningún
número.

---

## 7. Qué aporta cada método que el otro no puede dar

### 7.1 Lo que MASW aporta y el SEV no

| Aporte | Por qué el SEV no puede |
|---|---|
| **Rigidez al corte directa** (Vs) y de ahí `G_máx = ρ·Vs²` | La resistividad no tiene relación con el módulo de corte |
| **Parámetro de diseño sismorresistente** | No hay forma de obtener Vs de una curva de resistividad |
| **Detección de suelo blando somero** — nuestro hallazgo de 78 m/s (§4) contradice el "muy compactado" del informe y solo se puede ver con un método mecánico | Un suelo seco y suelto es igual de resistivo que uno seco y denso |
| **Respuesta mecánica complementaria** — la humedad puede cambiar Vs por succión, pero no existe conversión directa desde ρ | El método eléctrico no mide módulo de corte |
| **No requiere inyectar corriente ni 250 m de cable** — se puede medir sobre pavimento, dentro de un predio urbano | El informe declara que la urbanización le limitó la profundidad de exploración [p. 4] |
| **Cobertura 2-D** con la misma línea, si se apila por posición | Un SEV es 1-D bajo un punto; el informe hizo 3 sondeos en 0,186 km² |

### 7.2 Lo que el SEV aporta y MASW no

| Aporte | Por qué MASW no puede |
|---|---|
| **125 m de profundidad** contra nuestros 11 m | Nuestro tope lo pone la apertura de 40 m; llegar a 30 m requiere λ ≈ 60 m |
| **Identificación del acuífero** — el nivel productivo de 24 a 71,8 m en SEV 01 [p. 26, 30] | Está seis veces más abajo de nuestro alcance, y además Vs no distingue saturación |
| **Sensibilidad eléctrica a agua, arcilla y sales** | MASW no identifica cuál de esas causas produjo un cambio; el SEV tampoco las separa sin control geológico |
| **Indicio hidrogeológico profundo** | Nuestro tendido activo carece de soporte por debajo de 10–11 m (§5.2) |
| **Discriminación litológica cuarzoso / arcilloso**, que es exactamente el rasgo que podría estar detrás de la posible inversión de velocidad de §6 | Vs no distingue mineralogía; distingue rigidez, y las dos cosas se confunden |
| **Contexto estratigráfico y regional** (Grupo Asunción, Acuífero Patiño, calidad de agua, nitratos, cloruros) | Fuera del alcance de cualquier método sísmico |

### 7.3 Lo que ninguno de los dos da, y hace falta

- **Densidad, humedad y plasticidad reales** — ni un SPT, ni un penetrómetro, ni
  una calicata. Es el dato que arbitraría la discrepancia de §4.
- **Vp medido** — resolvería el freático, daría ν(z) real en vez de 0,35 fijo, y
  la relación Vp/Vs es, de hecho, **el discriminante clásico entre "más agua" y
  "más arcilla"**, que es la ambigüedad que dejamos abierta en §6.2.
- **Columna litológica** — inexistente en el informe (§2.5).

---

## 8. Verificaciones concretas para cerrar el contraste

Ordenadas por relación entre lo que aclaran y lo que cuestan.

### Prioridad 1 — sin trabajo de campo

1. **Pedir a la UCA el registro de la perforación recomendada.** [INFORME, p. 35]
   recomienda perforar hasta 60 m **en las coordenadas exactas de SEV 01**
   (X: 0435595; Y: 7198920) con muestreo sistemático y perfilaje geofísico de
   resistividad, potencial espontáneo y gamma natural. Si esa perforación se
   ejecutó, existe hoy **una columna litológica real y un nivel estático medido
   a 120 m de nuestra línea**, y sería el único dato duro capaz de resolver §4
   y §6 de una sola vez. **Es el ítem de mayor rendimiento de toda la lista y no
   cuesta un solo día de campo.**

2. **Registrar de una vez las coordenadas de nuestra línea.** El ítem sigue sin
   tildar en `FINAL_MEASUREMENTS.md:959`. Todo lo cuantitativo de este documento
   descansa en un plus code de tercera mano. Un GPS en los dos extremos del
   tendido cambia el estatus de la comparación.

3. **[COMPLETADA] Implementar ν por capa y propagarlo.** La API ahora acepta y
   registra ν(z). Cinco esquinas de sensibilidad muestran apenas 1,9 m/s de
   variación superficial, pero una envolvente de Vs con ancho mediano 42,5 m/s
   y máximo 132,1 m/s cerca de interfaces. No estima ν: documenta cuánto cambia
   el perfil antes de disponer de Vp medido.

### Prioridad 2 — la próxima campaña, en el mismo predio

4. **Una línea MASW centrada exactamente sobre la estaca de SEV 01**, con el mismo
   azimut que tuvo el tendido eléctrico. Es la verificación que convierte este
   documento de "contraste de predio" en "cotejo puntual". Con 120 m de por
   medio, sigue existiendo la duda de variación lateral; sin ellos, no.

5. **[COMPLETADA] Prueba directa contra la inversión de velocidad (§6.3).** Con
   interfaces fijas en 2,06 / 4,15 m, el modelo libre no mejoró a la solución
   monótona en la curva base y 0/24 contrastes pareados prefirieron un descenso
   específicamente bajo 4,15 m. Resultado: sin evidencia positiva de capa lenta;
   la monotonía sigue siendo un supuesto, no una propiedad demostrada.

6. **Refracción de onda P sobre el mismo tendido.** Con la misma fuente y los
   mismos geófonos, agregando el registro de primeros arribos. Aporta tres cosas
   de golpe: (a) ubica el nivel freático como refractor de ~1500 m/s y comprueba
   el rango 10–30 m del informe; (b) da ν(z) medido en vez de 0,35 asumido; y
   (c) **Vp/Vs es el discriminante que separa "más agua" de "más arcilla"** en el
   tramo de 4 a 11 m, que es la ambigüedad que este documento no puede cerrar.

7. **Ampliar la apertura.** Nuestro propio resultado dice que **la geometría pesa
   trece veces más que el procesamiento** (quitar dos offsets mueve c(f)
   29,76 m/s; cambiar de transformada, 2,28 m/s) [`00_INFORME_PRINCIPAL.md` §4].
   Para alcanzar el freático somero del informe (10 m) con margen, hace falta
   λ ≈ 60 m, es decir apertura ≥ 60 m contra los 40 m actuales.

8. **Reducir dx a 1 m en un sub-tendido corto**, para levantar el techo de
   aliasing de 21 Hz [`HALLAZGOS.md` §8] y **resolver el primer metro**, que hoy
   es ciego para los dos métodos (§1.3). Es la única forma de decir algo sobre la
   capa de 1186 Ω·m de SEV 01 y de verificar si los 78 m/s son del suelo o del
   césped.

### Prioridad 3 — barato y decisivo sobre puntos concretos

9. **Un penetrómetro dinámico ligero (DPL/DCP) o una calicata a 3 m** sobre la
   cancha. Arbitra §4 de forma directa: si el material a 1–2 m resulta suelto, el
   "muy compactado" del informe queda desmentido y nuestros 78 m/s quedan
   respaldados; si resulta denso, el problema es nuestro y hay que buscarlo en el
   paso de c(f) a Vs(z).

10. **Repetir la misma línea MASW en época de lluvias.** ρ debería responder con
    fuerza; Vs también puede cambiar por succión y tensión efectiva. Una serie
    estacional conjunta permitiría medir ambos efectos en el sitio, en lugar de
    asumir que la curva mecánica es invariante.

---

## 9. Cierre

**Lo que el contraste sostiene:**

- Los dos sitios están en el **mismo predio, a ≈ 120 m**, y SEV 01 se hizo sobre
  una cancha de fútbol de la UC. La comparación es más fuerte que un contraste
  regional, aunque menos que una validación puntual.
- La única interfaz que resolvemos (2,4 m) **coincide dentro de ~0,3 m** con una
  interfaz de SEV 01, y de un modo creíble: aparece en el sondeo cercano y no en
  los lejanos. Pero la equivalencia de un conductor delgado afloja esa
  coincidencia hasta ~±1 m, y no conviene venderla como más ajustada.
- **No localizar el nivel freático no contradice el informe**: su rango de
  10–30 m empieza en nuestro borde de soporte y se extiende muy por debajo. El
  resultado no demuestra que Rayleigh sea físicamente ciega a humedad.
- **Entre 4 y 24 m los dos estudios encajan sin forzar nada**: el SEV ve una
  unidad homogénea y nosotros vemos Vs subiendo, que es lo que corresponde a un
  aumento de compactación sin cambio de litología.

**Lo que el contraste pone en duda:**

- **Vs ≈ 78 m/s contra "seco y muy compactado".** Es una tensión descriptiva,
  no un arbitraje: el SEV no mide rigidez y MASW no mide compactación. Hace falta
  una verificación geotécnica local.
- **ν = 0,35 basal** introduce un sesgo de modelo relevante. En el sintético
  estratificado, ±0,10 movió la curva ~9 % y afectó sobre todo la Vs profunda.
  La API ya representa ν(z); los cinco escenarios confirman que el dato no lo
  identifica y que debe publicarse una envolvente, no un único perfil.

**La advertencia más importante para la tesis:**

> El SEV 01 ubica a **4,15 m** una caída de resistividad (105 → 24,2 Ω·m) que
> admite una hipótesis de mayor fracción arcillosa y posible inversión de Vs.
> La prueba sísmica dirigida, con interfaces fijadas desde el SEV, dio el mismo
> ajuste con y sin monotonía y **0/24** descensos dirigidos bajo 4,15 m. Por lo
> tanto no hay evidencia sísmica positiva de esa inversión. La monotonía sigue
> siendo un supuesto declarado, pero el rasgo eléctrico no debe presentarse como
> una capa lenta corroborada.

---

## Referencias primarias

- González & Asoc. S.S. (2023), *Estudio Hidrogeológico, Facultad de Ciencias y
  Tecnología, UC Campus Asunción - Sede Santa Librada*, 38 pp. Copia local:
  `docs/investigacion/sources/INFOR_HIDROGEO_CYT_UC_AS_JUL_2023.pdf`.
- Whalley, Jenkins y Attenborough (2012), *The velocity of shear waves in
  unsaturated soil*, Soil and Tillage Research 125, 30-37.
  DOI: `10.1016/j.still.2012.05.013`.
- Leong y Cheng (2016), *Effects of Confining Pressure and Degree of Saturation
  on Wave Velocities of Soils*, International Journal of Geomechanics 16(6).
  DOI: `10.1061/(ASCE)GM.1943-5622.0000727`.
- Dong y Lu (2016), *Dependencies of Shear Wave Velocity and Shear Modulus of
  Soil on Saturation*, Journal of Engineering Mechanics 142(11).
  DOI: `10.1061/(ASCE)EM.1943-7889.0001147`.

Los resultados propios se trazan a `00_INFORME_PRINCIPAL.md`, `HALLAZGOS.md`
§§8, 15-17, `test_inversion_velocidad.py` y los JSON de `cache/`. Las
conversiones OLC/UTM son cálculo propio; la coordenada de la línea proviene de
un plus code de terceros y debe sustituirse por GPS de sus extremos antes de
usar la distancia en una validación puntual.
