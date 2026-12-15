# -*- coding: utf-8 -*-
"""
Texto editorial: lo único del sitio que no sale de Resultados/*.csv.

Todo lo demás —tablas, cifras, figuras— lo produce datos.py desde los CSV de la corrida.
Las cifras de la corrida no van aquí: se calculan en datos.py. Los únicos números escritos a
mano son fechas, criterios y datos de comprobaciones antiguas ya cerradas.
"""

# Nota de contexto de la banda de corrida (build.py la pega después de los datos del
# manifiesto y antes del acuerdo con la experta, que lee de la validación). «v4» es la versión del
# DOCUMENTO de la experta, no la de la corrida.
NOTA_MODELO = (
 "Las categorías son las del documento «Posturas varias opciones» de la experta (su cuarta versión, "
 "27-09-2026), con los acuerdos del 15-10-2026."
)

# Aviso de la sección «Confiabilidad».
NOTA_CONFIANZA = (
 "<span class=\"ct\">Cuatro de las seis comprobaciones son de la corrida actual</span>"
 "<p>La consistencia, el acuerdo con la experta, la comparación con el segundo codificador y el contraste con el análisis publicado son de la corrida que produjo los "
 "números de arriba. El contraste con los facilitadores y la comparación de dos modelos se "
 "hicieron con <code>google/gemma-4-12B-it</code>, que el servidor ya no sirve, y con una "
 "taxonomía anterior: describen cómo se comprobó el método, <b>no esta corrida</b>.</p>"
)

ESTABILIDAD_CONSECUENCIA = (
 "Por eso <b>una corrida sola no es una medición</b>, sino una muestra de un clasificador "
 "estocástico. Lo que se publica aquí es el voto mayoritario de varias corridas, y cada "
 "respuesta lleva su grado de acuerdo entre ellas."
)

CERRADAS = (
 "La taxonomía de argumentos es la lista de nueve perfiles de razonamiento de la experta, adoptada "
 "el 16-10-2026. El 15-10-2026, con la experta, se cerraron los criterios de consenso (ver «Cómo funciona» en la "
 "portada) y la taxonomía numérica: bandas contiguas en todas las preguntas de horas (antes 15 "
 "respuestas caían en huecos), una tercera banda en admisión (más de 80) con el 50 dentro de "
 "«More», y en <b>P1_Q7</b> se separan las horas de ABP, sobre las que se mide el consenso, del "
 "total semanal. Antes, la v3 y la v4 del documento habían cerrado <b>P4_Q8</b> (rama «No»), las "
 "<b>unidades</b> (la de <b>P3_Q1</b> la fijó el equipo en horas por día, porque el panel respondió "
 "así siguiendo la síntesis del facilitador), <b>P3_Q3</b> («No specific number») y <b>P2_Q1</b> "
 "(opciones de «No»). Las respuestas que no contestan la pregunta son «fuera de tema» y no "
 "cuentan en el consenso."
)

# Qué decisión de taxonomía afecta a qué panel. Sirve para que cada página diga sólo lo
# que le toca, en vez de repetirlas todas en las cuatro.
#
# El número que ve el lector NO se escribe aquí: lo da la posición en esta lista (build.py).
# Antes iba a mano y al reordenar por prioridad quedaron numeradas 1, 9, 2, 3... Van en orden
# de urgencia, así que reordenar es una operación normal.
DECISIONES = [
 {'titulo': 'P3_Q7 y P4_Q6: revisar si se clasificaron o se forzaron',
  'paneles': [3, 4],
  'hoy': 'Las dos terminan con acuerdo alto y casi sin respuestas sin clasificar, pero quedar clasificada no es quedar bien clasificada. {acuerdo_p3q7_p4q6}',
  'evidencia': 'Cuando alguien escribe «PBL 50 %, examen 20 %, práctica 20 %» y el sistema lo mete en una sola opción de prioridad, se perdió una distribución entera. En P4_Q6, «socrática sólo en ciencias básicas» encaja en «Yes, only in basic sciences», que puede ser un sí que el panelista no dijo — y es justo la opción que gana la ronda final.',
  'decision': 'Decidir si con ese acuerdo basta para reportarlas o si hay que revisar a mano las demás respuestas.'},
]

