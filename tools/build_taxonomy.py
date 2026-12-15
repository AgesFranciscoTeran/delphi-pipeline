#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Genera pipeline/taxonomy.py y pipeline/stance_map.py desde el documento de la experta.

Entrada:  docs/emily_posturas_varias_opciones.json  (lectura estructurada del .docx)
Salida:   pipeline/taxonomy.py, pipeline/stance_map.py

Por qué existe
--------------
Hasta la v1 la taxonomía se transcribía a mano y `stance_map.py` reconstruía a mano la
anidación que el documento tenía y la transcripción aplanaba. Dos transcripciones manuales
del mismo documento es una de más: cuando la experta manda una versión nueva hay que repetir las
dos y cualquier desajuste entre ellas es un bug silencioso.

La v2 del documento declara la anidación de forma explícita (celda «- Yes» con sus
calificadores, celda «- No» con los suyos), así que las dos se pueden derivar de la misma
fuente. Este script es esa derivación.

Cómo aplana
-----------
El pipeline pide UNA opción de una lista cerrada. El árbol se aplana metiendo la postura en
el texto de la opción:

    - Yes → Only in clinical subjects      ==>   "Yes, only in clinical subjects"
    - No  → Lack of preparation            ==>   "No, lack of preparation"

Así la opción es autocontenida (el modelo no puede elegir un calificador sin comprometerse
con una postura, que es el error que más se veía) y el mapa de posturas sale del prefijo sin
intervención humana.

