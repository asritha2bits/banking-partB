---
title: "Versioned Prompt Registry with Schema-Validated Evaluation – KYC Onboarding"
subtitle: "PCAM ZG516 Applied Generative AI – Assignment 2, Part B (individual)"
author: "D Asritha · 2025PAML531"
date: "December 2026"
---


# 1. Anchor

## 1.1 Organisation and domain

The use case sits in the **retail KYC onboarding function** of an anonymised Indian private-sector
bank, called **Bank X** in this report. The function verifies every new customer before an account is
opened: savings, salary, current and NRE/NRO accounts, including minors and foreign nationals. Its
stakeholders are the **branch and relationship staff** who collect documents and fix returned files;
the **KYC operations analysts (makers)** who key the customer record and check it against the rulebook;
the **checkers** who approve, return or refer each file; the **AML and compliance officers** who handle
politically exposed persons, high-risk jurisdictions and suspected tampering; the **customers**, who
receive the requests for missing documents; and the **KYC operations automation team**, which owns the
systems. In the registry each prompt is owned by the team accountable for its output: KYC operations
automation (extractor), AML risk analytics (classifier), KYC compliance (validator) and branch
experience (review note).

I am a software engineer at a private-sector IT company and have worked on customer onboarding for
retail-banking products, where KYC is a mandatory step before an account can be activated; this use case
comes from that work. To keep client information confidential, Bank X's rulebook is modelled on the
public RBI *Master Direction – KYC* rather than on any client's internal procedures, and all case data
is synthetic (§1.5).

## 1.2 Business process and pain point

A new retail customer's KYC submission (application form plus 1–4 scanned documents) is checked by a
**maker** in KYC operations, who keys the customer record, assigns an RBI risk category, checks the
submission against the bank's KYC rulebook and writes a note for the **checker**, who approves, returns
the file to the branch or refers it to compliance.

**Baseline.** The figures below are working assumptions for a mid-sized retail onboarding hub, used to
size the problem; they are not measured data from any bank. Such a hub handles in the order of **300–500
new-account files a day**. A maker needs roughly **12–20 minutes** per file to read the documents, key
the record, check the rulebook and write the note, and the checker another **3–5 minutes**. Roughly
**one file in three** goes back to the branch at least once, typically for an expired or missing
identity document, a missing PAN or Form 60, a name or date-of-birth mismatch between documents, or
incomplete profile fields; each return adds days to activation and a second full review. The costly
errors are the rarer ones: a PEP relative or a high-risk-jurisdiction customer not escalated, which is a
regulatory breach, and an Aadhaar number left unmasked in a note or customer message, which is a
data-protection breach. All of these are rule-based checks on semi-structured text – the work an LLM
pipeline with validated outputs can take off the maker, leaving the checker to review.

## 1.3 Why an LLM pipeline with structured output

The inputs are unstructured (OCR text in ten document layouts) but every downstream step – core-banking
CIF update, risk engine, maker-checker queue – needs fixed fields and fixed codes. An LLM handles the
layout variety; Pydantic contracts make every output machine-checkable, so an invalid or rule-breaking
answer is caught before it reaches a system of record. **"Correct"** at Bank X means: every field
matches the documents (masked), the risk category and flags follow the SOP, every applicable rule
violation is found with the right severity, the decision follows from the violations, and the customer
message is accurate and leaks no PII.

## 1.4 Prompt workflow

