# -*- coding: utf-8 -*-
"""
Lee la salida del pipeline (Resultados/*.csv) y devuelve las estructuras que consume el sitio.

Nada de datos escritos a mano: si una tabla del sitio no sale de un CSV, es un bug. La versión
anterior tenía las tablas copiadas a mano y una de ellas quedó desactualizada cinco filas cuando
cambió el tratamiento de unidades. Por eso este módulo existe.

La única excepción son las traducciones al español de los enunciados (TEXTOS): el pipeline los
guarda en inglés, tal como se preguntaron. Si falta una traducción se cae al texto original.
"""
import os
import sys
import json
import collections
import pandas as pd

# El sitio es una VISTA del pipeline, así que importa su taxonomía en vez de duplicarla.
_RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUTA_PIPELINE = os.environ.get("DELPHI_PIPELINE", os.path.join(_RAIZ, "pipeline"))
RUTA_RESULTADOS = os.environ.get("DELPHI_RESULTADOS", os.path.join(_RAIZ, "Resultados"))
sys.path.insert(0, RUTA_PIPELINE)

from config import OFF_TOPIC_LABEL  # noqa: E402

# Etiquetas que no son una opción: no se pintan ni cuentan en lo categórico.
SIN_OPCION = ("Unclassified", OFF_TOPIC_LABEL)

from consensus_metrics import RESULTADOS, agreement_label  # noqa: E402

# Niveles de acuerdo y resultados: los fija el pipeline (config.py, 15-10-2026); el sitio no
# recalcula umbrales, sólo los ordena para mostrarlos.
ORDEN_ETIQUETAS = ["Acuerdo alto", "Acuerdo moderado", "Acuerdo bajo", "Sin acuerdo",
                   "Insuficiente"]
ORDEN_RESULTADOS = list(RESULTADOS)

TEXTOS = {
 "P1_Q1": "¿Cuántos semestres de cirugía deberían recibir los estudiantes?",
 "P1_Q2": "¿La especialización debe darse por formación académica o práctica clínica?",
 "P1_Q3": "¿Cómo debería impartirse el Desarrollo Comunitario Integral (DCI)?",
 "P1_Q4": "¿Deberían dar clases los recién graduados?",
 "P1_Q5": "¿Debería existir un organismo regulador imparcial?",
 "P1_Q6": "¿Cuántas horas de práctica clínica por módulo?",
 "P1_Q7": "¿Cuántas horas de docencia por semana?",
 "P2_Q1": "¿Es el ABP apropiado para la educación médica?",
 "P2_Q2": "¿Qué distribución de práctica y teoría deberían recibir?",
 "P2_Q3": "¿Cuántas horas diarias de clase presencial?",
 "P2_Q4": "¿Debería evaluarse la asistencia a clases magistrales?",
 "P2_Q5": "¿Debería haber atención en salud mental obligatoria?",
 "P2_Q6": "¿Debería haber clases los fines de semana?",
 "P2_Q7": "¿Son necesarios los exámenes escritos en ABP?",
 "P3_Q1": "¿Cuántas horas de docencia teórica por semana?",
 "P3_Q2": "¿Cuántos estudiantes deberían aceptarse en primer año?",
 "P3_Q3": "¿Cuántos estudiantes deberían ser rechazados en primer año?",
 "P3_Q4": "¿Es el ABP un buen método para enseñar medicina?",
 "P3_Q5": "¿Cuántas horas de ABP deberían dictarse?",
 "P3_Q6": "¿Cuántas horas de práctica deberíamos tener?",
 "P3_Q7": "¿Qué peso debería tener cada materia?",
 "P3_Q8": "¿Cuántas horas de colegio general deberían dictarse?",
 "P3_Q9": "¿Las artes liberales encajan con la educación médica de la USFQ?",
 "P3_Q10": "¿Cuándo deberían empezar los turnos nocturnos?",
 "P4_Q1": "¿Cuántas horas de docencia teórica por día?",
 "P4_Q2": "¿Cuántas horas de docencia práctica por día?",
 "P4_Q3": "¿Debería aprobarse el NBME para graduarse?",
 "P4_Q4": "¿Con qué frecuencia deberían evaluarse los estudiantes?",
 "P4_Q5": "¿Qué sistema de calificación debería usarse?",
 "P4_Q6": "¿Deberían recibir clases magistrales?",
 "P4_Q7": "¿Cuántos estudiantes deberían aceptarse en primer año?",
 "P4_Q8": "¿Debería la participación ser parte de la evaluación?",
}

# Traducción de las etiquetas de postura del pipeline a las del sitio.
POSTURA_ES = {"favor": "A favor", "conditional": "Condicional", "against": "En contra"}


