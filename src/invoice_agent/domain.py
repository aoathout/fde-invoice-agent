"""Invoice schema, reason codes, and review states.

The model fills `InvoiceExtraction`. Deterministic rules decide the state.
"""

from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

MONEY_QUANTUM = Decimal("0.01")
CURRENCY_USD = "USD"


class InvoiceState(StrEnum):
    NEEDS_REVIEW = "needs_review"
    POSTED = "posted"
    REJECTED = "rejected"


class ReasonCode(StrEnum):
    UNKNOWN_VENDOR = "UNKNOWN_VENDOR"
    MISSING_PO = "MISSING_PO"
    QTY_OVER_RECEIPT = "QTY_OVER_RECEIPT"
    PRICE_OVER_PO = "PRICE_OVER_PO"
    MATH_MISMATCH = "MATH_MISMATCH"
    DUPLICATE = "DUPLICATE"
    PROMPT_INJECTION = "PROMPT_INJECTION"
    UNGROUNDED_FIELD = "UNGROUNDED_FIELD"
    EXTRACTION_FAILED = "EXTRACTION_FAILED"


class LineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    quantity: str
    unit_price: str
    amount: str


class InvoiceExtraction(BaseModel):
    """Schema the extractor must return. Extra keys are rejected."""

    model_config = ConfigDict(extra="forbid")

    vendor_name: str
    invoice_number: str
    invoice_date: str
    po_number: str = ""
    currency: str = CURRENCY_USD
    total: str
    line_items: list[LineItem]
    notes: str = ""


class RuleResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    passed: bool
    message: str
    evidence: str
    field: str = ""


class LedgerLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account: str
    side: str
    amount: str


class LedgerEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_ref: str
    memo: str
    amount: str
    lines: list[LedgerLine]


class AuditEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    seq: int
    actor: str
    action: str
    payload: dict[str, object]
    event_hash: str
    created_at: str


class InvoiceDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    filename: str
    sha256: str
    state: str
    plain_text: str
    extraction: InvoiceExtraction | None
    rules: list[RuleResult]
    po_lines: list[dict[str, str]]
    ledger: LedgerEntry | None
    audit: list[AuditEvent]
    duplicate_of_id: int | None = None


class InvoiceSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: int
    filename: str
    state: str
    vendor_name: str
    invoice_number: str
    total: str
    reason_codes: list[str]


class QuickBooksBill(BaseModel):
    """A local stand-in for a QuickBooks Bill payload. Nothing is sent to Intuit."""

    model_config = ConfigDict(extra="forbid")

    vendor_name: str
    doc_number: str
    txn_date: str
    total: str
    private_note: str
    lines: list[dict[str, str]] = Field(default_factory=list)


def money(value: str) -> Decimal:
    """Parse a money or quantity string and quantize to cents."""

    return Decimal(value).quantize(MONEY_QUANTUM)


def format_money(value: str) -> str:
    return f"{money(value):.2f}"


def norm_text(value: str) -> str:
    return " ".join(value.casefold().split())


def failed_reason_codes(rules: list[RuleResult]) -> list[str]:
    codes = {rule.code for rule in rules if not rule.passed}
    return sorted(codes)


def duplicate_key(extraction: InvoiceExtraction) -> str:
    return "|".join(
        [
            norm_text(extraction.vendor_name),
            norm_text(extraction.invoice_number),
            format_money(extraction.total),
            extraction.invoice_date.strip(),
        ]
    )
