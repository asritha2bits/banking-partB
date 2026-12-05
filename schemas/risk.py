"""Prompt 2 - kyc_risk_classifier: extracted record + screening profile -> risk category."""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from .common import CASE_REF, ISO_DATE, Channel, MonthlyTxnBand, RiskCategory, RiskFlag, StrictModel
from .extractor import ExtractionOutput


class ScreeningResult(StrictModel):
    """Output of the bank's name-screening tool (sanctions / PEP / adverse media)."""

    pep_match: Literal["none", "self", "relative"] = "none"
    adverse_media_hit: bool = False
    sanctions_hit: bool = False


class CustomerProfile(StrictModel):
    country_of_residence: str = Field(min_length=2, max_length=60)
    expected_monthly_txn_band: MonthlyTxnBand
    product: Literal["savings", "salary", "current", "nre_savings", "nro_savings", "minor_savings", "basic_savings"]
    channel: Channel
    is_existing_customer: bool = False
    last_kyc_date: str | None = Field(default=None, pattern=ISO_DATE)
    screening: ScreeningResult


class RiskInput(StrictModel):
    case_ref: str = Field(pattern=CASE_REF)
    extraction: ExtractionOutput
    profile: CustomerProfile


DILIGENCE_FOR = {RiskCategory.LOW: "basic", RiskCategory.MEDIUM: "standard", RiskCategory.HIGH: "enhanced"}
UPDATION_YEARS_FOR = {RiskCategory.LOW: 10, RiskCategory.MEDIUM: 8, RiskCategory.HIGH: 2}
HIGH_TRIGGERS = {RiskFlag.PEP, RiskFlag.PEP_RELATIVE, RiskFlag.HIGH_RISK_JURISDICTION, RiskFlag.ADVERSE_MEDIA}
MEDIUM_TRIGGERS = {
    RiskFlag.CASH_INTENSIVE_BUSINESS,
    RiskFlag.HIGH_VALUE_PROFILE,
    RiskFlag.NON_RESIDENT,
    RiskFlag.INCOMPLETE_PROFILE,
}


class RiskOutput(StrictModel):
    case_ref: str = Field(pattern=CASE_REF)
    risk_category: RiskCategory
    risk_flags: list[RiskFlag] = Field(default_factory=list, max_length=8)
    due_diligence: Literal["basic", "standard", "enhanced"]
    periodic_updation_years: Literal[2, 8, 10]
    senior_management_approval_required: bool
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = Field(min_length=20, max_length=600)

    @model_validator(mode="after")
    def _risk_based_approach(self):
        """Bank X SOP 6.1 (RBI KYC Directions, risk-based approach):

        * any high trigger (PEP, PEP relative, FATF high-risk jurisdiction, adverse media) => HIGH
        * a HIGH customer needs enhanced due diligence, re-KYC every 2 years and senior-management approval
        * MEDIUM => standard diligence, re-KYC every 8 years; LOW => basic diligence, every 10 years
        * a LOW rating is not allowed while any medium trigger is present
        """
        flags = set(self.risk_flags)
        if len(flags) != len(self.risk_flags):
            raise ValueError("risk_flags must not repeat")
        if flags & HIGH_TRIGGERS and self.risk_category is not RiskCategory.HIGH:
            raise ValueError(f"flags {sorted(f.value for f in flags & HIGH_TRIGGERS)} force risk_category=high")
        if self.risk_category is RiskCategory.LOW and flags & MEDIUM_TRIGGERS:
            raise ValueError("a low rating cannot carry medium-risk flags")
        if self.due_diligence != DILIGENCE_FOR[self.risk_category]:
            raise ValueError(f"{self.risk_category.value} risk requires {DILIGENCE_FOR[self.risk_category]} due diligence")
        if self.periodic_updation_years != UPDATION_YEARS_FOR[self.risk_category]:
            raise ValueError(
                f"{self.risk_category.value} risk requires re-KYC every {UPDATION_YEARS_FOR[self.risk_category]} years"
            )
        needs_approval = self.risk_category is RiskCategory.HIGH
        if self.senior_management_approval_required != needs_approval:
            raise ValueError("senior_management_approval_required must be true exactly when risk_category=high")
        return self