def _ruta(nombre):
    ruta = os.path.join(RUTA_RESULTADOS, nombre)
    if not os.path.exists(ruta):
        raise SystemExit(
            f"\nNo encuentro {ruta}\n\n"
            f"  El sitio se genera a partir de la salida del pipeline, y esa carpeta está\n"
            f"  vacía o incompleta. Opciones:\n\n"
            f"    ./run.sh              corrida completa (llama al LLM, ~1 min)\n"
            f"    ./run.sh --sin-llm    si ya tienes 02_extracted.csv de una corrida anterior\n\n"
            f"  Si guardaste una corrida en otra carpeta, apunta a ella:\n"
            f"    DELPHI_RESULTADOS=/ruta/a/Resultados ./run.sh --solo-sitio\n")
    return ruta


def qid(panel, question):
    q = str(question)
    return f"P{panel}_Q{q[1:] if q.upper().startswith('Q') else q}"


def texto(qid_, respaldo=""):
    return TEXTOS.get(qid_, respaldo or qid_)


def cargar_extraidas():
    d = pd.read_csv(_ruta("02_extracted.csv"))
    d["qid"] = [qid(p, q) for p, q in zip(d.Panel, d.Question)]
    return d


def clasificadas(d=None):
    """Sólo respuestas con una opción asignada: es el denominador de todo lo categórico."""
    d = cargar_extraidas() if d is None else d
    return d[d.is_valid_response & d.selected_option.notna()
             & ~d.selected_option.isin(SIN_OPCION)]


# ── tablas del sitio ──────────────────────────────────────────────────────────

def _resultados():
    """{qid: fila de 03_convergence.csv}: el resultado de cada pregunta."""
    c = convergencia()
    return {r.qid: r for _, r in c.iterrows()}


def _orden(resultado, share):
    return (ORDEN_RESULTADOS.index(resultado) if resultado in ORDEN_RESULTADOS else 99,
            -(share if share == share else 0))


def categoricas_ronda_final():
    c = pd.read_csv(_ruta("03_categorical_consensus.csv"))
    c = c[c.Round == c.Round.max()].copy()
    c["qid"] = [qid(p, q) for p, q in zip(c.Panel, c.Question)]
    res = _resultados()
    filas = []
    for _, r in c.iterrows():
        rr = res.get(r.qid)
        # En las preguntas de sí / no el consenso se mide sobre la postura (criterio 1.2); aquí
        # la opción concreta queda como descripción de los calificadores.
        por_postura = rr is not None and rr.base == "postura"
        filas.append({"qid": r.qid, "texto": texto(r.qid, r["Question Text"]),
                      "opcion": "(sin datos suficientes)" if r.consensus_label == "Insuficiente"
                                else str(r.modal_option),
                      "n": int(r.n_classified), "total": int(r.n_responses),
                      "share": r.modal_share,
                      "etiqueta": r.consensus_label, "empate": bool(r.is_tie),
                      "resultado": None if por_postura or rr is None else rr.resultado,
                      "por_postura": por_postura})
    filas.sort(key=lambda f: (f["por_postura"],) + _orden(f["resultado"], f["share"]))
    return filas


def cuantitativas_ronda_final():
    q = pd.read_csv(_ruta("03_quantitative_consensus.csv"))
    q = q[q.Round == q.Round.max()].copy()
    q["qid"] = [qid(p, qq) for p, qq in zip(q.Panel, q.Question)]
    res = _resultados()

    def num(v):
        if pd.isna(v):
            return "—"
        return f"{v:g}".replace(".", ",")

    filas = [{"qid": r.qid, "texto": texto(r.qid, r["Question Text"]),
              "unidad": r.question_unit, "asumida": bool(r.unit_assumed),
              # cuántas de las respuestas contadas descansan en un supuesto de unidad:
              # el panelista dijo "8 horas" sin periodo y se tomó la unidad de la pregunta.
              "n_asumidas": int(r.get("n_unit_assumed", 0) or 0),
              "mediana": num(r["median"]),
              "iqr": "—" if pd.isna(r.q1) or pd.isna(r.q3) else f"{num(r.q1)}–{num(r.q3)}",
              "banda": "—" if pd.isna(r.get("modal_band")) else str(r.modal_band),
              "share": r.get("band_share"),
              "n": int(r.get("n_banded", r.n_numeric)), "total": int(r.n_responses),
              "etiqueta": r.consensus_label,
              "resultado": res[r.qid].resultado if r.qid in res else None}
             for _, r in q.iterrows()]
    filas.sort(key=lambda f: _orden(f["resultado"], f["share"] if f["share"] == f["share"] else 0))
    return filas


