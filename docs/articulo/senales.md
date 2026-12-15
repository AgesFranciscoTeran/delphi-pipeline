# Flagging responses for human review — draft section

Draft for *From Free Text to Consensus: A Reproducible LLM-Based Method for Round-by-Round
Analysis of Delphi Studies*. Numbers come from `tools/senales.py` and `tools/fig_senales.py`
(run `Resultados_v4f_k4`) and, for agreement with the expert, from `tools/validacion_emily.py`
(expert sheet returned on 3 December 2026); the design and every amendment are dated in
`docs/experimento_senales.md`. The calibration experiment comes from `tools/calibracion.py`
(run `Resultados_v5`, design and log in `docs/experimento_calibracion.md`). Two expert labels
were adjudicated (`docs/adjudicaciones.csv`) and every figure below uses them. On 14 December a
unit rule was corrected (see *Outcomes*) and every figure was recomputed. Agreement
between the two human coders comes from `tools/acuerdo_codificadores.py`.

---

## Methods

### Rationale

A generative model used as a coder is not deterministic. With temperature 0 and a fixed seed,
repeated runs of the same prompt still disagree on a small share of labels, and the model gives
no reliable account of why it chose a label. Reviewing every label by hand would remove the
benefit of automation. We therefore asked which signals, computed from a **single** run,
identify the responses a person should review. The design (signals, outcomes, evaluation) was
fixed in writing on 9 November 2026, before any signal was computed; later changes were made
only against the run-to-run outcome and are logged with their dates.

### Signals

Every signal is a suspicion score computed from one classification run; higher means more
suspicious.

| Signal | Computation | Calls to the LLM |
|---|---|---|
| Response length (baseline) | shorter response = more suspicious | none |
| Embeddings | cosine similarity between the response and the text of each option (bge-m3 via Ollama 0.18.3, model digest `790764642607`); score = similarity of the best option minus that of the assigned option. Categorical questions only | none |
| Code rules | (i) a numeric question whose response contains a number but receives no band; (ii) the assigned option has a more general or more specific sibling in the taxonomy (*No* / *No, subjective…*) | none |
| Token probabilities | margin, in log-probability, between the token that encodes the chosen option (or band) and the next alternative, read from the model's `logprobs` | none (same call) |
| Verified quotation | a separate call shows the assigned label and asks for the shortest verbatim fragment that supports it; code checks that the fragment exists in the response (fuzzy match); an empty quotation is maximal suspicion | 1 per response |
| Atomic features | a separate call, **without** the label, records stance (yes / no / conditional / none), whether a number is given, whether the response says the answer depends on something, and whether it is on topic; fixed rules count contradictions with the label (e.g. a bare *No* when the response is conditional, a number with no band) | 1 per response |
| Combined | logistic regression on all signals, scored by 5-fold cross-validation | — |

Missing values were assigned maximal suspicion. Ten texts could not be embedded (the
server returned NaN; a fixed rule retried content-preserving variants, which recovered 12).

### Outcomes

1. **Run-to-run instability** (available without human labels): the main-axis label differs
   among four runs of the identical prompt — the three production runs and a fourth run that
   also requested log-probabilities. For numeric questions the label is the band derived by code
   from the extracted number, the same band used to compute consensus. A number that counts
   something else (*"10 patients per week"* in a question about hours) gets no band; until 14
   December the rule missed some of these and took the number as hours.
2. **Deviation from the vote**: the fourth run disagrees with the majority of the other three.
3. **Error against the expert**: the voted label differs from the label assigned by an expert
   coder, the medical-education researcher who wrote the taxonomy. The sample has 244 responses,
   stratified by question (proportional allocation, at least five per question, spread across
   rounds; seed 42). Coding was blind: the sheet showed the question, the response and the
   options of each axis, and nothing produced by the model.

Signal thresholds and the combination were never tuned on outcome 3; the combination was fitted
to outcome 1 only.

The sample was drawn on 9 November 2026. The next day two questions changed which axis is the
main one (P1_Q3 and P3_Q3), so the expert's labels were matched to the current taxonomy by the
text of the option, not by the column it was written in. Seven labels with typing slips
(*"calsses"*) were read by their letter. A response with no main-axis label but a label on a
secondary axis was coded as *other axis only*, the category the pipeline also uses; two
responses with no label at all were excluded, leaving 242.

