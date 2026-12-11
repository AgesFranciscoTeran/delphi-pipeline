"""
Paso 3 — extracción supervisada con LLM (v2).

Cambios respecto a la v1 (todos motivados por el diagnóstico del 28-08-2026):
  * Opciones identificadas por LETRA (A, B, C…) y no por índice numérico. Gemma devolvía
    índices base 0 la mayoría de las veces y el código los leía base 1: la primera opción se
    volvía "Unclassified" y las demás se corrían una posición. Con letras no hay convención
    que confundir; además se pide el texto de la opción como comprobación cruzada.
  * "NONE" explícito para "ninguna opción encaja" (antes era el 0, ambiguo).
  * temperature=0 y seed fijos.
  * Extracción JSON robusta (antes sólo en compare_models.py) y, opcionalmente, JSON guiado
    por esquema (vLLM `guided_json`) que hace imposible un formato inválido.
  * Cuantitativas: se extrae la UNIDAD tal como la dice el panelista, sin convertir. La
    conversión (sólo día<->semana) se hace en consensus_metrics.py de forma explícita.
  * Caché con clave (response_id, modelo, hash del prompt): cambiar de modelo, de prompt o de
    taxonomía invalida la entrada automáticamente. El caché v1 mezclaba modelos.
  * Concurrencia (ThreadPool) — para escalar a estudios de decenas de miles de respuestas.
  * Manifiesto por corrida (modelo, temperatura, hash de taxonomía y prompts, versiones).
  * Se eliminan los campos `certainty` y `references_synthesis`: el diagnóstico mostró que el
    modelo los rellena sin evidencia (52 % "yes" en ronda 1, donde no había síntesis).
"""
import os
import re
import json
import time
import hashlib
import threading
import platform
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
from config import *
from taxonomy import get_taxonomy, taxonomy_hash

LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
NONE_TOKEN = "NONE"

SYSTEM_PROMPT = (
    "You are an expert qualitative researcher analyzing responses from a Delphi consensus "
    "study. Be precise, neutral, and base your analysis strictly on what the text says — do "
    "not infer beyond the text. Responses may be in English or Spanish."
)


# ── calibración con la experta (docs/experimento_calibracion.md, 04-12-2026) ──
# Tres variables, todas opcionales. Sin ellas el prompt es idéntico al de siempre y el caché
# sigue valiendo; con ellas el texto del prompt cambia, y con él su hash y su clave de caché.
#   DELPHI_EJEMPLOS   JSON {qid: [{response_id, response, codificacion}, ...]} en el orden en
#                     que se usan (tools/calibracion.py). Tiene respuestas del panel: no se versiona.
#   DELPHI_N_EJEMPLOS cuántos ejemplos por pregunta (los primeros de la lista; 99 = todos)
#   DELPHI_REGLAS     texto con reglas de decisión generales (docs/calibracion_reglas.md)
#   DELPHI_SOLO_IDS   JSON [response_id, ...]: extrae sólo esas respuestas
def _leer(var, como_json=True):
    ruta = os.environ.get(var)
    if not ruta:
        return None
    with open(ruta, encoding="utf-8") as f:
        return json.load(f) if como_json else f.read().strip()


EJEMPLOS = _leer("DELPHI_EJEMPLOS") or {}
N_EJEMPLOS = int(os.environ.get("DELPHI_N_EJEMPLOS", "99"))
REGLAS = _leer("DELPHI_REGLAS", como_json=False) or ""
_ids = _leer("DELPHI_SOLO_IDS")
SOLO_IDS = set(_ids) if _ids else None
if EJEMPLOS or REGLAS:
    PROMPT_VERSION = (f"{PROMPT_VERSION}+cal(n={N_EJEMPLOS if EJEMPLOS else 0},"
                      f"reglas={'si' if REGLAS else 'no'})")


def _qid_de(rid):
    m = re.match(r"Pan(\d+)_R\d+_Q(\d+)_", str(rid))
    return f"P{m.group(1)}_Q{m.group(2)}" if m else None


def _con_calibracion(prompt, rid):
    """Reglas y ejemplos de la experta, justo antes del formato de salida.

    Un ejemplo nunca es la respuesta que se clasifica (dejar uno fuera en desarrollo).
    """
    if rid is None or not (EJEMPLOS or REGLAS):
        return prompt
    partes = []
    if REGLAS:
        partes.append("Coding rules agreed with the study's expert coder:\n" + REGLAS)
    ejemplos = [e for e in EJEMPLOS.get(_qid_de(rid), []) if e["response_id"] != rid][:N_EJEMPLOS]
    if ejemplos:
        partes.append("Responses to this same question coded by the study's expert coder. Apply "
                      "her criteria; they are examples, not the response to classify:")
        for e in ejemplos:
            partes.append(f'Example response:\n"""{e["response"]}"""\nExpert coding: {e["codificacion"]}')
    marca = "Respond ONLY with valid JSON"
    assert marca in prompt
    return prompt.replace(marca, "\n\n".join(partes) + "\n\n" + marca, 1)


# ── prompts ──────────────────────────────────────────────────────────────────

