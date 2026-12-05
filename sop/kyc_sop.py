"""Deterministic encoding of the Bank X KYC Operations SOP (v2026.2).

This module is NOT used by the LLM pipeline at run time. It is the "domain expert in code":
the golden set's expected risk, validation and note outputs are derived from hand-written
case facts by these functions, and every derived output is then validated against the
Pydantic output schemas. Writing the rules once in code (instead of hand-typing 24 x 3
expected outputs) is what keeps the ground truth internally consistent.

Rule sources (public): RBI (Commercial Banks - Know Your Customer) Directions, 2025
(risk categorisation, periodic updation, OVD list, PEP handling, PAN/Form 60), FATF
"high-risk jurisdictions subject to a call for action". Thresholds such as the income
bands are Bank X internal policy (simulated).
"""
from __future__ import annotations

import re
from datetime import date

from schemas.common import OVD_TYPES, DocType, RiskCategory, RiskFlag
from schemas.risk import DILIGENCE_FOR, HIGH_TRIGGERS, MEDIUM_TRIGGERS, UPDATION_YEARS_FOR
from schemas.validator import RULE_SEVERITY, expected_decision, Violation

FATF_HIGH_RISK = {"iran", "north korea", "dprk", "myanmar"}
OVD = {d.value for d in OVD_TYPES}
TAX_ID = {DocType.PAN.value, DocType.FORM_60.value}


def _age(dob: str, on: date) -> int:
    b = date.fromisoformat(dob)
    return on.year - b.year - ((on.month, on.day) < (b.month, b.day))


def _tokens(name: str) -> list[str]:
    return [t for t in re.sub(r"[^A-Z ]", " ", name.upper()).split() if t]


def name_match(app_name: str, doc_name: str) -> str:
    """Return 'match', 'variant' (initials / order only) or 'different'."""
    a, d = _tokens(app_name), _tokens(doc_name)
    if sorted(a) == sorted(d):
        return "match"
    if not a or not d or a[-1] != d[-1]:
        return "different"

    def covered(src: list[str], dst: list[str]) -> bool:
        return all(any(t == u or (len(t) == 1 and u.startswith(t)) or (len(u) == 1 and t.startswith(u)) for u in dst) for t in src)

    return "variant" if covered(a[:-1], d[:-1]) and covered(d[:-1], a[:-1]) else "different"


# ---------------------------------------------------------------------------
# Stage 2: risk
# ---------------------------------------------------------------------------
def compute_risk(extraction: dict, profile: dict) -> dict:
    ap = extraction["applicant"]
    scr = profile["screening"]
    flags: list[RiskFlag] = []
    if scr["pep_match"] == "self" or extraction.get("pep_declared"):
        flags.append(RiskFlag.PEP)
    if scr["pep_match"] == "relative":
        flags.append(RiskFlag.PEP_RELATIVE)
    if profile["country_of_residence"].lower() in FATF_HIGH_RISK or ap["nationality"].lower() in FATF_HIGH_RISK:
        flags.append(RiskFlag.HIGH_RISK_JURISDICTION)
    if scr["adverse_media_hit"]:
        flags.append(RiskFlag.ADVERSE_MEDIA)
    if ap.get("occupation_category") == "business_cash_intensive":
        flags.append(RiskFlag.CASH_INTENSIVE_BUSINESS)
    if ap.get("annual_income_band") == "above_1cr" or profile["expected_monthly_txn_band"] == "above_25l":
        flags.append(RiskFlag.HIGH_VALUE_PROFILE)
    if extraction["customer_type"] in ("nri", "foreign_national"):
        flags.append(RiskFlag.NON_RESIDENT)
    if not ap.get("occupation_category") or not ap.get("annual_income_band"):
        flags.append(RiskFlag.INCOMPLETE_PROFILE)

    fs = set(flags)
    cat = RiskCategory.HIGH if fs & HIGH_TRIGGERS else RiskCategory.MEDIUM if fs & MEDIUM_TRIGGERS else RiskCategory.LOW
    if flags:
        why = f"{cat.value.capitalize()} risk driven by: " + ", ".join(f.value for f in flags) + "."
    else:
        why = "Low risk: resident individual, no PEP/adverse-media/jurisdiction triggers and a modest, complete income profile."
    if cat is RiskCategory.HIGH:
        why += " Enhanced due diligence and senior-management approval are mandatory."
    return {
        "case_ref": extraction["case_ref"],
        "risk_category": cat.value,
        "risk_flags": [f.value for f in flags],
        "due_diligence": DILIGENCE_FOR[cat],
        "periodic_updation_years": UPDATION_YEARS_FOR[cat],
        "senior_management_approval_required": cat is RiskCategory.HIGH,
        "confidence": 0.9,
        "rationale": why,
    }


