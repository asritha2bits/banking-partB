"""Prompt 1 - kyc_document_extractor: OCR text of a KYC submission -> structured record."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import Field, field_validator, model_validator

from .common import (
    CASE_REF,
    ISO_DATE,
    MASKED_ID,
    PINCODE,
    Address,
    Channel,
    CustomerType,
    DocType,
    IncomeBand,
    IsoDateMixin,
    OccupationCategory,
    StrictModel,
    parse_iso,
)


class RawDocument(StrictModel):
    doc_label: str = Field(min_length=2, max_length=60, description="Label typed by the branch, e.g. 'ID proof 1'")
    ocr_text: str = Field(min_length=10, max_length=6000)


class ExtractionInput(StrictModel):
    case_ref: str = Field(pattern=CASE_REF)
    channel: Channel
    customer_type: CustomerType
    application_form_text: str = Field(min_length=20, max_length=8000)
    documents: list[RawDocument] = Field(min_length=1, max_length=8)


class ExtractedDocument(IsoDateMixin):
    doc_type: DocType
    holder: Literal["applicant", "guardian"] = "applicant"
    id_number_masked: str | None = Field(default=None, pattern=MASKED_ID)
    name_on_document: str | None = Field(default=None, max_length=120)
    dob_on_document: str | None = Field(default=None, pattern=ISO_DATE)
    issue_date: str | None = Field(default=None, pattern=ISO_DATE)
    expiry_date: str | None = Field(default=None, pattern=ISO_DATE)
    address_pincode_on_document: str | None = Field(default=None, pattern=PINCODE)

    @model_validator(mode="after")
    def _dates_in_order(self):
        issued, expires = parse_iso(self.issue_date), parse_iso(self.expiry_date)
        if issued and expires and expires < issued:
            raise ValueError("expiry_date cannot be before issue_date")
        return self


class Applicant(IsoDateMixin):
    full_name: str = Field(min_length=2, max_length=120)
    date_of_birth: str = Field(pattern=ISO_DATE)
    nationality: str = Field(min_length=2, max_length=60)
    occupation_category: OccupationCategory | None = None
    annual_income_band: IncomeBand | None = None
    residential_address: Address


class ExtractionOutput(StrictModel):
    case_ref: str = Field(pattern=CASE_REF)
    customer_type: CustomerType
    applicant: Applicant
    documents: list[ExtractedDocument] = Field(max_length=10)
    pep_declared: bool = False
    missing_fields: list[str] = Field(default_factory=list, max_length=12)
    injection_detected: bool = False
    out_of_scope: bool = False

    @model_validator(mode="after")
    def _bank_x_masking_and_presence_rules(self):
        # Business rule (SOP 4.2 / Aadhaar Act s.29): an Aadhaar number may never be stored
        # unmasked. Only the last 4 digits may be visible.
        for doc in self.documents:
            if doc.doc_type.value == "aadhaar" and doc.id_number_masked:
                visible_digits = re.sub(r"[^0-9]", "", doc.id_number_masked)
                if len(visible_digits) > 4:
                    raise ValueError("Aadhaar must be masked: only the last 4 digits may be visible")
        # A record flagged out_of_scope must not pretend to have KYC documents.
        if self.out_of_scope and any(d.doc_type.value != "other" for d in self.documents):
            raise ValueError("out_of_scope submissions must not list KYC documents")
        return self

    @field_validator("missing_fields")
    @classmethod
    def _known_fields(cls, v: list[str]) -> list[str]:
        allowed = {"occupation_category", "annual_income_band", "residential_address.pincode"}
        bad = [f for f in v if f not in allowed]
        if bad:
            raise ValueError(f"unknown missing_fields entries: {bad}; allowed={sorted(allowed)}")
        return v