In one numeric question (P3_Q1, hours of theoretical teaching) the taxonomy defines its bands
in hours per day (up to 5, 5 to 8, more than 8), although the question says "per week"; most
panelists answered per day. Two expert labels placed a daily answer in the top band, which
matches a weekly reading (*"up to 4 hours a day or 20 hours a week"* coded as more than 8). The
principal investigator adjudicated both to the band the taxonomy gives (listed in
`docs/adjudicaciones.csv`); the expert's original labels are kept in the record.

### Evaluation

For each signal we report the area under the ROC curve (AUC) with a 95% bootstrap confidence
interval (2,000 resamples), and an effort–detection curve: responses are sorted from most to
least suspicious, and the curve shows the share of positive cases found as a function of the
share of responses reviewed. We summarise it as the share found after reviewing 20%.

Agreement between the voted label and the expert is reported as percent agreement and Cohen's
κ pooled across questions, both with 95% bootstrap intervals, by question type. Where the
expert noted an acceptable alternative (*"could also be D"*), a tolerant reading counts it as
agreement; the strict reading is the one reported unless stated otherwise. For yes/no
questions, whose consensus is measured by stance, we also report agreement on the stance.

### Calibration with the expert's labels

After the expert's sheet was returned we asked whether a small expert-coded sample can
calibrate the prompt, so that a person codes a few responses per question and the model codes
the rest. The design was fixed in writing on 4 December 2026, before any calibrated run. The
expert's round-1 responses (96, three per question) were the development set; rounds 2 and 3
(146) were the test set, scored with the configuration already frozen. After scoring, the
adjudication of a round-1 label (P3_Q1) changed one worked example, and that question was
extracted again; we report both figures. The calibrated prompt adds,
for each question, the expert's round-1 labels as worked examples (leaving out the response
being classified in development) and one written rule: when a question asks for a weekly
amount and the response gives an amount per day or per session and the number of days, report
the weekly total. No fine-tuning was involved. The calibrated and uncalibrated prompts were
compared on the same responses with a bootstrap interval of the paired difference and
McNemar's test, also after excluding five test responses nearly identical to a development
example (string similarity ≥ 0.8). The adjudicated labels apply to both prompts, and the
uncalibrated prompt already agreed with both adjudicated labels, so the adjudication does not
change the difference between the two prompts.

---

## Results

Of 775 valid responses, 38 (4.9%) changed label across the four runs and 21 (2.7%) were labeled
by the fourth run differently from the majority of the other three. The unstable responses were
of two kinds. Nine were numeric answers whose period was ambiguous (*"4 hours into two days"*,
*"an hour and a half, three days a week"*), read as hours per session in some runs and per
week in others. Twenty-nine were categorical; in 17 of them the runs disagreed only on the
qualifier within the same stance (*No* vs *No, subjective…*), which does not affect consensus,
measured at the stance level for yes/no questions. Five changed stance and seven belonged to
questions without a yes/no stance.

No signal computed from a single run identified unstable responses well (Figure X, panel A).
Code rules performed best (AUC 0.67, 95% CI 0.59–0.75): reviewing the 20% of responses they
ranked most suspicious found 55% of unstable ones (panel B). Combining all signals did not
improve on them (AUC 0.66, 0.56–0.75; 39% found at 20%). Atomic features (0.58, 0.52–0.64) and
verified quotation (0.56, 0.50–0.62) were weakly informative. Embeddings, restricted to
categorical questions, reached 0.61 with a confidence interval that included chance
(0.49–0.72). Token probabilities did not discriminate (0.47, 0.38–0.55): after reasoning, the
model was near-certain of every label — the log-probability margin never fell below 8 (median
13.2), including on responses whose label changed in other runs.

Two alarms are notable because they explain themselves. In 36 responses the model, shown its
own label, quoted nothing from the text that supported it; 5 of these were unstable (14%,
almost three times the base rate). Atomic features contradicted the label in 52 responses, 8 of
them unstable (15%).

**Agreement with the expert.** With the uncalibrated prompt, the voted label matched the
expert's in 78.5% of 242 responses (95% CI 73.1–83.5; κ 0.77, 0.72–0.82): 82.0% on categorical
questions (κ 0.81, 0.74–0.87; n = 150) and 72.8% on numeric ones (κ 0.66, 0.55–0.76; n = 92).
The tolerant reading added little (79.8%). On the 80 responses to yes/no questions, the stance
agreed in 93.8%. Single runs agreed with the expert as often as the vote (78.1% to 79.3%). On
secondary axes (for example,
*what the amount should depend on*), the two agreed in 85.1% of 154 responses, but only in 55.8%
of the 52 where at least one of them saw the axis addressed.