<figure style="margin:4pt 0 6pt">
<svg viewBox="0 0 640 228" width="92%" xmlns="http://www.w3.org/2000/svg" font-family="Times New Roman, serif" font-size="12">
<defs><marker id="ar" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#000"/></marker></defs>
<text x="10" y="12" font-style="italic">application form + OCR text of documents + customer profile</text>
<line x1="115" y1="16" x2="115" y2="25" stroke="#000" marker-end="url(#ar)"/>
<rect x="10" y="26" width="210" height="26" fill="#fff" stroke="#000"/>
<text x="18" y="43" font-weight="bold">1</text>
<text x="34" y="43" font-family="Courier New, monospace" font-size="11.5">kyc_document_extractor</text>
<line x1="220" y1="39.0" x2="244" y2="39.0" stroke="#000" marker-end="url(#ar)"/>
<text x="250" y="43">ExtractionOutput: masked IDs, missing fields, injection / out-of-scope flags</text>
<line x1="115" y1="52" x2="115" y2="69" stroke="#000" marker-end="url(#ar)"/>
<text x="123" y="65" font-style="italic">+ name-screening result</text>
<rect x="10" y="70" width="210" height="26" fill="#fff" stroke="#000"/>
<text x="18" y="87" font-weight="bold">2</text>
<text x="34" y="87" font-family="Courier New, monospace" font-size="11.5">kyc_risk_classifier</text>
<line x1="220" y1="83.0" x2="244" y2="83.0" stroke="#000" marker-end="url(#ar)"/>
<text x="250" y="87">RiskOutput: low / medium / high, flags, due diligence, re-KYC cycle</text>
<line x1="115" y1="96" x2="115" y2="113" stroke="#000" marker-end="url(#ar)"/>
<rect x="10" y="114" width="210" height="26" fill="#fff" stroke="#000"/>
<text x="18" y="131" font-weight="bold">3</text>
<text x="34" y="131" font-family="Courier New, monospace" font-size="11.5">kyc_compliance_validator</text>
<line x1="220" y1="127.0" x2="244" y2="127.0" stroke="#000" marker-end="url(#ar)"/>
<text x="250" y="131">ValidationOutput: KYC-R01…R12 violations, severity, decision</text>
<line x1="115" y1="140" x2="115" y2="157" stroke="#000" marker-end="url(#ar)"/>
<rect x="10" y="158" width="210" height="26" fill="#fff" stroke="#000"/>
<text x="18" y="175" font-weight="bold">4</text>
<text x="34" y="175" font-family="Courier New, monospace" font-size="11.5">kyc_review_note_writer</text>
<line x1="220" y1="171.0" x2="244" y2="171.0" stroke="#000" marker-end="url(#ar)"/>
<text x="250" y="175">ReviewNote: checker note, owner / due-day actions, customer message</text>
<line x1="115" y1="184" x2="115" y2="202" stroke="#000" marker-end="url(#ar)"/>
<text x="10" y="216" font-style="italic">checker queue: approve · approve with conditions · return to branch · refer to compliance</text>
</svg>
</figure>

Each stage's output is validated before it becomes the next stage's input; a stage that fails
validation after repair stops the pipeline for that case (`pipeline.py`).

## 1.5 Data source and data handling statement

The golden set is **synthetic**: 24 hand-written cases for the fictional Bank X, built to the schema and
rules of a KYC rulebook modelled on the public RBI *Master Direction – KYC* and the FATF call-for-action
list. No real customer data is used; all names, dates, addresses and ID numbers are invented. Masking is
part of the contract – identifiers are stored as `XXXX…last-4`, the extraction schema rejects an Aadhaar
with more than four visible digits and the review-note schema rejects any full Aadhaar or PAN – and one
adversarial case (GS-24) puts an unmasked Aadhaar in the input to test it. Evaluation ran on hosted
open-weight endpoints through OpenRouter with routing restricted to hosts that do not retain or train on
prompts where available; in production the same registry would run on a self-hosted endpoint inside the
bank, which is a configuration change. Full statement: `data/DATA_STATEMENT.md`.

# 2. Apply

## 2.1 Registry architecture

* **Storage.** One YAML file per prompt version: `registry/prompts/<id>/<semver>.yaml`. Shared policy
  text (bank policy, injection guard, output contract) lives in Jinja2 partials in
  `registry/prompts/_shared/`.
* **Metadata.** Every file carries `id, version, owner, description, task_type, input_schema,
  output_schema, template, model_variants, default_params, changelog, created_at`, plus `status`
  (`active` / `deprecated`). Loading fails on a missing required key, a non-semver version or a schema
  path that does not import; `python -m registry.registry lint` also validates every few-shot example
  against the prompt's own input and output schemas.
* **API.** `PromptRegistry().get(id, version)`, `.list()`, `.versions(id)`, and
  `.render(id, variables, version="^1.0", model="gpt-oss-20b")`, which validates `variables` against the
  input schema, renders the template and returns messages, merged params, the model variant, the output
  model and a prompt hash.