Qué NO hace
-----------
Las preguntas cuantitativas siguen siendo cuantitativas: se les actualizan las bandas, pero
su eje nominal de la v2 NO entra en la lista de opciones, porque convertirlas a nominal
destruiría la capa numérica (valor + unidad), que es la que alimenta el consenso cuantitativo.
Ese eje queda anotado en `extra_axes` para que no se pierda de vista: capturarlo de verdad es
la medición multi-eje de la Fase 1, y necesita confirmación de la experta.
"""
import json
import os
import re
import sys
from collections import OrderedDict

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRADA = os.path.join(RAIZ, "docs", "emily_posturas_varias_opciones.json")
SALIDA_TAX = os.path.join(RAIZ, "pipeline", "taxonomy.py")
SALIDA_STANCE = os.path.join(RAIZ, "pipeline", "stance_map.py")

sys.path.insert(0, os.path.join(RAIZ, "pipeline"))
from config import OFF_TOPIC_OPTION  # noqa: E402

# El tipo de cada pregunta lo fija el pipeline, no el documento: cambiarlo cambiaría el
# contrato con consensus_metrics.py y con el sitio. Se conserva el de la taxonomía vigente.
TIPOS = {
    "P1_Q1": "quantitative", "P1_Q2": "nominal", "P1_Q3": "nominal", "P1_Q4": "nominal",
    "P1_Q5": "nominal", "P1_Q6": "quantitative", "P1_Q7": "quantitative",
    "P2_Q1": "nominal", "P2_Q2": "nominal", "P2_Q3": "quantitative", "P2_Q4": "nominal",
    "P2_Q5": "nominal", "P2_Q6": "nominal", "P2_Q7": "nominal",
    "P3_Q1": "quantitative", "P3_Q2": "hybrid", "P3_Q3": "nominal", "P3_Q4": "nominal",
    "P3_Q5": "quantitative", "P3_Q6": "quantitative", "P3_Q7": "nominal",
    "P3_Q8": "quantitative", "P3_Q9": "nominal", "P3_Q10": "nominal",
    "P4_Q1": "quantitative", "P4_Q2": "quantitative", "P4_Q3": "nominal",
    "P4_Q4": "nominal", "P4_Q5": "nominal", "P4_Q6": "nominal", "P4_Q7": "hybrid",
    "P4_Q8": "nominal",
}

# P2_Q5 pasa de 'binary' a 'nominal': la v2 le da rama Sí/No MÁS calificadores MÁS un eje de
# sesiones por mes, así que dos opciones ya no alcanzan.

EMILY_NUM = {}
_n = 0
for _p, _k in ((1, 7), (2, 7), (3, 10), (4, 8)):
    for _i in range(1, _k + 1):
        _n += 1
        EMILY_NUM["P%d_Q%d" % (_p, _i)] = _n

# ── unidades ─────────────────────────────────────────────────────────────────
# La unidad sale del NOMBRE del eje cuando el documento la declara ("Numerical per week").
# Cuando no la declara se hereda la de la taxonomía vigente y se marca 'assumed', que es lo
# que el sitio muestra como «unidad asumida» y lo que bloquea la decisión 5.
UNIDAD_HEREDADA = {
    "P1_Q1": ("semesters", False),
    "P1_Q6": ("hours/week", False),
    "P1_Q7": ("hours/day", False),
    "P2_Q3": ("hours/day", False),
    "P3_Q1": ("hours/day", True),
    "P3_Q2": ("students", False),
    "P3_Q5": ("hours/week", False),
    "P3_Q6": ("hours/week", True),
    "P3_Q8": ("hours/week", False),
    "P4_Q1": ("hours/day", False),
    "P4_Q2": ("hours/day", False),
    "P4_Q7": ("students", False),
}

# Unidades que el equipo corrige sobre lo que declara el documento. Van aquí y no en el JSON
# porque el JSON se vuelve a extraer del .docx en cada versión y la corrección se perdería.
#   P3_Q1: la pregunta de la encuesta dice «per week» y la v4 lo copia bien, pero el panel
#   respondió por día: 19 de 29 respuestas dicen «per day»/«daily», sólo 3 dan horas por
#   semana, y las que no dan periodo dicen 3-6 horas. La síntesis del facilitador reformuló la
#   pregunta desde la ronda 1 («4-5 hours per day») y el panel la siguió en R2 y R3. Las
#   bandas del documento (3-5 / 6-8 / >=9) también están en escala diaria. Se analiza en la
#   unidad en que respondió el panel; las respuestas por semana se convierten (÷5, ver
#   UNIT_CONVERSIONS). Hay que declararlo en el artículo. Es lo que la v3 ya asumía.
UNIDAD_CORREGIDA = {
    "P3_Q1": "hours/day",
}

# Bandas acordadas con la experta (documento «Decisiones para la reunión» del 02-10-2026; respuestas
# del 15-10-2026). Contiguas: un valor entre dos bandas («5 a 6 horas» -> 5,5) ya no cae en un
# hueco que se resolvía con una regla nuestra. En admisión el 50 va a «More» y se añade «Many»
# para no juntar a quien dice 60 con quien dice 120.
_CONTIGUAS = OrderedDict([("Minimal", "<=5"), ("Moderate", ">5 and <=8"), ("Intensive", ">8")])
_ADMISION = OrderedDict([("Few", "<50"), ("More", "50-80"), ("Many", ">80")])
BANDAS_ACORDADAS = {
    **{q: _CONTIGUAS for q in ("P1_Q7", "P2_Q3", "P3_Q1", "P3_Q5", "P3_Q6", "P3_Q8",
                               "P4_Q1", "P4_Q2")},
    "P1_Q6": OrderedDict([("Minimal", "<=2"), ("Moderate", ">2 and <=5"), ("Intensive", ">5")]),
    "P3_Q2": _ADMISION,
    "P4_Q7": _ADMISION,
}

# P1_Q7 mezcla dos cantidades: el total semanal (20-30 h) y las horas de ABP (6-7 h). Acordado
# el 15-10-2026: se extraen las dos, el consenso se mide sobre las de ABP y el total queda como
# descripción.
# Eje principal acordado (09-11-2026). Por defecto el principal es el primer eje del documento,
# pero en estas dos la mayoría de las respuestas sólo habla del eje numérico (P1_Q3: 15 de 21
# mencionan los semestres; P3_Q3: 15 de 29, el porcentaje) y con el nominal como principal la
# pregunta quedaba «Insuficiente». El número de eje sigue el orden del documento (1 = primero).
EJE_PRINCIPAL_ACORDADO = {"P1_Q3": 2, "P3_Q3": 2}

MEDIDA_ACORDADA = {
    "P1_Q7": ("hours of PBL/ABP sessions per week only, not the total teaching hours",
              "total weekly teaching hours, if the panelist states them",
              ["ABP", "PBL"]),
}

PERIODOS = [
    ("per week", "hours/week"), ("per month", "hours/month"), ("per day", "hours/day"),
    ("per semester", "hours/semester"), ("per module", "hours/module"),
]


def unidad_declarada(tipo_eje):
    """Devuelve la unidad si el nombre del eje declara el periodo; si no, None."""
    t = tipo_eje.lower()
    if "session" in t and "per month" in t:
        return "sessions/month"
    for marca, unidad in PERIODOS:
        if marca in t:
            return unidad
    return None


# ── carga y normalización ────────────────────────────────────────────────────

def cargar():
    with open(ENTRADA, encoding="utf-8") as f:
        bruto = json.load(f)
    cuenta = {}
    fuera = OrderedDict()
    for item in bruto:
        p = item["panel"]
        cuenta[p] = cuenta.get(p, 0) + 1
        fuera["P%d_Q%d" % (p, cuenta[p])] = item
    return fuera


def limpiar(op):
    """Quita el guion inicial de las celdas de rama y normaliza espacios."""
    return re.sub(r"\s+", " ", op.strip().lstrip("-").strip())


def es_rama(op):
    """'- Yes' / '- No' abren una rama de postura. Devuelve 'Yes', 'No' o None."""
    t = limpiar(op).lower().rstrip(".:")
    return {"yes": "Yes", "no": "No"}.get(t)


def capitalizar(s):
    return s[0].upper() + s[1:] if s else s


def descapitalizar(s):
    # "Only in clinical subjects" -> "only in clinical subjects", pero "NBME ..." se respeta.
    if len(s) > 1 and s[1].isupper():
        return s
    return s[0].lower() + s[1:] if s else s


# Una opción que no cuelga de ninguna rama pero empieza así expresa una postura condicional.
# Es una inferencia del generador, no del documento: la experta las escribe en una celda aparte,
# en paralelo al Sí/No, no debajo de ninguno. Sin esta regla el pipeline perdería la postura
# "conditional", que hoy existe y sostiene buena parte de la capa de posturas.
PREFIJOS_CONDICIONALES = ("depends", "depending", "according to", "only if", "it depends")


def agrupar_ejes(ejes):
    """Agrupa las celdas del documento en ejes (19-10-2026).

    Una celda con tipo («Nominal», «Numerical per week», «Binary»…) abre un eje. Una celda
    «(sin etiqueta)» continúa uno: si empieza por «- Yes»/«- No» se une al eje que ya tiene
    ramas (la postura; en P2_Q6 la celda «- No» viene DESPUÉS del eje de frecuencia), si no, al
    eje anterior. En las preguntas con ramas, las opciones condicionales («Depends on…») de
    otros ejes nominales se pasan al eje de la postura: son una postura, no otra dimensión
    (P3_Q9, y «Depends on the availability» en P2_Q5). El primer eje es el principal.
    """
    grupos = []
    for eje in ejes:
        ops = [o for o in eje["opciones"] if limpiar(o)]
        if not ops:
            continue
        celda = {"tipo": eje["tipo"], "opciones": ops}
        if eje["tipo"].startswith("(sin etiqueta)") and grupos:
            destino = grupos[-1]
            if es_rama(ops[0]):
                con_ramas = [g for g in grupos if any(es_rama(o) for c in g for o in c["opciones"])]
                destino = con_ramas[-1] if con_ramas else grupos[-1]
            destino.append(celda)
        else:
            grupos.append([celda])
    postura = next((g for g in grupos if any(es_rama(o) for c in g for o in c["opciones"])), None)
    if postura is not None:
        for g in grupos:
            if g is postura or g[0]["tipo"].lower().startswith(("numer", "quantit", "cuantit")):
                continue
            for c in g:
                cond = [o for o in c["opciones"]
                        if limpiar(o).lower().startswith(PREFIJOS_CONDICIONALES)]
                if cond:
                    c["opciones"] = [o for o in c["opciones"] if o not in cond]
                    postura.append({"tipo": "(condicional)", "opciones": cond})
        grupos = [[c for c in g if c["opciones"]] for g in grupos]
        grupos = [g for g in grupos if g]
    return grupos


def aplanar_ejes(ejes):
    """
    Recorre los ejes en orden y devuelve (opciones, ejes_numericos, ramas).

    Una celda que empieza por '- Yes' o '- No' abre una rama: esa opción y todas las que la
    siguen EN ESA MISMA CELDA son calificadores de esa postura. Una celda que no empieza así
    aporta sus opciones sin prefijo.
    """
    opciones, numericos, ramas = [], [], {}
    vistas = set()
    fuera_de_tema = False
    # Rama abierta al final de la celda anterior: un eje numérico que va justo debajo de la
    # celda «- Yes» (P2_Q6 en la v4: con qué frecuencia) califica a ese Sí.
    rama_previa = None

    def anadir(texto, postura, calificador):
        if texto.lower() in vistas:
            return
        vistas.add(texto.lower())
        opciones.append(texto)
        if postura:
            ramas[texto] = (postura, calificador)

    for eje in ejes:
        tipo = eje["tipo"]
        ops = [o for o in eje["opciones"] if limpiar(o)]
        if not ops:
            continue
        postura = es_rama(ops[0])
        es_num = tipo.lower().startswith(("numer", "quantit", "cuantit"))

        if es_num and not postura:
            numericos.append({"tipo": tipo, "opciones": [limpiar(o) for o in ops],
                              "rama": rama_previa})
            rama_previa = None
            continue

        # Recorrido secuencial: cada '- Yes' / '- No' abre una rama, y las opciones que le
        # siguen EN LA MISMA CELDA cuelgan de ella. Las que van antes del primer marcador no
        # cuelgan de ninguna y van sin prefijo.
        #
        # Antes había una regla aparte para la celda que lista Sí Y No: en cuanto veía las dos
        # posturas juntas daba por paralelos todos los calificadores de esa celda. Se escribió
        # para el eje "Binary" de P2_Q5, que es sólo ['Yes', 'No']. En la v3, P1_Q4 mete las
        # DOS ramas con sus calificadores en una sola celda, y esa regla dejaba sin prefijo los
        # cinco calificadores del «Yes»: la pregunta se quedaba sin postura en la ronda final
        # (n = 0) y sus calificadores parecían hermanos de «Yes» en vez de hijos suyos.
        # El recorrido secuencial da lo mismo en P2_Q5 y lo correcto en P1_Q4.
        actual = None
        for o in ops:
            # «Does not answer the question» puede venir dentro de la celda «- No» (P2_Q4,
            # P4_Q3, P4_Q6 en la v4). No es un calificador del No: va sin prefijo y sin
            # postura, y al final de la lista.
            if limpiar(o).lower().rstrip(".") == OFF_TOPIC_OPTION.lower():
                fuera_de_tema = True
                continue
            s = es_rama(o)
            if s:
                actual = s
                anadir(s, s, None)
                continue
            texto = limpiar(o)
            if actual:
                anadir("%s, %s" % (actual, descapitalizar(texto)), actual, texto)
            else:
                anadir(capitalizar(texto), None, None)
        rama_previa = actual

    # Segunda pasada: sólo si la pregunta tiene ramas, las opciones sueltas de tipo
    # "Depends on ..." se leen como postura condicional (ver PREFIJOS_CONDICIONALES).
    ambiguas = []
    if ramas:
        for texto in opciones:
            if texto in ramas:
                # Una opción con forma condicional que además cuelga de una rama: gana la
                # posición en el documento, porque eso es lo que la experta escribió. Se avisa
                # porque las dos lecturas son defendibles y la elección cambia el resultado.
                cuerpo = texto.split(", ", 1)[-1].lower()
                if cuerpo.startswith(PREFIJOS_CONDICIONALES) and ramas[texto][0] != "Depends":
                    ambiguas.append(texto)
                continue
            if texto.lower().startswith(PREFIJOS_CONDICIONALES):
                ramas[texto] = ("Depends", texto)

    if fuera_de_tema:
        opciones.append(OFF_TOPIC_OPTION)
    return opciones, numericos, ramas, ambiguas


def bandas_de(eje_numerico):
    """'Minimal: 3-5' -> ('Minimal', '3-5'). Sin ':' el texto es a la vez nombre y rango."""
    bandas = OrderedDict()
    for op in eje_numerico["opciones"]:
        if ":" in op:
            nombre, rango = op.split(":", 1)
            bandas[nombre.strip()] = rango.strip()
        else:
            bandas[op.strip()] = op.strip()
    return bandas


def construir():
    doc = cargar()
    tax = OrderedDict()
    stance = OrderedDict()
    informe = []

    for qid, item in doc.items():
        tipo = TIPOS[qid]
        grupos = agrupar_ejes(item["ejes"])
        if qid in EJE_PRINCIPAL_ACORDADO:
            grupos.insert(0, grupos.pop(EJE_PRINCIPAL_ACORDADO[qid] - 1))
            informe.append("EJE PRINCIPAL %s: el eje %d del documento («%s»)"
                           % (qid, EJE_PRINCIPAL_ACORDADO[qid], grupos[0][0]["tipo"]))
        opciones, numericos, ramas, ambiguas = aplanar_ejes(grupos[0])
        # «Does not answer the question» siempre en el eje principal, aunque en el documento
        # venga en otro (P1_Q3 lo trae en el eje de actividades, que ahora es secundario)
        if any(limpiar(o).lower().rstrip(".") == OFF_TOPIC_OPTION.lower()
               for g in grupos[1:] for c in g for o in c["opciones"]):
            opciones.append(OFF_TOPIC_OPTION)
        for t in ambiguas:
            informe.append("POSTURA AMBIGUA %s: «%s» tiene forma condicional pero el documento "
                           "la pone bajo «%s»; gana la posición" % (qid, t, ramas[t][0]))
        entrada = OrderedDict()
        entrada["emily_num"] = EMILY_NUM[qid]
        entrada["text"] = item["pregunta"].strip()
        entrada["type"] = tipo

        if tipo in ("quantitative", "hybrid"):
            if not numericos:
                raise SystemExit("%s es %s pero la v2 no le da eje numérico" % (qid, tipo))
            entrada["bands"] = bandas_de(numericos[0])
            politicas_usadas = False
            if tipo == "hybrid":
                # El eje nominal contiguo son las políticas asociadas a cada banda. Sólo se
                # emparejan si hay tantas políticas como bandas; si no, emparejarlas por
                # posición inventaría una correspondencia que el documento no dice.
                nombres = list(entrada["bands"].keys())
                if len(opciones) == len(nombres):
                    entrada["band_policies"] = OrderedDict(zip(nombres, opciones))
                    politicas_usadas = True
                else:
                    informe.append(
                        "POLITICAS    %s: %d bandas y %d opciones nominales; no se emparejan "
                        "por posicion, el eje nominal pasa a extra_axes"
                        % (qid, len(nombres), len(opciones)))
            unidad = unidad_declarada(numericos[0]["tipo"])
            if qid in UNIDAD_CORREGIDA:
                informe.append("UNIDAD CORREGIDA %s: %s -> %s (decisión del equipo, ver "
                               "UNIDAD_CORREGIDA)" % (qid, unidad, UNIDAD_CORREGIDA[qid]))
                unidad = UNIDAD_CORREGIDA[qid]
            heredada, asumida = UNIDAD_HEREDADA.get(qid, (None, True))
            if unidad:
                entrada["unit"] = unidad
                entrada["unit_assumed"] = False
                if heredada and unidad != heredada:
                    informe.append("UNIDAD CAMBIA  %s: %s -> %s (el documento la declara)"
                                   % (qid, heredada, unidad))
            elif heredada:
                entrada["unit"] = heredada
                entrada["unit_assumed"] = True
                informe.append("UNIDAD ASUMIDA %s: %s (el documento dice sólo «%s»)"
                               % (qid, heredada, numericos[0]["tipo"]))
        else:
            # Los ejes numéricos de una pregunta nominal entran como opciones de texto:
            # ya vienen escritos como etiquetas discretas («Up to 4 semesters», «Maximum 20%»).
            # Si van debajo de una celda de rama, cuelgan de esa postura («Yes, once a month»);
            # si no (P2_Q5), van sueltos y sin postura, como hasta la v3.
            for e in numericos:
                for o in e["opciones"]:
                    if e.get("rama"):
                        texto = "%s, %s" % (e["rama"], descapitalizar(o))
                        ramas[texto] = (e["rama"], o)
                    else:
                        texto = capitalizar(o)
                    if texto.lower() not in {x.lower() for x in opciones}:
                        opciones.append(texto)
            # «Does not answer the question» siempre al final, detrás de los ejes numéricos.
            if OFF_TOPIC_OPTION in opciones:
                opciones.remove(OFF_TOPIC_OPTION)
                opciones.append(OFF_TOPIC_OPTION)
            entrada["options"] = opciones

        # Ejes secundarios: cada uno es una lista cerrada de opciones (las numéricas ya vienen
        # escritas como etiquetas discretas: «Once a month», «20 - 29%», «More than 90/100»).
        secundarios = []
        for i, g in enumerate(grupos[1:], 2):
            ops = []
            for c in g:
                for o in c["opciones"]:
                    t_ = capitalizar(limpiar(o))
                    if t_.lower() != OFF_TOPIC_OPTION.lower() and t_ not in ops:
                        ops.append(t_)
            if ops:
                secundarios.append(OrderedDict([("id", "eje_%d" % i), ("name", g[0]["tipo"]),
                                                ("options", ops)]))
        if secundarios:
            entrada["secondary_axes"] = secundarios
            informe.append("EJES         %s: %s" % (qid, " | ".join(
                "%s (%d)" % (e["name"], len(e["options"])) for e in secundarios)))

        if qid in BANDAS_ACORDADAS:
            viejas, nuevas = list(entrada.get("bands", {})), BANDAS_ACORDADAS[qid]
            if not set(viejas) <= set(nuevas):
                raise SystemExit("%s: el documento trae bandas %s que el acuerdo no cubre"
                                 % (qid, viejas))
            informe.append("BANDAS ACORDADAS %s: %s" % (
                qid, " / ".join("%s %s" % kv for kv in nuevas.items())))
            entrada["bands"] = OrderedDict(nuevas)
        if qid in MEDIDA_ACORDADA:
            entrada["measure"], entrada["secondary"], entrada["measure_keywords"] = \
                MEDIDA_ACORDADA[qid]
        tax[qid] = entrada
        if ramas:
            stance[qid] = ramas

    return tax, stance, informe


# ── escritura ────────────────────────────────────────────────────────────────

def py(v, sangria=0):
    sp = " " * sangria
    if isinstance(v, (dict, OrderedDict)):
        if not v:
            return "{}"
        cuerpo = "".join('%s    %s: %s,\n' % (sp, json.dumps(k, ensure_ascii=False),
                                              py(x, sangria + 4)) for k, x in v.items())
        return "{\n%s%s}" % (cuerpo, sp)
    if isinstance(v, list):
        if not v:
            return "[]"
        cuerpo = "".join("%s    %s,\n" % (sp, py(x, sangria + 4)) for x in v)
        return "[\n%s%s]" % (cuerpo, sp)
    if isinstance(v, tuple):
        return "(%s)" % ", ".join(py(x) for x in v)
    if v is True or v is False or v is None:
        return repr(v)          # json.dumps daría true/false/null, que no son Python
    return json.dumps(v, ensure_ascii=False)


CABECERA_TAX = '''"""
Taxonomía de preguntas y opciones — definida y revisada por la experta de dominio.

