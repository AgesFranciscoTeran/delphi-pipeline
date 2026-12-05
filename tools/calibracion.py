"""Experimento de calibración con la experta (docs/experimento_calibracion.md).

    python3 tools/calibracion.py preparar datos/validacion_v4_Emily.xlsx Resultados_v4f
    python3 tools/calibracion.py puntuar datos/validacion_v4_Emily.xlsx B0=Resultados_v4f C1=... C2=...

preparar  Divide la hoja de la experta por ronda (1 = desarrollo, 2-3 = prueba) y escribe en
          datos/calibracion/ (no se versiona: tiene respuestas del panel):
            ejemplos_r1.json  {qid: [{response_id, response, codificacion}]}, orden fijo (semilla 42)
            ids_dev.json, ids_test.json, ids_todos.json
            fuga.json         respuestas de prueba casi idénticas (≥ 0,8) a un ejemplo
puntuar   Acuerdo de cada configuración con la experta en desarrollo y en prueba; para cada
          configuración frente a la primera (B0): diferencia pareada con IC bootstrap y McNemar.
"""
import difflib
import json
import os
import random
import re
import sys

import numpy as np
import pandas as pd

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "pipeline"))
sys.path.insert(0, os.path.join(RAIZ, "tools"))
from config import EJE_NA, EJES_COLS, OFF_TOPIC_LABEL, OFF_TOPIC_OPTION  # noqa: E402
from taxonomy import EMILY_TAXONOMY  # noqa: E402
import validacion_emily as ve  # noqa: E402

LETRAS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
SALIDA = os.path.join(RAIZ, "datos", "calibracion")
SEMILLA = 42


def ronda(rid):
    return int(re.search(r"_R(\d)_", rid).group(1))


def codificacion(fila, tax):
    """La etiqueta de la experta, en los mismos términos (letras, bandas) que pide el prompt."""
    g = fila["gold"]
    cat = tax["type"] in ve.CATEG
    if cat:
        opts = tax["options"]
        idx = {ve.canon(o): i for i, o in enumerate(opts)}
        if g in idx:
            principal = f'option_letter {LETRAS[idx[g]]} ("{opts[idx[g]]}")'
        elif g == ve.SOLO_OTRO:
            principal = (f"option_letter {'NONE'}: the response does not answer the main question, "
                         "it only addresses another dimension")
        elif g == OFF_TOPIC_LABEL:
            principal = "option_letter NONE: the response does not answer the question"
        else:
            principal = "option_letter NONE: no option fits"
    else:
        if g in tax["bands"]:
            principal = f'band "{g}" ({tax["bands"][g]} {tax.get("unit", "")})'.rstrip()
        elif g == ve.SOLO_OTRO:
            principal = "band null: the response gives no amount, it only addresses another dimension"
        elif g == OFF_TOPIC_LABEL:
            principal = "band null: the response does not answer the question"
        else:
            principal = "band null: no amount that fits the question"
    partes = [principal]
    for e in tax.get("secondary_axes") or []:
        v = fila.get(f"gold_{e['id']}")
        if v is None or (isinstance(v, float) and np.isnan(v)) or v == EJE_NA:
            partes.append(f"{e['id']} NA")
        else:
            partes.append(f'{e["id"]} {LETRAS[e["options"].index(v)]} ("{v}")')
    return "; ".join(partes)