def posturas_ronda_final():
    """Consenso a nivel de postura. Necesita stance_map.py del pipeline."""
    try:
        from stance_map import stance_of, STANCE_MAP
    except ImportError:
        return []
    # OJO con el denominador: `n` son las respuestas con postura asignable y `total` son
    # los panelistas que contestaron esa pregunta, clasificables o no. Contar `total` sobre
    # las clasificadas haría que una pregunta con 5 de 8 respuestas se leyera como 5/5,
    # es decir, como unanimidad.
    todas = cargar_extraidas()
    todas = todas[todas.is_valid_response & (todas.Round == todas.Round.max())]
    n_panel = todas.groupby("qid").size().to_dict()
    d = clasificadas()
    d = d[d.Round == d.Round.max()]
    res = _resultados()
    filas = []
    for q, g in d.groupby("qid"):
        if q not in STANCE_MAP:
            continue
        c = collections.Counter()
        for o in g.selected_option:
            p, _ = stance_of(q, o)
            if p:
                c[p] += 1
        n = sum(c.values())
        tot = n_panel.get(q, len(g))
        f, co, ag = c.get("favor", 0), c.get("conditional", 0), c.get("against", 0)
        mx = max(f, co, ag)
        share = mx / n if n else 0
        ordenados = sorted([f, co, ag], reverse=True)
        empate = mx > 0 and ordenados[0] == ordenados[1]
        pct = (tot - n) / tot * 100 if tot else 0
        rr = res.get(q)
        filas.append({"qid": q, "texto": texto(q), "favor": f, "condicional": co,
                      "contra": ag, "n": n, "total": tot, "share": share,
                      "etiqueta": agreement_label(share, n, pct, empate),
                      "resultado": rr.resultado if rr is not None else None})
    filas.sort(key=lambda r: _orden(r["resultado"], r["share"]))
    return filas


def convergencia():
    c = pd.read_csv(_ruta("03_convergence.csv"))
    c["qid"] = [qid(p, q) for p, q in zip(c.Panel, c.Question)]
    return c


def ejes_secundarios(panel):
    """Resultado de cada eje secundario de las preguntas del panel (03_ejes_secundarios.csv)."""
    p = os.path.join(RUTA_RESULTADOS, "03_ejes_secundarios.csv")
    if not os.path.exists(p):
        return []
    e = pd.read_csv(p)
    e = e[e.Panel == panel].copy()
    e["orden"] = [int(q.split("_Q")[1]) for q in e.question_id]
    return [{"qid": r.question_id, "texto": texto(r.question_id), "eje": r.axis_name,
             "opcion": "—" if not isinstance(r.modal_final, str) else r.modal_final,
             "n": int(r.n_final), "mencionan": int(r.n_mencionan), "total": int(r.n_total),
             "etiqueta": r.agreement_final, "resultado": r.resultado}
            for _, r in e.sort_values(["orden", "axis_id"]).iterrows()]


def resumen_convergencia():
    return collections.Counter(convergencia().resultado.dropna())


def movimiento():
    """Trayectorias panelista×pregunta que cambian de opción entre primera y última ronda."""
    d = clasificadas()
    piv = d.pivot_table(index=["Panel", "qid", "Panelist"], columns="Round",
                        values="selected_option", aggfunc="first")
    ri, rf = min(piv.columns), max(piv.columns)
    piv = piv.dropna(subset=[ri, rf])
    piv = piv.assign(cambio=piv[ri] != piv[rf]).reset_index()
    total = {"n": len(piv), "cambian": int(piv.cambio.sum())}
    total["pct"] = round(total["cambian"] / total["n"] * 100) if total["n"] else 0
    por_panel = {int(p): {"n": len(g), "cambian": int(g.cambio.sum()),
                          "pct": round(g.cambio.mean() * 100)}
                 for p, g in piv.groupby("Panel")}
    return total, por_panel


def panel_de(qid_):
    """P3_Q7 -> 3"""
    return int(qid_.split("_")[0][1:])


def por_panel(filas, panel):
    """Filtra una lista de filas (dicts con 'qid') a un solo panel."""
    return [r for r in filas if panel_de(r["qid"]) == panel]


def paneles():
    d = cargar_extraidas()
    return sorted(int(p) for p in d.Panel.unique())