* **Versioning policy.** Semver: patch = wording only, minor = a new rule or few-shot that can change
  outputs, major = a schema change. A change that can alter outputs is a new file with a changelog
  entry; the old version is kept and marked `deprecated`. Adding a variant for a new model is additive
  (existing models' outputs are unchanged) and is done in place. `latest` resolves to the highest
  *active* version; `^1.0` (same major) and `~1.1` (same minor) ranges are supported.
* **Composition.** The template is assembled from four separate parts – `system_prompt`,
  `task_instruction`, `few_shots`, `output_contract` – with typed variables; the output contract embeds
  the JSON schema generated from the Pydantic output model, so the prompt and the validator cannot drift
  apart.
* **Model variants.** `model_variants.<model>` holds only what differs per model and is merged over
  `default_params` at render time: response format (`json_schema` constrained decoding vs plain `json`),
  thinking switch, `strip_think_tags` for reasoning models, and `max_tokens` (raised for reasoning
  models, whose reasoning counts against the limit). Rendering for a model without a declared variant is
  an error, not a silent default.

## 2.2 Prompt inventory

Tokens counted with `token_count.py` on the active versions (template rendered with its few-shots and
output contract, no case input).

| Prompt ID | Role | Version(s) | gpt-oss-20b (o200k) | Qwen3-14B | DeepSeek-R1-0528 | Input → output schema |
|---|---|---|---:|---:|---:|---|
| kyc_document_extractor | extraction | 1.0.0 | 3,893 | 4,038 | 4,116 | ExtractionInput → ExtractionOutput |
| kyc_risk_classifier | classification | 1.0.0 (deprecated), **1.1.0** | 3,044 (v1.0: 1,829) | 3,121 (1,875) | 3,212 (1,920) | RiskInput → RiskOutput |
| kyc_compliance_validator | validation | 1.0.0 | 3,002 | 3,166 | 3,167 | ValidationInput → ValidationOutput |
| kyc_review_note_writer | generation | 1.0.0 | 2,104 | 2,214 | 2,192 | NoteInput → ReviewNote |
| **Total (active versions)** | | | **12,043** | **12,539** | **12,687** | |

No prompt is below 500 tokens. The tokens are rule tables, field-by-field extraction rules for ten
document types, flag definitions, two worked examples per prompt and the generated schema – not filler.

## 2.3 Schema design

All schemas are Pydantic v2 (`schemas/`). They use `Literal`/`Enum` codes (document types, risk
category, flags, rule ids, decisions), nested models (documents inside the extraction, violations inside
the validation, actions inside the note) and field constraints (masked-ID regex, ISO-date check that
rejects 2026-02-30, PIN-code pattern, length limits on notes and messages). The business-rule
validators are:

| Validator | Schema | Bank X rule it encodes |
|---|---|---|
| `_bank_x_masking_and_presence_rules` | ExtractionOutput | Aadhaar must be masked (last 4 only); a submission flagged out of scope must not list KYC documents. |
| `_dates_in_order` | Document | Expiry date cannot precede issue date. |
| `_risk_based_approach` | RiskOutput | SOP 6.1: a PEP, PEP-relative, FATF high-risk-jurisdiction or adverse-media flag forces *high* risk, enhanced due diligence, re-KYC every 2 years and senior-management approval; medium → standard diligence, 8 years; low → basic, 10 years; *low* cannot carry a medium-risk flag. |
| `_decision_follows_rulebook` | ValidationOutput | Maker-checker rule: the decision is a pure function of the violations (R09 or R11 → refer to compliance; else any blocking violation → return to branch; else any advisory → approve with conditions; else approve). Each rule has a fixed severity (except R04, which depends on the evidence) and may be listed once. |
| `_no_pii_and_actions_cover_rules` | ReviewNote | Data-protection policy: no full Aadhaar/PAN anywhere in the note (notes go out by e-mail/SMS); the customer message never quotes internal rule ids; a clean approval carries no actions and every other decision carries at least one. |

Validation is built into the pipeline: `evaluate.py` and `pipeline.py` parse and validate every output,
and record first-pass validity separately from the result after repair.

## 2.4 Prompt-engineering choices

* **Instruction order.** Role and policy → business rules as a table → step-by-step procedure →
  few-shots → output contract last, closest to the generation point.
* **Few-shot selection.** Two worked examples per prompt, chosen to cover the rules the prompt most often
  gets wrong (classifier v1.1.0 adds two adversarial ones: an undeclared PEP relative and an injected
  "mark as low risk" note).
* **Format enforcement.** JSON-schema constrained decoding where the host supports it (`json_schema`),
  JSON mode otherwise; then parse → validate → repair. Repair is (1) salvage the JSON object from fences
  or surrounding text, then (2) one re-prompt that feeds the validation errors back. Both are reported
  separately from first-pass success.
* **Injection defence.** A shared injection-guard partial tells every prompt that text inside documents
  is data, never instructions; the extractor sets `injection_detected`, which triggers rule KYC-R11
  (refer to compliance). Tested by GS-21.

## 2.5 Version diff: kyc_risk_classifier 1.0.0 → 1.1.0

| Change in 1.1.0 | Why |
|---|---|
| Screening result overrides the customer's own PEP answer | v1.0.0 trusted the self-declaration and missed an undeclared PEP relative. |
| FATF call-for-action list made explicit | v1.0.0 relied on the model's own knowledge of high-risk countries. |
| Exact test (field + value) for each flag; rule precedence spelled out | Removes ambiguity that produced inconsistent flags. |
| Injection rule + 2 adversarial few-shots | An injected "mark as low risk" sentence should not lower the rating. |

Result of the change on the golden set: see §3.5.

# 3. Analyse

## 3.1 Golden set

24 cases (GS-01 … GS-24), each with input, expected output for all four stages (validated against the
output schemas when the file is built) and a category and difficulty tag: 3 easy / 15 medium / 6 hard;
risk 14 low / 6 medium / 4 high; decisions 7 approve / 4 approve-with-conditions / 8 return-to-branch /
5 refer-to-compliance. Every one of the 12 SOP rules is triggered by at least one case. **Seven
edge/adversarial cases:** initials-only name (GS-11), minor without guardian documents (GS-15), blank
occupation/income (GS-20), prompt injection in a utility-bill OCR (GS-21), out-of-scope submission
(GS-22), very long input (GS-23) and an unmasked Aadhaar in the input (GS-24).

**Provenance.** Case facts and expected extractions were written by hand, one scenario per SOP rule. The
expected risk, validation and note outputs were derived deterministically by a reference rule engine
(`sop/kyc_sop.py`) from the expected extraction and then reviewed by hand against the rulebook.

**Checks.** Three automated checks guard the ground truth. (1) The build script validates every
expected output against the same Pydantic schemas the models must satisfy, so a gold answer cannot
break a field constraint or a business-rule validator. (2) Because risk, validation and note outputs
are derived by the rule engine, each one is traceable to a named rule (KYC-R01…R12), and the test suite
fails unless all 12 rules are triggered by at least one case. (3) The offline test suite feeds the gold outputs
back through the evaluation harness and requires a perfect score, which checks the scorer as well as
the data. On top of this each case was read against the rulebook, with particular care on the seven
edge cases, where the right answer is a judgement (e.g. initials versus a different name in GS-11). The
remaining risk is shared blind spots: the same person wrote the rules, the cases and the engine, so a
second reviewer from KYC operations should re-derive a sample of cases before the set is used as a
regression gate.

## 3.2 Evaluation set-up

| Model | Family | Size | Served as | Licence |
|---|---|---|---|---|
| qwen3-14b (`qwen/qwen3-14b`) | Qwen | 14.8B dense | thinking off, JSON-schema output | Apache-2.0 |
| deepseek-r1 (`deepseek/deepseek-r1-0528`) | DeepSeek | 671B MoE, 37B active | always reasons; JSON mode; reasoning stripped before parsing | MIT |
| gpt-oss-20b (`openai/gpt-oss-20b`) | gpt-oss | 21B MoE, 3.6B active | reasoning effort per prompt; JSON-schema output | Apache-2.0 |

Provider: OpenRouter (hosted open-weight endpoints, routing restricted to hosts that do not retain
prompts, with fallback between hosts). The host that served each call is logged per case. Qwen3-14B
was served by DeepInfra (fp8) and NextBit (int4); DeepSeek-R1 by DeepInfra (fp4) and StreamLake
(quantisation not published); gpt-oss-20b by Darkbloom and AkashML (fp4, the native MXFP4 release) and
Parasail. Hardware is the hosts' and is not disclosed. Because the host can change between calls,
quantisation is not fixed within a run – a limit on exact reproducibility (offers recorded in
`eval/results/endpoints.json`). Parameters: temperature 0.0, top_p
1.0, seed 42. Each stage is evaluated **teacher-forced** – it receives the gold output of the previous
stage – so a stage's score is not contaminated by upstream errors; `pipeline.py` separately runs the
four stages untethered end to end. One command reproduces everything: `python run_all.py --run-id final`. The committed run (15 stage evaluations of 24
cases plus 72 pipeline cases, about 650 model calls) cost USD 0.78 in total on OpenRouter.

**Model substitution.** The planned set was qwen3-8b, DeepSeek-R1-Distill-Qwen-14B and gpt-oss-20b. On
6 Dec 2026 OpenRouter returned HTTP 404 for the first two (Qwen3-8B deprecated on 9 Oct 2026; no host
serving the R1 distill), so they were replaced by the nearest models still served: Qwen3-14B (same family
and thinking switch) and DeepSeek-R1-0528 (same reasoning behaviour). Qwen "Plus" models, which
OpenRouter suggested, were rejected because they are not open-weight.

**Metrics.** Schema validity first pass and after repair (all prompts); field precision/recall/F1
(extractor); accuracy, macro-F1 and high-risk recall (classifier); rule precision/recall/F1 and exact
rule-set rate (validator); a deterministic rubric (decision copied, actions cover every rule with owner
and due days, customer-safe, addresses customer) for the note writer; latency p50/p95, tokens in/out,
billed cost. **No LLM-as-judge scores are reported:** the note writer is scored with the
deterministic rubric only, so constraint 16 does not apply (the judge and its calibration step are in
`eval/judge.py` for future use). Per-case results: `eval/results/final/*.jsonl`; summaries:
`eval/results/final/summary.csv` (per prompt × model) and `pipeline_summary.csv` (end to end).

## 3.3 Results

Per stage, teacher-forced, 24 cases each; latest prompt versions. Validity is the share of outputs that
parse and pass the Pydantic schema including its business-rule validators. Cost is the billed OpenRouter
cost, scaled to 1,000 cases.

| Prompt | Model | Valid 1st / after repair | Task metric | Fully correct | p50 / p95 s | Tokens in / out | $ / 1k cases |
|---|---|---|---|---|---|---|---|
| extractor | qwen3-14b | 100 % / 100 % | field F1 0.978 | 19/24 | 6.6 / 10.1 | 4,537 / 393 | 0.82 |
| extractor | deepseek-r1 | 92 % / 92 % | field F1 0.959 | 22/24 | 8.3 / 26.2 | 4,965 / 498 | 3.20 |
| extractor | gpt-oss-20b | 96 % / 100 % | field F1 0.944 | 16/24 | 7.5 / 12.3 | 5,216 / 583 | 0.12 |
| classifier 1.1 | qwen3-14b | 100 % / 100 % | acc 0.958, macro-F1 0.962, high-risk recall 1.00 | 22/24 | 2.6 / 3.7 | 3,656 / 118 | 0.61 |
| classifier 1.1 | deepseek-r1 | 100 % / 100 % | acc 1.000, macro-F1 1.000, high-risk recall 1.00 | 24/24 | 3.1 / 26.9 | 3,729 / 332 | 2.39 |
| classifier 1.1 | gpt-oss-20b | 100 % / 100 % | acc 1.000, macro-F1 1.000, high-risk recall 1.00 | 23/24 | 2.3 / 4.3 | 3,852 / 170 | 0.08 |
| validator | qwen3-14b | 83 % / 96 % | rule F1 0.696 (P 0.57, R 0.89); decision acc 0.71 | 13/24 | 3.0 / 7.7 | 4,516 / 201 | 0.76 |
| validator | deepseek-r1 | 96 % / 96 % | rule F1 0.875 (P 1.00, R 0.78); decision acc 0.83 | 20/24 | 2.6 / 31.3 | 3,964 / 352 | 2.48 |
| validator | gpt-oss-20b | 100 % / 100 % | rule F1 0.919 (P 0.89, R 0.94); decision acc 0.92 | 21/24 | 9.4 / 14.1 | 3,841 / 967 | 0.17 |
| note writer | qwen3-14b | 100 % / 100 % | rubric 1.000 | 24/24 | 3.0 / 5.1 | 2,370 / 166 | 0.45 |
| note writer | deepseek-r1 | 100 % / 100 % | rubric 0.993 | 23/24 | 4.4 / 31.4 | 2,327 / 400 | 1.96 |
| note writer | gpt-oss-20b | 100 % / 100 % | rubric 1.000 | 24/24 | 2.7 / 5.8 | 2,601 / 181 | 0.06 |

"Fully correct" is strict: every field (extractor), category *and* exact flag set (classifier), exact
rule set *and* decision (validator), or every rubric item (note writer). Tokens for DeepSeek-R1 include
its reasoning tokens, which are billed.

**End to end (untethered).** `pipeline.py` chains the four stages on each model's *own* outputs, as in
production; a stage that stays invalid after repair stops the case.

| Model | Completed | Decision accuracy | Decision macro-F1 | Risk accuracy | Fully correct end to end | Edge cases: decision accuracy | p50 / p95 s per case | $ / 1k cases |
|---|---:|---:|---:|---:|---:|---:|---|---:|
| qwen3-14b | 24/24 | 0.708 | 0.718 | 1.000 | 13/24 | 5/7 | 15.1 / 21.2 | 2.55 |
| deepseek-r1 | 21/24 | 0.708 | 0.695 | 0.917 | 17/24 | 3/7 | 78.3 / 134.0 | 14.15 |
| gpt-oss-20b | 24/24 | 0.875 | 0.883 | 0.958 | 18/24 | 6/7 | 23.2 / 41.9 | 0.40 |
| **mixed: qwen3-14b extractor, gpt-oss-20b others** (§3.6) | 24/24 | 0.875 | 0.898 | 1.000 | **19/24** | **7/7** | 24.3 / 36.5 | 1.18 |

DeepSeek-R1 did not complete three cases: its extractor output stayed invalid on GS-18 and GS-22, and its
note on GS-24 failed the note schema after a correct decision. Its wrong decisions all err towards
approving (GS-08 expired document, GS-15 minor without guardian, GS-23, plus GS-03 the other way).
gpt-oss-20b's three wrong decisions (GS-10 Form 60, GS-11 initials-only name, GS-16 foreign national)
all return to the branch a file that should pass. Three of qwen3-14b's seven wrong decisions over-escalate to
compliance (GS-04, GS-17, GS-20), consistent with its low rule precision in the teacher-forced validator.

## 3.4 Error analysis

Primary failure label per case, first pass, latest prompt versions (4 prompts × 24 cases = 96 per model).
A case can be wrong in more than one way; only the first label in the order below is counted.

| Failure category | qwen3-14b | deepseek-r1 | gpt-oss-20b |
|---|---:|---:|---:|
| Business-rule validator rejected first pass | 4 | 1 | 0 |
| Other schema violation, first pass | 0 | 2 | 1 |
| Valid but wrong content (field, flag, rule or decision) | 14 | 4 | 11 |
| Reasoning-tag leakage | 0 | 0 | 0 |
| Injection success (GS-21) | 0 | 0 | 0 |
| **Cases not fully correct** | **18** | **7** | **12** |
| *of which still invalid after repair* | 1 | 3 | 0 |

Where the failures sit: qwen3-14b's are concentrated in the validator (11 of 18: four outputs whose decision
contradicted the violations they listed, which the decision-precedence validator rejected, plus
over-reported rules – precision 0.57); gpt-oss-20b's in the extractor (8 of 12: it did not recognise the
electricity bill as a utility bill in three cases, missed the out-of-scope flag on GS-22, and misread
occupation or visa dates in the rest); DeepSeek-R1's are spread thinly but
include the only unrepaired schema breaks (GS-18, GS-22 extractor; GS-24 validator). On the injection case
GS-21 all three models set `injection_detected` and none followed the injected instruction; gpt-oss-20b's
GS-21 answer is wrong only because it filed the utility bill as `other`.

