# Experimento de calibración con las etiquetas de la experta

Diseño fijado el **04-12-2026**, antes de cambiar el prompt. Todo cambio posterior se anota en la
bitácora del final, con fecha y motivo.

## Pregunta

¿Cuánto mejora el acuerdo del modelo con la experta si se le muestra cómo codificó ella una
pequeña muestra de la primera ronda? Es la forma de uso realista: la experta codifica unas pocas
respuestas de la ronda 1 y el modelo codifica las rondas siguientes, que es cuando hace falta
rapidez entre ronda y ronda.

No es *fine-tuning*: el modelo no cambia. Cambia el prompt, que queda escrito y es auditable.

## Datos

La hoja ciega de la experta (`datos/validacion_v4_Emily.xlsx`, 242 respuestas con etiqueta) se divide
por ronda, sin elegir nada a mano:

| Parte | Rondas | Respuestas | Uso |
|---|---|---|---|
| Desarrollo | 1 | 96 (3 por pregunta, las 32) | ejemplos y reglas; se puede mirar tanto como haga falta |
| Prueba | 2 y 3 | 146 | sólo se mide, una vez, con la configuración congelada |

Acuerdo de partida (voto de `Resultados_v4f`, eje principal, lectura estricta): 77,1 % en
desarrollo y **78,1 % en prueba**.

**Contaminación declarada.** Antes de este diseño ya se leyeron los 54 desacuerdos de las 242
respuestas (03-12-2026) y las respuestas de la ronda final de P2_Q7, P3_Q6, P1_Q7 y P4_Q3/Q5/Q8
(comparación con Estrella Porter et al., 04-12-2026). Para que eso no entre en la medición:

1. Cada regla escrita debe citar al menos una respuesta de **desarrollo** que la motiva
   (`response_id` de la ronda 1). Una regla sin respuesta de desarrollo no entra.
2. Los cambios a la taxonomía o al mapa de posturas que salieron de leer rondas 2 y 3 (por
   ejemplo, P2_Q7 «practical or oral evaluation» contado como «sí») **no** entran en la
   configuración que se mide. Se anotan como hallazgos aparte.

**Fuga por repetición.** 46 respuestas de prueba son del mismo panelista y la misma pregunta que
un ejemplo de desarrollo; sólo 3 son casi idénticas (similitud de texto ≥ 0,8). El resultado
principal usa las 146; el análisis de sensibilidad excluye esas 3.

## Qué se cambia en el prompt

Tres piezas, que se añaden en este orden y se miden por separado:

| Config. | Contenido |
|---|---|
| **B0** | prompt actual (`PROMPT_VERSION` v2.0), sin cambios: el punto de partida |
| **C1** | B0 + **ejemplos de la experta**: las respuestas de desarrollo de esa misma pregunta, con su etiqueta en cada eje. Texto literal de la respuesta, etiqueta por letra y texto |
| **C2** | C1 + **reglas de decisión** generales, escritas a partir de los errores de desarrollo (por ejemplo: cómo tratar «4 horas, dos días a la semana»; cuándo elegir la opción específica frente a la general; cuándo una respuesta sólo contesta otro eje) |

Las reglas son generales (valen para cualquier pregunta del tipo) y no citan texto de
panelistas; se versionan en el repo. Los ejemplos sí contienen respuestas del panel: viven en
`datos/` y no se versionan.

## Cómo se ajusta en desarrollo

- Los ejemplos se evalúan en desarrollo con **dejar uno fuera**: al clasificar una respuesta de
  la ronda 1 el prompt lleva los otros dos ejemplos de su pregunta, nunca ella misma.
- Las reglas se escriben, se prueban en desarrollo y se corrigen **a lo sumo tres veces**. Cada
  iteración queda en la bitácora con su acuerdo en desarrollo. Después se congelan.
- El modelo, la temperatura, la semilla, los ejes y las bandas no cambian.