**Two human coders.** A second person coded the same sample blind. The three pairs are compared on
the 215 responses labelled by both people, with the original labels (the adjudications only
touched the expert's sheet).

| Pair | Agreement [95 % CI] | κ [95 % CI] |
|---|---|---|
| Expert – second coder | 69.8 % [63.7; 76.3] | 0.68 [0.61; 0.74] |
| Model, uncalibrated – expert | 80.0 % [74.4; 85.1] | 0.79 [0.73; 0.84] |
| Model, uncalibrated – second coder | 69.3 % [63.3; 75.3] | 0.67 [0.61; 0.74] |
| Model, calibrated – expert | 81.9 % [76.3; 87.0] | 0.81 [0.75; 0.86] |
| Model, calibrated – second coder | 72.1 % [66.0; 78.1] | 0.70 [0.64; 0.77] |

The second coder agreed with the model about as often as with the expert: the paired difference was
−0.5 points [−5.6; +4.7] without calibration and +2.3 [−2.3; +7.0] with it. On the 150 responses
where the two people agreed, the calibrated model gave the same label in 139 (92.7 %); on the 65
where they differed, it sided with the expert in 37, with the second coder in 16 and with neither
in 12. Of those 65, 29 have a yes/no stance from both people, and in 23 the stance is the same: they
differ in the qualifier ("Yes" against "Yes, only in basic sciences"). Stance agreement between the
two people was 91.9 % (74 responses).

The second coder wrote NA on the main axis of 39 responses, where the instructions asked for NONE or
for off-topic; one further cell was unreadable. The 29 responses left without any label from them are
excluded. Reading those blanks as "no option fits" (244 responses) gives 62.3 % between the two people,
80.3 % between the calibrated model and the expert, and 67.2 % between it and the second coder, so
the order of the three pairs does not depend on that choice.

Of the 52 disagreements, 24 were another option of the same question, 8 another band, 10
numeric responses the model left unclassified and the expert placed in a band, 9 involved a
response that addressed only a secondary axis, and 1 a judgment of off-topic. Forty-two of the
52 (81%) were identical in all four runs. The model's errors were therefore mostly systematic:
repeating the run does not reveal them. In numeric questions the period was again the main
source (*"4 hours 3 days a week"* read as four hours a week).

**Signals against expert error** (Figure Y). Single-run signals ranked errors above chance, but
none was strong. The combined score, fitted to instability and never to error, reached AUC 0.62
(0.53–0.71) and found 33% of errors after reviewing 20% of responses. Code rules reached 0.62
(0.54–0.69; 35%) and atomic features 0.57 (0.52–0.63; 33%). Embeddings, on categorical
questions only, were the highest (0.67, 0.55–0.78; 38%), with a wide interval. Run-to-run
instability, which needs four runs, did no better (0.58, 0.53–0.63). Unstable responses were
usually wrong (9 of 12, against 18.7% of stable ones), but they held only 9 of the 52 errors.
Token probabilities pointed the wrong way (0.31, 0.23–0.39): the model was, if anything, more
confident on labels the expert rejected. Length was uninformative (0.43, 0.34–0.52).

The alarms that explain themselves were precise but sparse. An empty verified quotation flagged
12 responses, 6 of them errors; a contradiction of atomic features, 19 (10 errors); a number
with no band, 9 (7 errors). Together they flagged 31 responses (12.8%), and 15 of them were
errors: about half of what they flag is wrong, more than twice the base rate (21.5%). Still, they
found only 29% of the errors.

**Calibration** (Table Z). On the test rounds the calibrated prompt agreed with the expert in
82.9% of 146 responses, against 78.8% without calibration: +4.1 points (95% CI 0.0 to +8.2;
8 responses corrected, 2 broken; McNemar p = 0.11). With the configuration as frozen, before the
corrected example, it was 82.2%: +3.4 points (−0.7 to +8.2; p = 0.23). Without the five near-duplicates the figures
were 82.5% and 78.3%. The gain came from numeric questions (74.5% → 80.9%; n = 47) more than
from categorical ones (80.8% → 83.8%; n = 99), and from round 2 (67.6% → 75.7%) rather than
round 3 (90.3% in both). Most of the numeric gain is the weekly-total rule (*"two days a week of
4 hours"* is now 8 hours a week). In development, where each example set lacked the response
being classified, agreement did not change (78.1% in both), so the test gain is not an artefact
of tuning on the development set. Agreement grew with the number of examples per question:
77–79% with none, 79.5% with one, 80.1% with two and 80–82% with three (single runs, before
the adjudication).

Applied to all 775 responses, the calibrated prompt kept the vote as stable as before (96.4%
of responses with the same label in all three runs, 95.9% without calibration; none without a
majority) and changed the conclusion of 5 of 32 questions; 15 questions reached consensus
instead of 14. Over the full expert sample it
agreed in 81.0% (κ 0.80, 0.75–0.85; categorical 82.7%, numeric 78.3%), and 40 of its 46
disagreements were again identical in every run. Calibration also carries the coder's own
readings. One development example was a *"Yes, participation must be part of the evaluation.
However, it cannot be so subjective…"* that the expert coded as the *No, subjective posture*
option. The calibrated model began to code similar conditional yeses the same way, and one
question went from a tie to 62% against.

---

## Discussion points

- Agreement with the expert above the agreement between two people does not mean the model codes
  better than a person. The model receives the expert's taxonomy and, once calibrated, her worked
  examples, so it follows her reading. The fairer test is the second coder, whose labels it never
  saw: they agree with the model as often as with the expert.
- Repetition buys reproducibility, not accuracy. Voting over runs makes the reported labels,
  and therefore the consensus, stable from one execution to the next, and no single-run signal
  predicts instability well enough to replace it. Against the expert, however, the vote was no
  more accurate than any single run, and 81% of its errors were identical in every run.
- Human review therefore needs two parts: the alarms, which are precise (about half of what
  they flag is wrong), and a random audit sample, because most errors are systematic and raise
  no alarm. The audit sample is also what measures accuracy at all.
- The model's confidence is not a usable alarm for a reasoning model at temperature 0. It did
  not predict instability, and it ran against error.
- The cheapest signals were among the most useful: two code rules derived from the structure
  of the taxonomy. Most residual instability, and most numeric error, came from the instrument
  (ambiguous periods in numeric answers, nested options), not from the model's reading of the
  text. A Delphi that asks for a number should ask for its unit and period.
- Agreement on the stance (93.8%) was much higher than on the full label (82.0% on categorical
  questions). For yes/no questions, consensus measured by stance is the more robust estimate.
- Embeddings measure topic, not stance; they cannot separate *yes* and *no* about the same
  subject. They were weak on instability and, with a wide interval, the best single ranking
  of categorical errors.
- Three expert-coded responses per question, put into the prompt as examples, raised agreement
  by about four points at no cost in stability. The gain is modest and its interval reaches
  zero with 146 test responses. Calibration aligns the model with this coder, including the
  readings another coder might dispute; it does not make the model more correct in any wider
  sense. The examples should be chosen and checked by a second person.
- Part of what looked like model error was the instrument again: a question that asked for
  hours per week while its bands, and most answers, were per day. The expert herself read two
  daily answers against the weekly wording.
- Auditability rests on three verifiable elements, not on the model's reasoning: each label with
  a quotation checked by code, a measured rule that decides what is reviewed, and a person who
  reviews those cases.

---

**Figure X.** Signals for selecting responses for human review. (A) AUC of each single-run
signal for predicting run-to-run instability, with 95% bootstrap confidence intervals; the
dashed line marks chance. (B) Effort–detection curves for the three best signals: share of
unstable responses found as a function of the share reviewed, most suspicious first; dots mark
20% reviewed. n = 775 responses, 38 unstable across four runs. *Embeddings: categorical
questions only (n = 437).

![Figure X](fig_senales.png)

**Figure Y.** The same signals against disagreement with the expert. (A) AUC for predicting
that the voted label differs from the expert's, with 95% bootstrap confidence intervals; the
combination keeps the weights fitted to instability. (B) Effort–detection curves: share of
errors found as a function of the share reviewed. n = 242 responses coded by the expert, 52
errors (uncalibrated prompt). *Embeddings: categorical questions only (n = 134). †Run-to-run instability needs four
runs; shown for reference.

![Figure Y](fig_validacion.png)

**Table Z.** Agreement with the expert before and after calibration (majority vote of three
runs). Development: round 1, the expert's examples, each response classified without its own
example. Test: rounds 2 and 3. The calibrated row is the
production run, after correcting one example (82.2% before). Difference: paired bootstrap 95% CI.

| Prompt | Development (n = 96) | Test (n = 146) | Test, numeric (n = 47) | Test, categorical (n = 99) | Difference in test | McNemar p |
|---|---|---|---|---|---|---|
| Uncalibrated | 78.1% | 78.8% | 74.5% | 80.8% | — | — |
| Calibrated (3 examples + weekly-total rule) | 78.1% | 82.9% | 80.9% | 83.8% | +4.1 (0.0 to +8.2) | 0.11 |
