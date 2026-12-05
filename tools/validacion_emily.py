"""Validación contra la experta: acuerdo modelo–experta y objetivo 2 del experimento de señales.

    python3 tools/validacion_emily.py datos/validacion_v4_Emily.xlsx Resultados_v4f \\
        --senales Resultados_v4f/senales_Resultados_v4f_k4 \\
        --corridas Resultados_v4f_k1 Resultados_v4f_k2 Resultados_v4f_k3 Resultados_v4f_k4

Lee la hoja ciega de la codificadora (datos/validacion_v4_<X>.xlsx, generada por
pipeline/muestra_validacion.py) y la compara con el VOTO del modelo (<res>/02_extracted.csv),
con cada corrida suelta y, para el objetivo 2, con las señales ya guardadas (sin llamar al GLM).

Cómo se leen las etiquetas
--------------------------
* Cada etiqueta («B. Yes, basic sciences») se ubica por el TEXTO de la opción en los ejes de la
  taxonomía vigente, no por la columna en que está. La muestra se generó el 9-11-2026; el 10-11
  P1_Q3 y P3_Q3 cambiaron de eje principal (semestres / porcentaje pasaron a principal), y en la
  hoja esos dos ejes están en el orden viejo. Ubicar por texto lo resuelve sin casos especiales.
* NONE = ninguna opción encaja («Unclassified»); NA o vacío en un eje secundario = no dice nada
  de ese eje («No aplica»); FUERA o «Does not answer the question» = fuera de tema.
* Eje principal vacío pero con algo en otro eje = «sólo otro eje», el mismo caso que el
  pipeline separa con consensus_metrics.solo_otro_eje.
* Sin nada en ningún eje: fuera de tema si la nota lo dice; si no, la fila no cuenta.
* Las notas «también puede ser X. …» dan una lectura TOLERANTE (el modelo acierta si elige la
  etiqueta o la alternativa). La lectura que cuenta es la ESTRICTA.

Salida en <res>/validacion/ (las carpetas Resultados* no se versionan: tienen respuestas):
  06_validacion_items.csv   una fila por respuesta: etiqueta de la experta, del voto, de cada corrida
  06_validacion_senales.csv AUC e IC por señal para el error (objetivo 2)
  resumen.json              las cifras que citan el artículo, el sitio y el README
"""
import argparse
import difflib
import json
import os
import re
import sys

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "pipeline"))
sys.path.insert(0, os.path.join(RAIZ, "tools"))
from config import EJE_NA, EJES_COLS, OFF_TOPIC_LABEL, OFF_TOPIC_OPTION  # noqa: E402
from taxonomy import EMILY_TAXONOMY  # noqa: E402

SOLO_OTRO = "(sólo otro eje)"
CATEG = {"nominal", "binary"}
B = 2000


def qid_of(rid):
    m = re.match(r"Pan(\d+)_R\d+_Q(\d+)_", rid)
    return f"P{m.group(1)}_Q{m.group(2)}"


def norm(s):
    """Minúsculas, sin el rango entre paréntesis de las bandas y sin puntuación."""
    s = re.sub(r"\s*\([^()]*\)\s*$", "", str(s))
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def ejes(tax):
    """{eje: [opciones]} con los nombres de columna del pipeline («principal», eje_2, eje_3)."""
    principal = tax["options"] if tax["type"] in CATEG else list(tax["bands"].keys())
    out = {"principal": principal}
    for e in tax.get("secondary_axes") or []:
        out[e["id"]] = e["options"]
    return out


def canon(item):
    return OFF_TOPIC_LABEL if norm(item) == norm(OFF_TOPIC_OPTION) else item


def ubicar(texto, tax):
    """(eje, opción) cuyo texto coincide; None si no está en ningún eje."""
    for eje, items in ejes(tax).items():
        for it in items:
            if norm(texto) == norm(it):
                return eje, canon(it)
    return None


def opciones_hoja(celda):
    """Textos de las opciones tal como los vio la codificadora («A. …» por línea)."""
    if pd.isna(celda):
        return []
    return [m.group(1) for ln in str(celda).splitlines()
            if (m := re.match(r"^\s*[A-Z]\.\s*(.+?)\s*$", ln))]


def eje_de_columna(celda, tax):
    """Qué eje vigente es una columna de la hoja (por el texto de su primera opción)."""
    opts = opciones_hoja(celda)
    u = ubicar(opts[0], tax) if opts else None
    return u[0] if u else None