def _prev_round_note(round_num):
    return (f"This is Round {round_num}; the panelist may have seen a synthesis of "
            f"Round {round_num - 1}.") if round_num > 1 else ""


def build_categorical_prompt(question_text, response_text, round_num, options):
    """Nominal / binary: elegir UNA opción por letra (o NONE)."""
    opts = "\n".join(f"  {LETTERS[i]}. {opt}" for i, opt in enumerate(options))
    last = LETTERS[len(options) - 1]
    return f"""Classify this Delphi response into ONE of the predefined options.

Question: {question_text}
Round: {round_num}
{_prev_round_note(round_num)}

Response:
\"\"\"{response_text}\"\"\"

Predefined options (each has a letter):
{opts}

Choose the SINGLE option whose meaning best matches the panelist's position.
If the panelist's position is not covered by any option, answer "{NONE_TOKEN}".
Do not choose an option just because it shares a word with the response.

Respond ONLY with valid JSON (no preamble, no markdown):
{{
  "option_letter": "<one letter from A to {last}, or {NONE_TOKEN}>",
  "option_text": "<the exact text of the chosen option, or empty string if {NONE_TOKEN}>",
  "core_argument": "<1-2 sentence paraphrase of the panelist's reasoning, in English>",
  "key_phrases": ["<up to 3 short phrases quoted from the response>"]
}}
"""


def build_quantitative_prompt(question_text, response_text, round_num, bands, unit,
                              measure=None, secondary=None):
    band_str = "\n".join(f"  - {name}: {rng}" for name, rng in bands.items())
    band_names = " | ".join(bands.keys())
    units = " | ".join(UNIT_VOCAB)
    # Sólo cuando la taxonomía separa qué se mide (P1_Q7: horas de ABP aparte del total). Para
    # el resto el prompt queda idéntico, así que su caché sigue valiendo.
    medida = f"What is measured here: {measure}\n" if measure else ""
    campo = (f'  "value_secondary": <{secondary}, as a number; null if not stated>,\n'
             if secondary else "")
    # La primera versión decía sólo «if the panelist only gives a different quantity»: con eso
    # el modelo seguía poniendo un total semanal («20 hours») como horas de ABP. Hace falta
    # decir que, si la respuesta no nombra esa cantidad, «value» va vacío.
    regla = ('- "value" must be ONLY the quantity described in "What is measured here". If the '
             'response does not explicitly refer to that quantity (for example, it gives a total '
             'without saying how much of it is that quantity), "value" MUST be null and "band" '
             'null; put the number the panelist gives in "value_secondary".\n' if measure else "")
    return f"""Analyze this response to a QUANTITATIVE Delphi question (it asks for a number).

Question: {question_text}
The question asks for a value in this unit: {unit}
{medida}Round: {round_num}
{_prev_round_note(round_num)}

Response:
\"\"\"{response_text}\"\"\"

Reference bands (in the question's unit):
{band_str}

Respond ONLY with valid JSON (no preamble, no markdown):
{{
  "value": <the main number the panelist proposes, as a number; null if none>,
  "unit": "<the unit the panelist actually uses, one of: {units}>",
  "value_type": "<exact|range|minimum|maximum|none>",
  "value_raw": "<the value exactly as written in the response>",
{campo}  "band": "<one of: {band_names}; or null if no number is given>",
  "core_argument": "<1-2 sentence paraphrase of the panelist's reasoning, in English>",
  "key_phrases": ["<up to 3 short phrases quoted from the response>"]
}}

Rules:
- Report the number EXACTLY as the panelist states it. Do NOT convert between units
  (e.g. do not turn "5 hours per day" into hours per week). Put the panelist's own unit in "unit".
- "unit" must be the unit WRITTEN in the response. If the response gives a number without
  stating a unit or period, use "none" — do NOT infer the unit from the question.
- If the panelist states the value in more than one unit, report the one matching "{unit}".
- If a range is given, put the midpoint in "value" and set value_type to "range".
- "band" must be judged in the question's unit; if the panelist's unit differs, set band to null.
- core_argument must be YOUR paraphrase, not a quote.
{regla}"""


def build_open_prompt(question_text, response_text, round_num):
    """Tipo 'open' (todavía no existe en la taxonomía; P1_Q3 es candidata en la Fase 1)."""
    return f"""Analyze this response to an OPEN Delphi question (asks for a method/approach).

Question: {question_text}
Round: {round_num}
{_prev_round_note(round_num)}

Response:
\"\"\"{response_text}\"\"\"

Respond ONLY with valid JSON (no preamble, no markdown):
{{
  "proposed_approach": "<1-2 sentence paraphrase of the method they propose>",
  "core_argument": "<1-2 sentence paraphrase of why>",
  "key_phrases": ["<up to 3 short phrases quoted from the response>"]
}}
"""