CAPAS = [
 ("Convertir las respuestas en etiquetas", "Listo", "ok",
  "La etiqueta de una respuesta no es determinista, pero las conclusiones sí: se publica el "
  "voto mayoritario de tres corridas, las respuestas sin mayoría quedan sin clasificar, y la "
  "sección «Confiabilidad» muestra cuántas conclusiones cambiarían con una corrida sola.",
  "—"),
 ("Calcular el consenso de cada pregunta", "Listo", "ok",
  "Mediana y rango para las numéricas, distribución y n para las de opción. Las respuestas "
  "fuera de tema se cuentan aparte y no entran en el denominador.", "—"),
 ("Resultados numéricos", "Listo", "ok",
  "Unidades declaradas y bandas contiguas (acordadas el 15-10-2026). El consenso se mide sobre "
  "la banda, con el mismo criterio que las preguntas de opción.", "—"),
 ("Definir qué cuenta como «consenso»", "Listo", "ok",
  "Fijado a priori el 15-10-2026 con la literatura Delphi: acuerdo alto (≥ 70 %) y estable "
  "(cambio neto ≤ 15 % entre las dos últimas rondas). Se reporta también con 75 y 80 %.",
  "—"),
 ("Saber si el sistema codifica tan bien como una persona", "Medido", "ok",
  "Dos personas codificaron a ciegas la misma muestra; su acuerdo entre sí y con el sistema está "
  "en «Confiabilidad». Falta discutir sus desacuerdos.",
  "La experta + 2.º codificador"),
 ("Las razones que dan los panelistas", "A medias", "wip",
  "Taxonomía de argumentos de la experta (nueve perfiles) adoptada el 16-10-2026; cada respuesta se "
  "clasifica con voto de tres corridas y el grafo postura → argumento está en cada panel. Falta "
  "validar la clasificación contra una persona.",
  "La experta + 2.º codificador"),
]

# Lectura de la cuadrícula de cada panel. Descripciones internas: no comparan un panel con
# otro, porque son estudios distintos con distintas preguntas. Sustituyeron a las lecturas de
# la red de acuerdo, que se retiró (promediaba el acuerdo sobre 2–5 preguntas por par).
# El parecido medio por ronda lo calcula datos.parecido_medio y lo escribe build.py.

NOTA_PANELES = (
 "Los cuatro paneles son <b>estudios independientes</b>: ningún panelista participa en más de "
 "uno, y de las 32 preguntas sólo una se repite entre paneles. Por eso cada uno tiene su "
 "página y no se agregan ni se comparan resultados entre ellos."
)


# Criterios de consenso fijados el 15-10-2026 (docs/criterios_consenso.md). Va en «Cómo se
# obtienen los números».
CRITERIOS = (
 "<b>Qué cuenta como consenso.</b> Los criterios se fijaron a priori, desde la literatura "
 "Delphi y antes de recalcular los resultados. El acuerdo es el porcentaje del panel en la "
 "postura (en las preguntas de sí / no), la opción o la banda mayoritaria: alto desde 70 %, "
 "moderado desde 60 %, bajo desde 50 %. Hay <b>consenso</b> cuando el acuerdo es alto en la "
 "última ronda y además es <b>estable</b>: entre las dos últimas rondas cambió de opción, en "
 "neto, como mucho el 15 % del panel. Si el acuerdo es alto pero todavía se mueve, es consenso "
 "no consolidado; si no hay acuerdo pero el panel ya no se mueve, es disenso estable, que "
 "también es un resultado del Delphi."
)


# Qué significa cada resultado (acuerdo × estabilidad, criterios del 15-10-2026). Va debajo del
# gráfico de trayectoria de cada panel; el color lo pone figuras.COL_RESULTADO.
SIGNIFICADO_RESULTADOS = [
 ("Consenso",
  "En la última ronda al menos el 70 % del panel está en la misma postura u opción, y entre "
  "las dos últimas rondas cambió de opción, en neto, como mucho el 15 %. El panel se puso de "
  "acuerdo y el acuerdo se sostiene."),
 ("Consenso no consolidado",
  "Hay acuerdo alto en la última ronda, pero llegó moviéndose: entre las dos últimas rondas "
  "cambió de opción más del 15 % del panel. Puede ser un consenso que se estaba formando o uno "
  "que todavía podía deshacerse."),
 ("Disenso estable",
  "Ninguna postura u opción llega al 70 %, y el panel ya no se mueve (cambio de 15 % o menos). "
  "El desacuerdo es la conclusión: el panel está dividido y no va a converger. Es un resultado "
  "válido del Delphi, no un fracaso."),
 ("Sin estabilizar",
  "Ninguna postura u opción llega al 70 % y el panel todavía se estaba moviendo (más del 15 % "
  "cambió entre las dos últimas rondas). No se puede concluir ni consenso ni disenso: con otra "
  "ronda podría haber ido para cualquier lado."),
 ("Insuficiente",
  "No hay datos suficientes para juzgar: menos de 5 respuestas clasificadas en alguna de las dos "
  "últimas rondas, o más del 40 % sin clasificar."),
]


# Argumentos (el porqué): taxonomía de la experta, clasificación automática.
NOTA_ARGUMENTOS = (
 "Además de qué responde cada panelista, el sistema clasifica <b>por qué</b>: el argumento de "
 "cada respuesta se asigna a uno de los nueve perfiles de razonamiento que definió la experta "
 "(formación clínica intensiva, científica, equilibrio, ABP, estructura tradicional, bienestar, "
 "exigencia, evaluación orientada al aprendizaje y formación integral), o a «sin argumento» "
 "si la respuesta no da una razón. Como con las posturas, es el voto de tres corridas. La "
 "taxonomía es de la experta; la clasificación es automática y <b>todavía no está validada</b> "
 "contra una persona."
)