def alternativas(nota, tax):
    """Opciones que la nota menciona como «también puede ser X. …» (ubicadas por texto)."""
    if pd.isna(nota):
        return []
    nota = str(nota)
    alt = []
    for m in re.finditer(r"\b([A-K])\.\s*([^\n]+)", nota):
        seg = norm(m.group(2))
        mejor = None
        for eje, items in ejes(tax).items():
            for it in items:
                n = norm(it)
                if n and (seg == n or seg.startswith(n + " ")) and (not mejor or len(n) > len(norm(mejor[1]))):
                    mejor = (eje, canon(it))
        if mejor:
            alt.append(mejor)
    if re.search(r"no respond", nota, re.I):
        alt.append(("principal", OFF_TOPIC_LABEL))
    return alt


ADJUDICACIONES = os.path.join(RAIZ, "docs", "adjudicaciones.csv")


def leer_experta(path, adjudicar=True):
    """Etiquetas de la experta, con las adjudicaciones de docs/adjudicaciones.csv aplicadas.

    Una adjudicación corrige una etiqueta que no es coherente con la taxonomía (por ejemplo, la
    unidad de la pregunta); el archivo dice cuál, quién la decidió y por qué. La hoja original
    no se toca.
    """
    h = pd.read_excel(path, sheet_name=0)
    filas, avisos = [], []
    for _, r in h.iterrows():
        q = qid_of(r.response_id)
        tax = EMILY_TAXONOMY[q]
        gold = {}
        columnas = [("human_label", "options"), ("human_label_eje_2", "options_eje_2"),
                    ("human_label_eje_3", "options_eje_3")]
        for col_lab, col_opt in columnas:
            lab = r.get(col_lab)
            eje_col = eje_de_columna(r.get(col_opt), tax)
            if pd.isna(lab) or not str(lab).strip():
                continue
            s = str(lab).strip()
            if s.upper() in ("NA", "N/A"):
                if eje_col and eje_col != "principal":
                    gold[eje_col] = EJE_NA
                continue
            if s.upper() in ("NONE", "0"):
                if eje_col:
                    gold[eje_col] = "Unclassified" if eje_col == "principal" else EJE_NA
                continue
            if s.upper() in ("FUERA", "OFF", "OFF-TOPIC"):
                gold["principal"] = OFF_TOPIC_LABEL
                continue
            m = re.match(r"^([A-Z])\.\s*(.+)$", s)
            u = ubicar(m.group(2) if m else s, tax)
            if not u and m:
                # erratas al copiar («calsses»): la letra, contra las opciones de esa columna
                opts = opciones_hoja(r.get(col_opt))
                i = ord(m.group(1)) - ord("A")
                if i < len(opts) and difflib.SequenceMatcher(None, norm(opts[i]), norm(m.group(2))).ratio() > 0.8:
                    u = ubicar(opts[i], tax)
                    avisos.append(f"{r.response_id}: «{s}» leída por la letra como «{opts[i]}»")
            if not u:
                avisos.append(f"{r.response_id}: «{s}» no está en la taxonomía vigente")
                continue
            gold[u[0]] = u[1]
        secundarios = [e for e in ejes(tax) if e != "principal"]
        en_otro = any(gold.get(e) not in (None, EJE_NA) for e in secundarios)
        if "principal" in gold:
            g, estado = gold["principal"], "etiqueta"
        elif en_otro:
            g, estado = SOLO_OTRO, "solo_otro_eje"
        elif not pd.isna(r.get("notes")) and re.search(r"no respond", str(r.notes), re.I):
            g, estado = OFF_TOPIC_LABEL, "nota_fuera"
        else:
            g, estado = None, "sin_etiqueta"
        alt = {a for e, a in alternativas(r.get("notes"), tax) if e == "principal" and a != g}
        fila = {"response_id": r.response_id, "qid": q, "question_type": r.question_type,
                "gold": g, "gold_estado": estado, "gold_alt": "|".join(sorted(alt))}
        for e in EJES_COLS:
            fila[f"gold_{e}"] = gold.get(e, EJE_NA) if e in secundarios else None
        filas.append(fila)
    df = pd.DataFrame(filas)
    if adjudicar and os.path.exists(ADJUDICACIONES):
        for _, a in pd.read_csv(ADJUDICACIONES).iterrows():
            col = "gold" if a.eje == "principal" else f"gold_{a.eje}"
            sel = df.response_id == a.response_id
            assert sel.sum() == 1 and df.loc[sel, col].iloc[0] == a.etiqueta_experta, a.response_id
            df.loc[sel, col] = a.etiqueta_adjudicada
            df.loc[sel, "gold_alt"] = ""
            avisos.append(f"{a.response_id}: adjudicada {a.etiqueta_experta} -> {a.etiqueta_adjudicada}")
    return df, avisos


