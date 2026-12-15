# Comparación con el análisis publicado (Estrella Porter et al., 2020)

Estrella Porter PD, …, Guillemot JR. *Medical education from the point of view of medical
students: Results from four participatory Delphi panels in Quito, Ecuador.* Medical Teacher,
2020. doi:10.1080/0142159X.2020.1792865. Los mismos cuatro paneles y las mismas 32 preguntas.

El artículo publicado sintetizó cada pregunta a mano (un estudiante por pregunta, otro revisaba)
y reporta una frase final por pregunta en el *Supplemental Table 1*. Aquí se compara esa frase con
el resultado del pipeline (`Resultados_v5/03_convergence.csv`, ronda final; prompt calibrado con
las etiquetas de la experta) y, donde no coinciden, con las respuestas de la ronda final leídas a mano
(4-12-2026). La primera versión de esta comparación usaba `Resultados_v4f` (sin calibrar); al
final se anota qué cambió. Ni el artículo ni su suplemento se versionan aquí.

Criterio:

- **Coincide**: misma conclusión de contenido. El pipeline puede marcarla «no consolidada»
  cuando la estabilidad o el umbral no se cumplen; eso no cuenta como desacuerdo.
- **Mismo contenido, distinto estatus**: la frase publicada dice «la mayoría» o «consenso» y el
  pipeline encuentra la misma opción modal pero bajo el 70 % fijado el 15-10-2026.
- **Error del pipeline**: las respuestas dan la razón al artículo.
- **No sostenida por los datos**: las respuestas de la ronda final contradicen la frase publicada.

## Resumen

| Resultado | Preguntas |
|---|---|
| Coincide | 21 |
| Mismo contenido, distinto estatus | 6 |
| Error del pipeline | 2 |
| Frase publicada no sostenida por la ronda final | 3 |

## Pregunta por pregunta

| Pregunta | Artículo publicado | Pipeline (ronda final) | Veredicto |
|---|---|---|---|
| P1_Q1 semestres de cirugía | sin consenso: dos semestres o dentro de cada módulo | banda 1–2 semestres 5 de 5, no consolidado; otro eje: «Each semester» 4 | Coincide |
| P1_Q2 especialización | estructura académica | «Academic education» 71 %, no consolidado | Coincide |
| P1_Q3 DCI | actividades variadas, no repetidas, elegibles | eje 2: actividades variadas, decidir qué hacer | Coincide (eje 2) |
| P1_Q4 graduados recientes | sólo ciencias básicas, con examen de selección | «basic sciences» 3, «with passing exam» 3 | Coincide |
| P1_Q5 organismo regulador | necesario, con estudiantes | a favor 86 % (con representación estudiantil 3), consenso | Coincide |
| P1_Q6 práctica por módulo | 8 h/semana en dos días | 8, 8 y 9 h/semana contra 4; insuficiente (4 con horas; uno responde en pacientes) | Mismo contenido, distinto estatus |
| P1_Q7 horas de clase por semana | 20–25 h en total | banda 5–8 h (toma sólo las horas de PBL; 2 cifras perdidas); insuficiente | **Error del pipeline** (bandas y extracción) |
| P2_Q1 PBL apropiado | todos: sí, bien hecho | «sí, con esfuerzo» 71 %, no consolidado; medido por opción | Coincide |
| P2_Q2 teoría y práctica | igual de importantes, la práctica crece por año | equilibrado 4, según el año 2; 57 %, disenso estable | Mismo contenido, distinto estatus |
| P2_Q3 horas diarias presenciales | la mayoría, 6 h | 6 h la moda; 67 %, disenso estable | Mismo contenido, distinto estatus |
| P2_Q4 evaluar asistencia | la mayoría, no | en contra 71 %, consenso | Coincide |
| P2_Q5 apoyo psicológico | todos, obligatorio | a favor 100 %, consenso | Coincide |
| P2_Q6 clases en fin de semana | no | en contra 71 %, consenso | Coincide |
| P2_Q7 exámenes escritos en PBL | sin consenso: 4 a favor, 2 en contra, 1 indiferente | a favor 100 % | **Error del pipeline** (mapa de posturas: «practical or oral evaluation» cuenta como sí) |
| P3_Q1 teoría | 4–6 h al día | 4–6 h/día; el corte de banda en 5 h lo parte: 67 %, disenso | Mismo contenido, distinto estatus |
| P3_Q2 admitidos | 70 como máximo | banda 50–80, mediana 70; consenso | Coincide |
| P3_Q3 rechazados | sólo quien no alcance el mínimo | eje 2: «sin número fijo» 2, según notas o promedio 2, infraestructura 1; eje principal insuficiente | Coincide (eje 2, con pocas respuestas) |
| P3_Q4 PBL buen modelo | sí, con problemas | a favor 100 %, consenso | Coincide |
| P3_Q5 horas de PBL | la mayoría, 6 h/semana | 6 h la moda; 67 %, disenso estable | Mismo contenido, distinto estatus |
| P3_Q6 horas de práctica | la mayoría, 8 h (dos días de 4) | 8 h/semana la moda (4 de 9, «dos días de 4 h» ya leído como 8); banda 5–8 h 56 %, disenso estable | Mismo contenido, distinto estatus |
| P3_Q7 peso de las materias | más peso a medicina | prioridad a medicina 75 %, no consolidado | Coincide |
| P3_Q8 educación general | ≤4–5 h/semana | banda ≤5 h 71 %, consenso | Coincide |
| P3_Q9 artes liberales | contribuyen | a favor 78 %, no consolidado | Coincide |
| P3_Q10 guardias nocturnas | la mayoría, desde 4.º año | «Final years (4–6)» 7 de 9, consenso | Coincide |
| P4_Q1 teoría por día | 4 h | 4 h (8 de 8) | Coincide |
| P4_Q2 práctica por día | 4 h | 4 h (8 de 8) | Coincide |
| P4_Q3 NBME para graduarse | **debe ser requisito** | **no** (8 de 8) | **No sostenida**: los 8 dicen que no |
| P4_Q4 frecuencia de evaluación | semanal | semanal (8 de 8) | Coincide |
| P4_Q5 sistema de calificación | **Pass/Fail** | numérico 0–100 4, mixto 2, Pass/Fail 2; disenso | **No sostenida**: Pass/Fail es la posición de 2 de 8 |
| P4_Q6 clases magistrales | sólo ciencias básicas | «only in basic sciences» 7 de 8, consenso | Coincide |
| P4_Q7 admitidos | 50 como máximo | 50 (8 de 8) | Coincide |
| P4_Q8 evaluar participación | **sí** | 4 sí, 4 no a mano; el pipeline da 62 % en contra (lee un «Yes, but…» como no); disenso estable | **No sostenida**: empate |