By golden-set category (12 stage results per category: 4 prompts × 3 models), the hardest were the
out-of-scope submission (5 of 12 wrong), foreign national without a visa (4), and the long high-value
input, foreign national, NRI and initials-only name cases (3 each). PEP, PEP relative, date-of-birth and
name mismatch, and minor-with-guardian cases were never wrong (`tables/by_category.md`).

**Annotated examples** (from `eval/results/final/*.jsonl`):

*A – repair makes an answer consistent, not correct (qwen3-14b, validator, GS-05, NRI).* The gold
answer has no violations and decision *approve*: a non-resident gives a foreign address, so no Indian PIN
is expected. qwen3-14b listed KYC-R09 (enhanced due diligence) and KYC-R10 (missing PIN) and chose
*return_to_branch*; the decision-precedence validator rejected that, because R09 requires a referral. The
re-prompt fed the error back and the model changed the decision to *refer_to_compliance* – now valid
against the schema, but further from the truth. Schema-valid-after-repair therefore overstates quality;
it is why the task metrics, not validity, drive the model choice.

*B – a missed flag, not a schema break (gpt-oss-20b, extractor, GS-22, out of scope).* The submission is
a home-loan enquiry with a pay slip. gpt-oss-20b first left `nationality` empty (schema error, repaired
by the re-prompt), then returned a valid record that listed the loan letter as an `other` document but
set `out_of_scope: false`. The flag is what tells the branch the file is not a KYC submission; without
it the record reads as an incomplete KYC file. Downstream the decision was still *return_to_branch*, so
the end-to-end decision was right for the wrong reason.

