"""Versioned gold-set rows. One JSON object per line."""

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from invoice_agent.constants import SYNTHETIC_MARKER

GOLD_SCHEMA_VERSION = 1


class GoldLineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    quantity: str
    unit_price: str
    amount: str


class ExpectedExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vendor_name: str
    invoice_number: str
    invoice_date: str
    po_number: str = ""
    currency: str = "USD"
    total: str
    line_items: list[GoldLineItem]
    notes: str = ""


class ExpectedDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal["post", "review", "reject"]
    reason_codes: list[str]


class GoldInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: str
    document_name: str


class GoldCase(BaseModel):
    """One labeled case. Placeholder rows are synthetic and are not scored."""

    model_config = ConfigDict(extra="forbid")

    schema_version: int = Field(description="Gold file schema version.")
    id: str
    synthetic: bool
    placeholder: bool
    split: Literal["gold"]
    notes: str
    input: GoldInput
    expected_extraction: ExpectedExtraction
    expected_decision: ExpectedDecision

    @model_validator(mode="after")
    def placeholder_is_marked(self) -> Self:
        if self.schema_version != GOLD_SCHEMA_VERSION:
            raise ValueError(f"unsupported gold schema version: {self.schema_version}")
        if self.placeholder and not self.synthetic:
            raise ValueError("placeholder cases must be synthetic")
        if self.placeholder and SYNTHETIC_MARKER not in self.notes:
            raise ValueError(f"placeholder notes must include {SYNTHETIC_MARKER}")
        return self


class CaseScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    skipped: bool
    passed: bool | None
    reason: str


class EvalReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gold_file: str
    case_count: int
    skipped_placeholders: int
    scored: int
    correct_fields: int
    total_fields: int
    decision_matches: int
    escaped_bad_invoices: int
    cases: list[CaseScore]


class BaselineFile(BaseModel):
    """Committed counts. A run that drifts from these counts fails the check."""

    model_config = ConfigDict(extra="forbid")

    gold_file: str
    case_count: int
    skipped_placeholders: int
    scored: int
    correct_fields: int
    total_fields: int
    decision_matches: int
    escaped_bad_invoices: int
    note: str
