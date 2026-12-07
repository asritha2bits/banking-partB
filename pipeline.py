"""End-to-end pipeline: extractor -> risk classifier -> compliance validator -> review note, untethered
(each stage receives the previous stage's *predicted* output, not the gold one).

evaluate.py scores each stage in isolation (teacher forcing). This script measures what a KYC analyst
would actually get, including error cascades, and lets each stage run on a different model, so a
per-prompt model assignment can be tested as a whole.

    python pipeline.py --model gpt-oss-20b                                   # one model for all stages
    python pipeline.py --stage-models extractor=gpt-oss-20b,risk=qwen3-14b,validator=gpt-oss-20b,note=qwen3-14b
    python pipeline.py --model qwen3-14b --cases GS-21,GS-22 --risk-version 1.0.0

Writes eval/results/<run_id>/pipeline__<label>.jsonl and pipeline_summary.json.
A case whose stage output is still invalid after repair stops there and counts as a pipeline failure.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from eval import evaluate as E  # noqa: E402
from eval import metrics  # noqa: E402
from eval.llm_client import load_config, make_client  # noqa: E402
from registry import PromptRegistry  # noqa: E402

ALIAS = {"extractor": "kyc_document_extractor", "risk": "kyc_risk_classifier",
         "validator": "kyc_compliance_validator", "note": "kyc_review_note_writer"}


def run_pipeline_case(case: dict, reg: PromptRegistry, clients: dict, models: dict, versions: dict) -> dict:
    preds: dict[str, dict] = {}
    stages_out = []
    stopped_at = None
    for stage in E.STAGES:
        c = copy.deepcopy(case)
        for prev, pred in preds.items():  # feed predictions, keep this stage's own gold for scoring
            c["expected"][E.GOLD_KEY[prev]] = pred
        try:
            row = E.run_case(stage, c, reg, clients[stage], versions[stage], models[stage])
        except Exception as e:  # noqa: BLE001
            row = {"stage": stage, "final_valid": False, "correct": False, "error": repr(e), "output": None,
                   "latency_s": 0.0, "tokens_in": 0, "tokens_out": 0, "cost_usd": None,
                   "first_pass": {"valid": False}}
        stages_out.append({k: row.get(k) for k in ("stage", "model", "prompt_version", "final_valid", "correct",
                                                   "latency_s", "tokens_in", "tokens_out", "cost_usd", "error")}
                          | {"first_pass_valid": row["first_pass"]["valid"], "output": row.get("output")})
        if not row["final_valid"]:
            stopped_at = stage
            break
        preds[stage] = row["output"]
    gold = case["expected"]
    val = preds.get("kyc_compliance_validator")
    note = preds.get("kyc_review_note_writer")
    dec_ok = bool(val) and val["decision"] == gold["validation"]["decision"]
    note_score = metrics.score_note(note, gold["note"], case["customer_first_name"]) if note else None
    costs = [s["cost_usd"] for s in stages_out if s.get("cost_usd") is not None]
    return {
        "case_id": case["case_id"], "category": case["category"],
        "is_edge_or_adversarial": case["is_edge_or_adversarial"], "stopped_at": stopped_at,
        "completed": stopped_at is None, "final_decision": val["decision"] if val else None,
        "gold_decision": gold["validation"]["decision"], "decision_correct": dec_ok,
        "risk_correct": bool(preds.get("kyc_risk_classifier"))
        and preds["kyc_risk_classifier"]["risk_category"] == gold["risk"]["risk_category"],
        "note_rubric": note_score["rubric_score"] if note_score else 0.0,
        "end_to_end_correct": dec_ok and bool(note_score) and note_score["rubric_score"] == 1.0,
        "latency_s": round(sum(s["latency_s"] or 0 for s in stages_out), 3),
        "tokens_in": sum(s["tokens_in"] or 0 for s in stages_out),
        "tokens_out": sum(s["tokens_out"] or 0 for s in stages_out),
        "cost_usd": round(sum(costs), 6) if costs else None, "stages": stages_out,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", help="one model for every stage")
    ap.add_argument("--stage-models", default="", help="extractor=..,risk=..,validator=..,note=..")
    ap.add_argument("--risk-version", default="latest")
    ap.add_argument("--cases", default="")
    ap.add_argument("--run-id", default="")
    a = ap.parse_args()

    cfg = load_config()
    reg = PromptRegistry()
    models = {s: a.model for s in E.STAGES} if a.model else {}
    for kv in filter(None, a.stage_models.split(",")):
        k, v = kv.split("=")
        models[ALIAS.get(k, k)] = v
    missing = [s for s in E.STAGES if not models.get(s)]
    if missing:
        raise SystemExit(f"no model for {missing}; use --model or --stage-models")
    versions = {s: reg.resolve_version(s, a.risk_version if s == "kyc_risk_classifier" else "latest")
                for s in E.STAGES}
    clients = {s: make_client(models[s], cfg) for s in E.STAGES}
    cases = [json.loads(x) for x in E.GOLDEN.read_text(encoding="utf-8").splitlines() if x.strip()]
    if a.cases:
        keep = set(a.cases.split(","))
        cases = [c for c in cases if c["case_id"] in keep]

    label = a.model or "mixed-" + "-".join(models[s] for s in E.STAGES)
    run_dir = E.RESULTS / (a.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    run_dir.mkdir(parents=True, exist_ok=True)
    out = run_dir / f"pipeline__{label}.jsonl"
    rows = []
    with out.open("w", encoding="utf-8") as f:
        for i, case in enumerate(cases, 1):
            r = run_pipeline_case(case, reg, clients, models, versions)
            rows.append(r)
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()
            print(f"  [{i:2}/{len(cases)}] {r['case_id']} decision={r['final_decision']} (gold {r['gold_decision']}) "
                  f"{'E2E-OK' if r['end_to_end_correct'] else ('stopped at ' + r['stopped_at'] if r['stopped_at'] else 'wrong')}"
                  f" {r['latency_s']:.1f}s", flush=True)
    n = len(rows)
    costs = [r["cost_usd"] for r in rows if r["cost_usd"] is not None]
    summ = {"label": label, "models": models, "versions": versions, "n": n,
            "completion_rate": round(sum(r["completed"] for r in rows) / n, 4),
            "decision_accuracy": round(sum(r["decision_correct"] for r in rows) / n, 4),
            "decision_macro_f1": metrics.macro_f1([(r["final_decision"], r["gold_decision"]) for r in rows],
                                                  ("approve", "approve_with_conditions", "return_to_branch",
                                                   "refer_to_compliance")),
            "risk_accuracy": round(sum(r["risk_correct"] for r in rows) / n, 4),
            "end_to_end_correct_rate": round(sum(r["end_to_end_correct"] for r in rows) / n, 4),
            "edge_decision_accuracy": round(sum(r["decision_correct"] for r in rows if r["is_edge_or_adversarial"])
                                            / max(1, sum(r["is_edge_or_adversarial"] for r in rows)), 4),
            **metrics.latency_stats([r["latency_s"] for r in rows]),
            "tokens_in_per_case": round(sum(r["tokens_in"] for r in rows) / n, 1),
            "tokens_out_per_case": round(sum(r["tokens_out"] for r in rows) / n, 1),
            "cost_usd_billed": round(sum(costs), 6) if costs else None, "per_case_log": out.name}
    sp = run_dir / "pipeline_summary.json"
    allsum = json.loads(sp.read_text()) if sp.exists() else []
    allsum = [s for s in allsum if s["label"] != label] + [summ]
    sp.write_text(json.dumps(allsum, indent=1))
    print(json.dumps({k: v for k, v in summ.items() if k not in ("models", "versions")}, indent=1))


if __name__ == "__main__":
    main()