def _con_ejes(prompt, tax):
    """Añade los ejes secundarios al prompt (sólo si la pregunta los tiene: para el resto el
    prompt queda idéntico y su caché sigue valiendo)."""
    ejes = tax.get("secondary_axes") or []
    if not ejes:
        return prompt
    bloque = ["The question has other dimensions. For EACH one, choose the single option the "
              "response supports, or \"NA\" if the response says nothing about that dimension. "
              "These are independent of the main answer above."]
    if tax.get("type") in ("quantitative", "hybrid"):
        # 09-11-2026: con un eje «Depends on…» al lado, el modelo a veces dejaba «value» vacío
        # aunque la respuesta daba la cifra (P1_Q6, P102 R3: 10 h -> nada).
        bloque.append("If the response gives a number AND says what it depends on, report BOTH: "
                      "the number in \"value\" and the dependency in its dimension. A dependency "
                      "never replaces the number.")
    campos = []
    for e in ejes:
        bloque.append(f"Dimension {e['id']} ({e['name']}):")
        bloque += [f"  {LETTERS[i]}. {o}" for i, o in enumerate(e["options"])]
        campos.append(f'  "{e["id"]}": "<one letter from A to {LETTERS[len(e["options"]) - 1]}, or NA>",')
    marca = "Respond ONLY with valid JSON"
    assert marca in prompt and '  "core_argument":' in prompt
    prompt = prompt.replace(marca, "\n".join(bloque) + "\n\n" + marca, 1)
    return prompt.replace('  "core_argument":', "\n".join(campos) + '\n  "core_argument":', 1)


def resolve_axis(letra, opciones):
    """Letra de un eje secundario -> opción, o EJE_NA (también si la letra no es válida)."""
    letra = str(letra or "").strip().upper()
    if letra and letra[0] in LETTERS[:len(opciones)] and letra not in ("NA", "N/A", NONE_TOKEN):
        return opciones[LETTERS.index(letra[0])]
    return EJE_NA


def build_prompt_for_type(tax, question_text, response_text, round_num, rid=None):
    prompt = _con_ejes(_build_prompt_base(tax, question_text, response_text, round_num), tax)
    return _con_calibracion(prompt, rid)


def _build_prompt_base(tax, question_text, response_text, round_num):
    qtype = tax["type"]
    if qtype in ("quantitative", "hybrid"):
        return build_quantitative_prompt(question_text, response_text, round_num,
                                         tax["bands"], tax.get("unit", "as asked"),
                                         tax.get("measure"), tax.get("secondary"))
    if qtype in ("nominal", "binary"):
        return build_categorical_prompt(question_text, response_text, round_num, tax["options"])
    return build_open_prompt(question_text, response_text, round_num)


def guided_schema_for(tax):
    """Esquema JSON para decodificación guiada (vLLM `guided_json`)."""
    qtype = tax["type"]
    common = {
        "core_argument": {"type": "string"},
        "key_phrases": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
    }
    for e in tax.get("secondary_axes") or []:
        common[e["id"]] = {"type": "string",
                           "enum": [LETTERS[i] for i in range(len(e["options"]))] + ["NA"]}
    req_ejes = [e["id"] for e in tax.get("secondary_axes") or []]
    if qtype in ("nominal", "binary"):
        letters = [LETTERS[i] for i in range(len(tax["options"]))] + [NONE_TOKEN]
        return {"type": "object",
                "properties": {"option_letter": {"type": "string", "enum": letters},
                               "option_text": {"type": "string"}, **common},
                "required": ["option_letter", "option_text", "core_argument", "key_phrases"]
                            + req_ejes}
    if qtype in ("quantitative", "hybrid"):
        return {"type": "object",
                "properties": {"value": {"type": ["number", "null"]},
                               "unit": {"type": "string", "enum": UNIT_VOCAB},
                               "value_type": {"type": "string",
                                              "enum": ["exact", "range", "minimum", "maximum", "none"]},
                               "value_raw": {"type": "string"},
                               "band": {"type": ["string", "null"],
                                        "enum": list(tax["bands"].keys()) + [None]},
                               **common},
                "required": ["value", "unit", "value_type", "value_raw", "band",
                             "core_argument", "key_phrases"]}
    return {"type": "object",
            "properties": {"proposed_approach": {"type": "string"}, **common},
            "required": ["proposed_approach", "core_argument", "key_phrases"]}


# ── parsing / normalización ─────────────────────────────────────────────────

def extract_json(raw):
    """JSON robusto: tolera fences ```json, preámbulos de razonamiento y texto posterior."""
    raw = (raw or "").strip()
    if "```" in raw:
        for part in raw.split("```"):
            part = part.strip()
            if part.lower().startswith("json"):
                part = part[4:].strip()
            if part.startswith("{"):
                raw = part
                break
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("no JSON object found")
    return json.loads(raw[start:end + 1])


def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


def resolve_letter(letter, option_text, options):
    """
    Devuelve (selected_option, status, letter_text_mismatch).
      status: 'classified' | 'off_topic' | 'none_fits' | 'invalid_output'
    Elegir «Does not answer the question» no es clasificar: sale como OFF_TOPIC_LABEL.
    """
    sel, status, mismatch = _resolve_letter(letter, option_text, options)
    if status == "classified" and _norm(sel) == _norm(OFF_TOPIC_OPTION):
        return OFF_TOPIC_LABEL, "off_topic", mismatch
    return sel, status, mismatch