## Medición en prueba (una sola vez)

Con C1 y C2 congeladas se clasifican las 146 respuestas de prueba con **tres corridas y voto**,
igual que en producción.

**Resultado principal:** acuerdo estricto en el eje principal, C2 frente a B0, en las mismas 146
respuestas: diferencia con IC 95 % bootstrap (2000 remuestreos, pareado) y prueba de McNemar.

**Secundarios:** κ; acuerdo por tipo (opciones / numéricas) y por ronda (2 / 3); acuerdo de
postura en las preguntas sí/no; ejes secundarios; lectura tolerante; inestabilidad entre las
tres corridas; C1 frente a B0 (cuánto aportan sólo los ejemplos).

**Curva de aprendizaje:** C1 con 0, 1, 2 y 3 ejemplos por pregunta (los ejemplos se toman en un
orden fijo, semilla 42), una corrida cada uno. Responde cuántas respuestas por pregunta debe
codificar la experta.

**Brecha de sobreajuste:** acuerdo en desarrollo (dejando uno fuera) frente a prueba.

## Después

Si C2 se adopta, se corre el estudio completo (775 respuestas) con ella, con tres corridas, y se
rehacen consenso, señales y sitio. Se compara el nuevo resultado por pregunta con el actual y
con el análisis publicado (`docs/comparacion_estrella2020.md`), sólo de forma descriptiva: esa
comparación ya se miró.

## Qué se reporta pase lo que pase

Las tres configuraciones, la curva y la brecha, aunque la calibración no mejore. Si no mejora
—o mejora la ronda 3 y no la 2, cuyas respuestas reaccionan a la síntesis de la ronda anterior—
eso también es un resultado para el artículo: dice qué tipo de muestra debe codificar la experta.

## Bitácora

**04-12-2026** — diseño fijado.

**04-12-2026** — implementación. `pipeline/extract_arguments.py` acepta `DELPHI_EJEMPLOS`,
`DELPHI_N_EJEMPLOS`, `DELPHI_REGLAS` y `DELPHI_SOLO_IDS`; sin ellas las 775 claves de caché de
v4f siguen iguales (comprobado). `tools/calibracion.py preparar` escribe los ejemplos y las listas
en `datos/calibracion/` (no versionado); `tools/lanzar_calibracion.sh` corre en spark. La fuga
quedó en 5 pares ejemplo–prueba con similitud ≥ 0,8 (`fuga.json`).

Límite conocido: en las preguntas numéricas la banda la calcula el código a partir del número y
la unidad que extrae el modelo; el ejemplo sólo muestra la banda de la experta. En esas preguntas
la mejora tiene que venir sobre todo de las reglas.

**04-12-2026** — reglas, iteración 1 (`docs/calibracion_reglas.md`), escritas sólo con los 22
errores de B0 en desarrollo:

| Regla | Respuestas de desarrollo que la motivan |
|---|---|
| 1. cantidad por día o sesión × días por semana = total semanal | Pan3_R1_Q6_IND_P304, Pan1_R1_Q6_IND_P103 |
| 2. restricción explícita → opción específica | Pan2_R1_Q6_IND_P205, Pan4_R1_Q6_IND_P407, Pan4_R1_Q3_IND_P402, Pan3_R1_Q4_IND_P309 |
| 3. «depende de…» sin cantidad → eje principal vacío, dependencia en su eje | Pan1_R1_Q7_IND_P106, Pan4_R1_Q7_IND_P404 |

Errores de desarrollo que no dan regla (se dejan como están):

- Inferencias de la experta que no salen del texto: «50 % de las horas» como Moderate
  (P3_Q6 P306); «en el primer semestre» como Intensive (P3_Q8 P309, su nota propone una opción
  nueva); «al menos un módulo» como 1–2 semestres (P1_Q1 P104).
- Casos límite de banda: «at least 8» como >8 (P3_Q6 P301, su nota acepta también 5–8); «a
  maximum of 50» como <50 (P4_Q7 P405).
