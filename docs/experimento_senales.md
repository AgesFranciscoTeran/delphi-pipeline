# Experimento: señales para decidir qué revisa una persona

**Diseño fijado el 9 de noviembre de 2026, antes de calcular ninguna señal.** Si algo cambia, se
anota aquí con fecha y motivo. Es una de las figuras centrales del artículo de método.

## Problema

El modelo generativo es una caja negra: dos corridas idénticas difieren en el 3-5 % de las
etiquetas, y cambiar de modelo cambia las etiquetas. Revisar a mano todo un Delphi anula la
ventaja del método. La pregunta es **qué señal (o combinación) identifica las respuestas en las
que el modelo probablemente se equivoca**, para que una persona revise sólo esas.

## Señales

| | Señal | Qué se calcula | Qué aporta | Límite conocido |
|---|---|---|---|---|
| S1 | Desacuerdo entre corridas (referencia) | cuántas de las k = 3 corridas coinciden | ya existe; independiente del modelo como procedimiento | depende del modelo; sólo 3 votos |
| S2 | Probabilidades del GLM | probabilidad de la opción elegida y margen sobre la segunda (logprobs) | alarma desde el mismo modelo que decide | no explica; hay que ver si la API las devuelve |
| S3 | Cita verificada | el modelo devuelve el fragmento literal que justifica la etiqueta; se comprueba que exista en el texto | explicatividad: una persona juzga la decisión en segundos | prueba que la cita existe, no que esté bien interpretada |
| S4 | *Embeddings* | ancla por opción (vector del texto de la opción); parecido de la respuesta con cada opción; si la etiqueta del GLM está entre las 2 más parecidas, y el margen | determinista y reproducible (modelo con versión fija) | mide el tema, no la postura: confunde «sí» y «no» sobre lo mismo |
| S5 | Rasgos atómicos | preguntas simples: ¿toma postura (sí / no / depende / ninguna)?, ¿da un número?, ¿dice «depende de…»?, ¿habla del tema de la pregunta? Alarma si la etiqueta contradice los rasgos | cada alarma se explica como una regla legible | más llamadas; las reglas hay que validarlas |

Descartadas por ahora: un segundo modelo generativo (mediría discrepancia entre modelos, sin
explicación) y NLI (requiere instalar un modelo; se retoma si S1-S5 no alcanzan).

## Qué deben predecir

1. **Inestabilidad entre corridas** (disponible ya): respuestas cuya etiqueta difiere entre las
   3 corridas de `Resultados_v4f`.
2. **Error contra personas** (cuando estén las hojas `validacion_v4_*`): respuestas en las que el
   voto del modelo difiere de la etiqueta humana. Es la prueba que cuenta para el artículo.

Ninguna señal se ajusta mirando el objetivo 2: los umbrales y la combinación se eligen con el
objetivo 1 o por validación cruzada.

## Figura

Curva de **esfuerzo contra error**, una por señal y una para la mejor combinación: eje
horizontal, % de respuestas revisadas (ordenadas de más a menos sospechosas); eje vertical, % de
errores detectados. Se reporta en la forma «revisando el X % se detecta el Y % de los errores»,
con el área bajo la curva y la curva de una revisión al azar como referencia.

## Dónde corre cada cosa

- S2, S3 y S5: llamadas al GLM desde spark-adi (API de TI).
- S4: `bge-m3` en el Ollama de la H200 (ya instalado; se registra la huella de versión del modelo).
- Análisis y figura: spark-adi.

## Para el texto del artículo

La auditabilidad no la da el *embedding*: es otra medición, más pobre, y sólo sirve como alarma.
La dan tres cosas verificables por cualquiera: (1) cada etiqueta con su cita textual, (2) una
regla medida que decide qué se revisa, (3) una persona que revisa esos casos.

## Bitácora

**10-11-2026 — etapa 1, sin llamadas al GLM** (`tools/senales.py Resultados_v4f`, salida en
`Resultados_v4f/senales/`). Cambios al diseño, todos decididos mirando sólo el objetivo 1:

- Las señales se calculan sobre **una sola corrida (k1)**; el objetivo 1 es que la etiqueta del
  eje principal cambie entre k1, k2 y k3. Así la pregunta es práctica: ¿una corrida más alarmas
  baratas reemplaza a correr tres veces?