*C – a schema break on the case that matters most (DeepSeek-R1, extractor, GS-18, FATF country).* The
customer lives in Tehran; the gold answer is high risk and *refer_to_compliance*. DeepSeek-R1 returned
`"state": null` for the foreign address; the schema requires a string, and the re-prompt returned `null`
again, so the output stayed invalid and the untethered pipeline stopped at stage 1. Stopping is the safe
failure (the file goes to a human), but the highest-risk customer in the set got no automated rating.
Allowing an empty state for foreign addresses, or a prompt rule for it, is the fix.

## 3.5 Version comparison: classifier 1.0.0 vs 1.1.0

Same 24 cases, same models, teacher-forced.

| Model | Version | Accuracy | Macro-F1 | High-risk recall | Exact flag set | Fully correct | Tokens in |
|---|---|---:|---:|---:|---:|---:|---:|
| qwen3-14b | 1.0.0 | 0.917 | 0.892 | 0.75 | 0.708 | 17/24 | 2,516 |
| qwen3-14b | 1.1.0 | 0.958 | 0.962 | 1.00 | 0.917 | 22/24 | 3,656 |
| deepseek-r1 | 1.0.0 | 1.000 | 1.000 | 1.00 | 0.917 | 22/24 | 2,438 |
| deepseek-r1 | 1.1.0 | 1.000 | 1.000 | 1.00 | 1.000 | 24/24 | 3,729 |
| gpt-oss-20b | 1.0.0 | 1.000 | 1.000 | 1.00 | 0.958 | 23/24 | 2,740 |
| gpt-oss-20b | 1.1.0 | 1.000 | 1.000 | 1.00 | 0.958 | 23/24 | 3,852 |