GENERADO por tools/build_taxonomy.py desde docs/emily_posturas_varias_opciones.json.
NO EDITAR A MANO: edita el documento de la experta, vuelve a extraer el JSON y regenera.

Fuente: «Posturas varias opciones» v4 (la experta, 27-09-2026).

Cómo se aplanó el árbol
-----------------------
El documento anida: la celda «- Yes» lleva sus calificadores y la celda «- No» los suyos.
El pipeline pide UNA opción de una lista cerrada, así que la postura va dentro del texto
de la opción ("Yes, only in clinical subjects"). Ventaja: el modelo no puede elegir un
calificador sin comprometerse con una postura — que era el fallo más común — y stance_map.py
se deriva del prefijo en vez de transcribirse a mano.

Tipos:
  - quantitative : pide un número; tiene 'bands'
  - nominal      : conjunto cerrado de opciones; tiene 'options'
  - hybrid       : número acoplado a una política; tiene 'bands' + 'band_policies'

'extra_axes' (sólo en preguntas cuantitativas) es lo que la v2 añade y esta corrida todavía
NO mide: convertir esas preguntas a nominal destruiría la capa numérica. Medir varios ejes a
la vez es la Fase 1 y necesita confirmación de la experta.

Numeración de la experta -> nuestros IDs:
  Panel 1 -> #1-7   (P1_Q1 .. P1_Q7)
  Panel 2 -> #8-14  (P2_Q1 .. P2_Q7)
  Panel 3 -> #15-24 (P3_Q1 .. P3_Q10)
  Panel 4 -> #25-32 (P4_Q1 .. P4_Q8)