def _resolve_letter(letter, option_text, options):
    """
    La letra manda; el texto sirve de comprobación. Si la letra es inválida se intenta
    el texto (coincidencia exacta normalizada).
    """
    letter = str(letter or "").strip().upper()
    text = str(option_text or "").strip()
    if letter == NONE_TOKEN or letter == "":
        if letter == "" and text:
            match = _match_text(text, options)
            if match is not None:
                return match, "classified", False
        return "Unclassified", "none_fits" if letter == NONE_TOKEN else "invalid_output", False
    letter = letter[0]
    idx = LETTERS.find(letter)
    if 0 <= idx < len(options):
        chosen = options[idx]
        mismatch = bool(text) and _norm(text) != _norm(chosen)
        return chosen, "classified", mismatch
    match = _match_text(text, options)
    if match is not None:
        return match, "classified", False
    return "Unclassified", "invalid_output", False


def _match_text(text, options):
    t = _norm(text)
    for opt in options:
        if _norm(opt) == t:
            return opt
    return None


def canonical_band(band, bands):
    if band is None or (isinstance(band, float) and pd.isna(band)):
        return None
    b = str(band).strip().lower()
    for name in bands:
        if name.lower() == b:
            return name
    return None


def canonical_unit(unit):
    u = str(unit or "").strip().lower().replace(" per ", "/").replace(" ", "")
    aliases = {"hoursperday": "hours/day", "h/day": "hours/day", "hours/daily": "hours/day",
               "hoursperweek": "hours/week", "h/week": "hours/week", "hours/wk": "hours/week",
               "semester": "semesters", "year": "years", "student": "students", "%": "percent",
               "null": "none", "": "none"}
    u = aliases.get(u, u)
    return u if u in UNIT_VOCAB else "other"


def _to_number(x):
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(x))
    return float(m.group(0).replace(",", ".")) if m else None


# Nivel de razonamiento (`reasoning_effort`: low, high...). Vacío = el del servidor, como v5.
ESFUERZO = os.environ.get("DELPHI_ESFUERZO", "").strip()


def modo_decodificacion():
    """Firma del MODO en que se le pide al modelo, no sólo de lo que se le pide."""
    firma = f"guided={int(bool(USE_GUIDED_JSON))},sinraz={int(bool(SIN_RAZONAMIENTO))}"
    # Sólo si está puesto: así las claves de las corridas anteriores no cambian.
    return firma + (f",esfuerzo={ESFUERZO}" if ESFUERZO else "")


def prompt_hash(prompt):
    """Identifica qué se pidió Y cómo.

    El modo de decodificación entra en el hash a propósito. Activar `guided_json` cambia cómo
    se produce la salida —el servidor la restringe al esquema— igual que cambiar el prompt.
    Si no entrara, encender la decodificación guiada reutilizaría el caché de las 770 hechas
    sin ella y sólo reintentaría las 5 que fallaron: una corrida mezclada, con dos modos de
    decodificación distintos conviviendo en la misma tabla. Para un artículo de métodos eso es
    justo lo que no se puede tener.

    El precio es que cambiar el modo obliga a reextraer las 775. Es el precio correcto.
    """
    firma = f"{PROMPT_VERSION}|{modo_decodificacion()}"
    return hashlib.sha1((firma + "\n" + prompt).encode("utf-8")).hexdigest()[:12]


def cache_key(rid, model, phash):
    return f"{rid}|{model}|{phash}"


# ── llamada al modelo ────────────────────────────────────────────────────────

def call_llm(client, prompt, tax, model=None, max_tokens=None, con_lp=False):
    """Texto de la respuesta; con `con_lp`, también los logprobs: (texto, logprobs)."""
    kwargs = dict(
        model=model or MODEL_LLM,
        max_tokens=max_tokens or MAX_TOKENS,
        temperature=TEMPERATURE,
        seed=SEED,
        timeout=REQUEST_TIMEOUT,
        messages=[{"role": "system", "content": SYSTEM_PROMPT},
                  {"role": "user", "content": prompt}],
    )
    extra = {}
    if USE_GUIDED_JSON:
        extra["guided_json"] = guided_schema_for(tax)
    if SIN_RAZONAMIENTO:
        # Codificación deductiva contra una lista cerrada a temperatura 0: no hace falta cadena
        # de pensamiento, y tenerla activa es lo que agota el presupuesto antes de emitir el
        # JSON. vLLM lo desactiva por plantilla en los modelos que lo soportan; si el servidor
        # lo rechaza con 400, poner SIN_RAZONAMIENTO = False.
        extra["chat_template_kwargs"] = {"enable_thinking": False}
    if ESFUERZO:
        extra["reasoning_effort"] = ESFUERZO
    if extra:
        kwargs["extra_body"] = extra
    if con_lp:
        kwargs.update(logprobs=True, top_logprobs=5)
    resp = client.chat.completions.create(**kwargs)
    if con_lp:
        return texto_de(resp), getattr(resp.choices[0], "logprobs", None)
    return texto_de(resp)


