# datos/

Inputs of the pipeline. **They are not distributed**: they hold the panel's raw answers and the
coders' labels, and the study is not yet published (see `.gitignore`).

| File | What it is |
|---|---|
| `dataset_prueba.xlsx` | The 786 answers of the medical-curriculum Delphi (4 panels × 3 rounds) plus the facilitators' syntheses |
| `validation_emily_done.xlsx` | The first 44 answers labelled blind by the expert (earlier taxonomy); used by `pipeline/score_validation.py` |
| `validacion_v4_A.xlsx`, `validacion_v4_B.xlsx` | The 244-answer validation sample for the current taxonomy, one sheet per coder |

Without these files the pipeline stops at `pipeline/preprocess.py` with `FileNotFoundError`; the
tests do not need them. Another location can be given with `DELPHI_DATOS`.
