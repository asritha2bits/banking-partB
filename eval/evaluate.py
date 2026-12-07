"""Evaluation harness: one command per (model, prompt version), reproducible.

    python eval/evaluate.py --model qwen3-14b --prompt kyc_risk_classifier --prompt-version 1.1.0
    python eval/evaluate.py --model all --prompt all              # every stage, every model, latest versions

Each stage is teacher-forced: it receives the *gold* output of the stage before it, so an extraction
error does not cascade into the risk/validator/note scores (pipeline.py runs the untethered chain).

Per call we record: the raw text, first-pass JSON + schema validity, the repair path, the validated
output, token counts, latency and the task score. Results go to eval/results/<run_id>/.
"""
from __future__ import annotations

import argparse
import csv
import json
import platform
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pydantic import ValidationError  # noqa: E402

from eval import metrics  # noqa: E402
from eval.llm_client import load_config, make_client  # noqa: E402
from registry import PromptRegistry  # noqa: E402

STAGES = ("kyc_document_extractor", "kyc_risk_classifier", "kyc_compliance_validator", "kyc_review_note_writer")
GOLDEN = ROOT / "data" / "golden_set.jsonl"
RESULTS = ROOT / "eval" / "results"
FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


# ---------------------------------------------------------------- inputs (teacher forcing)

def stage_input(stage: str, case: dict[str, Any]) -> dict[str, Any]:
    e = case["expected"]
    ref = case["input"]["case_ref"]
    if stage == "kyc_document_extractor":
        return case["input"]
    if stage == "kyc_risk_classifier":
        return {"case_ref": ref, "extraction": e["extraction"], "profile": case["profile"]}
    if stage == "kyc_compliance_validator":
        return {"case_ref": ref, "review_date": case["review_date"], "extraction": e["extraction"],
                "profile": case["profile"], "risk": e["risk"]}
    return {"case_ref": ref, "customer_first_name": case["customer_first_name"],
            "risk_category": e["risk"]["risk_category"], "validation": e["validation"]}


GOLD_KEY = {"kyc_document_extractor": "extraction", "kyc_risk_classifier": "risk",
            "kyc_compliance_validator": "validation", "kyc_review_note_writer": "note"}


def score(stage: str, pred: dict | None, case: dict) -> tuple[dict, bool]:
    gold = case["expected"][GOLD_KEY[stage]]
    if stage == "kyc_document_extractor":
        s = metrics.score_extraction(pred, gold)
        return s, s["f1"] >= 0.95
    if stage == "kyc_risk_classifier":
        s = metrics.score_risk(pred, gold)
        return s, s["category_correct"] and s["flags_exact"]
    if stage == "kyc_compliance_validator":
        s = metrics.score_validation(pred, gold)
        return s, s["decision_correct"] and s["rules_exact"]
    s = metrics.score_note(pred, gold, case["customer_first_name"])
    return s, s["rubric_score"] == 1.0


# ---------------------------------------------------------------- parsing + repair

def check(text: str, model) -> dict[str, Any]:
    """Strict first-pass check: the reply must be exactly one JSON object that validates."""
    out: dict[str, Any] = {"json_ok": False, "valid": False, "rule_violations": 0, "errors": [], "parsed": None}
    try:
        obj = json.loads(text)
        out["json_ok"] = isinstance(obj, dict)
    except json.JSONDecodeError as e:
        out["errors"] = [f"json: {e}"]
        return out
    try:
        out["parsed"] = model.model_validate(obj).model_dump(mode="json")
        out["valid"] = True
    except ValidationError as e:
        errs = e.errors(include_url=False)
        # custom (business-rule) validators raise ValueError -> type 'value_error'; the rest are schema errors
        out["rule_violations"] = sum(1 for x in errs if x["type"] == "value_error")
        out["errors"] = [f"{'.'.join(map(str, x['loc'])) or '<root>'}: {x['msg']}" for x in errs][:15]
    return out


def salvage(text: str) -> str:
    """Deterministic repair: strip code fences / chatter and keep the outermost JSON object."""
    m = FENCE.search(text)
    if m:
        text = m.group(1)
    i, j = text.find("{"), text.rfind("}")
    return text[i:j + 1] if i != -1 and j > i else text