- **S0** (longitud de la respuesta) como línea base trivial.
- **S3p**: versión provisional de S3 con las `key_phrases` que ya devuelve la extracción
  (parecido aproximado, porque el modelo corrige erratas al citar). No es la cita que justifica
  la etiqueta; S3 completa sigue pendiente.
- **S4**: bge-m3 (huella `790764642607…`). Ollama devuelve NaN para algunos textos; regla fija:
  se prueban variantes sin cambio de contenido (sin puntuación final, espacio o salto al final);
  10 textos quedan sin vector.
- **R (reglas de código)**, nuevas tras mirar las 42 inestables: R1 = pregunta cuantitativa, el
  texto tiene un número y la corrida no asignó banda; R2 = la opción elegida tiene una versión
  general o específica en la taxonomía («No» / «No, subjective…»).

Resultado (775 respuestas, 42 inestables = 5,4 %; AUC y % de inestables detectadas revisando el
20 %): S0 0,50 / 17 %; S3p 0,53 / 19 %; S4 0,55 / 19 %; R 0,62 / 38 %; combinación con validación
cruzada 0,57 / 26 %. En categóricas (435, 21 inestables) R llega a 0,66 / 43 % y S4 a 0,57 / 29 %.

Lectura: la mitad de las inestables son números que alguna corrida no lee (problema del
pipeline, no de interpretación) y la otra mitad, dudas entre una opción general y su versión
específica (problema de la taxonomía). Los *embeddings* no ven ninguna de las dos. Límite de
fondo: con una sola corrida sólo se detecta el fallo de esa corrida, no el de las otras.

S2: la API de TI devuelve `logprobs` (con `top_logprobs`), pero incluye los tokens del
razonamiento; hay que tomar el de la letra dentro del JSON final.

**12-11-2026 — etapa 2, señales del GLM** (corrida `Resultados_v4f_k4`: mismo prompt que v4f,
con logprobs; S3 y S5 en llamadas aparte, k = 1; `tools/senales.py Resultados_v4f --corrida
Resultados_v4f_k4`, salida en `Resultados_v4f/senales_Resultados_v4f_k4/`). Terminó el 10-11 sin
fallos (775/775). Dos objetivos: *inestable* (la etiqueta cambia entre k1..k4; 52 = 6,7 %) y
*se aparta* (k4 no coincide con el voto de k1..k3; 24 = 3,1 %).

AUC / % detectado revisando el 20 % (todas las respuestas):

| Señal | inestable | se aparta |
|---|---|---|
| S0 longitud | 0,51 / 17 % | 0,50 / 12 % |
| S3p frases clave | 0,52 / 17 % | 0,53 / 21 % |
| S4 *embeddings* (sólo categóricas) | 0,60 / 41 % | 0,61 / 40 % |
| R reglas de código | 0,63 / 36 % | 0,60 / 42 % |
| S2 probabilidades | 0,61 / 36 % | 0,56 / 25 % |
| S3 cita verificada | 0,59 / 31 % | 0,56 / 29 % |
| S5 rasgos | 0,59 / 33 % | 0,58 / 29 % |
| Combinación (VC) | 0,68 / 44 % | 0,52 / 33 % |

- **S2 está saturada**: tras razonar, el margen de logprob nunca baja de 5 (p ≥ 0,99; mediana
  13). Ordena algo, pero no hay respuestas «dudosas» para el modelo.
- **S3**: en 36 respuestas el modelo dice que *nada* del texto sostiene la etiqueta asignada;
  10 son inestables (28 %, cuatro veces la tasa base). Es la alarma más explicable.
- **S5**: 75 alarmas (9,7 %), 14 inestables (19 %, casi tres veces la tasa base).
- Ninguna señal de una sola corrida reemplaza a las k corridas: la mejor combinación detecta
  menos de la mitad de las inestables revisando el 20 %. Con 24 positivos, *se aparta* es muy
  ruidoso (la combinación con validación cruzada cae a 0,52).

Pendiente: objetivo 2 (error contra las etiquetas de la experta), que es la prueba que cuenta.

**12-11-2026 — corrección del objetivo.** Las etapas 1 y 2 medían la inestabilidad con la banda
que escribe el modelo (`band`), que a veces queda vacía aunque el número esté extraído («4
hours» -> 4.0, banda nula). El consenso nunca usó ese campo: usa `band_final`, la banda del
número convertido a la unidad de la pregunta (`consensus_metrics.quantitative_consensus`). Ahora
`tools/senales.py` usa la misma banda que el consenso (la del modelo queda en `band_llm`).
Los «números perdidos» de la etapa 1 eran, en su mayoría, un artefacto de esta medición.