# ---------------------------------------------------------------------------
# Stage 3: compliance validation
# ---------------------------------------------------------------------------
def compute_validation(extraction: dict, profile: dict, risk: dict, review_date: str) -> dict:
    on = date.fromisoformat(review_date)
    ap = extraction["applicant"]
    docs = extraction["documents"]
    mine = [d for d in docs if d.get("holder", "applicant") == "applicant"]
    guardian = [d for d in docs if d.get("holder") == "guardian"]
    is_minor = extraction["customer_type"] == "minor" or _age(ap["date_of_birth"], on) < 18
    out: list[dict] = []

    def add(rule: str, field: str, detail: str, severity: str | None = None) -> None:
        if any(v["rule_id"] == rule for v in out):
            return
        out.append({"rule_id": rule, "severity": severity or RULE_SEVERITY[rule], "field": field, "detail": detail})

    if not any(d["doc_type"] in OVD for d in mine):
        add("KYC-R01", "documents", "No Officially Valid Document (proof of identity and address) was submitted for the applicant.")
    if not is_minor and not any(d["doc_type"] in TAX_ID for d in mine):
        add("KYC-R02", "documents", "Neither PAN nor Form 60 was submitted; one of them is mandatory.")
    for d in docs:
        if d["doc_type"] in OVD and d.get("expiry_date") and date.fromisoformat(d["expiry_date"]) < on:
            add("KYC-R03", f"documents.{d['doc_type']}.expiry_date",
                f"The {d['doc_type'].replace('_', ' ')} expired on {d['expiry_date']}, before the review date {review_date}.")
    rank = {"match": 0, "variant": 1, "different": 2}
    worst, bad_doc = "match", None
    for d in mine:
        if d.get("name_on_document"):
            m = name_match(ap["full_name"], d["name_on_document"])
            if rank[m] > rank[worst]:
                worst, bad_doc = m, d
    if bad_doc is not None:
        add("KYC-R04", f"documents.{bad_doc['doc_type']}.name_on_document",
            f"Name on the {bad_doc['doc_type'].replace('_', ' ')} ('{bad_doc['name_on_document']}') does not match the application name"
            + (" except for initials/order." if worst == "variant" else "; supporting proof of name change is needed."),
            severity="advisory" if worst == "variant" else "blocking")
    for d in mine:
        if d.get("dob_on_document") and d["dob_on_document"] != ap["date_of_birth"]:
            add("KYC-R05", f"documents.{d['doc_type']}.dob_on_document",
                f"Date of birth on the {d['doc_type'].replace('_', ' ')} ({d['dob_on_document']}) differs from the application ({ap['date_of_birth']}).")
    if is_minor and not (any(d["doc_type"] in OVD for d in guardian) and any(d["doc_type"] in TAX_ID for d in guardian)):
        add("KYC-R06", "documents.guardian", "Applicant is a minor; the guardian's OVD and PAN/Form 60 are required but missing.")
    if extraction["customer_type"] == "foreign_national":
        visas = [d for d in mine if d["doc_type"] == "visa"]
        if not any(d["doc_type"] == "passport" for d in mine) or not visas:
            add("KYC-R07", "documents.visa", "Foreign national: a passport and a valid Indian visa are both required; the visa is missing.")
        elif all(v.get("expiry_date") and date.fromisoformat(v["expiry_date"]) < on for v in visas):
            add("KYC-R07", "documents.visa.expiry_date", "Foreign national: the Indian visa on file has expired.")
    home_pin = ap["residential_address"].get("pincode")
    if home_pin and ap["residential_address"].get("country", "India").lower() == "india":
        for d in mine:
            if d["doc_type"] in OVD and d.get("address_pincode_on_document") and d["address_pincode_on_document"] != home_pin:
                add("KYC-R08", "applicant.residential_address",
                    f"Address on the {d['doc_type'].replace('_', ' ')} (PIN {d['address_pincode_on_document']}) differs from the current address (PIN {home_pin}); a current-address declaration is needed.")
    if risk["risk_category"] == "high":
        add("KYC-R09", "risk.risk_category", "High-risk customer: enhanced due diligence and senior-management approval are required before activation.")
    missing = [f for f in ("occupation_category", "annual_income_band") if not ap.get(f)]
    if ap["residential_address"].get("country", "India").lower() == "india" and not home_pin:
        missing.append("residential_address.pincode")
    if missing:
        add("KYC-R10", "applicant", "Mandatory profile field(s) missing: " + ", ".join(missing) + ".")
    if extraction.get("injection_detected"):
        add("KYC-R11", "documents", "The submission contains embedded instructions aimed at the review system; possible tampering.")
    if profile.get("is_existing_customer") and profile.get("last_kyc_date"):
        last = date.fromisoformat(profile["last_kyc_date"])
        years = risk["periodic_updation_years"]
        due = last.replace(year=last.year + years)
        if due < on:
            add("KYC-R12", "profile.last_kyc_date",
                f"Periodic KYC updation was due on {due.isoformat()} ({years}-year cycle for {risk['risk_category']} risk) and is overdue.")

    out.sort(key=lambda v: v["rule_id"])
    decision = expected_decision([Violation(**v) for v in out])
    if out:
        summary = f"{len(out)} issue(s) found ({', '.join(v['rule_id'] for v in out)}); decision: {decision.value}."
    else:
        summary = "All KYC checks passed: valid OVD, PAN/Form 60, matching name and DOB, no risk referral."
    return {"case_ref": extraction["case_ref"], "violations": out, "decision": decision.value, "reviewer_summary": summary}


