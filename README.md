# Bank X KYC – Versioned Prompt Registry with Schema-Validated Evaluation (PCAM ZG516, Assignment 2 Part B)

A four-prompt KYC onboarding pipeline for a fictional bank: **document extractor → risk classifier →
compliance validator → review-note writer**. Prompts live in a versioned file-based registry, every input
and output is a Pydantic v2 model with business-rule validators, and a 24-case synthetic golden set is
evaluated on three open-weight model families (Qwen, DeepSeek, gpt-oss-20b).

## Repository layout

```
registry/prompts/<id>/<semver>.yaml   prompt specs (metadata, template parts, few-shots, model variants, changelog)
registry/prompts/_shared/*.j2         shared Jinja2 partials (bank policy, injection guard, output contract)
registry/registry.py                  load / list / get / render API + `lint`
schemas/*.py                          Pydantic v2 input/output models and business-rule validators
sop/kyc_sop.py                        reference rule engine (KYC-R01..R12) used to derive expected outputs
data/build_golden_set.py              builds data/golden_set.jsonl (deterministic)
data/DATA_STATEMENT.md                provenance, masking, data handling, AI-assistant declaration
models/config.yaml                    provider, model ids, quantisation, prices, judge model
models/config.local.yaml              optional local Ollama stand-ins for a laptop without an API key
models/check_endpoints.py             records the hosts/quantisation/prices OpenRouter offers per model
eval/evaluate.py (+ ./evaluate.py)    per-stage evaluation (teacher-forced), per-case JSONL logs
eval/metrics.py                       validity, F1 / macro-F1, rubric, latency, token metrics
eval/judge.py                         LLM-as-judge for review notes + human calibration
eval/report_tables.py                 comparison / version-diff / category / edge-case / failure tables
pipeline.py                           untethered end-to-end run, optionally a different model per stage
run_all.py                            one command for everything above
token_count.py                        prompt token counts with the target models' tokenizers
tests/test_offline.py                 offline checks (no model calls)
```

## Setup

Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                    # then put your OpenRouter key in .env
```

Models are called through OpenRouter's OpenAI-compatible API (hosted open-weight endpoints, allowed by
constraint 15). `.env` is git-ignored; the key is read from `OPENROUTER_API_KEY`.

**Models evaluated** (`models/config.yaml`): `qwen3-14b` (qwen/qwen3-14b), `deepseek-r1`
(deepseek/deepseek-r1-0528) and `gpt-oss-20b` (openai/gpt-oss-20b) – one per allowed family. The plan was
qwen3-8b and DeepSeek-R1-Distill-Qwen-14B, but on 2026-12-06 OpenRouter returned HTTP 404 for both
(Qwen3-8B deprecated 2026-10-09; no host serving the R1 distill), so they were replaced by the nearest
open-weight models still served. Their old prompt variants are kept in the registry. The committed
results in `eval/results/final/` come from these three hosted models; the committed run cost USD 0.78.

```bash
python run_all.py --run-id final            # everything; add --resume to continue an interrupted run
```

To run locally instead, install Ollama, `ollama pull qwen3:14b deepseek-r1:671b gpt-oss:20b` (needs a large GPU server), and in
`models/config.yaml` set `provider_kind: ollama` and `base_url: http://localhost:11434`. Any other
OpenAI-compatible server (vLLM, LM Studio) works by setting `LLM_BASE_URL`.

### Local stand-in run (no API key, small laptop) – not the reported results

No OpenRouter key was available, and the laptop the evaluation ran on (Intel i3-1115G4, 3.8 GB RAM,
no discrete GPU) cannot hold the evaluated models. Before a key was available, a partial run was made
with two small models already installed in Ollama, listed in `models/config.local.yaml`; it is kept,
unfinished, in `eval/results/final-local-partial/` and is **not** used in the report:

| logical name | Ollama tag | params | prompt variant used |
|---|---|---|---|
| `qwen2.5-3b` | `qwen2.5:3b` | 3.1B | the `qwen3-8b` variant (`variants_from`) |
| `qwen2.5-1.5b` | `qwen2.5:1.5b` | 1.5B | the `qwen3-8b` variant (`variants_from`) |

These are **stand-ins, not the assignment's model set**: the numbers describe these two models only.
The prompts are unchanged; `variants_from` makes a stand-in reuse another model's prompt variant, and
`supports_thinking: false` stops the `think` setting being sent to a model without a thinking mode.

