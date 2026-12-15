# From free text to consensus

**A reproducible LLM-based pipeline for round-by-round analysis of Delphi studies.**

[![tests](https://github.com/AgesFranciscoTeran/delphi-pipeline/actions/workflows/tests.yml/badge.svg)](https://github.com/AgesFranciscoTeran/delphi-pipeline/actions/workflows/tests.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

A Delphi study asks a panel of experts the same questions over several rounds, feeds back the
group's answers between rounds, and looks for consensus. When panelists answer in free text,
measuring consensus means reading every answer and assigning it to a category, round after round,
by hand. This project replaces that reading with a language model that classifies each answer
against an **expert-defined coding scheme**, and then measures agreement and stability between
rounds with criteria fixed in advance. Every step that does not need reading is done by rules, and
every step that does is repeated, voted and checked.

The case study is a Delphi on the medical curriculum at Universidad San Francisco de Quito (USFQ):
four independent panels, three rounds, 32 questions and 786 free-text answers. A methods paper is in
preparation: *From Free Text to Consensus: A Reproducible LLM-Based Method for Round-by-Round
Analysis of Delphi Studies*.

> **Code only.** The panel's answers, the expert's coding document and the human validation labels
> are not in this repository. The results site (in Spanish) is a working document for the study
> team: [agesfranciscoteran.github.io/delphi-pipeline](https://agesfranciscoteran.github.io/delphi-pipeline/sitio/).

---

## At a glance

| | |
|---|---|
| Panels / rounds / questions | 4 independent panels (7, 7, 10 and 8 panelists) / 3 rounds / 32 questions |
| Answers | 786 free-text answers (775 valid), English and Spanish, plus 96 facilitator syntheses |
| Question types | 20 categorical, 10 numeric (hours, semesters, students), 2 hybrid |
| Coding scheme | generated from the expert's document: stances, options, numeric bands, 18 secondary dimensions, 9 argument profiles |
| Model | `zai-org/GLM-5.3-Flash`, served on university infrastructure; data never leave it |
| Repetition | 3 independent runs per answer, majority vote; 96.4 % of answers get the same label in all three, 0 without majority |
| Consensus criteria | fixed in writing on 15 October 2026, before final results (agreement ≥ 70 %, net change ≤ 15 %) |
| Calibration | the prompt carries the expert's labels for three round-1 answers per question as worked examples, plus one written rule (weekly totals) |
| Outcome (32 questions) | 15 consensus · 6 consensus not consolidated · 7 stable dissent · 4 insufficient data |
| Human validation | blind expert coding of 242 answers: 81.0 % agreement (κ = 0.80); on rounds not used for calibration, 82.9 % against 78.8 % without it |
| Output | CSV tables per step, run manifests, and a static site generated from them |

---

## Pipeline

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/pipeline_dark.png">
  <img alt="Pipeline: free-text answers and the expert coding scheme feed an LLM classification, repeated in 3 runs with a majority vote per dimension; rules convert units, assign numeric bands and map stances; consensus is measured per round and the site is generated from the CSVs. The vote also feeds the signals for human review and the validation against blind expert labels." src="docs/img/pipeline_light.png">
</picture>

<sub>Diagram source: [`docs/img/pipeline.mmd`](docs/img/pipeline.mmd).</sub>

`run.sh` runs the whole chain; `run.sh --sin-llm` recomputes everything after the model step from
the cached extraction, and `run.sh --solo-sitio` only rebuilds the site.

| Step | Module | What it produces |
|---|---|---|
| 1 | `pipeline/preprocess.py` | Valid answers (empty and placeholder answers flagged), facilitator syntheses kept apart |
| 2 | `pipeline/classify_questions.py` | Question type: categorical, numeric or hybrid |
| 3 | `pipeline/extract_arguments.py` | LLM classification per answer: option letter (or `NONE`), number and unit as written, one option per secondary dimension, verbatim key phrases; cached by (answer, model, prompt hash) |
| 3b | `tools/correr_k.sh`, `tools/consolidar.py` | k independent runs and the majority vote, dimension by dimension; no majority means unclassified |
| 4 | `pipeline/consensus_metrics.py` | Unit conversion by rule, numeric bands, agreement per round, net change (Scheibe), outcome per question, sensitivity at 75 % and 80 % |
| 4b | `pipeline/stance_view.py` | Consensus at the level of the stance (yes / no / conditional) for yes/no questions |
| 5 | `tools/argumentos.py` | Each answer's argument mapped to the expert's nine argument profiles |
| 6 | `sitio/build.py`, `sitio/figuras.py` | The results site and its figures, one page per panel |
| – | `tools/senales.py`, `tools/senales_llm.py` | Experiment: which single-run signals flag answers for human review |
| – | `pipeline/score_validation.py` | Agreement and Cohen's κ against human coders, with bootstrap intervals |
| – | `tools/validacion_emily.py` | Validation of the current taxonomy: labels matched by option text, agreement per axis and per run, signals against expert error |
| – | `tools/acuerdo_codificadores.py` | Agreement between the two human coders and of the system with each, on the same answers |

---

## Key design decisions

1. **The coding scheme belongs to the expert, and code copies it.** The categories come from a
   Word document written by the study's medical-education researcher. `tools/leer_docx_emily.py`
   reads it and `tools/build_taxonomy.py` generates `pipeline/taxonomy.py` and
   `pipeline/stance_map.py`; nobody edits them by hand, and a test fails if they drift from the
   document. Decisions agreed with the expert (corrected units, contiguous bands, which dimension is
   primary) live in one place in the generator, each with its date.

2. **The model reads; rules count.** The model picks an option by letter, or `NONE` when nothing
   fits, and copies the number and unit as the panelist wrote them. Converting units (per day ↔ per
   week), assigning numeric bands and mapping options to stances are deterministic rules. Letters
   replaced indices after a diagnosis showed a model mixing 0- and 1-based numbering; the option
   text is asked as a cross-check and mismatches are logged.

3. **One answer, several dimensions.** A panelist can answer *how many hours* and *on what it
   depends* in the same sentence. The coding scheme keeps a primary dimension and up to two
   secondary ones per question, each with its own options or "not applicable"; they are voted and
   reported separately. An answer that only speaks to a secondary dimension leaves the primary
   denominator instead of counting as unclassified.

4. **Consensus criteria were written before the results.** Agreement levels (high ≥ 70 %, moderate
   ≥ 60 %, low ≥ 50 %), stability (net change ≤ 15 % between the last two rounds), the minimum
   number of classified answers (5) and the maximum share unclassified (40 %) were fixed on
   15 October 2026 in [`docs/criterios_consenso.md`](docs/criterios_consenso.md). Each question
   ends in one of four outcomes — consensus, consensus not consolidated, stable dissent, not
   stabilised — or *insufficient*, with sensitivity analyses at 75 % and 80 %.

5. **A model is not deterministic, so it is repeated.** With temperature 0 and a fixed seed, two runs still disagree on 2–3 % of labels (batching on the server). Each answer is classified in
   three independent runs and the majority wins; what is reproducible is the archived cache and
   run manifest (model, prompt hash, coding-scheme hash, versions), not the parameters.

6. **Data stay on institutional infrastructure.** The model is served by the university (first an
   on-premises vLLM server, now its IT department's API). Because the API is reachable from one
   machine and the results live on another, the repository documents a two-machine workflow with a
   mirror script ([`docs/RUNBOOK.md`](docs/RUNBOOK.md)).

7. **Results are never copied by hand.** Every table, figure and result on the site is computed from
   the pipeline's CSVs. Hand-copied numbers went stale twice: five of twelve rows of a table when unit
   handling changed, and the stability and validation figures in the text when the calibrated run
   replaced the previous one. What is still written by hand is prose, dates and criteria.

8. **Diagnose, then test.** Problems found in the diagnosis of the first version (shifted
   options, silent unit assumptions, ties reported as dominant options, failed extractions counted
   as valid) became regression tests. The suite has 76 tests on synthetic inputs and runs without
   data, model or network, in continuous integration.

---

## Results

The four panels are independent studies (no shared panelists, one shared question), so each has
its own page and results are never pooled.

![A panel's page on the results site](docs/img/sitio_panel.png)

*Results site, panel 3 (interface in Spanish, like the study). Each panel page shows the outcome of
every question, the distribution behind it and the expert decisions still pending.*

| How one question moved between rounds | Agreement per question across rounds |
|---|---|
| ![Flows between rounds](docs/img/flujo_P2_Q1.png) | ![Trajectories](docs/img/trayectoria_panel3.png) |

*Left: panel 2, "Is problem-based learning appropriate for medical education?"; six of seven
panelists change option between rounds 1 and 3. Right: panel 3, share of the panel in the majority
stance or option per round, against the 70 % threshold; dashed segments are not stable (net change
above 15 %).*

---

## Evaluation

### Stability of the model

| Measure | Result |
|---|---|
| Labels identical in all 3 runs (current taxonomy, calibrated prompt) | 96.4 % of 775 answers; none without a majority |
| Answers repeated word for word by a panelist in the next round | 34 of 35 receive the same label |
| Earlier test-retest (5 runs) | 5.8 % of labels change between runs |

### Agreement with people

- **Blind expert coding (current taxonomy).** The expert labelled a sample of 244 answers,
  stratified by question and round, without seeing anything the model produced; 242 carry a
  label. Two of her labels read a daily answer against the weekly wording of one question whose
  bands are per day; they were adjudicated to the taxonomy's band and are listed in
  [`docs/adjudicaciones.csv`](docs/adjudicaciones.csv). Without calibration, the voted label
  agreed with hers in 78.5 % (95 % CI 73.1–83.5; κ = 0.77): 82.0 % on categorical questions and
  72.8 % on numeric ones. On yes/no questions, where consensus is measured by stance, the stance
  agreed in 93.8 % of 80 answers. Single runs agreed as often as the vote, and 42 of the 52
  disagreements were identical in all four runs: the errors that remain are systematic, mostly
  the period of numeric answers.
  Scoring: [`tools/validacion_emily.py`](tools/validacion_emily.py).
- **Second human coder.** A second person coded the same 244 answers blind. On the 215 that carry a
  label from both people (original labels, no adjudication):

  | Pair | Agreement (95 % CI) | κ |
  |---|---|---|
  | Expert and second coder | 69.8 % (63.7–76.3) | 0.68 |
  | System and expert: uncalibrated / calibrated | 80.0 % / 81.9 % | 0.79 / 0.81 |
  | System and second coder: uncalibrated / calibrated | 69.3 % / 72.1 % | 0.67 / 0.70 |

  The second coder agrees with the system about as often as with the expert (difference −0.5
  points uncalibrated, 95 % CI −5.6 to +4.7; +2.3 calibrated, −2.3 to +7.0). Where the two people
  agree (150 answers), the calibrated system gives the same label in 139. Where they differ (65), it
  sides with the expert in 37 and with the second coder in 16. Scoring:
  [`tools/acuerdo_codificadores.py`](tools/acuerdo_codificadores.py).
- **Calibration with the expert's labels.** Her round-1 labels (three per question) were put in
  the prompt as worked examples, with one written rule for weekly totals; rounds 2 and 3 (146
  answers) were held out, with the design and the configuration fixed before scoring them
  ([`docs/experimento_calibracion.md`](docs/experimento_calibracion.md)). Agreement on the
  held-out rounds rose from 78.8 % to 82.9 % (+4.1
  points, 95 % CI 0.0 to +8.2; McNemar p = 0.11; 82.2 % before one example was corrected after an
  adjudication), mostly on numeric questions (74.5 → 80.9 %). The calibrated prompt is the one in
  production: 81.0 % on the whole sample (κ = 0.80), and it changed the conclusion of 5 of the 32
  questions. It also carries the coder's own readings: one example coded a conditional *yes* as
  a *no*, and the model began to do the same in similar answers.
- **Blind expert coding (earlier taxonomy).** An earlier round of 44 answers gave 75 % agreement,
  κ = 0.72, and 21 of 24 at the stance level. The categories the expert proposed during that
  exercise went into the current taxonomy.
- **Published manual analysis.** The same four panels were analysed by hand in Estrella Porter et
  al. (2020, *Medical Teacher*, [doi](https://doi.org/10.1080/0142159X.2020.1792865)). Comparing the
  32 conclusions, with differences settled by reading the final-round answers: 21 match, 6 have the
  same content but do not reach the 70 % criterion here, 2 are errors of the pipeline, and in 3 the
  final-round answers do not support the published statement
  ([question by question](docs/comparacion_estrella2020.md)).
- **Facilitator syntheses (earlier taxonomy).** The study's facilitators wrote a synthesis of each
  round by hand. The pipeline's conclusions agreed with them on the 20 categorical questions; in
  two cases the synthesis was the one in error. The comparison sheet for the current run is
  generated and waits for a reviewer's verdict.
- **Two model families** on the same 44 items gave equivalent results; seven of the eight errors
  left by the chosen model were the same answers the other model got wrong.

### Which answers should a person review?

![Signals against disagreement with the expert](docs/articulo/fig_validacion.png)

Reviewing every label defeats the purpose of automating, so we asked which signals, computed from
**a single run**, point to the answers worth reviewing. The design was fixed before computing any
signal ([`docs/experimento_senales.md`](docs/experimento_senales.md)), and no signal was tuned on the
expert's labels. Two outcomes were tested, on the uncalibrated runs: instability across four runs
(38 of 775 answers) and disagreement with the expert (52 of 242, shown above).

- **Against instability,** two rules derived from the coding scheme were the best signal (AUC 0.67;
  reviewing 20 % of answers finds 55 % of unstable ones).
- **Against the expert,** no signal was strong: the combined score reached AUC 0.62 and finds a
  third of the errors at 20 % reviewed. The alarms that explain themselves (an empty verified
  quotation, contradicting atomic features, a number with no band) flag 13 % of answers, and about
  half of what they flag is wrong, but they find only 29 % of the errors.
- **The model's token probabilities** were useless for instability and pointed the wrong way for
  error (AUC 0.31): it was most confident on labels the expert rejected.

Repeating runs and voting keeps labels reproducible, but it does not make them more accurate. Human
review therefore needs both the alarms and a random audit sample. Draft write-up:
[`docs/articulo/senales.md`](docs/articulo/senales.md).

---

## Limitations

- **Small panels.** Seven to ten panelists per panel: one person changes a share by 10–14 points,
  which is why stability and a minimum of five classified answers are required before calling
  consensus.
- **The system follows the expert's reading.** Two people agree on 70 % of labels; the system
  agrees more with the expert, who wrote the taxonomy and whose labels calibrate the prompt. That
  is alignment with her readings, not evidence that it codes better than a person. The second coder
  wrote "NA" on the main axis of 39 answers; the 29 left without any label from them are excluded, and
  counting those as "no option fits" lowers human–human agreement to 62.3 %. Numeric questions agree less (78 % after
  calibration), mostly because answers leave the period ambiguous.
- **The model changes underneath.** The university has replaced the served model without notice
  three times; a pre-flight check stops a run when the configured model is not served, and the
  model is part of the cache key, so runs are never mixed.
- **Instrument ambiguity is measured, not removed.** Answers such as "4 hours into two days" are
  read differently across runs; they are reported as unstable rather than forced into a band.
- **Association, not evaluation of the curriculum.** The pipeline measures what the panel said and
  how it converged; it does not judge the proposals.

---

## Running it

Requirements: Python 3.11+, the packages in `requirements.txt`, and for the model step any
OpenAI-compatible endpoint. Configuration is by environment variables; see
[`delphi.env.example`](delphi.env.example).

```bash
pip install -r requirements.txt
python -m pytest tests -q                 # 76 tests, no data, model or network needed

source ~/.delphi_env                      # DELPHI_LLM_URL, DELPHI_API_KEY, DELPHI_DATOS
./run.sh                                  # full pipeline and site
./run.sh --sin-llm                        # recompute everything after the model step
tools/correr_k.sh <base> <target> 3       # three runs and the majority vote
```

Without the study's data (`datos/`, not distributed) the pipeline stops at the first step; the
tests run on synthetic inputs and do not need it (two that check the private coding document
and an archived run are skipped). `pipeline/run_smoke_offline.py` runs the whole chain on the
study's data with a simulated model, to test the plumbing without a model server.

---

## Repository

```
run.sh               the whole chain: preprocessing, model, metrics, site
pipeline/            the analysis: cleaning, question types, LLM classification, consensus
                     metrics, stance view, argument profiles, validation scoring
tools/               coding-scheme generator, k runs and vote, argument classification,
                     signals experiment, run reports, launchers and the two-machine mirror
sitio/               the results site generator (Python to static HTML and SVG) and its output
tests/               regression tests, one per problem found in the diagnosis
docs/                runbook, consensus criteria, diagnosis, signals experiment, paper drafts
datos/               where the study's data go (not distributed)
```

Documentation: [runbook](docs/RUNBOOK.md) · [consensus criteria](docs/criterios_consenso.md) ·
[diagnosis and plan](docs/diagnostico_v2.md) · [signals experiment](docs/experimento_senales.md) ·
[calibration experiment](docs/experimento_calibracion.md) ·
[comparison with the published analysis](docs/comparacion_estrella2020.md) ·
[coding-scheme review](docs/revision-posturas-varias-opciones.md) · [site](sitio/README.md).
Code comments and working documents are in Spanish, the language of the study team; prompts and
the coding scheme are in English, the language of most answers.

## Authorship

Designed and built by **Francisco Terán** (Applied Mathematics and Computing, Universidad San
Francisco de Quito) as a project in the USFQ research minor, under the supervision of
**Jonathan Guillemot**. The Delphi study, its questions and the coding scheme were designed by a
medical-education researcher at USFQ, who also acts as the expert coder. Code and documentation
were written with the help of an AI coding assistant (Anthropic's Claude), under the author's
direction; problem framing, design decisions and evaluation protocol are the author's.

Code released under the [MIT License](LICENSE). The study's data and the expert's documents are
not covered and are not distributed here. If you use the method, please cite it as described in
[`CITATION.cff`](CITATION.cff).

*Status: December 2026 — validation with two human coders done, manuscript in preparation.*
