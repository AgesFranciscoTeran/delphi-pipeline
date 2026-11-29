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
| Repetition | 3 independent runs per answer, majority vote; 94.7 % of labels unanimous, 0 without majority |
| Consensus criteria | fixed in writing on 15 October 2026, before final results (agreement ≥ 70 %, net change ≤ 15 %) |
| Outcome (32 questions) | 14 consensus · 5 consensus not consolidated · 8 stable dissent · 1 not stabilised · 4 insufficient data |
| Human validation | earlier taxonomy: 75 % agreement with a blind expert coder (κ = 0.72, 44 items); new 244-item sample with the current taxonomy in progress |
| Output | CSV tables per step, run manifests, and a static site generated from them (no number written by hand) |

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

5. **A model is not deterministic, so it is repeated.** With temperature 0 and a fixed seed, two
   runs still disagree on 3–6 % of labels (batching on the server). Each answer is classified in
   three independent runs and the majority wins; what is reproducible is the archived cache and
   run manifest (model, prompt hash, coding-scheme hash, versions), not the parameters.

6. **Data stay on institutional infrastructure.** The model is served by the university (first an
   on-premises vLLM server, now its IT department's API). Because the API is reachable from one
   machine and the results live on another, the repository documents a two-machine workflow with a
   mirror script ([`docs/RUNBOOK.md`](docs/RUNBOOK.md)).

7. **No number is written by hand.** Every table, figure and number on the site is read from the
   pipeline's CSVs. An earlier hand-copied table went stale in five of twelve rows when unit handling
   changed; regenerating the site now cannot produce that inconsistency.

8. **Diagnose, then test.** Problems found in the diagnosis of the first version (shifted
   options, silent unit assumptions, ties reported as dominant options, failed extractions counted
   as valid) became regression tests. The suite has 74 tests on synthetic inputs and runs without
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
| Labels identical in all 3 runs (current taxonomy) | 94.7 % of 775 answers; none without a majority |
| Answers repeated word for word by a panelist between rounds | 30 of 30 receive the same label |
| Earlier test-retest (5 runs) | 5.8 % of labels change between runs |

### Agreement with people

- **Blind expert coding (earlier taxonomy).** The expert labelled 44 answers without seeing the
  model's output: 75 % agreement, κ = 0.72, and 21 of 24 at the stance level — the usual range
  between two human coders. The number cannot be recomputed with the current taxonomy, which added
  several categories the expert proposed during that exercise, so a new sample of 244 answers,
  stratified by question and round, is being labelled by two coders.
- **Facilitator syntheses (earlier taxonomy).** The study's facilitators wrote a synthesis of each
  round by hand. The pipeline's conclusions agreed with them on the 20 categorical questions; in
  two cases the synthesis was the one in error. The comparison sheet for the current run is
  generated and waits for a reviewer's verdict.
- **Two model families** on the same 44 items gave equivalent results; seven of the eight errors
  left by the chosen model were the same answers the other model got wrong.

### Which answers should a person review?

![Signals for human review](docs/articulo/fig_senales.png)

Reviewing every label defeats the purpose of automating, so we asked which signals, computed from
**a single run**, point to the answers worth reviewing. The design was fixed before computing any
signal ([`docs/experimento_senales.md`](docs/experimento_senales.md)); the outcome used so far is
instability across four runs (39 of 775 answers). Two rules derived from the coding scheme were the
best signal (AUC 0.67; reviewing 20 % of answers finds 56 % of unstable ones). The model's own token
probabilities were useless: after reasoning it is near-certain of every label, including those that
change in another run. Embeddings (bge-m3) measure topic, not stance, and were close to chance. Most
residual instability came from the instrument — numeric answers with an ambiguous period, nested
options — rather than from the model's reading. Repeating runs and voting remains necessary. The test
against human errors waits for the new validation sample. Draft write-up:
[`docs/articulo/senales.md`](docs/articulo/senales.md).

---

## Limitations

- **Small panels.** Seven to ten panelists per panel: one person changes a share by 10–14 points,
  which is why stability and a minimum of five classified answers are required before calling
  consensus.
- **Validation of the current taxonomy is in progress.** The κ above refers to the earlier taxonomy
  and a single expert coder.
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
python -m pytest tests -q                 # 74 tests, no data, model or network needed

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

*Status: November 2026 — validation in progress, manuscript in preparation.*
