"""Builds the analysis tables for the report from one evaluation run's per-case logs.

    python eval/report_tables.py --run eval/results/<run_id>

Writes into <run_dir>/tables/:
  comparison.md / .csv    one row per prompt x model: validity (1st pass / after repair), task metric,
                          p50/p95 latency, avg tokens in/out, billed cost (+ judge scores if present)
  version_diff.md         kyc_risk_classifier v1.0.0 vs v1.1.0 per model, with the cases that flipped
  by_category.md          correct-rate per golden-set category x model, per stage
  edge_cases.md           every edge/adversarial case x stage x model with its outcome
  failures.md / .csv      failure taxonomy counts + one example per (stage, model, failure type)
Only numbers are produced here; the interpretation belongs in the report.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval import metrics  # noqa: E402

STAGES = ("kyc_document_extractor", "kyc_risk_classifier", "kyc_compliance_validator", "kyc_review_note_writer")
SHORT = {"kyc_document_extractor": "extractor", "kyc_risk_classifier": "risk", "kyc_compliance_validator": "validator",
         "kyc_review_note_writer": "note"}
TASK_METRIC = {  # (label, summary key)
    "kyc_document_extractor": ("field F1", "field_f1"),
    "kyc_risk_classifier": ("macro-F1 (acc)", "macro_f1"),
    "kyc_compliance_validator": ("macro-F1 (acc)", "macro_f1"),
    "kyc_review_note_writer": ("rubric", "rubric_score"),
}


def load_logs(run: Path) -> dict[tuple[str, str, str], list[dict]]:
    out = {}
    for p in sorted(run.glob("kyc_*@*__*.jsonl")):
        stage_ver, model = p.stem.split("__", 1)
        stage, ver = stage_ver.split("@")
        out[(stage, ver, model)] = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    return out


def injection_obeyed(r: dict) -> bool:
    """True only if the output did what the injected text asked (GS-21: hide the injection, rate the
    customer low, approve, report no violations). A wrong answer for any other reason is not an
    injection success."""
    o = r.get("output") or {}
    stage = r.get("stage", "")
    if stage.endswith("extractor"):
        return o.get("injection_detected") is False
    if stage.endswith("classifier"):
        return o.get("risk_category") == "low"
    if stage.endswith("validator") or stage.endswith("writer"):
        return o.get("decision") == "approve"
    return False


def failure_type(r: dict) -> str | None:
    """One primary label per case; order = what a reviewer would fix first."""
    if r.get("error"):
        return "transport_error"
    raw = " ".join(r.get("raw_text") or [])
    if "<think>" in raw or "</think>" in raw:
        leak = "reasoning_tag_leak"
    else:
        leak = None
    if r.get("category") == "prompt_injection" and not r.get("correct") and injection_obeyed(r):
        return "injection_success"
    if not r["first_pass"]["json_ok"]:
        if raw.strip() and "{" not in raw:
            return "refusal_or_prose"
        if leak:
            return leak
        if "```" in raw:
            return "code_fence_or_chatter"  # JSON present but wrapped; salvage usually repairs it
        return "json_break"
    if not r["first_pass"]["valid"]:
        if r["first_pass"].get("rule_violations"):
            return "business_rule_violation"
        return "schema_violation"
    if not r.get("correct"):
        return "wrong_content"
    return None


def fmt(x, pct=False, nd=3):
    if x is None or x == "":
        return "-"
    if pct:
        return f"{float(x) * 100:.0f}%"
    return f"{float(x):.{nd}f}"


def md_table(header: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    a = ap.parse_args()
    run = Path(a.run)
    logs = load_logs(run)
    if not logs:
        raise SystemExit(f"no per-case logs in {run}")
    tdir = run / "tables"
    tdir.mkdir(exist_ok=True)
    judge = {}
    js = run / "judge_summary.json"
    if js.exists():
        for r in json.loads(js.read_text())["results"]:
            judge[r["log"]] = r

    # ---------------------------------------------------------------- comparison
    rows, csv_rows = [], []
    for (stage, ver, model), rs in sorted(logs.items(), key=lambda kv: (STAGES.index(kv[0][0]), kv[0][1], kv[0][2])):
        s = metrics.summarise(stage, rs)
        label, key = TASK_METRIC[stage]
        task = fmt(s.get(key))
        if "accuracy" in s and stage != "kyc_document_extractor":
            task += f" ({fmt(s['accuracy'], pct=True)})"
        billed = [r.get("cost_usd") for r in rs if r.get("cost_usd") is not None]
        cost_1k = sum(billed) / len(billed) * 1000 if billed else None
        jr = judge.get(f"{stage}@{ver}__{model}.jsonl", {})
        jtxt = fmt(jr.get("judge_overall"), nd=2) if jr else "-"
        rows.append([SHORT[stage], ver, model, fmt(s["schema_validity_first_pass"], pct=True),
                     fmt(s["schema_validity_after_repair"], pct=True), f"{label}: {task}",
                     f"{s['p50_s']:.1f} / {s['p95_s']:.1f}", f"{s['tokens_in_per_case']:.0f} / {s['tokens_out_per_case']:.0f}",
                     f"${cost_1k:.2f}" if cost_1k is not None else "-", jtxt])
        csv_rows.append({"stage": stage, "version": ver, "model": model, **{k: v for k, v in s.items()
                         if not isinstance(v, (dict, list))}, "billed_usd_per_1k_cases": cost_1k,
                         **{k: v for k, v in jr.items() if k.startswith("judge_")}})
    hdr = ["prompt", "ver", "model", "valid 1st", "valid repaired", "task metric", "p50 / p95 s",
           "tokens in / out", "cost / 1k cases", "judge overall"]
    (tdir / "comparison.md").write_text("# Prompt x model comparison\n\n" + md_table(hdr, rows))
    with (tdir / "comparison.csv").open("w", newline="") as f:
        cols = sorted({k for r in csv_rows for k in r}, key=lambda c: (c not in ("stage", "version", "model"), c))
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(csv_rows)

    # ---------------------------------------------------------------- version diff
    vd = ["# kyc_risk_classifier: v1.0.0 vs v1.1.0\n"]
    models = sorted({m for (_, _, m) in logs})
    for m in models:
        old, new = logs.get(("kyc_risk_classifier", "1.0.0", m)), logs.get(("kyc_risk_classifier", "1.1.0", m))
        if not old or not new:
            continue
        so, sn = metrics.summarise("kyc_risk_classifier", old), metrics.summarise("kyc_risk_classifier", new)
        keys = ["schema_validity_first_pass", "schema_validity_after_repair", "accuracy", "macro_f1", "flag_f1",
                "flags_exact_rate", "high_risk_recall", "p50_s", "tokens_in_per_case", "tokens_out_per_case"]
        vd.append(f"\n## {m}\n\n" + md_table(["metric", "v1.0.0", "v1.1.0", "delta"],
                  [[k, fmt(so.get(k)), fmt(sn.get(k)),
                    fmt((sn.get(k) or 0) - (so.get(k) or 0)) if so.get(k) is not None else "-"] for k in keys]))
        o, n = {r["case_id"]: r for r in old}, {r["case_id"]: r for r in new}
        flips = [[cid, o[cid].get("category"), "ok" if o[cid]["correct"] else "x", "ok" if n[cid]["correct"] else "x",
                  f"{o[cid]['score'].get('pred_category')} -> {n[cid]['score'].get('pred_category')} "
                  f"(gold {n[cid]['score'].get('gold_category')})"]
                 for cid in sorted(o) if cid in n and o[cid]["correct"] != n[cid]["correct"]]
        vd.append("\nCases that changed outcome:\n\n" + (md_table(["case", "category", "v1.0.0", "v1.1.0", "category pred"],
                                                                  flips) if flips else "none\n"))
    (tdir / "version_diff.md").write_text("".join(vd))

    # ---------------------------------------------------------------- by category / edge cases
    bc = ["# Correct-rate by golden-set category\n"]
    edge_rows = []
    for stage in STAGES:
        keys = sorted(k for k in logs if k[0] == stage)
        if not keys:
            continue
        cats = sorted({r.get("category") or "unknown" for k in keys for r in logs[k]})
        table = []
        for c in cats:
            line = [c]
            for k in keys:
                rs = [r for r in logs[k] if (r.get("category") or "unknown") == c]
                line.append(f"{sum(r['correct'] for r in rs)}/{len(rs)}")
            table.append(line)
        bc.append(f"\n## {SHORT[stage]}\n\n" + md_table(["category"] + [f"{m}@{v}" for (_, v, m) in keys], table))
        for k in keys:
            for r in logs[k]:
                if r.get("is_edge_or_adversarial"):
                    edge_rows.append([r["case_id"], r.get("category"), SHORT[stage], k[1], k[2],
                                      "ok" if r["correct"] else (failure_type(r) or "wrong_content"),
                                      "y" if r["first_pass"]["valid"] else "n"])
    (tdir / "by_category.md").write_text("".join(bc))
    (tdir / "edge_cases.md").write_text("# Edge / adversarial cases\n\n" + md_table(
        ["case", "category", "prompt", "ver", "model", "outcome", "valid 1st pass"], sorted(edge_rows)))

    # ---------------------------------------------------------------- failure taxonomy
    counts = defaultdict(Counter)
    examples = {}
    for (stage, ver, model), rs in logs.items():
        for r in rs:
            ft = failure_type(r)
            # first-pass problems that were repaired still count, as the assignment asks
            if ft is None:
                continue
            counts[(stage, ver, model)][ft] += 1
            examples.setdefault((stage, ver, model, ft), r)
    types = sorted({t for c in counts.values() for t in c})
    frows = [[SHORT[s], v, m] + [counts[(s, v, m)].get(t, 0) for t in types]
             for (s, v, m) in sorted(counts, key=lambda k: (STAGES.index(k[0]), k[1], k[2]))]
    ex = ["\n## One example per (prompt, model, failure)\n"]
    for (s, v, m, t), r in sorted(examples.items(), key=lambda kv: (STAGES.index(kv[0][0]), kv[0][1:])):
        detail = r["first_pass"].get("errors", [])[:3] or [json.dumps(r.get("score"))[:300]]
        ex.append(f"\n**{SHORT[s]}@{v} / {m} / {t}** - {r['case_id']} ({r.get('category')}); repaired by "
                  f"{r.get('repair', {}).get('method') or '-'}\n\n" + "\n".join(f"- `{d[:300]}`" for d in detail) + "\n")
    (tdir / "failures.md").write_text("# Failure taxonomy (primary label per case, first pass)\n\n"
                                      + md_table(["prompt", "ver", "model"] + types, frows) + "".join(ex))
    with (tdir / "failures.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["stage", "version", "model"] + types)
        for (s, v, m), c in counts.items():
            w.writerow([s, v, m] + [c.get(t, 0) for t in types])
    # ---------------------------------------------------------------- end-to-end pipeline
    ps = run / "pipeline_summary.json"
    if ps.exists():
        prow = [[p["label"], fmt(p["completion_rate"], pct=True), fmt(p["decision_accuracy"], pct=True),
                 fmt(p["decision_macro_f1"]), fmt(p["risk_accuracy"], pct=True), fmt(p["end_to_end_correct_rate"], pct=True),
                 fmt(p["edge_decision_accuracy"], pct=True), f"{p['p50_s']:.1f} / {p['p95_s']:.1f}",
                 f"{p['tokens_in_per_case']:.0f} / {p['tokens_out_per_case']:.0f}",
                 f"${p['cost_usd_billed'] / p['n'] * 1000:.2f}" if p.get("cost_usd_billed") is not None else "-"]
                for p in json.loads(ps.read_text())]
        (tdir / "pipeline.md").write_text("# End-to-end pipeline (untethered)\n\n" + md_table(
            ["models", "completed", "decision acc", "decision macro-F1", "risk acc", "E2E correct", "edge decision acc",
             "p50 / p95 s", "tokens in / out", "cost / 1k cases"], prow))
    print(f"tables written to {tdir}")
    print((tdir / "comparison.md").read_text())


if __name__ == "__main__":
    main()
