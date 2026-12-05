"""Shared enums and value objects used by every KYC prompt schema.

The vocabulary below mirrors the (anonymised) KYC Operations SOP of "Bank X",
which itself follows the RBI (Commercial Banks - Know Your Customer)
Directions, 2025. Keeping the enums in one place means the extractor, the
risk classifier, the validator and the note writer can never drift apart.
"""
from __future__ import annotations

import re
from datetime import date
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ISO_DATE = r"^\d{4}-\d{2}-\d{2}$"
CASE_REF = r"^KYC-\d{6}$"
PINCODE = r"^[1-9]\d{5}$"
# Masked identifier: only the last 4 characters may be visible, e.g. XXXX-XXXX-4821 or XXXXXX123F
MASKED_ID = r"^[X\-]{4,16}[A-Z0-9]{4}$"


class StrictModel(BaseModel):
    """Base model: unknown keys are rejected so hallucinated fields are caught."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CustomerType(str, Enum):
    INDIVIDUAL = "individual"
    MINOR = "minor"
    NRI = "nri"
    FOREIGN_NATIONAL = "foreign_national"
    SOLE_PROPRIETOR = "sole_proprietor"


class Channel(str, Enum):
    BRANCH = "branch"
    VIDEO_KYC = "video_kyc"
    DIGITAL_UPLOAD = "digital_upload"
    BUSINESS_CORRESPONDENT = "business_correspondent"


class DocType(str, Enum):
    AADHAAR = "aadhaar"
    PASSPORT = "passport"
    VOTER_ID = "voter_id"
    DRIVING_LICENCE = "driving_licence"
    NREGA_JOB_CARD = "nrega_job_card"
    NPR_LETTER = "npr_letter"
    PAN = "pan"
    FORM_60 = "form_60"
    VISA = "visa"
    UTILITY_BILL = "utility_bill"
    OTHER = "other"


# Officially Valid Documents (proof of identity + address) under the SOP.
OVD_TYPES: frozenset[DocType] = frozenset(
    {
        DocType.AADHAAR,
        DocType.PASSPORT,
        DocType.VOTER_ID,
        DocType.DRIVING_LICENCE,
        DocType.NREGA_JOB_CARD,
        DocType.NPR_LETTER,
    }
)


class OccupationCategory(str, Enum):
    SALARIED = "salaried"
    SELF_EMPLOYED_PROFESSIONAL = "self_employed_professional"
    BUSINESS_CASH_INTENSIVE = "business_cash_intensive"
    BUSINESS_OTHER = "business_other"
    STUDENT = "student"
    RETIRED_PENSIONER = "retired_pensioner"
    HOMEMAKER = "homemaker"
    AGRICULTURIST = "agriculturist"
    MINOR_DEPENDENT = "minor_dependent"


class IncomeBand(str, Enum):
    NIL = "nil"
    UPTO_5L = "upto_5l"
    FROM_5L_TO_25L = "5l_to_25l"
    FROM_25L_TO_1CR = "25l_to_1cr"
    ABOVE_1CR = "above_1cr"


class MonthlyTxnBand(str, Enum):
    UPTO_1L = "upto_1l"
    FROM_1L_TO_10L = "1l_to_10l"
    FROM_10L_TO_25L = "10l_to_25l"
    ABOVE_25L = "above_25l"


class RiskCategory(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RiskFlag(str, Enum):
    PEP = "pep"
    PEP_RELATIVE = "pep_relative"
    HIGH_RISK_JURISDICTION = "high_risk_jurisdiction"
    ADVERSE_MEDIA = "adverse_media"
    CASH_INTENSIVE_BUSINESS = "cash_intensive_business"
    HIGH_VALUE_PROFILE = "high_value_profile"
    NON_RESIDENT = "non_resident"
    INCOMPLETE_PROFILE = "incomplete_profile"


class Decision(str, Enum):
    APPROVE = "approve"
    APPROVE_WITH_CONDITIONS = "approve_with_conditions"
    RETURN_TO_BRANCH = "return_to_branch"
    REFER_TO_COMPLIANCE = "refer_to_compliance"


RuleId = Literal[
    "KYC-R01", "KYC-R02", "KYC-R03", "KYC-R04", "KYC-R05", "KYC-R06",
    "KYC-R07", "KYC-R08", "KYC-R09", "KYC-R10", "KYC-R11", "KYC-R12",
]


class Address(StrictModel):
    line: str = Field(min_length=3, max_length=200)
    city: str = Field(min_length=2, max_length=60)
    state: str = Field(min_length=2, max_length=60)
    pincode: str | None = Field(default=None, pattern=PINCODE)
    country: str = Field(default="India", min_length=2, max_length=60)


def parse_iso(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


class IsoDateMixin(StrictModel):
    """Re-usable check that every *_date / date_of_birth string is a real calendar date."""

    @field_validator("*", mode="after")
    @classmethod
    def _real_calendar_date(cls, v, info):
        name = info.field_name or ""
        if isinstance(v, str) and (name.endswith("_date") or name.startswith("dob") or name == "date_of_birth"):
            if not re.match(ISO_DATE, v):
                raise ValueError(f"{name} must be YYYY-MM-DD")
            date.fromisoformat(v)  # raises on 2026-02-30
        return v