# Experimento de señales (docs/experimento_senales.md). Con DELPHI_SENALES=1 se piden además
# los logprobs; el prompt, el hash y el caché no cambian, así que la corrida sigue siendo una
# corrida más del mismo instrumento.
SENALES = os.environ.get("DELPHI_SENALES", "0") == "1"


def senal_s2(lp, tax):
    """Probabilidad del token que decide la etiqueta y margen sobre la alternativa siguiente.

    Los logprobs incluyen los tokens del razonamiento; el campo que decide se busca en la
    ÚLTIMA aparición de "option_letter" (categóricas) o "band" (cuantitativas).
    """
    campo = ("option_letter" if tax["type"] in ("nominal", "binary")
             else "band" if tax["type"] in ("quantitative", "hybrid") else None)
    toks = (getattr(lp, "content", None) or []) if lp is not None else []
    if campo is None or not toks:
        return None
    textos = [t.token for t in toks]
    completo = "".join(textos)
    ms = list(re.finditer(r'"%s"\s*:\s*"?' % campo, completo))
    if not ms:
        return {"campo": campo, "encontrado": False, "n_tokens": len(toks)}
    pos, acc = ms[-1].end(), 0
    for i, t in enumerate(textos):
        if acc + len(t) > pos:
            break
        acc += len(t)
    else:
        return {"campo": campo, "encontrado": False, "n_tokens": len(toks)}
    tok = toks[i]
    alts = [[a.token, float(a.logprob)] for a in (getattr(tok, "top_logprobs", None) or [])]
    lps = sorted((a[1] for a in alts), reverse=True)
    return {"campo": campo, "encontrado": True, "token": tok.token, "logprob": float(tok.logprob),
            "margen": (lps[0] - lps[1]) if len(lps) > 1 else None, "alternativas": alts,
            "n_tokens": len(toks)}


def texto_de(resp):
    """Texto de la respuesta, mirando también el canal de razonamiento.

    Los modelos de razonamiento servidos por vLLM devuelven DOS canales: `content` con la
    respuesta y `reasoning_content` con el pensamiento. Cuando el presupuesto de tokens se
    acaba mientras el modelo todavía piensa, `content` llega **None** y todo lo escrito está
    en `reasoning_content`.

    Antes eso caía como «json: no JSON object found», que suena a que el modelo contestó mal
    cuando en realidad no llegó a contestar. Aquí se distingue: si el JSON está en el canal de
    razonamiento se usa, y si no hay nada en ninguno se dice que faltó presupuesto, que es
    accionable (subir DELPHI_MAX_TOKENS).
    """
    eleccion = resp.choices[0]
    msg = eleccion.message
    texto = getattr(msg, "content", None)
    if texto and texto.strip():
        return texto
    razonamiento = getattr(msg, "reasoning_content", None)
    if razonamiento and razonamiento.strip():
        return razonamiento
    motivo = getattr(eleccion, "finish_reason", None)
    if motivo == "length":
        raise ValueError(
            f"sin presupuesto: el modelo agotó max_tokens razonando y no emitió respuesta "
            f"(subir DELPHI_MAX_TOKENS, ahora {MAX_TOKENS})")
    raise ValueError(f"respuesta vacía en content y reasoning_content (finish_reason={motivo})")


def postprocess(parsed, tax):
    """Normaliza la salida del modelo al esquema de columnas del pipeline."""
    qtype = tax["type"]
    out = {"core_argument": parsed.get("core_argument"),
           "key_phrases": parsed.get("key_phrases") or []}
    if qtype in ("nominal", "binary"):
        sel, status, mismatch = resolve_letter(parsed.get("option_letter"),
                                               parsed.get("option_text"), tax["options"])
        out.update(selected_option=sel, option_letter=str(parsed.get("option_letter") or ""),
                   option_text=str(parsed.get("option_text") or ""),
                   classification_status=status, letter_text_mismatch=mismatch)
    elif qtype in ("quantitative", "hybrid"):
        value = _to_number(parsed.get("value"))
        raw = str(parsed.get("value_raw") or "")
        # El modelo etiqueta mal la unidad en parte de los casos (manda a "other" cosas como
        # "8 hours a day"). El periodo está escrito en el texto: se resuelve con una regla fija.
        from consensus_metrics import unit_from_raw
        unit, unit_src = unit_from_raw(raw, canonical_unit(parsed.get("unit")))
        band = canonical_band(parsed.get("band"), tax["bands"])
        out.update(unit_source=unit_src)
        out.update(numeric_value=value, value_unit=unit,
                   value_type=str(parsed.get("value_type") or "none"),
                   value_raw=str(parsed.get("value_raw") or ""),
                   band=band,
                   classification_status="classified" if value is not None else "none_fits")
        if tax.get("secondary"):
            out["value_secondary"] = _to_number(parsed.get("value_secondary"))
        if qtype == "hybrid":
            out["band_policy"] = tax.get("band_policies", {}).get(band)
    else:
        out.update(proposed_approach=parsed.get("proposed_approach"),
                   classification_status="classified")
    for e in tax.get("secondary_axes") or []:
        out[e["id"]] = resolve_axis(parsed.get(e["id"]), e["options"])
    return out


