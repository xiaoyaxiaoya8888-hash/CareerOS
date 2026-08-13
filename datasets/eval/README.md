# Agent Evaluation Datasets

Golden-set evaluation for the CareerOS agent loop (docs/adr/0004, docs/adr/0006).
The datasets are **synthetic by construction** — fictional candidate, fictional
companies, fictional postings — and **fully reproducible**: every file in here
can be regenerated with one command, and CI re-runs the whole evaluation on
every push (`.github/workflows/ci.yml`).

## Reproducibility contract

```bash
python datasets/eval/build_datasets.py   # rebuild every golden/system file
python -m careeros eval all --datasets datasets   # run all four suites
```

`build_datasets.py` is deterministic: golden sets are **copies of the authored
demo artifacts** under `demo/workspace/` (which `demo/build_demo.py` generates
from scratch), and the system sets apply **documented, controlled
imperfections** — the same class of mistakes a real agent run makes. Nothing
is hand-tuned to flatter a number; the builder docstring lists every deviation.

## How each golden set is constructed

| Suite | Golden source | Planted deviations in the system set |
|---|---|---|
| `jd_parse` | the 4 demo JD analyses (`demo/workspace/artifacts/jd_analyses/`) | 02 misses the 硕士优先 requirement; 03 drops `MCU` from tech_stack and `量产` from keywords |
| `matching` | the 4 demo Match Reports (engine-stamped scores) | 04 over-credits one verdict (`partial` → `met`); score/tier restamped by the engine so the file stays internally consistent, as a production run would leave it |
| `fact_consistency` | the demo Evidence Bank + Candidate Profile + a `labels.json` (expected violation codes per file) | the clean demo positioning (must pass) + 3 planted files, one per violation code: metric inflation → `unverified_metric`, fabricated entity → `unverified_entity`, nonexistent evidence id → `unknown_evidence` |
| `form_filling` | a 12-field fictional application answer set (name, contact, school, dates, authorization, salary, self-ID) | `graduation_date` and `salary_expectation` written wrong |

## What each suite measures

- **jd_parse** — per-field precision/recall/F1 (requirements, responsibilities,
  tech_stack, keywords, plus exact fields) and an overall F1: did the agent
  extract the JD completely and without invention?
- **matching** — verdict accuracy (each requirement judged as the golden
  does), tier accuracy, and score MAE: is the agent's fit judgment both
  correct and consistent with the public score formula?
- **fact_consistency** — precision/recall/F1 of Fact Lock violation detection:
  does the deterministic Fact Lock catch every planted fabrication without
  false-positiving the clean positioning? `labels.json` maps each system file
  to the violation codes it must produce.
- **form_filling** — per-field accuracy of filled application forms: did the
  agent transcribe profile facts correctly, including dates and compensation?

## Interpreting the numbers

The numbers this repo quotes (in the root README) are the outputs of these
scripts on these synthetic sets — **not benchmark claims about real-world job
data**. There is no real candidate and no real posting anywhere in here. If
you change the datasets, the numbers change with them; CI keeps the quoted
numbers honest by re-running everything.

## Extending

To add a case: extend `demo/workspace/` with a new lead (or adjust
`demo/build_demo.py`), add the deviation to `build_datasets.py`, and re-run
the two commands above. For fact_consistency, plant the violating file under
`datasets/eval/planted/fact_consistency/` and register its expected code in
the builder's label map.
