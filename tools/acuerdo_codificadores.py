"""Acuerdo entre las dos personas que codificaron la muestra, y del sistema con cada una.

    python3 tools/acuerdo_codificadores.py datos/validacion_v4_Emily.xlsx \\
        datos/validacion_v4_codificador2.xlsx Resultados_v4f Resultados_v5

Las tres comparaciones (experta–2.º, sistema–experta, sistema–2.º) se hacen sobre las MISMAS
respuestas: las que tienen etiqueta de las dos personas. Se usan las etiquetas originales, sin
adjudicaciones, porque éstas sólo se hicieron sobre la hoja de la experta.

El segundo codificador escribió NA en el eje principal donde las instrucciones pedían NONE o
FUERA. Sin letra en ningún otro eje, esas filas no cuentan; la lectura «NA = ninguna opción»
se da aparte para ver cuánto pesa.

Salida: <res>/validacion/acuerdo_codificadores.json y 06_codificadores_items.csv (no versionados).
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(RAIZ, "pipeline"), os.path.join(RAIZ, "tools")]
from validacion_emily import B, etiquetas_modelo, kappa_ic, leer_experta, prop_ic  # noqa: E402


def juntar(hoja1, hoja2, res, na_es_ninguna=False):
    g1, _ = leer_experta(hoja1, adjudicar=False)
    g2, _ = leer_experta(hoja2, adjudicar=False)
    if na_es_ninguna:
        for g in (g1, g2):
            g.loc[g.gold_estado == "sin_etiqueta", "gold"] = "Unclassified"
    v = g1[["response_id", "qid", "gold"]].rename(columns={"gold": "experta"})
    v = v.merge(g2[["response_id", "gold"]].rename(columns={"gold": "segundo"}), on="response_id")
    v = v.join(etiquetas_modelo(os.path.join(res, "02_extracted.csv"))["modelo"], on="response_id")
    v["ronda"] = v.response_id.str.extract(r"_R(\d+)_")[0].astype(int)
    return v[v.experta.notna() & v.segundo.notna()].reset_index(drop=True)


def dif_ic(x, y, seed=42):
    """Diferencia pareada de proporciones (x - y) con IC 95 % por bootstrap."""
    d = np.asarray(x, dtype=float) - np.asarray(y, dtype=float)
    rng = np.random.default_rng(seed)
    m = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(B)]
    return [float(d.mean()), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))]


def comparar(v):
    pares = {"experta_segundo": ("experta", "segundo"), "sistema_experta": ("experta", "modelo"),
             "sistema_segundo": ("segundo", "modelo")}
    out, ok = {"n": int(len(v))}, {}
    for k, (a, b) in pares.items():
        ok[k] = (v[a] == v[b]).to_numpy()
        out[k] = {"acuerdo": prop_ic(ok[k]), "kappa": kappa_ic(v[a], v[b])}
    h = ok["experta_segundo"]
    out["dif_sistema_experta_menos_humanos"] = dif_ic(ok["sistema_experta"], h)
    out["dif_sistema_segundo_menos_humanos"] = dif_ic(ok["sistema_segundo"], h)
    out["humanos_coinciden"] = {"n": int(h.sum()), "sistema_igual": int((h & ok["sistema_experta"]).sum())}
    d = ~h
    out["humanos_difieren"] = {"n": int(d.sum()), "sistema_con_experta": int((d & ok["sistema_experta"]).sum()),
                               "sistema_con_segundo": int((d & ok["sistema_segundo"]).sum())}
    return out


def main():
    hoja1, hoja2, *corridas = sys.argv[1:]
    for res in corridas:
        v = juntar(hoja1, hoja2, res)
        r = {"todas": comparar(v), "ronda_1": comparar(v[v.ronda == 1]), "rondas_2_3": comparar(v[v.ronda > 1]),
             "na_es_ninguna": comparar(juntar(hoja1, hoja2, res, na_es_ninguna=True))}
        w = v.assign(hh=v.experta == v.segundo, se=v.experta == v.modelo, s2=v.segundo == v.modelo)
        g = w.groupby("qid")[["hh", "se", "s2"]].sum().assign(n=w.groupby("qid").size())
        r["por_pregunta"] = {q: {k: int(x) for k, x in f.items()} for q, f in g.to_dict("index").items()}
        out = os.path.join(res, "validacion")
        os.makedirs(out, exist_ok=True)
        v.to_csv(os.path.join(out, "06_codificadores_items.csv"), index=False)
        with open(os.path.join(out, "acuerdo_codificadores.json"), "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=1)
        print("==", res)
        for k in ("todas", "ronda_1", "rondas_2_3", "na_es_ninguna"):
            x = r[k]
            print(f"{k} (n={x['n']})")
            for p in ("experta_segundo", "sistema_experta", "sistema_segundo"):
                a, c = x[p]["acuerdo"], x[p]["kappa"]
                print(f"  {p:16s} {a[0]:.3f} [{a[1]:.3f}, {a[2]:.3f}]  k {c[0]:.2f} [{c[1]:.2f}, {c[2]:.2f}]")
            for p in ("dif_sistema_experta_menos_humanos", "dif_sistema_segundo_menos_humanos"):
                print("  " + p, [round(z, 3) for z in x[p]])
            print("  coinciden", x["humanos_coinciden"], "| difieren", x["humanos_difieren"])


if __name__ == "__main__":
    main()