"""
'''

PIE_TAX = '''

def taxonomy_hash():
    """SHA1 del contenido de la taxonomía: entra en la clave del caché y en el manifiesto."""
    import hashlib, json
    blob = json.dumps(EMILY_TAXONOMY, sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:12]


def get_taxonomy(panel, question):
    """Look up the taxonomy entry for a (panel, question) pair."""
    q = str(question)
    return EMILY_TAXONOMY.get("P%s_Q%s" % (panel, q[1:] if q.upper().startswith("Q") else q))


if __name__ == "__main__":
    from collections import Counter
    tipos = Counter(v["type"] for v in EMILY_TAXONOMY.values())
    print("Preguntas: %d   hash: %s" % (len(EMILY_TAXONOMY), taxonomy_hash()))
    for t, n in sorted(tipos.items()):
        print("  %-14s %d" % (t, n))
    n_opts = [len(v["options"]) for v in EMILY_TAXONOMY.values() if "options" in v]
    print("Opciones por pregunta nominal: min %d / mediana %d / max %d"
          % (min(n_opts), sorted(n_opts)[len(n_opts) // 2], max(n_opts)))
'''

CABECERA_STANCE = '''"""
Mapa opción -> (postura, calificador).

GENERADO por tools/build_taxonomy.py desde la anidación del documento de la experta.
NO EDITAR A MANO.