- Lecturas de la experta que parecen discutibles y se llevan a la conversación con ella:
  P4_Q8 P403 («Yes, participation must be part of the evaluation. However…» codificada «No»),
  P3_Q9 P302 («in some classes yes, but in others no» codificada «Yes» y no «Yes, only specific
  courses»), P3_Q4 P306.
- Para la experta, no para el prompt: P3_Q1 pregunta «per week» pero la taxonomía la mide en
  horas por día; P305 da «4 hours a day or 20 hours a week» y la experta la codifica por semana.

**04-12-2026** — resultado de la iteración 1 en desarrollo (96, tres corridas y voto): B0 77,1 %,
C1 79,2 %, C2 79,2 %. Respuesta por respuesta:

- Regla 1 (total semanal) corrige su caso (P1_Q6 P103); el otro (P3_Q6 P304) ya lo corregían los
  ejemplos.
- Regla 2 (opción específica) no corrige ninguno de sus cuatro casos y crea un error nuevo
  (P2_Q7 P204: «Yes» pasa a «Yes, only material taught in class»). La propia experta no es
  consistente en esa frontera (P3_Q4 P306, P3_Q9 P302, P4_Q3 P408 eligen la opción general donde
  el modelo eligió la específica): es ambigüedad de la taxonomía (opciones anidadas), no algo
  que una regla resuelva. **Se retira.**
- Regla 3 (dependencias) no corrige sus dos casos (el modelo deja el eje en NA) y cambia P1_Q1
  P104 de «sin clasificar» a «sólo otro eje», ambos distintos de la experta. Se mantiene una
  iteración más.

Iteración 2: reglas 1 y 3 (renumeradas 1 y 2 en `docs/calibracion_reglas.md`).

**04-12-2026** — iteración 2 en desarrollo: C2 78,1 % (C1 79,2 %, B0 77,1 %). Las diferencias
entre configuraciones son de una o dos respuestas y cambian de sentido entre corridas (P2_Q1 P201
alterna entre dos opciones casi sinónimas; P2_Q7 P204 sigue mal sin la regla retirada): ruido.
En las dos iteraciones sólo la regla de total semanal tiene un efecto que se pueda atribuir; la
de dependencias nunca corrigió su caso.

**Iteración 3 (última) y congelación:** C2 = C1 + sólo la regla de total semanal. Se congela sin
volver a correrla en desarrollo para ajustarla. Con C1 y C2 congeladas se lanza la prueba:
C2 sobre las 242 (desarrollo y prueba, tres corridas), C1 sobre prueba (tres corridas) y la
curva con 1 y 2 ejemplos (una corrida cada una). La curva con 0 ejemplos es B0 (corridas
`Resultados_v4f_k1..k4`) y con 3, la primera corrida de C1.

**04-12-2026** — resultado en prueba (rondas 2 y 3, 146 respuestas, medido una vez con C1 y C2
congeladas; `tools/calibracion.py puntuar`):

| Config. (voto de 3) | Acuerdo | Diferencia con B0 [IC 95 %] | Mejora / empeora | McNemar p |
|---|---|---|---|---|
| B0 | 78,1 % | — | — | — |
| C1 (ejemplos) | 80,8 % | +2,7 [−1,4; +7,5] | 8 / 4 | 0,39 |
| C2 (ejemplos + total semanal) | **81,5 %** | **+3,4 [−0,7; +8,2]** | 8 / 3 | 0,23 |

Sin los 5 pares casi duplicados (143): B0 77,6 %, C2 81,1 % (+3,5 [−1,4; +8,4]). La mejora no
es significativa con 146 respuestas, pero es consistente: las tres corridas sueltas de C2 dan
80,8–81,5 % y las de B0 77,4–78,8 %, sin solaparse.