def etiquetas_modelo(path):
    """Etiqueta del eje principal y de los secundarios, como las usa el consenso."""
    from consensus_metrics import solo_otro_eje
    from senales import con_banda_final
    d = con_banda_final(pd.read_csv(path))
    otro = solo_otro_eje(d)
    lab = []
    for i, r in d.iterrows():
        sel = r.selected_option
        if otro.loc[i]:
            lab.append(SOLO_OTRO)
        elif isinstance(sel, str) and norm(sel) in (norm(OFF_TOPIC_LABEL), norm(OFF_TOPIC_OPTION)):
            lab.append(OFF_TOPIC_LABEL)
        elif r.question_type in CATEG:
            lab.append(sel if isinstance(sel, str) else "Unclassified")
        else:
            lab.append(r.band if isinstance(r.band, str) else "Unclassified")
    out = pd.DataFrame({"response_id": d.response_id, "modelo": lab})
    for e in EJES_COLS:
        out[f"modelo_{e}"] = d[e].where(d[e].notna(), EJE_NA) if e in d.columns else EJE_NA
    return out.set_index("response_id")


def kappa_ic(g, p, seed=42):
    g, p = np.asarray(g, dtype=object), np.asarray(p, dtype=object)
    k = cohen_kappa_score(g, p)
    rng = np.random.default_rng(seed)
    ks = []
    for _ in range(B):
        i = rng.integers(0, len(g), len(g))
        if len(set(g[i])) > 1:
            ks.append(cohen_kappa_score(g[i], p[i]))
    return k, float(np.percentile(ks, 2.5)), float(np.percentile(ks, 97.5))