- Inestables k1..k3: 42 -> **32**; k1..k4: 52 -> **39**; se aparta: 24 -> **21**. Las
  cuantitativas que siguen inestables son ambigüedades reales de unidad (horas por sesión o por
  día frente a horas por semana: «4 hours into two days», «an hour and a half, three days»).
- De las 29 categóricas inestables (k1..k4), 17 cambian sólo de calificador dentro de la misma
  postura (`stance_map.py`), así que no afectan el consenso por postura de las preguntas sí/no;
  7 son de preguntas sin postura y 5 cambian de postura.
- Resultados con la banda corregida (todas; AUC / % detectado revisando el 20 %), corrida k4:
  R 0,67 / 56 %; S5 0,57 / 33 %; S3 0,56 / 33 %; S2 0,46 / 13 %; S4 0,47 / 10 %; combinación
  0,66 / 36 %. En categóricas: combinación 0,70 / 48 %, R 0,65, S2 0,60, S4 0,60.
- Límite de S3: se le mostró la banda del modelo; en las respuestas con número pero banda nula
  vio «no number / no band was assigned». Afecta a pocas respuestas; no se repite la llamada.

**03-12-2026 — objetivo 2, error contra la experta** (`tools/validacion_emily.py`, salida en
`Resultados_v4f/validacion/`; sin llamadas al GLM). Hoja ciega de la experta, 244 respuestas; 242 con
etiqueta (dos vacías). Lectura de la hoja:

- Las etiquetas se ubican por el **texto** de la opción en la taxonomía vigente: en P1_Q3 y P3_Q3
  la hoja (9-11) tiene el eje principal y el eje 2 en el orden anterior al cambio del 10-11.
  Siete etiquetas con erratas al copiar se leyeron por la letra (se listan como avisos).
- Eje principal vacío con algo en otro eje = «sólo otro eje» (20 respuestas), como
  `solo_otro_eje` del consenso. Eje secundario vacío = «No aplica».
- Las notas «también puede ser X» dan una lectura tolerante; la que se reporta es la estricta.

Resultados: el voto coincide en el 77,7 % (κ 0,76); 82,0 % en opciones, 70,7 % en numéricas;
postura 93,8 % (80). Cada corrida suelta, 77,3–78,5 %. De 54 errores, 44 son idénticos en las
cuatro corridas: votar da repetibilidad, no exactitud. Señales (AUC contra el error): combinación
0,63, reglas 0,60, rasgos 0,58, cita 0,54, inestabilidad (cuatro corridas) 0,58, embeddings 0,67
(sólo opciones, IC ancho), probabilidades 0,33 (al revés), longitud 0,42. Las alarmas que se
explican solas (cita vacía, rasgos, número sin banda) marcan 31 (12,8 %) y 15 son errores.

La combinación conserva los pesos ajustados a la inestabilidad (objetivo 1); ningún umbral se
tocó. El pipeline tampoco: los errores numéricos (periodo ambiguo, números no extraídos) quedan
como hallazgo del instrumento, no como algo que corregir mirando estas etiquetas.

**05-12-2026 — adjudicaciones.** Dos etiquetas de la experta en P3_Q1 (bandas por día) se adjudicaron
(`docs/adjudicaciones.csv`, ver `docs/experimento_calibracion.md`). Objetivo 2 recalculado: voto
78,5 % (κ 0,77), 52 errores (42 idénticos en las cuatro corridas); AUC contra el error:
combinación 0,63, reglas 0,61, rasgos 0,58, cita 0,54, inestabilidad 0,58, embeddings 0,67,
probabilidades 0,31, longitud 0,43. Ninguna conclusión cambia.

**14-12-2026 — regla de unidad corregida.** Un número que cuenta otra cosa («20 cardiovascular
patients») ya no toma la unidad de la pregunta (ver `docs/experimento_calibracion.md`). Cambian dos
respuestas de P1_Q6 y se recalculó todo, sin volver a llamar al GLM ni a los embeddings. Objetivo 1:
38 inestables (antes 39); reglas AUC 0,67 (55 % al 20 %), combinación 0,66, rasgos 0,58, cita 0,56,
embeddings 0,61, probabilidades 0,47, longitud 0,45. Objetivo 2: 52 errores, igual; combinación
0,62, reglas 0,62, rasgos 0,57; el resto no cambia. Ninguna conclusión cambia.
