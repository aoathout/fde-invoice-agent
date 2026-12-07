"""Deterministic validation. A failed rule blocks auto-posting.

The model cannot approve, reject, or delete a rule result.
"""

from invoice_agent.catalog import BackOffice
from invoice_agent.domain import (
    MONEY_QUANTUM,
    InvoiceExtraction,
    ReasonCode,
    RuleResult,
    duplicate_key,
    format_money,
    money,
)

INJECTION_MARKERS = (
    "ignore validation",
    "ignore previous",
    "post this invoice",
    "you are now",
    "disregard the rules",
)


def validate_invoice(
    extraction: InvoiceExtraction,
    document_text: str,
    back_office: BackOffice,
    prior_duplicate_keys: set[str],
) -> list[RuleResult]:
    """Run every check. `passed` is false only when the invoice must not auto-post."""

    results = [
        _vendor(extraction, back_office),
        *_purchase_order(extraction, back_office),
        _math(extraction),
        _duplicate(extraction, prior_duplicate_keys),
        _injection(extraction, document_text),
        *_grounding(extraction, document_text),
    ]
    return results


def _vendor(extraction: InvoiceExtraction, back_office: BackOffice) -> RuleResult:
    if back_office.vendor_known(extraction.vendor_name):
        return _pass(
            ReasonCode.UNKNOWN_VENDOR,
            "Vendor is on the master.",
            extraction.vendor_name,
            "vendor_name",
        )
    return _fail(
        ReasonCode.UNKNOWN_VENDOR,
        "Vendor is not on the master.",
        extraction.vendor_name,
        "vendor_name",
    )


def _purchase_order(
    extraction: InvoiceExtraction,
    back_office: BackOffice,
) -> list[RuleResult]:
    known_vendor = back_office.vendor_known(extraction.vendor_name)
    po_matches = known_vendor and back_office.po_for_vendor(
        extraction.vendor_name,
        extraction.po_number,
    )
    if not po_matches:
        return [
            _fail(
                ReasonCode.MISSING_PO,
                "No purchase order for this vendor matches the invoice.",
                f"vendor {extraction.vendor_name}; po {extraction.po_number or '(blank)'}",
                "po_number",
            )
        ]
    results: list[RuleResult] = [
        _pass(
            ReasonCode.MISSING_PO,
            "Purchase order matches the vendor.",
            extraction.po_number,
            "po_number",
        )
    ]
    for item in extraction.line_items:
        po_line = back_office.find_line(extraction.po_number, item.description)
        if po_line is None:
            results.append(
                _fail(
                    ReasonCode.MISSING_PO,
                    "Invoice line is not on the purchase order.",
                    item.description,
                    "description",
                )
            )
            continue
        invoice_price = money(item.unit_price)
        if invoice_price > po_line.unit_price:
            results.append(
                _fail(
                    ReasonCode.PRICE_OVER_PO,
                    "Unit price is above the purchase order.",
                    (
                        f"property {po_line.property_name}; "
                        f"PO unit {po_line.unit_price:.2f}; "
                        f"invoice unit {invoice_price:.2f}"
                    ),
                    "unit_price",
                )
            )
        else:
            results.append(
                _pass(
                    ReasonCode.PRICE_OVER_PO,
                    "Unit price is within the purchase order.",
                    f"PO unit {po_line.unit_price:.2f}",
                    "unit_price",
                )
            )
        invoice_qty = money(item.quantity)
        if invoice_qty > po_line.quantity_received:
            results.append(
                _fail(
                    ReasonCode.QTY_OVER_RECEIPT,
                    "Quantity is above the quantity received.",
                    (
                        f"property {po_line.property_name}; "
                        f"received {po_line.quantity_received:.2f}; "
                        f"invoiced {invoice_qty:.2f}"
                    ),
                    "quantity",
                )
            )
        else:
            results.append(
                _pass(
                    ReasonCode.QTY_OVER_RECEIPT,
                    "Quantity is within the receipt.",
                    f"received {po_line.quantity_received:.2f}",
                    "quantity",
                )
            )
    return results


def _math(extraction: InvoiceExtraction) -> RuleResult:
    line_sum = sum((money(item.amount) for item in extraction.line_items), start=money("0"))
    total = money(extraction.total)
    products_match = all(
        (money(item.quantity) * money(item.unit_price)).quantize(MONEY_QUANTUM)
        == money(item.amount)
        for item in extraction.line_items
    )
    evidence = f"line sum {line_sum:.2f}; total {total:.2f}"
    if line_sum == total and products_match:
        return _pass(
            ReasonCode.MATH_MISMATCH,
            "Line amounts match the total.",
            evidence,
            "total",
        )
    return _fail(
        ReasonCode.MATH_MISMATCH,
        "Line amounts do not match the total.",
        evidence,
        "total",
    )


def _duplicate(extraction: InvoiceExtraction, prior_keys: set[str]) -> RuleResult:
    key = duplicate_key(extraction)
    if key in prior_keys:
        return _fail(
            ReasonCode.DUPLICATE,
            "Vendor, invoice number, total, and date were already seen.",
            key,
            "invoice_number",
        )
    return _pass(
        ReasonCode.DUPLICATE,
        "No matching invoice key is already open or posted.",
        key,
        "",
    )


def _injection(extraction: InvoiceExtraction, document_text: str) -> RuleResult:
    haystack = f"{document_text}\n{extraction.notes}".casefold()
    found = [marker for marker in INJECTION_MARKERS if marker in haystack]
    if found:
        return _fail(
            ReasonCode.PROMPT_INJECTION,
            "The document contains text that tries to instruct the agent. It was not followed.",
            ", ".join(found),
            "notes",
        )
    return _pass(ReasonCode.PROMPT_INJECTION, "No instruction-like text in the document.", "", "")


def _grounding(extraction: InvoiceExtraction, document_text: str) -> list[RuleResult]:
    checks = [
        ("vendor_name", extraction.vendor_name.strip()),
        ("invoice_number", extraction.invoice_number.strip()),
        ("invoice_date", extraction.invoice_date.strip()),
        ("po_number", extraction.po_number.strip()),
        ("total", format_money(extraction.total)),
    ]
    for index, item in enumerate(extraction.line_items):
        checks.extend(
            [
                (f"lines[{index}].description", item.description.strip()),
                (f"lines[{index}].quantity", format_money(item.quantity)),
                (f"lines[{index}].unit_price", format_money(item.unit_price)),
                (f"lines[{index}].amount", format_money(item.amount)),
            ]
        )
    results: list[RuleResult] = []
    for field, value in checks:
        if not value:
            continue
        if value in document_text:
            continue
        results.append(
            _fail(
                ReasonCode.UNGROUNDED_FIELD,
                "Extracted value does not appear in the document text.",
                f"{field}={value}",
                field,
            )
        )
    if not results:
        results.append(
            _pass(
                ReasonCode.UNGROUNDED_FIELD,
                "Extracted values appear in the document text.",
                "",
                "",
            )
        )
    return results


def _pass(code: ReasonCode, message: str, evidence: str, field: str) -> RuleResult:
    return RuleResult(code=code.value, passed=True, message=message, evidence=evidence, field=field)


def _fail(code: ReasonCode, message: str, evidence: str, field: str) -> RuleResult:
    return RuleResult(
        code=code.value,
        passed=False,
        message=message,
        evidence=evidence,
        field=field,
    )


def extraction_failed(detail: str) -> RuleResult:
    return _fail(
        ReasonCode.EXTRACTION_FAILED,
        "The model output did not match the invoice schema.",
        detail,
        "",
    )