def extract_single(client, response_id, response_text, question_text, round_num, tax,
                   model=None, retries=None, max_tokens=None):
    prompt = build_prompt_for_type(tax, question_text, response_text, round_num, rid=response_id)
    phash = prompt_hash(prompt)
    last_error = None
    # El presupuesto escala SÓLO ante un fallo por falta de presupuesto, y con techo. Reintentar
    # con el mismo tope es repetir el mismo fallo; subirlo a ciegas para todos encarece las 775
    # por culpa de cinco. `max_tokens` no entra en la clave del caché (que va por prompt), así
    # que escalar no invalida nada.
    presupuesto = max_tokens or MAX_TOKENS
    intentos_max = retries or RETRIES
    intento = 0
    while True:
        intento += 1
        try:
            lp = None
            if SENALES:
                raw, lp = call_llm(client, prompt, tax, model=model, max_tokens=presupuesto,
                                   con_lp=True)
            else:
                raw = call_llm(client, prompt, tax, model=model, max_tokens=presupuesto)
            parsed = extract_json(raw)
            out = postprocess(parsed, tax)
            out.update(response_id=response_id, question_type=tax["type"],
                       extraction_model=model or MODEL_LLM, prompt_hash=phash,
                       prompt_version=PROMPT_VERSION, raw_output=str(raw)[:2000],
                       extraction_status="ok", max_tokens_usados=presupuesto)
            if SENALES:
                out["s2"] = senal_s2(lp, tax)
            return out
        except (json.JSONDecodeError, ValueError) as e:
            last_error = f"json: {e}"
            # Un fallo por presupuesto NO gasta el cupo de reintentos: sube el tope y se
            # concede un intento extra mientras quede margen hasta el techo. Antes compartían
            # cupo, así que con RETRIES=3 desde 2500 la escalada llegaba a 10000 y se quedaba
            # ahí: el techo de 16000 no se alcanzaba nunca en una corrida normal.
            if "sin presupuesto" in str(e) and presupuesto < MAX_TOKENS_TECHO:
                presupuesto = min(presupuesto * 2, MAX_TOKENS_TECHO)
                intento -= 1
            time.sleep(0.5)
        except Exception as e:
            last_error = f"{type(e).__name__}: {str(e)[:120]}"
            time.sleep(2)
        if intento >= intentos_max:
            break
    return {"response_id": response_id, "question_type": tax["type"],
            "extraction_model": model or MODEL_LLM, "prompt_hash": phash,
            "prompt_version": PROMPT_VERSION, "extraction_status": "failed",
            "error": last_error, "max_tokens_usados": presupuesto}


# ── caché, manifiesto, corrida ───────────────────────────────────────────────

def load_cache(cache_path):
    if os.path.exists(cache_path) and CACHE_RESULTS:
        with open(cache_path) as f:
            cache = json.load(f)
        print(f"Loaded cache: {len(cache)} extractions")
        return cache
    return {}


def save_cache(cache, cache_path):
    tmp = cache_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cache, f, indent=1, ensure_ascii=False)
    os.replace(tmp, cache_path)


def write_manifest(n_total, n_processed, n_failed, elapsed_s):
    manifest_path = os.path.join(OUTPUT_DIR, "run_manifest.json")
    entry = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "step": "extract_arguments",
        "model": MODEL_LLM, "url": URL_LLM,
        "temperature": TEMPERATURE, "seed": SEED, "max_tokens": MAX_TOKENS,
        "guided_json": USE_GUIDED_JSON, "prompt_version": PROMPT_VERSION,
        "reasoning_effort": ESFUERZO or None,
        "taxonomy_hash": taxonomy_hash(),
        "n_valid_responses": int(n_total), "n_processed_now": int(n_processed),
        "n_failed": int(n_failed), "elapsed_s": round(elapsed_s, 1),
        "python": platform.python_version(),
        "pandas": pd.__version__,
    }
    try:
        import openai
        entry["openai_sdk"] = openai.__version__
    except Exception:
        pass
    runs = []
    if os.path.exists(manifest_path):
        with open(manifest_path) as f:
            runs = json.load(f)
    runs.append(entry)
    with open(manifest_path, "w") as f:
        json.dump(runs, f, indent=2)
    print(f"Manifest updated: {manifest_path}")


def plan_jobs(ind):
    """Para cada respuesta válida: prompt, hash y clave de caché."""
    jobs = []
    for _, row in ind[ind["is_valid_response"]].iterrows():
        tax = get_taxonomy(row[COL_PANEL], row[COL_QUESTION])
        if tax is None:
            continue
        prompt = build_prompt_for_type(tax, row[COL_QUESTION_TEXT], row[COL_RESPONSE],
                                       int(row[COL_ROUND]), rid=row["response_id"])
        phash = prompt_hash(prompt)
        jobs.append({"rid": row["response_id"], "key": cache_key(row["response_id"], MODEL_LLM, phash),
                     "text": row[COL_RESPONSE], "question_text": row[COL_QUESTION_TEXT],
                     "round": int(row[COL_ROUND]), "tax": tax})
    return jobs