def contexto_panel(panel):
    """
    Cifras de un panel. Cada panel es un ESTUDIO INDEPENDIENTE: distintos panelistas
    (no hay ninguno repetido) y distintas preguntas (de 32, sólo una se repite entre
    paneles). Por eso no se agregan ni se comparan entre sí.
    """
    d = cargar_extraidas()
    g = d[d.Panel == panel]
    cat = por_panel(categoricas_ronda_final(), panel)
    cua = por_panel(cuantitativas_ronda_final(), panel)
    pos = por_panel(posturas_ronda_final(), panel)
    c = convergencia()
    cv = c[c.qid.map(panel_de) == panel]
    return {"panel": panel,
            "n_panelistas": g.Panelist.nunique(), "n_preguntas": g.qid.nunique(),
            "n_respuestas": len(g), "n_rondas": g.Round.nunique(),
            "cat": cat, "cuant": cua, "postura": pos,
            "n_cat": len(cat), "n_cuant": len(cua), "n_pos": len(pos),
            "n_eval": len(cv),
            "consenso": int((cv.resultado == "Consenso").sum()),
            "disenso": int((cv.resultado == "Disenso estable").sum()),
            "n_asumidas": sum(r["n_asumidas"] for r in cua)}


def contexto():
    """Cifras de cabecera, todas derivadas."""
    d = cargar_extraidas()
    cat = categoricas_ronda_final()
    cua = cuantitativas_ronda_final()
    pos = posturas_ronda_final()
    res = convergencia()
    return {"n_respuestas": len(d), "n_validas": int(d.is_valid_response.sum()),
            "n_preguntas": d.qid.nunique(), "n_paneles": d.Panel.nunique(),
            "n_rondas": d.Round.nunique(), "n_panelistas": d.Panelist.nunique(),
            "n_eval": len(res), "consenso": int((res.resultado == "Consenso").sum()),
            "disenso": int((res.resultado == "Disenso estable").sum()),
            "cat_total": len(cat), "cuant_total": len(cua), "pos_total": len(pos)}


def _conclusiones(carpeta):
    """{(tabla, question_id): conclusión de la ronda final} de una carpeta de resultados."""
    out = {}
    for nombre, col in (("03_categorical_consensus.csv", "modal_option"),
                        ("03b_stance_consensus.csv", "modal_stance"),
                        ("03_quantitative_consensus.csv", None)):
        p = os.path.join(carpeta, nombre)
        if not os.path.exists(p):
            continue
        t = pd.read_csv(p)
        t = t.loc[t.groupby("question_id").Round.idxmax()]
        for _, r in t.iterrows():
            out[(nombre, r.question_id)] = (r.consensus_label, r[col] if col else None)
    p = os.path.join(carpeta, "03_convergence.csv")
    if os.path.exists(p):
        for _, r in pd.read_csv(p).iterrows():
            if "resultado" in r:
                out[("03_convergence.csv", r.question_id)] = (r.resultado, None)
    return out


def estabilidad_conclusiones():
    """¿Cambia alguna conclusión según qué corrida se mire? None si no hay consolidación.

    La estabilidad por respuesta (cuántas etiquetas cambian entre corridas) no dice si el
    ruido llega a las conclusiones. Esto sí: compara la conclusión de ronda final de cada
    pregunta en cada corrida suelta y en el voto consolidado. Las corridas se buscan junto a
    la carpeta de resultados, por el nombre que dejó consolidar.py en el manifiesto.
    """
    paso = next((x for x in reversed(manifiesto()) if x.get("step") == "consolidar"), None)
    if not paso:
        return None
    base = os.path.dirname(os.path.abspath(RUTA_RESULTADOS))
    corridas = [_conclusiones(os.path.join(base, c)) for c in paso.get("corridas", [])]
    if len(corridas) < 2 or not all(corridas):
        return None
    voto = _conclusiones(RUTA_RESULTADOS)
    cambian, contra_mayoria = [], []
    for clave, final in voto.items():
        sueltas = [c.get(clave) for c in corridas]
        if len(set(sueltas)) > 1:
            cambian.append(clave[1])
            (modal, n), = collections.Counter(sueltas).most_common(1)
            if n <= len(sueltas) / 2 or modal != final:
                contra_mayoria.append(clave[1])
    return {"k": len(corridas), "n": len(voto), "cambian": sorted(set(cambian)),
            "n_cambian": len(cambian), "contra_mayoria": sorted(set(contra_mayoria))}


def _etiqueta_principal(d):
    """Etiqueta del eje principal: opción, o banda calculada por código en las numéricas."""
    raiz = os.path.join(_RAIZ, "tools")
    if raiz not in sys.path:
        sys.path.insert(0, raiz)
    from senales import con_banda_final
    d = con_banda_final(d)
    num = d.question_type.isin(["quantitative", "hybrid"])
    return d.assign(etiqueta=d.selected_option.where(~num, d.band).fillna("(sin etiqueta)"))