Antes esto era una transcripción manual: el documento anidaba las opciones bajo la postura,
taxonomy.py las aplanaba perdiendo el nivel de arriba, y este módulo lo reconstruía opción por
opción. Dos transcripciones a mano del mismo documento, que podían desajustarse en silencio.
Ahora las dos salen de la misma fuente y el prefijo de la opción ("Yes, ...") determina la
postura sin que nadie decida nada.

Posturas: "favor" | "against" | "conditional". Las preguntas sin anidación (elección entre
alternativas, no sí/no) no aparecen aquí y se analizan por opción.
"""

F, A, C = "favor", "against", "conditional"

'''

PIE_STANCE = '''
STANCE_ES = {"favor": "A favor", "against": "En contra", "conditional": "Condicional"}


def stance_of(qid, option):
    """(postura, calificador) de una opción; (None, None) si la pregunta no tiene postura."""
    entrada = STANCE_MAP.get(qid)
    if not entrada:
        return None, None
    if option in entrada:
        return entrada[option]
    objetivo = " ".join(str(option).lower().split())
    for k, v in entrada.items():
        if " ".join(k.lower().split()) == objetivo:
            return v
    return None, None


if __name__ == "__main__":
    print("Preguntas con postura: %d" % len(STANCE_MAP))
    for q, m in STANCE_MAP.items():
        from collections import Counter
        c = Counter(p for p, _ in m.values())
        print("  %-7s %2d opciones  %s" % (q, len(m), dict(c)))
'''


def main():
    tax, stance, informe = construir()

    with open(SALIDA_TAX, "w", encoding="utf-8") as f:
        f.write(CABECERA_TAX)
        f.write("\nEMILY_TAXONOMY = %s\n" % py(tax))
        f.write(PIE_TAX)

    with open(SALIDA_STANCE, "w", encoding="utf-8") as f:
        f.write(CABECERA_STANCE)
        f.write("STANCE_MAP = {\n")
        for qid, mapa in stance.items():
            f.write("    %s: {\n" % json.dumps(qid))
            for opcion, (postura, calif) in mapa.items():
                sigla = {"Yes": "F", "No": "A"}.get(postura, "C")
                f.write("        %s: (%s, %s),\n"
                        % (json.dumps(opcion, ensure_ascii=False), sigla,
                           json.dumps(calif, ensure_ascii=False) if calif else "None"))
            f.write("    },\n")
        f.write("}\n")
        f.write(PIE_STANCE)

    print("taxonomy.py      %d preguntas" % len(tax))
    print("stance_map.py    %d preguntas con postura, %d opciones mapeadas"
          % (len(stance), sum(len(m) for m in stance.values())))
    if informe:
        print("\nAvisos:")
        for linea in informe:
            print("  " + linea)
    return 0


if __name__ == "__main__":
    sys.exit(main())