def preflight(client):
    """Comprueba que el endpoint sirve el modelo configurado ANTES de mandar nada.

    Sin esto, un modelo mal configurado no da error: da 706 extracciones "failed" una por una,
    tarda minutos y al final sobrescribe 02_extracted.csv con filas vacías. Ha pasado tres
    veces. El síntoma es difícil de leer porque las respuestas que sí están en caché sí se
    resuelven, así que la corrida parece medio funcionar.

    Devuelve (ok, mensaje). No lanza: quien llama decide si aborta.
    """
    try:
        servidos = [m.id for m in client.models.list().data]
    except Exception as e:
        return False, (f"El endpoint {URL_LLM} no responde ({type(e).__name__}). "
                       f"¿Está levantado vLLM? ¿La VPN está activa?")
    if MODEL_LLM in servidos:
        return True, f"{MODEL_LLM} disponible en {URL_LLM}"
    return False, (
        f"El endpoint {URL_LLM} NO sirve el modelo configurado.\n"
        f"     configurado: {MODEL_LLM}\n"
        f"     disponible:  {', '.join(servidos) if servidos else '(ninguno)'}\n\n"
        f"  Para una corrida puntual:\n"
        f"     DELPHI_MODELO=\"{servidos[0] if servidos else '<id>'}\" ./run.sh\n"
        f"  Si el cambio es permanente, actualizar MODEL_LLM en pipeline/config.py.\n"
        f"  OJO: el modelo entra en la clave del caché, así que cambiarlo vuelve a extraer\n"
        f"  las 775 respuestas con un solo modelo (no mezcla corridas).")


def run_extraction(ind, client=None):
    from openai import OpenAI
    propio = client is None          # con cliente inyectado (tests, smoke) no hay que sondear
    client = client or OpenAI(base_url=URL_LLM, api_key=API_KEY)
    if propio and os.environ.get("DELPHI_SIN_PREFLIGHT") != "1":
        ok, msg = preflight(client)
        print(f"   Preflight: {msg}\n")
        if not ok:
            raise SystemExit("\nAbortado antes de tocar el caché o los CSV.\n")
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    cache_path = os.path.join(OUTPUT_DIR, "02_extraction_cache.json")
    cache = load_cache(cache_path)

    jobs = plan_jobs(ind)
    todo = [j for j in jobs if j["key"] not in cache or cache[j["key"]].get("extraction_status") != "ok"]
    print(f"\n   Valid responses: {len(jobs)} | cached: {len(jobs) - len(todo)} | to process: {len(todo)}\n")

    lock = threading.Lock()
    done = 0
    t0 = time.time()

    def work(job):
        return job["key"], extract_single(client, job["rid"], job["text"], job["question_text"],
                                          job["round"], job["tax"])

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [pool.submit(work, j) for j in todo]
        for fut in as_completed(futures):
            key, res = fut.result()
            with lock:
                cache[key] = res
                done += 1
                tag = (res.get("selected_option") or res.get("band") or res.get("numeric_value")
                       or res.get("extraction_status"))
                print(f"  [{done}/{len(todo)}] {res['response_id']} ({res['question_type']}) -> {tag}", flush=True)
                if done % 25 == 0:
                    save_cache(cache, cache_path)
    save_cache(cache, cache_path)

    failed = [k for j in jobs for k in [j["key"]] if cache.get(k, {}).get("extraction_status") != "ok"]
    if failed:
        pd.DataFrame({"cache_key": failed,
                      "error": [cache.get(k, {}).get("error") for k in failed]}
                     ).to_csv(os.path.join(OUTPUT_DIR, "02_extraction_errors.csv"), index=False)
    print(f"\nDone: {len(jobs) - len(failed)} ok, {len(failed)} failed  ({time.time() - t0:.0f}s)")
    write_manifest(len(jobs), len(todo), len(failed), time.time() - t0)
    return cache, jobs


EXTRACTION_COLUMNS = [
    "question_type", "selected_option", "option_letter", "option_text", "classification_status",
    "letter_text_mismatch", "numeric_value", "value_unit", "unit_source", "value_type", "value_raw", "band",
    "value_secondary", "eje_2", "eje_3", "band_policy", "proposed_approach", "core_argument", "key_phrases", "extraction_model",
    "prompt_hash", "prompt_version", "extraction_status", "max_tokens_usados",
]


def build_extraction_df(ind, cache, jobs):
    key_by_rid = {j["rid"]: j["key"] for j in jobs}
    records = []
    for _, row in ind.iterrows():
        rid = row["response_id"]
        ext = cache.get(key_by_rid.get(rid, ""), {}) if row["is_valid_response"] else {}
        rec = {
            "response_id": rid,
            COL_PANEL: row[COL_PANEL], COL_ROUND: row[COL_ROUND],
            COL_QUESTION: row[COL_QUESTION], COL_QUESTION_TEXT: row[COL_QUESTION_TEXT],
            COL_CATEGORY: row[COL_CATEGORY], COL_PANELIST: row[COL_PANELIST],
            COL_RESPONSE: row[COL_RESPONSE],
            "is_valid_response": bool(row["is_valid_response"]),
            "is_short": bool(row.get("is_short", False)),
            "response_length": row["response_length"],
        }
        for c in EXTRACTION_COLUMNS:
            rec[c] = ext.get(c)
        rec["key_phrases"] = json.dumps(ext.get("key_phrases") or [], ensure_ascii=False)
        if not row["is_valid_response"]:
            rec["extraction_status"] = "skipped_invalid"
        records.append(rec)
    return pd.DataFrame(records)