```powershell
$env:MODELS_CONFIG = "models/config.local.yaml"           # bash: export MODELS_CONFIG=models/config.local.yaml
python run_all.py --limit 1 --skip-endpoints --run-id smoke-local   # all steps, 1 case each
python run_all.py --skip-endpoints --run-id final                   # full run: ~15-20 h on that laptop
python run_all.py --skip-endpoints --run-id final --resume          # continue after an interruption
```

`--resume` keeps the cases already finished in the run folder and runs only the missing ones and any
that failed on a transport error (timeout, dropped connection). The local client also retries such
errors twice before recording a case as failed. The pipeline, judge and table steps are re-run in full.

`--skip-endpoints` skips the OpenRouter host check, which does not apply locally. Billed cost is
`null` for local calls. Unset `MODELS_CONFIG` to return to the OpenRouter models in `models/config.yaml`.

## Checks that need no model

```bash
python data/build_golden_set.py          # regenerates data/golden_set.jsonl, validating every expected output
python -m registry.registry lint         # every few-shot example validates against its own schemas
python token_count.py                    # per-prompt tokens; requirement: each >= 500, total >= 4,000
pytest -q                                # golden set shape, registry, scoring path with gold answers
```

## Reproduce the evaluation – one command

```bash
python run_all.py --run-id final
```

This writes everything to `eval/results/final/`:

| step | what | output |
|---|---|---|
| 1 | hosts, quantisation and prices OpenRouter offers per model | `eval/results/endpoints.json` |
| 2 | 4 prompts (latest) x 3 models x 24 cases | `<stage>@<ver>__<model>.jsonl`, `summary.json` |
| 3 | `kyc_risk_classifier` v1.0.0 x 3 models (version comparison) | as above |
| 4 | untethered end-to-end pipeline per model | `pipeline__<model>.jsonl`, `pipeline_summary.json` |
| 5 | LLM judge on review notes (only after calibration passed) | `judge__*.jsonl`, `judge_summary.json` |
| 6 | analysis tables | `tables/*.md`, `tables/*.csv` |

Smoke test first: `python run_all.py --limit 2` (2 cases per prompt x model).
Each run folder holds `summary.csv` (per prompt × model) and, after the pipeline step,
`pipeline_summary.csv`. Every run is also appended to `eval/results/summary.csv`, a local history that
includes smoke tests and is not committed.

Settings: temperature 0.0, top_p 1.0, seed 42 (per-prompt `default_params`, overridden by `model_variants`).
Hosted inference is not bit-for-bit deterministic even at temperature 0, so re-runs can differ by a case
or two; the per-case logs of the reported run are committed. Each call logs its billed cost and serving
host (`cost_usd`, `served_by`).

Single pieces:

```bash
python evaluate.py --model qwen3-14b --prompt kyc_risk_classifier --prompt-version 1.1.0
python evaluate.py --model all --prompt all                      # every stage, every model, latest versions
python pipeline.py --stage-models extractor=gpt-oss-20b,risk=qwen3-14b,validator=gpt-oss-20b,note=qwen3-14b
python eval/report_tables.py --run eval/results/final
```

## LLM judge calibration (constraint 16)

The judge (`gpt-oss-20b` in `models/config.yaml`; `qwen2.5-3b` in the local stand-in run, set in
`models/config.local.yaml` – keep `MODELS_CONFIG` set for the judge commands too) scores review notes on faithfulness,
actionability, customer clarity and overall quality (1-5). Before its scores are used:

```bash
python eval/judge.py sample --run eval/results/final --n 8   # writes eval/judge_calibration.jsonl
# score every note yourself in eval/judge_calibration.jsonl (human_scores 1-5) BEFORE seeing judge output
python eval/judge.py calibrate                                # agreement, MAE, Spearman; gate: within-1 >= 0.80, MAE <= 0.75
python eval/judge.py score --run eval/results/final           # if the gate passed
python eval/report_tables.py --run eval/results/final         # adds the judge column
```

## Troubleshooting

- `No endpoints found matching your data policy`: no host for that model accepts `data_collection: deny`.
  Remove that line from `routing` for the model in `models/config.yaml` and note it in the report.
- `token_count.py` offline: tokenizers download from Hugging Face and OpenAI on first use. Without
  internet, put tokenizer JSON files in a folder and set `TOKENIZER_DIR` (see `token_count.py`).
- `python -m registry.registry lint` prints a harmless `RuntimeWarning` about `sys.modules`.