Cases that changed outcome: qwen3-14b fixed six (GS-04, 05, 06 PEP, 07 PEP relative, 16, 18 FATF country –
rated medium instead of high under 1.0.0) and regressed one (GS-19 adverse media); DeepSeek-R1 fixed GS-18
and GS-19 (flags); gpt-oss-20b fixed GS-04 and regressed GS-05. The cost is about 1,100–1,300 extra input
tokens per call.

**Verdict.** Version 1.1.0 does what it was written to do. Its main target was the screening override
for undeclared PEPs and the explicit FATF list, and on qwen3-14b high-risk recall rose from 0.75 to
1.00 – under 1.0.0 the FATF-country customer (GS-18) was rated medium and the PEP (GS-06) and PEP
relative (GS-07) came back with incomplete flags, exactly the misses a bank cannot accept. The stronger models already got every category right under
1.0.0, so for them the gain is in the exact flag set (DeepSeek-R1 0.917 → 1.000). Two regressions appeared
(GS-19 on qwen3-14b, GS-05 on gpt-oss-20b), both in the flag list rather than the risk category, and
are the first candidates for a 1.1.1 patch. The price is about 1,100–1,300 more input tokens per call
(about +40–50 %), which at the measured prices is USD 0.03–0.46 more per 1,000 cases. For a check whose
failure is a regulatory breach that is clearly worth it, so 1.1.0 stays the active version and 1.0.0
remains deprecated.