def guardia_de_fallos(df):
    """No sobrescribe 02_extracted.csv si la extracción falló demasiado.

    Una corrida con el 28 % de fallos no da un error: da tablas que parecen resultados pero
    están calculadas sobre la mitad del panel, con preguntas enteras marcadas «Insuficiente»
    por falta de datos y no por falta de acuerdo. Es peor que no tener nada, porque se lee
    igual que un resultado.

    Las extracciones buenas quedan en el caché, así que al volver a correr sólo se reintentan
    las que fallaron. Para saltárselo a propósito: DELPHI_IGNORA_FALLOS=1.
    """
    validas = int(df["is_valid_response"].sum())
    fallidas = int((df["extraction_status"] == "failed").sum())
    if not validas:
        return
    pct = fallidas / validas * 100
    if pct <= MAX_FALLOS_PCT or os.environ.get("DELPHI_IGNORA_FALLOS") == "1":
        return
    raise SystemExit(
        f"\n  EXTRACCIÓN INCOMPLETA: {fallidas} de {validas} fallaron ({pct:.0f} %).\n"
        f"  No se sobrescribe 02_extracted.csv — la corrida anterior queda intacta.\n\n"
        f"  Qué falló, agrupado:\n"
        f"     python3 -c \"import pandas as pd,collections;\\\n"
        f"       d=pd.read_csv('{os.path.join(OUTPUT_DIR, '02_extraction_errors.csv')}');\\\n"
        f"       print(d.error.str.slice(0,60).value_counts().head())\"\n\n"
        f"  Causa más común: MAX_TOKENS corto para un modelo de razonamiento — gasta el\n"
        f"  presupuesto pensando y trunca el JSON. Probar:\n"
        f"     DELPHI_MAX_TOKENS=4000 ./run.sh\n\n"
        f"  Las {int((df['extraction_status'] == 'ok').sum())} buenas están en el caché: al\n"
        f"  volver a correr sólo se reintentan las que fallaron.\n"
        f"  Para aceptar esta corrida igual: DELPHI_IGNORA_FALLOS=1 ./run.sh\n")


def print_summary(df):
    ok = df[df["extraction_status"] == "ok"]
    print("\n── Extraction Summary ──────────────────────────────")
    print(f"   Extracted OK: {len(ok)} / {int(df['is_valid_response'].sum())} valid "
          f"({(df['extraction_status'] == 'failed').sum()} failed)")
    print("\n   By question type:")
    print(ok["question_type"].value_counts().to_string())
    cat = ok[ok["question_type"].isin(["nominal", "binary"])]
    if len(cat):
        st = cat["classification_status"].value_counts()
        print(f"\n   Categorical: {len(cat)} | none_fits: {st.get('none_fits', 0)} | "
              f"invalid_output: {st.get('invalid_output', 0)} | "
              f"letter/text mismatch: {int((cat['letter_text_mismatch'] == True).sum())}")
        by_q = cat.assign(unc=cat["selected_option"].eq("Unclassified")).groupby(
            [COL_PANEL, COL_QUESTION])["unc"].mean().mul(100).round(0)
        print("   Unclassified % by question (top 5):")
        print(by_q.sort_values(ascending=False).head(5).to_string())
    quant = ok[ok["question_type"].isin(["quantitative", "hybrid"])]
    if len(quant):
        print(f"\n   Quantitative: {len(quant)} | with number: {int(quant['numeric_value'].notna().sum())}")
        print("   Units reported:", quant["value_unit"].value_counts().to_dict())
    print("────────────────────────────────────────────────────\n")


def main():
    print("\n═══ SUPERVISED EXTRACTION v2 (letters, temperature 0, hashed cache) ═══\n")
    ind_path = os.path.join(OUTPUT_DIR, "01_individual_clean.csv")
    if not os.path.exists(ind_path):
        raise FileNotFoundError("Run preprocess.py first.")
    ind = pd.read_csv(ind_path)
    if SOLO_IDS is not None:
        ind = ind[ind["response_id"].isin(SOLO_IDS)].reset_index(drop=True)
        print(f"DELPHI_SOLO_IDS: sólo {len(ind)} respuestas")
    if EJEMPLOS or REGLAS:
        print(f"Calibración: {PROMPT_VERSION}")
    print(f"Loaded {len(ind)} individual responses")
    cache, jobs = run_extraction(ind)
    df = build_extraction_df(ind, cache, jobs)
    guardia_de_fallos(df)
    out_path = os.path.join(OUTPUT_DIR, "02_extracted.csv")
    df.to_csv(out_path, index=False)
    print_summary(df)
    print(f"Saved: {out_path}\n")
    return df


if __name__ == "__main__":
    main()