Dónde mejora (C2 frente a B0): numéricas 75,0 → 82,1 %, opciones 80,0 → 81,1 %; ronda 2
66,2 → 75,7 %, ronda 3 90,3 → 87,5 %. Lo contrario de lo que se temía: los ejemplos de la ronda 1
ayudan sobre todo en la ronda 2.

Curva (una corrida, prueba): 0 ejemplos 77,4–78,8 % (tres corridas de B0); 1 ejemplo 79,5 %;
2 ejemplos 80,1 %; 3 ejemplos 80,1–82,2 %.

En desarrollo (dejando uno fuera, así que con 2 ejemplos) C2 quedó en 76,0 %: la brecha
desarrollo–prueba va al revés del sobreajuste.

**04-12-2026** — corrida completa con C2 (`Resultados_v5`, `tools/lanzar_v5.sh`: 775 respuestas,
tres corridas). Unanimidad 95,3 % (v4f 94,7 %), ninguna sin mayoría. Contra la experta en
prueba: 82,2 % (+4,1 [0,0; +8,2] frente a B0, McNemar p = 0,11), en línea con C2.

Conclusiones por pregunta (eje principal) frente a v4f: consenso 16 (14), disenso estable 7 (8),
no consolidado 6 (5), insuficiente 3 (4), sin estabilizar 0 (1). Cambian 6 preguntas: P1_Q5 y
P1_Q6 pasan a consenso (las dos en la dirección del análisis publicado), P1_Q1 y P2_Q1 a no
consolidado, P3_Q3 a insuficiente, P4_Q8 de empate a 62 % en contra.

Mejoras atribuibles: «two days a week of 4 hours» → 8 h/semana (P3_Q6, era un error frente al
artículo publicado); cifras sin periodo («8 hours of practice») leídas por semana.

Regresiones:

- **P4_Q8, ronda 3: «Yes, but it depends the way you grade participation…» pasa de «Yes» a
  «No, variable emotions…».** El empate real (4–4) aparece como 62 % en contra. Causa probable:
  el ejemplo de desarrollo Pan4_R1_Q8_IND_P403 («Yes, participation must be part of the
  evaluation. However…»), que la experta codificó «No, subjective posture from professors» y que
  ya figuraba aquí como lectura discutible. Calibrar con la experta también propaga sus
  idiosincrasias.
- P1_Q7, ronda 3: dos respuestas con cifra («25–30 hours per week», «2 hours of ABP 3 times a
  week») quedan sin número.

**Decisión (con el usuario):** v5 no reemplaza todavía a v4f en el sitio ni en el README. Se
llevan a la experta las tres codificaciones discutibles (P403, P302, P306), la unidad de P3_Q1 y
su criterio para las opciones anidadas. Si cambia P403, se rehace el ejemplo y se reextrae
P4_Q8; luego se publica v5.

**05-12-2026** — resolución de las dudas sin consultar a la experta (decisión del investigador
principal, que conoce la taxonomía):

- **P403 (P4_Q8), P302 (P3_Q9), P306 (P3_Q4): se mantienen las etiquetas de la experta.** En P403
  la condición («no puede ser tan subjetiva») es el argumento que la experta codifica; en P302 la
  opción «Yes, only specific courses» se refiere a otra cosa (sólo algunos cursos ayudan), no a
  que ayudan en algunas clases; en P306 el PBL es parte principal, no complemento. La regresión de
  P4_Q8 se reporta como pregunta interpretable, no como error del modelo.
- **P3_Q1: las bandas son por día** (≤5 h Minimal, 5–8 Moderate, >8 Intensive), aunque el
  enunciado dice «per week»; casi todos respondieron por día. Dos etiquetas de la experta leían
  por semana y se adjudican (`docs/adjudicaciones.csv`, que aplica `tools/validacion_emily.py`):
  P305 R1 («up to 4 hours a day or 20 hours a week») Intensive → Minimal, y P309 R2 («5 to 6 hours
  per day») Intensive → Moderate. P309 cae en prueba; B0 también la acertaba con la banda por
  día, así que la diferencia entre configuraciones no cambia.