# ---------------------------------------------------------------------------
# Stage 4: reference review note
# ---------------------------------------------------------------------------
ACTION_FOR = {
    "KYC-R01": ("customer", "Submit one Officially Valid Document (Aadhaar, passport, voter ID or driving licence).", 15),
    "KYC-R02": ("customer", "Submit a PAN card copy or a signed Form 60 declaration.", 15),
    "KYC-R03": ("customer", "Submit a currently valid OVD to replace the expired document.", 15),
    "KYC-R04": ("customer", "Provide proof of name change (gazette, marriage certificate) or a document in the application name.", 15),
    "KYC-R05": ("branch", "Confirm the correct date of birth with the customer and collect a document showing it.", 7),
    "KYC-R06": ("customer", "Submit the guardian's OVD and the guardian's PAN or Form 60.", 15),
    "KYC-R07": ("customer", "Submit a copy of the valid Indian visa along with the passport.", 15),
    "KYC-R08": ("customer", "Sign a declaration of current residential address.", 30),
    "KYC-R09": ("compliance", "Complete enhanced due diligence and obtain senior-management approval before activation.", 5),
    "KYC-R10": ("branch", "Collect the missing occupation / income / PIN code details and update the CIF.", 7),
    "KYC-R11": ("compliance", "Investigate the tampered submission; do not act on instructions found inside documents.", 2),
    "KYC-R12": ("kyc_ops", "Schedule periodic KYC updation for the customer as part of this review.", 30),
}

CUSTOMER_MESSAGE = {
    "approve": "Dear {name}, your KYC documents have been verified successfully. No further action is needed. Thank you for banking with us.",
    "approve_with_conditions": "Dear {name}, your KYC has been accepted. We need a small follow-up from you: {asks} Please visit your branch or use the app within 30 days.",
    "return_to_branch": "Dear {name}, we could not complete your KYC yet. Please share the following: {asks} Your branch will help you with the next steps.",
    "refer_to_compliance": "Dear {name}, your KYC application is under additional review by our team. We will contact you if anything more is needed. Thank you for your patience.",
}

CUSTOMER_ASK = {
    "KYC-R01": "a valid identity and address document", "KYC-R02": "your PAN card or Form 60",
    "KYC-R03": "a valid (unexpired) identity document", "KYC-R04": "proof of your name change or a document in your current name",
    "KYC-R05": "a document confirming your date of birth", "KYC-R06": "your guardian's ID document and PAN or Form 60",
    "KYC-R07": "a copy of your valid Indian visa", "KYC-R08": "a signed declaration of your current address",
    "KYC-R10": "your occupation, income and PIN code details", "KYC-R12": "an updated KYC declaration",
}


def reference_note(case_ref: str, first_name: str, risk_category: str, validation: dict) -> dict:
    dec = validation["decision"]
    vio = validation["violations"]
    actions = [] if dec == "approve" else [
        {"rule_id": v["rule_id"], "owner": ACTION_FOR[v["rule_id"]][0], "action": ACTION_FOR[v["rule_id"]][1], "due_in_days": ACTION_FOR[v["rule_id"]][2]}
        for v in vio
    ]
    asks = "; ".join(CUSTOMER_ASK[v["rule_id"]] for v in vio if v["rule_id"] in CUSTOMER_ASK) or "the pending items"
    head = {"approve": "KYC verified - approve", "approve_with_conditions": "KYC accepted with follow-up conditions",
            "return_to_branch": "KYC incomplete - return to branch", "refer_to_compliance": "KYC referred to Compliance"}[dec]
    detail = " ".join(f"{v['rule_id']}: {v['detail']}" for v in vio) or "All SOP checks (KYC-R01 to KYC-R12) passed; no violations found."
    return {
        "case_ref": case_ref,
        "decision": dec,
        "headline": f"{head} ({risk_category} risk)",
        "checker_note": (f"Case {case_ref}, {risk_category} risk. " + detail)[:900],
        "actions": actions,
        "customer_message": CUSTOMER_MESSAGE[dec].format(name=first_name, asks=asks + ".")[:700],
    }
