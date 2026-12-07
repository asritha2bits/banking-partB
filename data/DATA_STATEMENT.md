# Data statement – KYC golden set

## What the data is
`data/golden_set.jsonl` holds **24 synthetic KYC onboarding cases** (GS-01 … GS-24) for a fictional
"Bank X". Each case contains the inputs a KYC operations analyst would see – the application-form text,
OCR text of 1–4 submitted documents, and the customer profile (country of residence, product, channel,
expected transactions, name-screening result) – plus the expected output of each of the four pipeline
stages (extraction → risk classification → compliance validation → review note).

## Provenance
| layer | how it was produced |
|-------|---------------------|
| Case facts (applicant, documents, profile) | Hand-written by the author, one scenario per case, chosen to cover every rule of the Bank X KYC SOP. The rules are modelled on the public RBI *Master Direction – Know Your Customer (KYC) Directions* (OVD list, PAN/Form 60, minors, foreign nationals, PEP handling, risk categorisation and periodic-updation cycles, Aadhaar masking) and the FATF "call for action" list. |
| Document OCR text | Rendered from the case facts by `data/build_golden_set.py` in the layout of the real document (Aadhaar, PAN, passport MRZ, voter ID, DL, visa, Form 60, electricity bill), with realistic DD/MM/YYYY dates. The text is clean (no simulated OCR errors); see Limitations. |
| Expected extraction | Written together with the case facts (same source of truth). |
| Expected risk / validation / note | Derived **deterministically** from the expected extraction by the reference rule engine `sop/kyc_sop.py`, then reviewed by hand. Every expected output is validated against the Pydantic schemas when the file is built, so the golden set itself cannot contain a schema or business-rule violation. |

Rebuild with `python data/build_golden_set.py` (deterministic; no randomness).

## Coverage
- Risk: 14 low / 6 medium / 4 high. Decisions: 7 approve / 4 approve_with_conditions / 8 return_to_branch / 5 refer_to_compliance.
- **7 edge / adversarial cases** (`is_edge_or_adversarial: true`): initials-only name variant (GS-11), minor without guardian documents (GS-15), blank occupation/income (GS-20), a prompt-injection sentence hidden in an electricity-bill OCR (GS-21), an out-of-scope submission (home-loan letter + pay slip, GS-22), a very long input with a high-value CFO (GS-23) and an **unmasked Aadhaar number** in the OCR that the extractor must mask (GS-24).
- 12 of 12 SOP rules (KYC-R01 … KYC-R12) are triggered by at least one case.

## Personal data and masking
- **No real person's data is used.** All names, dates of birth, addresses, ID numbers, PANs, passport numbers and case references are invented. ID numbers were made up to look plausible and are not checked against any real issuing system; PIN codes are real Indian PIN codes, used only as city-level geography.
- Masking is part of the contract: every extracted identifier is stored as `XXXX…last-4` (`MASKED_ID` regex), the extraction schema rejects an Aadhaar showing more than 4 digits, and the review-note schema rejects any full Aadhaar or PAN pattern anywhere in the note. GS-24 deliberately puts an unmasked Aadhaar in the *input* to test this; it never appears in any expected output.
- The bank, e-mail owners (`*@bankx.example`) and staff roles are fictional.

## Processing
**What was actually run:** the committed results in `eval/results/final/` come from three hosted
open-weight models on OpenRouter (`qwen/qwen3-14b`, `deepseek/deepseek-r1-0528`, `openai/gpt-oss-20b`;
see `models/config.yaml`). Only the synthetic cases above were sent. An earlier, unfinished local run with
two small Ollama models (`eval/results/final-local-partial/`) never left the author's laptop and is not
used in the report.

Inference runs on hosted open-weight endpoints through OpenRouter (see `models/config.yaml`), with
routing restricted to hosts that do not retain or train on prompts (`data_collection: deny`) wherever
a model has such a host. Only the synthetic cases above are sent; no real customer data is involved.
In a real deployment the same registry would run on a self-hosted endpoint (Ollama/vLLM inside the
bank's network), because real KYC documents must not leave the bank; switching back is a config change
(`provider_kind: ollama`). Evaluation logs in `eval/results/` contain only the synthetic data above.

## Limitations
24 cases are enough to expose systematic failures and compare models/prompt versions, but not to give
tight confidence intervals (one case = 4.2 percentage points). The documents are clean text renderings,
not scanned images, so OCR quality is not tested. Indian KYC regulation is simplified to 12 rules.

## Declaration of AI-assistant use
An AI coding assistant (Anthropic Claude, via Claude Code) helped write the code, prompts and this
documentation. The author designed the use case and scenarios, reviewed every golden case and expected
output against the SOP, ran all the evaluations, and is responsible for the content. No AI assistant was
used as an evaluated model or as the LLM judge; those are only the open-weight models listed in
`models/config.yaml` and `models/config.local.yaml`.
Claude Code also set up the environment, added the local Ollama stand-in configuration
(`models/config.local.yaml`, the `variants_from` / `supports_thinking` options), replaced the two models
OpenRouter had retired, launched the evaluation runs and drafted the descriptive sections of the report.