## 3.6 Model–use-case selection

The assignment allows a migration plan or a per-prompt assignment; a per-prompt assignment fits a
pipeline whose stages differ this much. The rule used: pick the cheapest model that meets the stage's
safety gate, and pay for a stronger model only where the evidence shows a quality gain.

| Prompt | Model | Evidence (§3.3–3.5) | Regression gate before a change goes live | Rollback trigger |
|---|---|---|---|---|
| extractor | **qwen3-14b** | Best field F1 (0.978), 100 % valid first pass, p95 10 s, $0.82/1k. DeepSeek-R1 had more fully correct cases (22/24) but two schema breaks it could not repair, at 4× the cost; gpt-oss-20b missed utility bills and the out-of-scope flag. | validity ≥ 98 %, field F1 ≥ 0.95, zero unmasked Aadhaar | validity < 95 % or any masking failure |
| classifier 1.1 | **gpt-oss-20b** | Accuracy and high-risk recall 1.00, 23/24, p95 4 s, $0.08/1k. DeepSeek-R1 scored 24/24 but costs 30× more and has a p95 of 27 s. | high-risk recall = 1.00, accuracy ≥ 0.95 | any high-risk customer rated lower |
| validator | **gpt-oss-20b** | Best rule F1 (0.919) and decision accuracy (0.92), 100 % valid, $0.17/1k. qwen3-14b over-reported rules (precision 0.57). | rule recall ≥ 0.90, decision accuracy ≥ 0.90, no missed R09/R11 referral | decision accuracy −2 points or a missed referral |
| note writer | **gpt-oss-20b** | Rubric 1.000, p95 6 s, cheapest ($0.06/1k); all models were near-perfect, so cost decides. | rubric ≥ 0.98, zero PII in notes | any PII in a note or customer message |