def preparar(hoja, res):
    gold, avisos = ve.leer_experta(hoja)
    gold = gold[gold.gold.notna()].copy()
    textos = pd.read_csv(os.path.join(res, "02_extracted.csv")).set_index("response_id").Response
    gold["ronda"] = gold.response_id.map(ronda)
    gold["response"] = gold.response_id.map(textos)
    dev, test = gold[gold.ronda == 1], gold[gold.ronda > 1]

    ejemplos = {}
    for q, g in dev.groupby("qid"):
        filas = g.sort_values("response_id").to_dict("records")
        random.Random(f"{SEMILLA}-{q}").shuffle(filas)
        ejemplos[q] = [{"response_id": f["response_id"], "response": f["response"],
                        "codificacion": codificacion(f, EMILY_TAXONOMY[q])} for f in filas]

    fuga = []
    for _, t in test.iterrows():
        for e in ejemplos.get(t.qid, []):
            s = difflib.SequenceMatcher(None, str(t.response).lower(), str(e["response"]).lower()).ratio()
            if s >= 0.8:
                fuga.append({"test": t.response_id, "ejemplo": e["response_id"], "similitud": round(s, 3)})

    os.makedirs(SALIDA, exist_ok=True)
    for nombre, obj in (("ejemplos_r1.json", ejemplos), ("ids_dev.json", sorted(dev.response_id)),
                        ("ids_test.json", sorted(test.response_id)),
                        ("ids_todos.json", sorted(gold.response_id)), ("fuga.json", fuga)):
        with open(os.path.join(SALIDA, nombre), "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
    print(f"desarrollo {len(dev)} ({dev.qid.nunique()} preguntas) | prueba {len(test)} | "
          f"fuga ≥0,8: {len(fuga)} | avisos de lectura: {len(avisos)}")
    q = next(iter(ejemplos))
    print(f"ejemplo de codificación ({q}):", ejemplos[q][0]["codificacion"])


def mcnemar(a, b):
    """p exacta (binomial) para pares discordantes: a acierta y b no, o al revés."""
    from scipy.stats import binomtest
    n01, n10 = int(((a == 1) & (b == 0)).sum()), int(((a == 0) & (b == 1)).sum())
    p = binomtest(n01, n01 + n10, 0.5).pvalue if n01 + n10 else 1.0
    return n01, n10, float(p)


def puntuar(hoja, configs):
    gold, _ = ve.leer_experta(hoja)
    gold = gold[gold.gold.notna()].copy()
    gold["parte"] = np.where(gold.response_id.map(ronda) == 1, "desarrollo", "prueba")
    fuga = set()
    ruta_fuga = os.path.join(SALIDA, "fuga.json")
    if os.path.exists(ruta_fuga):
        fuga = {f["test"] for f in json.load(open(ruta_fuga, encoding="utf-8"))}
    ok, hay = {}, {}
    for nombre, carpeta in configs:
        m = ve.etiquetas_modelo(os.path.join(carpeta, "02_extracted.csv"))
        etiq = gold.response_id.map(m["modelo"])
        hay[nombre] = gold.response_id.isin(m.index).to_numpy()
        ok[nombre] = (etiq == gold.gold).astype(int).to_numpy()
    base = configs[0][0]
    rng = np.random.default_rng(SEMILLA)
    filas = []
    for parte in ("desarrollo", "prueba", "prueba sin fuga"):
        sel = (gold.parte == "prueba") & ~gold.response_id.isin(fuga) if parte == "prueba sin fuga" \
            else gold.parte == parte
        sel = sel.to_numpy()
        for nombre, _ in configs:
            if not hay[nombre][sel].all():
                continue                       # esta configuración no se corrió en esta parte
            a, b = ok[nombre][sel], ok[base][sel]
            fila = {"parte": parte, "config": nombre, "n": int(sel.sum()), "acuerdo": a.mean()}
            if nombre != base:
                d = a - b
                bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(2000)]
                n01, n10, p = mcnemar(a, b)
                fila.update(diferencia=d.mean(), ic_bajo=np.percentile(bs, 2.5),
                            ic_alto=np.percentile(bs, 97.5), mejora=n01, empeora=n10, p_mcnemar=p)
            filas.append(fila)
    t = pd.DataFrame(filas)
    print(t.round(4).to_string(index=False))
    return t


if __name__ == "__main__":
    if len(sys.argv) < 4:
        print(__doc__)
        sys.exit(1)
    if sys.argv[1] == "preparar":
        preparar(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "puntuar":
        puntuar(sys.argv[2], [tuple(x.split("=", 1)) for x in sys.argv[3:]])