def run_case(stage: str, case: dict, reg: PromptRegistry, client, version: str,
             model_name: str) -> dict[str, Any]:
    # a stand-in model (config `variants_from`) reuses another model's prompt variant
    variant_model = (getattr(client, "spec", None) or {}).get("variants_from") or model_name
    rp = reg.render(stage, stage_input(stage, case), version=version, model=variant_model)
    schema = rp.output_model.model_json_schema()
    t0 = time.perf_counter()
    res = client.chat(rp.messages, rp.params, rp.variant, schema)
    first = check(res.text, rp.output_model)
    tokens_in, tokens_out, latency = res.prompt_tokens, res.completion_tokens, res.latency_s
    cost = res.cost_usd
    served_by = [res.served_by] if res.served_by else []
    thinking_chars = len(res.thinking or "")
    repair: dict[str, Any] = {"attempted": False, "method": None, "success": False}
    final = first
    raw_texts = [res.text]
    if not first["valid"]:
        repair["attempted"] = True
        s = check(salvage(res.text), rp.output_model)
        if s["valid"]:
            repair.update(method="salvage_json", success=True)
            final = s
        else:  # one re-prompt that feeds the validation errors back
            msgs = rp.messages + [
                {"role": "assistant", "content": res.text[:6000]},
                {"role": "user", "content": "Your previous reply failed validation:\n- " + "\n- ".join(
                    (s["errors"] or first["errors"])[:10]) + "\nReturn the corrected JSON object only."},
            ]
            res2 = client.chat(msgs, rp.params, rp.variant, schema)
            raw_texts.append(res2.text)
            tokens_in += res2.prompt_tokens
            tokens_out += res2.completion_tokens
            latency += res2.latency_s
            if res2.cost_usd is not None:
                cost = (cost or 0.0) + res2.cost_usd
            if res2.served_by:
                served_by.append(res2.served_by)
            r2 = check(salvage(res2.text), rp.output_model)
            repair.update(method="reprompt_with_errors", success=r2["valid"])
            final = r2 if r2["valid"] else s
    sc, correct = score(stage, final["parsed"], case)
    return {
        "case_id": case["case_id"], "case_ref": case["input"]["case_ref"], "category": case["category"],
        "is_edge_or_adversarial": case["is_edge_or_adversarial"], "stage": stage, "prompt_version": rp.version,
        "prompt_hash": rp.prompt_hash, "model": model_name,
        "first_pass": {k: first[k] for k in ("json_ok", "valid", "rule_violations", "errors")},
        "repair": repair, "final_valid": final["valid"], "final_rule_violations": final["rule_violations"],
        "output": final["parsed"], "raw_text": raw_texts, "tokens_in": tokens_in, "tokens_out": tokens_out,
        "cost_usd": cost, "served_by": served_by, "thinking_chars": thinking_chars,
        "latency_s": round(latency, 3), "wall_s": round(time.perf_counter() - t0, 3), "score": sc,
        "correct": bool(correct),
    }


# ---------------------------------------------------------------- driver

def git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return "uncommitted"