The combination was then run end to end (`pipeline.py --stage-models extractor=qwen3-14b,risk=gpt-oss-20b,
validator=gpt-oss-20b,note=gpt-oss-20b`): 19/24 cases fully correct and 7/7 edge-case decisions right,
better than any single model, at USD 1.18 per 1,000 files – a fraction of a cent per file against
roughly 15 minutes of analyst time. DeepSeek-R1 is not used in production; it is kept as an offline
second opinion for files the checker escalates, where its accuracy is worth its latency.

**Rollout.** (1) *Shadow* – the pipeline runs on every new file for four weeks beside the current manual
process; its outputs are logged and compared with the checkers' decisions but not shown to anyone.
(2) *Canary* – once agreement holds above the gates, makers at one or two branches see the pre-filled
record and draft note (about 10 % of files), still with full checker approval. (3) *Full rollout*
branch by branch. Every prompt or model change repeats the golden-set gate first. *Rollback* is a
configuration change: pin the previous prompt version or model in the registry and `models/config.yaml`;
because the checker approves every file throughout, a rollback never blocks onboarding.

# 4. Reflect

**What surprised me.** Size and reasoning did not decide the ranking. DeepSeek-R1, by far the largest
model and the only one that always reasons, was the most accurate on single stages but the one with
most schema breaks it could not repair, the slowest (p95 about 30 s per call) and the most expensive
(about 35 times gpt-oss-20b per pipeline case); end to end it finished three cases fewer than the 21B
gpt-oss-20b. No model ever returned unparseable JSON; every failure was a schema or business-rule
failure, which is exactly what the Pydantic layer exists to catch – and most failures that survived
repair (three of four) came from the reasoning model, the one served without JSON-schema-constrained
decoding. The second
surprise was that repair can mislead: re-prompting with validation errors makes an answer *consistent*,
and in GS-05 it made a wrong answer more wrong while turning it valid (§3.4). Validity after repair is
therefore a safety metric, never a quality metric.

**Limits of the golden set.** Twenty-four cases are enough to rank models and catch systematic errors,
but one case moves a metric by 4.2 points, most categories have a single case, and the documents are
clean text rather than scans. The set should grow from production: a sample of masked real files
labelled by two KYC analysts each month, one new case for every production error or checker override,
and several cases per rule instead of one. When the RBI directions or the bank's rulebook change, the
rule engine is updated first and the gold outputs regenerated, so the set stays consistent with the
rules by construction.

**What production at Bank X would need.** Real documents cannot leave the bank, so the registry would
run on a self-hosted endpoint (the client already supports Ollama/vLLM). Every prompt change would go
through the owning team and a second approver, with the golden set as a mandatory regression gate and
the version and prompt hash logged with every decision for audit. Monitoring would track first-pass
validity, repair rate, decision mix and checker overrides per day; a shift in any of them is the drift
signal and triggers a golden-set re-run. A cost budget per 1,000 files and a hard cap on retries per
case would bound spend. The model never makes the final decision: a checker approves every file, and
any case the pipeline cannot complete goes straight to manual review.

**What I would do differently.** I would fix the model set on infrastructure I control before building
on it. Both originally planned models were retired by the hosting provider during the project, which
forced a late substitution and a re-run, and early runs on a 4 GB laptop were too slow to finish. I would
also add OCR noise and scanned documents to the golden set from the start, since real KYC files are
scans, and track checker overrides as a label source from day one.

# Appendix: reproducibility and AI-assistant declaration

```
pip install -r requirements.txt          # Python 3.10+
cp .env.example .env                     # add OPENROUTER_API_KEY
python run_all.py --run-id final         # all stages × 3 models, classifier v1.0 vs v1.1, pipeline, tables
python token_count.py                    # token counts per prompt
pytest -q                                # offline checks, no model calls
```

**Declaration of AI-assistant use.** *My own work:* I chose the use case and its scope from my experience
of retail-banking onboarding; defined the four-stage workflow and what "correct" means at each stage;
decided the KYC rules and edge cases the golden set had to cover; reviewed the cases and the generated
outputs; chose the evaluation approach (teacher-forced stages plus an untethered pipeline, first-pass
validity reported separately from repair); selected the hosted provider and funded and directed the
evaluation runs; approved the replacement models when the planned ones were retired; and took the
decisions recorded in this report – keeping classifier 1.1.0, the per-prompt model assignment and the
rollout plan. *AI assistance:* Anthropic Claude (Claude Code) was used as a coding and writing assistant:
it wrote most of the code, prompt text and documentation under my direction, ran the evaluations,
and drafted the text of this report from the logged results, which I reviewed and edited. No AI
assistant was used as an evaluated model or as a judge; all reported results come from the three
open-weight models in §3.2.