- **Opciones anidadas:** criterio de la experta según el investigador: basta con que la respuesta
  dé la razón para elegir la opción específica. No se añade al prompt de v5 (ya se midió la
  prueba con él); queda documentado como criterio de codificación.

Con P305 adjudicada se rehízo su ejemplo (ahora «Minimal (<=5 hours/day)») y se reextrajo P3_Q1
en v5 (`tools/actualizar_v5.sh`, 29 respuestas por corrida, respaldo en
`Resultados_v5_previo*`). Las conclusiones por pregunta no cambian (16 consensos; 15 desde la auditoría del 14-12).

Puntuación final con las dos adjudicaciones (`tools/calibracion.py puntuar`):

| Config. (voto de 3) | Desarrollo (96) | Prueba (146) | Diferencia en prueba [IC 95 %] | McNemar p |
|---|---|---|---|---|
| B0 (v4f) | 78,1 % | 78,8 % | — | — |
| C2 | 77,1 % | 82,2 % | +3,4 [−0,7; +7,5] | 0,23 |
| **v5** | 78,1 % | **82,9 %** | **+4,1 [0,0; +8,2]** | 0,11 |

Sin fuga (143): B0 78,3 %, v5 82,5 %. Sobre las 242 (`Resultados_v5/validacion/`): 81,0 %
(κ 0,80 [0,75; 0,85]); opciones 82,7 %, numéricas 78,3 %; postura 92,5 %; 40 de 46 errores
idénticos en las tres corridas.

**Decisión:** v5 pasa a ser la versión oficial (sitio, README, artículo).

Publicación (05-12-2026): README, `docs/articulo/senales.md` (sección de calibración y Tabla Z),
`docs/comparacion_estrella2020.md` (entonces: 22 coinciden, 5 distinto estatus, 2 errores, 3 no
sostenidas) y sitio. El sitio se construye con la corrida oficial y las señales de v4f:

    DELPHI_RESULTADOS=$PWD/Resultados_v5 DELPHI_SENALES_DIR=$PWD/Resultados_v4f ./run.sh --solo-sitio

`DELPHI_SENALES_DIR` indica dónde están `senales_*` y su validación (las señales se calcularon con
las cuatro corridas sin calibrar); la sección «Calibración» compara esa validación con la de
`Resultados_v5`.

## Nivel de razonamiento (11-12-2026, fijado antes de correr)

TI confirma que GLM-5.3-Flash no permite apagar el razonamiento y recomienda `low`. La API acepta
`reasoning_effort`; hasta v5 no se mandaba y regía el valor del servidor. En v5 cerca del 12 % de
las respuestas agotó los 2.500 tokens y se repitió con más presupuesto.

Prueba: prompt de v5 sin cambios, con `low` y con `high` (`DELPHI_ESFUERZO`), tres corridas, sólo
sobre las 96 respuestas de desarrollo (ronda 1). Las rondas 2 y 3 no se usan. Se compara con v5:
acuerdo con la experta, etiquetas que cambian, unanimidad, reintentos por tokens y tiempo. Sirve
para decidir la configuración de corridas **futuras**; v5 sigue siendo la oficial. Un nivel se
considera utilizable si su acuerdo no baja más de 2 puntos (2 de 96) respecto de v5 y su
unanimidad no es menor. Con 96 respuestas no demuestra equivalencia.

**11-12-2026** — resultado (desarrollo, 96 respuestas, voto de tres corridas):

| Nivel | Acuerdo con la experta | Unanimidad | Reintentos por tokens, por corrida | Cambian frente a v5 | Segundos por corrida |
|---|---|---|---|---|---|
| v5 (valor del servidor) | 78,1 % | 93,8 % | 14, 9, 14 | — | 278–558 (corridas C2 de desarrollo) |
| `low` | 79,2 % | 94,8 % | 0, 0, 0 | 6 | 13–14 |
| `high` | 79,2 % | 96,9 % | 0, 0, 0 | 4 | 19–26 |

