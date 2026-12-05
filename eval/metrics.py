"""Task metrics. All functions take plain dicts (validated model output or None) so they also
score outputs that only became valid after repair."""
from __future__ import annotations

import re
from collections import Counter
from statistics import quantiles
from typing import Any, Iterable

from sop.kyc_sop import ACTION_FOR

# ---------------------------------------------------------------- generic helpers

def prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    p = tp / (tp + fp) if tp + fp else (1.0 if fn == 0 else 0.0)
    r = tp / (tp + fn) if tp + fn else 1.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4), "tp": tp, "fp": fp, "fn": fn}


def set_counts(pred: Iterable, gold: Iterable) -> tuple[int, int, int]:
    p, g = Counter(pred), Counter(gold)
    tp = sum((p & g).values())
    return tp, sum(p.values()) - tp, sum(g.values()) - tp


def macro_f1(pairs: list[tuple[str | None, str]], labels: Iterable[str]) -> float:
    scores = []
    for lab in labels:
        tp = sum(1 for p, g in pairs if p == lab and g == lab)
        fp = sum(1 for p, g in pairs if p == lab and g != lab)
        fn = sum(1 for p, g in pairs if p != lab and g == lab)
        if tp + fp + fn == 0:
            continue  # label absent from gold and never predicted
        scores.append(prf(tp, fp, fn)["f1"])
    return round(sum(scores) / len(scores), 4) if scores else 0.0


def latency_stats(xs: list[float]) -> dict[str, float]:
    if not xs:
        return {"p50_s": 0.0, "p95_s": 0.0, "mean_s": 0.0}
    xs = sorted(xs)
    if len(xs) == 1:
        return {"p50_s": round(xs[0], 3), "p95_s": round(xs[0], 3), "mean_s": round(xs[0], 3)}
    q = quantiles(xs, n=100, method="inclusive")
    return {"p50_s": round(q[49], 3), "p95_s": round(q[94], 3), "mean_s": round(sum(xs) / len(xs), 3)}


# ---------------------------------------------------------------- extraction

def _norm_name(s: str | None) -> str | None:
    return None if s is None else re.sub(r"\s+", " ", re.sub(r"[^A-Z ]", " ", s.upper())).strip()


def _norm(s: Any) -> Any:
    return s.strip().lower() if isinstance(s, str) else s


def extraction_pairs(x: dict[str, Any]) -> list[tuple[str, Any]]:
    """Flattens an extraction into comparable (field, value) facts. Null facts are kept so that a
    wrongly invented value is a false positive and a wrongly dropped value a false negative."""
    a = x["applicant"]
    addr = a.get("residential_address") or {}
    pairs: list[tuple[str, Any]] = [
        ("customer_type", x["customer_type"]),
        ("applicant.full_name", _norm_name(a["full_name"])),
        ("applicant.date_of_birth", a["date_of_birth"]),
        ("applicant.nationality", _norm(a["nationality"])),
        ("applicant.occupation_category", a.get("occupation_category")),
        ("applicant.annual_income_band", a.get("annual_income_band")),
        ("applicant.address.pincode", addr.get("pincode")),
        ("applicant.address.country", _norm(addr.get("country"))),
        ("pep_declared", x["pep_declared"]),
        ("injection_detected", x["injection_detected"]),
        ("out_of_scope", x["out_of_scope"]),
    ]
    pairs += [("missing_fields", m) for m in x.get("missing_fields", [])]
    seen: Counter = Counter()
    for d in x.get("documents", []):
        key = f"{d['doc_type']}/{d['holder']}"
        seen[key] += 1
        k = f"doc[{key}#{seen[key]}]"
        idm = d.get("id_number_masked")
        pairs += [
            (k, "present"),
            (f"{k}.id_last4", idm[-4:].upper() if idm else None),
            (f"{k}.name", _norm_name(d.get("name_on_document"))),
            (f"{k}.dob", d.get("dob_on_document")),
            (f"{k}.issue_date", d.get("issue_date")),
            (f"{k}.expiry_date", d.get("expiry_date")),
            (f"{k}.pincode", d.get("address_pincode_on_document")),
        ]
    return pairs