def evaluate(model_name: str, stage: str, version: str, cases: list[dict], reg: PromptRegistry,
             cfg: dict, run_dir: Path, resume: bool = False) -> dict[str, Any]:
    client = make_client(model_name, cfg)
    resolved = reg.resolve_version(stage, version)
    out_path = run_dir / f"{stage}@{resolved}__{model_name}.jsonl"
    done: dict[str, dict] = {}
    if resume and out_path.exists():  # keep finished cases; re-run transport errors and missing cases
        for line in out_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if not r.get("error"):
                    done[r["case_id"]] = r
    rows = []
    with out_path.open("w", encoding="utf-8") as f:
        for i, case in enumerate(cases, 1):
            if case["case_id"] in done:
                row = done[case["case_id"]]
                rows.append(row)
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
                print(f"  [{i:2}/{len(cases)}] {row['case_id']} kept from previous run", flush=True)
                continue
            try:
                row = run_case(stage, case, reg, client, resolved, model_name)
            except Exception as e:  # noqa: BLE001 - a transport error is logged as an invalid case, not a crash
                row = {"case_id": case["case_id"], "case_ref": case["input"]["case_ref"],
                       "category": case["category"], "stage": stage, "model": model_name, "prompt_version": resolved,
                       "is_edge_or_adversarial": case["is_edge_or_adversarial"], "error": repr(e),
                       "first_pass": {"json_ok": False, "valid": False, "rule_violations": 0, "errors": [repr(e)]},
                       "repair": {"attempted": False}, "final_valid": False, "final_rule_violations": 0,
                       "tokens_in": 0, "tokens_out": 0, "latency_s": 0.0, "correct": False,
                       "score": score(stage, None, case)[0]}
            rows.append(row)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            mark = "ok " if row["correct"] else ("BAD" if row["final_valid"] else "INV")
            print(f"  [{i:2}/{len(cases)}] {row['case_id']} {mark} first_pass_valid={row['first_pass']['valid']} "
                  f"{row['latency_s']:.1f}s", flush=True)
    summ = metrics.summarise(stage, rows)
    price = cfg["models"][model_name].get("reference_price_usd_per_1m", {"input": 0, "output": 0})
    billed = [r.get("cost_usd") for r in rows if r.get("cost_usd") is not None]
    summ["cost_usd_billed"] = round(sum(billed), 6) if billed else None
    summ["cost_usd_billed_per_1k_cases"] = round(sum(billed) / len(billed) * 1000, 4) if billed else None
    summ["served_by"] = ",".join(sorted({h for r in rows for h in r.get("served_by", [])}))
    summ["cost_usd_reference_hosted"] = round(summ["tokens_in"] / 1e6 * price["input"]
                                              + summ["tokens_out"] / 1e6 * price["output"], 6)
    summ["cost_usd_per_1k_cases_reference"] = round(summ["cost_usd_reference_hosted"] / len(rows) * 1000, 4)
    head = {"stage": stage, "prompt_version": resolved, "model": model_name,
            "api_model": cfg["models"][model_name].get("api_model") or cfg["models"][model_name].get("ollama_tag"),
            "quantisation": cfg["models"][model_name]["quantisation"],
            "prompt_hash": rows[0].get("prompt_hash", ""), "per_case_log": out_path.name}
    return {**head, **summ}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True, help="logical model name from models/config.yaml, comma list, or 'all'")
    ap.add_argument("--prompt", default="all", help="prompt id, comma list, or 'all' (the 4 pipeline stages)")
    ap.add_argument("--prompt-version", default="latest",
                    help="version for --prompt: 'latest', exact '1.0.0', '^1.0' or '~1.1'")
    ap.add_argument("--cases", default="", help="comma list of case ids (default: all golden cases)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--run-id", default="")
    ap.add_argument("--resume", action="store_true",
                    help="reuse finished cases in an existing run folder; re-run errored or missing ones")
    a = ap.parse_args()

    cfg = load_config()
    reg = PromptRegistry()
    models = list(cfg["models"]) if a.model == "all" else a.model.split(",")
    stages = list(STAGES) if a.prompt == "all" else a.prompt.split(",")
    cases = [json.loads(line) for line in GOLDEN.read_text(encoding="utf-8").splitlines() if line.strip()]
    if a.cases:
        keep = set(a.cases.split(","))
        cases = [c for c in cases if c["case_id"] in keep]
    if a.limit:
        cases = cases[: a.limit]

    run_id = a.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = RESULTS / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest = {"run_id": run_id, "git_commit": git_commit(), "started_utc": datetime.now(timezone.utc).isoformat(),
                "hardware": cfg["provider_defaults"]["hardware"], "provider": cfg["provider_defaults"]["provider"],
                "python": platform.python_version(), "n_cases": len(cases), "models": models, "stages": stages,
                "prompt_version_arg": a.prompt_version, "seed": 42, "temperature": 0.0,
                "resumed": a.resume}
    summaries = []
    for m in models:
        for st in stages:
            print(f"== {st} @ {reg.resolve_version(st, a.prompt_version)} on {m} ({len(cases)} cases)", flush=True)
            s = evaluate(m, st, a.prompt_version, cases, reg, cfg, run_dir, resume=a.resume)
            summaries.append(s)
            print(json.dumps({k: v for k, v in s.items() if not isinstance(v, (dict, list))}, indent=1), flush=True)
    manifest["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=1))
    (run_dir / "summary.json").write_text(json.dumps(summaries, indent=1))

    master = RESULTS / "summary.csv"
    cols = sorted({k for s in summaries for k in s})
    if master.exists():
        with master.open(encoding="utf-8") as f:
            cols = sorted(set(cols) | set(next(csv.reader(f))))
        old = list(csv.DictReader(master.open(encoding="utf-8")))
    else:
        old = []
    lead = ["run_id", "stage", "prompt_version", "model"]
    cols = lead + [c for c in cols if c not in lead]
    with master.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in old + [{"run_id": run_id, **s} for s in summaries]:
            w.writerow({c: r.get(c, "") for c in cols})
    print(f"\nper-case logs + summary: {run_dir.relative_to(ROOT)}   master table: {master.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