def validacion():
    """validacion/resumen.json de la corrida (tools/validacion_emily.py), o None."""
    p = os.path.join(RUTA_RESULTADOS, "validacion", "resumen.json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def codificadores():
    """validacion/acuerdo_codificadores.json (tools/acuerdo_codificadores.py), o None."""
    p = os.path.join(RUTA_RESULTADOS, "validacion", "acuerdo_codificadores.json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def acuerdo_preguntas(qids):
    """(coincidencias, n) con la experta en esas preguntas, o None si no hay validación."""
    p = os.path.join(RUTA_RESULTADOS, "validacion", "06_validacion_items.csv")
    if not os.path.exists(p):
        return None
    v = pd.read_csv(p)
    v = v[v.qid.isin(qids)]
    return int((v.error == 0).sum()), len(v)


def estabilidad_etiquetas():
    """Cuántas respuestas no reciben la misma etiqueta en todas las corridas, y entre pares.

    Con la etiqueta del eje principal, como el experimento de señales. None sin consolidación.
    """
    paso = next((x for x in reversed(manifiesto()) if x.get("step") == "consolidar"), None)
    if not paso:
        return None
    base = os.path.dirname(os.path.abspath(RUTA_RESULTADOS))
    ets = []
    for c in paso.get("corridas", []):
        p = os.path.join(base, c, "02_extracted.csv")
        if not os.path.exists(p):
            return None
        d = pd.read_csv(p)
        ets.append(_etiqueta_principal(d[d.is_valid_response.astype(bool)])
                   .set_index("response_id").etiqueta)
    t = pd.concat(ets, axis=1, keys=range(len(ets)))
    pares = [float((t[i] != t[j]).mean()) for i in t for j in t if i < j]
    return {"k": len(ets), "n": len(t), "inestables": int((t.nunique(axis=1) > 1).sum()),
            "par_min": min(pares), "par_max": max(pares)}


def respuestas_repetidas():
    """Respuestas que un panelista repitió palabra por palabra en la ronda siguiente, y cuántas
    recibieron la misma etiqueta: {"n", "iguales"}."""
    d = cargar_extraidas()
    d = _etiqueta_principal(d[d.is_valid_response.astype(bool)])
    d = d.assign(t=d.Response.astype(str).str.lower().str.split().str.join(" "))
    sig = d.assign(Round=d.Round - 1)
    m = d.merge(sig, on=["Panel", "Question", "Panelist", "Round"], suffixes=("", "_s"))
    m = m[m.t == m.t_s]
    return {"n": len(m), "iguales": int((m.etiqueta == m.etiqueta_s).sum())}


def parecido_medio(panel):
    """Parecido medio entre panelistas por ronda: para cada par, la fracción de preguntas de
    opción clasificadas para ambos en que eligen la misma; promedio sobre los pares."""
    d = clasificadas()
    d = d[d.Panel == panel]
    out = []
    for _, g in d.groupby("Round"):
        piv = g.pivot_table(index="Panelist", columns="qid", values="selected_option",
                            aggfunc="first")
        filas, v = [piv.loc[i] for i in piv.index], []
        for i in range(len(filas)):
            for j in range(i + 1, len(filas)):
                ambos = filas[i].notna() & filas[j].notna()
                if ambos.any():
                    v.append(float((filas[i][ambos] == filas[j][ambos]).mean()))
        out.append(sum(v) / len(v) if v else float("nan"))
    return out


def manifiesto():
    """Datos de la corrida, si el pipeline dejó el manifiesto. {} si no hay.

    NO usa _ruta(): esa función aborta el proceso cuando falta el archivo, que es lo correcto
    para un CSV sin el cual el sitio no tiene contenido, pero no para el manifiesto, que es
    opcional. Con _ruta() el `if not os.path.exists` de abajo era inalcanzable y una carpeta
    sin manifiesto tumbaba la generación entera del sitio."""
    p = os.path.join(RUTA_RESULTADOS, "run_manifest.json")
    if not os.path.exists(p):
        return {}
    with open(p) as f:
        return json.load(f)


if __name__ == "__main__":
    ctx = contexto()
    print("Contexto:", json.dumps(ctx, indent=1, ensure_ascii=False))
    print("\nConvergencia:", dict(resumen_convergencia()))
    tot, pp = movimiento()
    print("Movimiento:", tot)
    print(f"\nCategóricas: {len(categoricas_ronda_final())} | "
          f"Cuantitativas: {len(cuantitativas_ronda_final())} | "
          f"Posturas: {len(posturas_ronda_final())}")