## Lectura

- En las conclusiones, el pipeline reproduce el análisis humano publicado en 21 de 32
  preguntas, y en otras 6 encuentra el mismo contenido con un estatus más prudente.
- Las tres frases publicadas que la ronda final no sostiene son del mismo panel (4) y repiten
  casi literalmente el argumento de un panelista. Es el riesgo de la síntesis narrativa que el
  método quiere hacer visible: con un criterio fijado por escrito, «hubo consenso» se puede
  comprobar.
- Los dos errores del pipeline que quedan son de la taxonomía, no de la lectura del modelo: una
  banda que no corresponde a lo que se respondió (total contra horas de PBL) y una opción asignada
  a la postura equivocada. Son los mismos tipos de error que aparecen contra la experta.
- Las 6 de «distinto estatus» son casi todas numéricas: la síntesis llama «consenso» a la moda,
  y el pipeline exige el 70 %. En P3_Q1 además el corte de una banda (5 h) parte un rango que
  los panelistas comparten («4 a 6 horas al día»).

## Qué cambió con la calibración (v4f → v5, 05-12-2026)

- **P3_Q6** deja de ser error del pipeline: la regla del total semanal lee «dos días de 4 h» como
  8 h/semana, y la moda coincide con el artículo (queda bajo el 70 %).
- **P1_Q6** no cambia: insuficiente. Entre el 05 y el 14-12-2026 figuró como consenso (80 %) por
  un error de la regla de unidades, que contó «10 patients per week» como 10 horas.
- **P2_Q1** pasa de 57 % a 71 % en «sí, con esfuerzo»: no consolidado, que cuenta como coincide.
- **P1_Q5** sube a 86 % a favor (consenso); **P1_Q1** pasa de insuficiente a no consolidado;
  **P3_Q3** de disenso a insuficiente en el eje principal. El veredicto no cambia.
- **P2_Q4** y **P2_Q6** bajan a 71 % en contra (antes 83 y 86 %) y siguen en consenso, justo sobre el
  umbral.
- **P4_Q8** empeora en el pipeline: el empate real (4–4) aparece como 62 % en contra, porque un
  ejemplo de la experta codifica un «Yes, … However» como «No». La frase publicada («sí») sigue sin
  sostenerse con ninguna de las dos lecturas.
- **P1_Q7** sigue siendo error y pierde dos cifras de la ronda final.
