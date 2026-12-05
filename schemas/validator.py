"""Prompt 3 - kyc_compliance_validator: record + risk -> rule violations and a decision."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .common import CASE_REF, ISO_DATE, Decision, RuleId, StrictModel
from .extractor import ExtractionOutput
from .risk import CustomerProfile, RiskOutput


class ValidationInput(StrictModel):
    case_ref: str = Field(pattern=CASE_REF)
    review_date: str = Field(pattern=ISO_DATE)
    extraction: ExtractionOutput
    profile: CustomerProfile
    risk: RiskOutput


class Violation(StrictModel):
    rule_id: RuleId
    severity: Literal["blocking", "advisory"]
    field: str = Field(min_length=2, max_length=80)
    detail: str = Field(min_length=10, max_length=300)


# Which severity each rule carries is fixed by the SOP, not chosen by the model.
RULE_SEVERITY: dict[str, str] = {
    "KYC-R01": "blocking",  # no OVD
    "KYC-R02": "blocking",  # no PAN / Form 60
    "KYC-R03": "blocking",  # OVD expired
    "KYC-R04": "blocking",  # name mismatch (downgraded to advisory for initials/order variants)
    "KYC-R05": "blocking",  # DOB mismatch
    "KYC-R06": "blocking",  # minor without guardian KYC
    "KYC-R07": "blocking",  # foreign national without passport + valid visa
    "KYC-R08": "advisory",  # address on OVD differs from current address
    "KYC-R09": "blocking",  # high risk -> senior management approval
    "KYC-R10": "blocking",  # mandatory profile field missing
    "KYC-R11": "blocking",  # instruction injection / tampering in submission
    "KYC-R12": "advisory",  # periodic updation overdue
}
REFERRAL_RULES = {"KYC-R09", "KYC-R11"}


def expected_decision(violations: list[Violation]) -> Decision:
    ids = {v.rule_id for v in violations}
    if ids & REFERRAL_RULES:
        return Decision.REFER_TO_COMPLIANCE
    if any(v.severity == "blocking" for v in violations):
        return Decision.RETURN_TO_BRANCH
    if violations:
        return Decision.APPROVE_WITH_CONDITIONS
    return Decision.APPROVE


class ValidationOutput(StrictModel):
    case_ref: str = Field(pattern=CASE_REF)
    violations: list[Violation] = Field(default_factory=list, max_length=12)
    decision: Decision
    reviewer_summary: str = Field(min_length=20, max_length=500)

    @model_validator(mode="after")
    def _decision_follows_rulebook(self):
        """Bank X maker-checker rule: the decision is a pure function of the violations.

        referral rule (R09/R11) => refer_to_compliance; else any blocking => return_to_branch;
        else any advisory => approve_with_conditions; else approve.
        """
        seen: set[str] = set()
        for v in self.violations:
            if v.rule_id in seen:
                raise ValueError(f"{v.rule_id} listed twice")
            seen.add(v.rule_id)
            fixed = RULE_SEVERITY[v.rule_id]
            # R04 is the one rule whose severity depends on the evidence (initials vs a different name).
            if v.rule_id != "KYC-R04" and v.severity != fixed:
                raise ValueError(f"{v.rule_id} must have severity={fixed}")
        want = expected_decision(self.violations)
        if self.decision is not want:
            raise ValueError(f"decision must be {want.value} for the listed violations, got {self.decision.value}")
        return self