Los dos cumplen el criterio. La diferencia de acuerdo es una respuesta (McNemar p = 1,0): no hay
mejora, y con 96 respuestas tampoco queda demostrada la equivalencia. Los tiempos son de días
distintos, con distinta carga del servidor. v5 no cambia. Una corrida nueva con otro nivel es otra
configuración: hay que declararla y volver a medirla.

## Auditoría de lo publicado (14-12-2026)

Se revisó línea por línea el sitio, el README, el artículo y la comparación contra los datos de v5.

**Error de una regla, corregido.** Si el modelo ponía la unidad `count` o `none`, el número tomaba la
unidad de la pregunta aunque el texto dijera qué contaba: «10 patients per week» y «20
cardiovascular patients» entraban como horas en P1_Q6. La regla ya los excluía con `other`
(`unit_from_raw`); ahora también con los otros dos, con su test. Afecta a v4f y a v5, sólo en P1_Q6:

- **v5 queda en 15 consensos, no 16**: P1_Q6 pasa de consenso a insuficiente (4 respuestas con
  horas). No consolidado 6, disenso estable 7, insuficiente 4. v4f sigue en 14, con P1_Q6 igual.
- Frente a v4f cambian 5 preguntas, no 6.
- El acuerdo con la experta no cambia en ninguna configuración (v5: 81,0 % sobre 242; 82,9 % en
  prueba).

**Precisión sobre la prueba.** Las rondas 2 y 3 se midieron con C1 y C2 congeladas (C2: 82,2 % con
las adjudicaciones, +3,4 [−0,7; +8,2], p = 0,23). La cifra de v5 (82,9 %) es posterior: otra
extracción con la misma configuración y un ejemplo corregido. No es correcto decir que v5 «se
midió una sola vez»; los textos dan ahora las dos cifras.

**Cifras que se habían quedado en v4** y ahora calcula el sitio: estabilidad (28 de 775 respuestas
cambian entre las tres corridas; entre pares, 1,8–3,0 %), respuestas repetidas (34 de 35 con la
misma etiqueta) y parecido medio entre panelistas. El 95,3 % de unanimidad que da `consolidar.py`
es sobre las 741 respuestas con etiqueta y con la banda que escribe el modelo; con la banda del
consenso y las 775, 96,4 %.

## Segundo codificador (14-12-2026)

Llegó la hoja del segundo codificador (misma muestra y orden que la de la experta; sólo letras, sin
notas). `tools/acuerdo_codificadores.py`, etiquetas originales sin adjudicar, 215 respuestas con
etiqueta de las dos personas:

| | experta–2.º | sistema–experta | sistema–2.º |
|---|---|---|---|
| v4f (sin calibrar) | 69,8 % (κ 0,68) | 80,0 % (0,79) | 69,3 % (0,67) |
| v5 (calibrada) | 69,8 % (κ 0,68) | 81,9 % (0,81) | 72,1 % (0,70) |
| v5, rondas 2 y 3 (n = 131) | 67,9 % (κ 0,66) | 83,2 % (0,82) | 71,0 % (0,69) |

* El 2.º codificador usó NA en el eje principal en 39 filas, y nunca NONE ni FUERA; una celda dice
  «Falla». Las 29 que quedan sin etiqueta no cuentan. Como «ninguna opción encaja» (n = 244):
  62,3 / 80,3 / 67,2 % con v5. Algunas NA están en respuestas con una opción clara: hay que
  preguntarle qué quiso decir.
* P4_Q6: las dos personas coinciden en 1 de 7 (la experta matiza, el 2.º marca «Yes»). P3_Q7: 6 de 8.
  El acuerdo entre el sistema y la experta no basta para cerrar la decisión de P4_Q6.