def prop_ic(x, seed=42):
    x = np.asarray(x, dtype=float)
    rng = np.random.default_rng(seed)
    m = [x[rng.integers(0, len(x), len(x))].mean() for _ in range(B)]
    return float(x.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def acuerdo(v, col="modelo"):
    """Acuerdo estricto y tolerante, y kappa, del eje principal."""
    ok = (v[col] == v.gold).to_numpy()
    tol = np.array([a == g or a in str(alt).split("|")
                    for a, g, alt in zip(v[col], v.gold, v.gold_alt.fillna(""))])
    a, alo, ahi = prop_ic(ok)
    k, klo, khi = kappa_ic(v.gold, v[col])
    return {"n": int(len(v)), "acuerdo": a, "acuerdo_ic": [alo, ahi], "acuerdo_tolerante": float(tol.mean()),
            "kappa": float(k), "kappa_ic": [klo, khi]}


def postura(v, col="modelo"):
    from stance_map import stance_of
    pares = []
    for _, r in v.iterrows():
        sg, _ = stance_of(r.qid, r.gold)
        sm, _ = stance_of(r.qid, r[col])
        if sg is not None and sm is not None:
            pares.append(sg == sm)
    return {"n": len(pares), "acuerdo": float(np.mean(pares)) if pares else None}


def senales_error(v, carpeta, out):
    """Objetivo 2: ¿las señales de una corrida ordenan primero las respuestas mal clasificadas?

    Mismo cálculo y misma figura que el objetivo 1 (tools/fig_senales.py). La combinación es la
    del objetivo 1, ajustada contra la inestabilidad; no se reajusta mirando el error.
    """
    import fig_senales as fs
    t, puntajes, d = fs.calcular(carpeta, etiquetas=v)
    fs.dibujar(t, puntajes, [os.path.join(out, f"fig_validacion.{e}") for e in ("png", "pdf")],
               textos=fs.TEXTOS_ERROR)
    # alarmas que se explican solas: cuántas hay y cuántas son errores
    alarmas = {"cita_vacia": d.S3_cita.fillna(0) <= 0, "rasgos_S5": d.S5_alarmas > 0,
               "R1_numero_sin_banda": d.R1_numero_sin_banda > 0,
               "R2_opcion_anidada": d.R2_opcion_anidada > 0, "inestable": d.inestable == 1}
    alarmas["cita_S5_R1"] = alarmas["cita_vacia"] | alarmas["rasgos_S5"] | alarmas["R1_numero_sin_banda"]
    al = {k: {"n": int(m.sum()), "errores": int(d.error[m].sum())} for k, m in alarmas.items()}
    return t, d, al


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("hoja")
    ap.add_argument("res")
    ap.add_argument("--senales")
    ap.add_argument("--corridas", nargs="*", default=[])
    a = ap.parse_args()
    out = os.path.join(a.res, "validacion")
    os.makedirs(out, exist_ok=True)

    gold, avisos = leer_experta(a.hoja)
    for x in avisos:
        print("AVISO", x)
    print("Hoja:", len(gold), "respuestas |", gold.gold_estado.value_counts().to_dict())

    v = gold.join(etiquetas_modelo(os.path.join(a.res, "02_extracted.csv")), on="response_id")
    for c in a.corridas:
        m = etiquetas_modelo(os.path.join(c, "02_extracted.csv"))
        v[os.path.basename(c.rstrip("/"))] = v.response_id.map(m["modelo"])
    v = v[v.gold.notna()].copy()
    v["error"] = (v.modelo != v.gold).astype(int)
    v.to_csv(os.path.join(out, "06_validacion_items.csv"), index=False)

    res = {"hoja": os.path.basename(a.hoja), "n_hoja": int(len(gold)), "n": int(len(v)),
           "estados": gold.gold_estado.value_counts().to_dict(), "avisos": avisos}
    grupos = {"todas": v, "opciones": v[v.question_type.isin(CATEG)],
              "numericas": v[~v.question_type.isin(CATEG)]}
    res["voto"] = {k: acuerdo(g) for k, g in grupos.items()}
    res["voto_postura"] = postura(v)
    res["corridas"] = {}
    for c in a.corridas:
        n = os.path.basename(c.rstrip("/"))
        res["corridas"][n] = {k: acuerdo(g, n) for k, g in grupos.items()}

    sec = {}
    for e in EJES_COLS:
        w = v[v[f"gold_{e}"].notna()]
        if len(w) == 0:
            continue
        habla = (w[f"gold_{e}"] != EJE_NA) | (w[f"modelo_{e}"] != EJE_NA)
        sec[e] = {"n": int(len(w)), "acuerdo": float((w[f"gold_{e}"] == w[f"modelo_{e}"]).mean()),
                  "n_alguno_habla": int(habla.sum()),
                  "acuerdo_alguno_habla": float((w[f"gold_{e}"] == w[f"modelo_{e}"])[habla].mean())
                  if habla.any() else None}
    res["ejes_secundarios"] = sec

    # tipos de desacuerdo en el voto
    dis = v[v.error == 1]
    def tipo(r):
        g, m = r.gold, r.modelo
        if SOLO_OTRO in (g, m):
            return "sólo otro eje"
        if OFF_TOPIC_LABEL in (g, m):
            return "fuera de tema"
        if "Unclassified" in (g, m):
            return "sin clasificar"
        if r.question_type not in CATEG:
            return "otra banda"
        return "otra opción"
    res["tipos_desacuerdo"] = dis.apply(tipo, axis=1).value_counts().to_dict()
    res["desacuerdos_tolerados"] = int(sum(m in str(alt).split("|")
                                           for m, alt in zip(dis.modelo, dis.gold_alt.fillna(""))))

    runs = [os.path.basename(c.rstrip("/")) for c in a.corridas]
    if runs:
        iguales = v[runs].nunique(axis=1) == 1
        res["errores_sistematicos"] = {"errores": int(v.error.sum()),
                                       "iguales_en_todas_las_corridas": int((iguales & (v.error == 1)).sum())}

    if a.senales:
        t, d, al = senales_error(v, a.senales, out)
        t.to_csv(os.path.join(out, "06_validacion_senales.csv"), index=False, float_format="%.4f")
        res["senales"] = {"n": int(len(d)), "errores": int(d.error.sum()), "alarmas": al,
                          "error_si_inestable": float(d.error[d.inestable == 1].mean()),
                          "error_si_estable": float(d.error[d.inestable == 0].mean()),
                          "tabla": t.round(4).to_dict(orient="records")}
        print(t.round(3).to_string(index=False))

    with open(os.path.join(out, "resumen.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1, default=float)
    for k, g in res["voto"].items():
        print(f"voto {k:9s} n={g['n']:3d} acuerdo={g['acuerdo']:.3f} [{g['acuerdo_ic'][0]:.3f}, "
              f"{g['acuerdo_ic'][1]:.3f}] kappa={g['kappa']:.3f} [{g['kappa_ic'][0]:.3f}, "
              f"{g['kappa_ic'][1]:.3f}] tolerante={g['acuerdo_tolerante']:.3f}")
    for n, x in res["corridas"].items():
        print(f"{n}: " + " ".join(f"{k}={g['acuerdo']:.3f}" for k, g in x.items()))
    for k in ("voto_postura", "ejes_secundarios", "tipos_desacuerdo", "errores_sistematicos"):
        print(k, json.dumps(res.get(k), ensure_ascii=False, default=float))
    if "senales" in res:
        print("alarmas", res["senales"]["alarmas"])


if __name__ == "__main__":
    main()
