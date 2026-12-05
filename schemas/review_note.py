"""Prompt 4 - kyc_review_note_writer: validation result -> checker note + customer message."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import Field, model_validator

from .common import CASE_REF, Decision, RiskCategory, RuleId, StrictModel
from .validator import ValidationOutput

FULL_AADHAAR = re.compile(r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)")
FULL_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
INTERNAL_RULE = re.compile(r"KYC-R\d{2}")


class NoteInput(StrictModel):
    case_ref: str = Field(pattern=CASE_REF)
    customer_first_name: str = Field(min_length=1, max_length=40)
    risk_category: RiskCategory
    validation: ValidationOutput


class ActionItem(StrictModel):
    rule_id: RuleId
    owner: Literal["branch", "customer", "compliance", "kyc_ops"]
    action: str = Field(min_length=10, max_length=220)
    due_in_days: int = Field(ge=1, le=30)


class ReviewNote(StrictModel):
    case_ref: str = Field(pattern=CASE_REF)
    decision: Decision
    headline: str = Field(min_length=10, max_length=120)
    checker_note: str = Field(min_length=60, max_length=900)
    actions: list[ActionItem] = Field(default_factory=list, max_length=12)
    customer_message: str = Field(min_length=40, max_length=700)

    @model_validator(mode="after")
    def _no_pii_and_actions_cover_rules(self):
        text = " ".join([self.headline, self.checker_note, self.customer_message] + [a.action for a in self.actions])
        # Business rule (Bank X data-protection policy): notes are shared over e-mail / SMS, so
        # they must never carry a full Aadhaar or PAN number.
        if FULL_AADHAAR.search(text) or FULL_PAN.search(text):
            raise ValueError("note contains a full Aadhaar/PAN number")
        # Customers must never see internal rule ids.
        if INTERNAL_RULE.search(self.customer_message):
            raise ValueError("customer_message must not quote internal KYC rule ids")
        if self.decision is Decision.APPROVE and self.actions:
            raise ValueError("a clean approval must not carry actions")
        if self.decision is not Decision.APPROVE and not self.actions:
            raise ValueError("every non-approve decision needs at least one action")
        return self
