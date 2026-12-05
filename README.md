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

To run locally instead, install Ollama, `ollama pull qwen3:8b deepseek-r1:14b gpt-oss:20b`, and in
`models/config.yaml` set `provider_kind: ollama` and `base_url: http://localhost:11434`. Any other
OpenAI-compatible server (vLLM, LM Studio) works by setting `LLM_BASE_URL`.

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
Every run is also appended to `eval/results/summary.csv`.

Settings: temperature 0.0, top_p 1.0, seed 42 (per-prompt `default_params`, overridden by `model_variants`).
Hosted inference is not bit-for-bit deterministic even at temperature 0, so re-runs can differ by a case
or two; the per-case logs of the reported run are committed. Each call logs its billed cost and serving
host (`cost_usd`, `served_by`).

Single pieces:

```bash
python evaluate.py --model qwen3-8b --prompt kyc_risk_classifier --prompt-version 1.1.0
python evaluate.py --model all --prompt all                      # every stage, every model, latest versions
python pipeline.py --stage-models extractor=gpt-oss-20b,risk=qwen3-8b,validator=gpt-oss-20b,note=qwen3-8b
python eval/report_tables.py --run eval/results/final
```

## LLM judge calibration (constraint 16)

The judge (`gpt-oss-20b`, set in `models/config.yaml`) scores review notes on faithfulness,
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