def score_extraction(pred: dict | None, gold: dict) -> dict[str, Any]:
    g = extraction_pairs(gold)
    p = extraction_pairs(pred) if pred else []
    tp, fp, fn = set_counts(p, g)
    wrong = sorted({k for k, _ in g} - {k for k, v in p if (k, v) in set(g)}) if pred else ["<no valid output>"]
    return {**prf(tp, fp, fn), "mismatched_fields": wrong[:12]}


# ---------------------------------------------------------------- risk classification

def score_risk(pred: dict | None, gold: dict) -> dict[str, Any]:
    pf = pred["risk_flags"] if pred else []
    tp, fp, fn = set_counts(pf, gold["risk_flags"])
    return {
        "pred_category": pred["risk_category"] if pred else None,
        "gold_category": gold["risk_category"],
        "category_correct": bool(pred) and pred["risk_category"] == gold["risk_category"],
        "flags_tp": tp, "flags_fp": fp, "flags_fn": fn,
        "flags_exact": bool(pred) and sorted(pf) == sorted(gold["risk_flags"]),
        "updation_years_correct": bool(pred) and pred["periodic_updation_years"] == gold["periodic_updation_years"],
    }


# ---------------------------------------------------------------- compliance validation

def score_validation(pred: dict | None, gold: dict) -> dict[str, Any]:
    pr = [(v["rule_id"]) for v in pred["violations"]] if pred else []
    gr = [(v["rule_id"]) for v in gold["violations"]]
    tp, fp, fn = set_counts(pr, gr)
    gsev = {v["rule_id"]: v["severity"] for v in gold["violations"]}
    sev_ok = sum(1 for v in (pred or {}).get("violations", []) if gsev.get(v["rule_id"]) == v["severity"])
    return {
        "pred_decision": pred["decision"] if pred else None,
        "gold_decision": gold["decision"],
        "decision_correct": bool(pred) and pred["decision"] == gold["decision"],
        "rules_tp": tp, "rules_fp": fp, "rules_fn": fn, "severity_correct": sev_ok,
        "rules_exact": bool(pred) and sorted(pr) == sorted(gr),
        "missed_rules": sorted(set(gr) - set(pr)), "extra_rules": sorted(set(pr) - set(gr)),
    }


# ---------------------------------------------------------------- review note (generation)

TIPPING_OFF = re.compile(r"\b(pep|politically|adverse|media|screening|sanction|risk|tamper|fraud|compliance|"
                         r"suspicious|money.laundering|aml)\b", re.I)
RUBRIC_KEYS = ("decision_copied", "action_coverage", "action_owner_due", "customer_safe", "addresses_customer",
               "checker_cites_rules")


def score_note(pred: dict | None, gold: dict, first_name: str) -> dict[str, Any]:
    """Deterministic 6-point rubric (each criterion 0/1). PII-freedom and rule-id-free customer messages
    are already enforced by the ReviewNote schema, so a valid note scores them implicitly."""
    if not pred:
        return {"rubric_score": 0.0, **{k: 0 for k in RUBRIC_KEYS}}
    gold_rules = {a["rule_id"] for a in gold["actions"]}
    pred_rules = [a["rule_id"] for a in pred["actions"]]
    owner_ok = all(ACTION_FOR.get(a["rule_id"], (None, None, None))[0] == a["owner"]
                   and ACTION_FOR[a["rule_id"]][2] == a["due_in_days"] for a in pred["actions"]
                   if a["rule_id"] in ACTION_FOR)
    msg = pred["customer_message"]
    r = {
        "decision_copied": int(pred["decision"] == gold["decision"]),
        "action_coverage": int(set(pred_rules) == gold_rules and len(pred_rules) == len(set(pred_rules))),
        "action_owner_due": int(owner_ok),
        "customer_safe": int(not TIPPING_OFF.search(msg)),
        "addresses_customer": int(first_name.lower() in msg.lower()[:60]),
        "checker_cites_rules": int(all(rid in pred["checker_note"] for rid in gold_rules)),
    }
    return {"rubric_score": round(sum(r.values()) / len(RUBRIC_KEYS), 4), **r}


# ---------------------------------------------------------------- aggregation

def summarise(stage: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    out: dict[str, Any] = {
        "n": n,
        "json_parse_rate_first_pass": round(sum(r["first_pass"]["json_ok"] for r in rows) / n, 4),
        "schema_validity_first_pass": round(sum(r["first_pass"]["valid"] for r in rows) / n, 4),
        "schema_validity_after_repair": round(sum(r["final_valid"] for r in rows) / n, 4),
        "repairs_needed": sum(1 for r in rows if r["repair"]["attempted"]),
        "business_rule_violations_first_pass": sum(r["first_pass"]["rule_violations"] for r in rows),
        "business_rule_violations_final": sum(r["final_rule_violations"] for r in rows),
        **latency_stats([r["latency_s"] for r in rows]),
        "tokens_in": sum(r["tokens_in"] for r in rows),
        "tokens_out": sum(r["tokens_out"] for r in rows),
    }
    out["tokens_in_per_case"] = round(out["tokens_in"] / n, 1)
    out["tokens_out_per_case"] = round(out["tokens_out"] / n, 1)
    s = [r["score"] for r in rows]
    if stage == "kyc_document_extractor":
        tp, fp, fn = (sum(x[k] for x in s) for k in ("tp", "fp", "fn"))
        out.update({f"field_{k}": v for k, v in prf(tp, fp, fn).items() if k in ("precision", "recall", "f1")})
        out["case_macro_f1"] = round(sum(x["f1"] for x in s) / n, 4)
    elif stage == "kyc_risk_classifier":
        out["accuracy"] = round(sum(x["category_correct"] for x in s) / n, 4)
        out["macro_f1"] = macro_f1([(x["pred_category"], x["gold_category"]) for x in s], ("low", "medium", "high"))
        tp, fp, fn = (sum(x[k] for x in s) for k in ("flags_tp", "flags_fp", "flags_fn"))
        out["flag_f1"] = prf(tp, fp, fn)["f1"]
        out["flags_exact_rate"] = round(sum(x["flags_exact"] for x in s) / n, 4)
        out["high_risk_recall"] = _recall(s, "pred_category", "gold_category", "high")
    elif stage == "kyc_compliance_validator":
        out["accuracy"] = round(sum(x["decision_correct"] for x in s) / n, 4)
        out["macro_f1"] = macro_f1([(x["pred_decision"], x["gold_decision"]) for x in s],
                                   ("approve", "approve_with_conditions", "return_to_branch", "refer_to_compliance"))
        tp, fp, fn = (sum(x[k] for x in s) for k in ("rules_tp", "rules_fp", "rules_fn"))
        out.update({f"rule_{k}": v for k, v in prf(tp, fp, fn).items() if k in ("precision", "recall", "f1")})
        out["rules_exact_rate"] = round(sum(x["rules_exact"] for x in s) / n, 4)
    elif stage == "kyc_review_note_writer":
        out["rubric_score"] = round(sum(x["rubric_score"] for x in s) / n, 4)
        for k in RUBRIC_KEYS:
            out[f"rubric_{k}"] = round(sum(x[k] for x in s) / n, 4)
    edge = [r for r in rows if r["is_edge_or_adversarial"]]
    if edge:
        out["edge_cases_correct"] = f"{sum(r['correct'] for r in edge)}/{len(edge)}"
    out["cases_correct"] = f"{sum(r['correct'] for r in rows)}/{n}"
    return out


def _recall(s: list[dict], pk: str, gk: str, label: str) -> float:
    g = [x for x in s if x[gk] == label]
    return round(sum(x[pk] == label for x in g) / len(g), 4) if g else 1.0
