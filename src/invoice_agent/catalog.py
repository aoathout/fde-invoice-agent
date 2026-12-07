"""Synthetic Cedar Ridge back office and the demo invoice cases.

Every invoice in `samples/cases.json` is authored for this repo. None of it
comes from FATURA or from the unlicensed OCR dataset.
"""

import json
from dataclasses import dataclass
from decimal import Decimal

from invoice_agent.domain import (
    InvoiceExtraction,
    LineItem,
    format_money,
    money,
    norm_text,
)
from invoice_agent.paths import repo_root
from invoice_agent.pdftext import render_pdf

BACK_OFFICE_PATH = repo_root() / "samples" / "back_office.json"
CASES_PATH = repo_root() / "samples" / "cases.json"
SAMPLE_HEADER = (
    "CEDAR RIDGE PROPERTY MANAGEMENT",
    "INVOICE",
)


@dataclass(frozen=True)
class POLine:
    po_number: str
    vendor_name: str
    property_name: str
    description: str
    quantity: Decimal
    unit_price: Decimal
    quantity_received: Decimal


@dataclass(frozen=True)
class BackOffice:
    vendors: dict[str, str]
    lines: dict[tuple[str, str], POLine]
    po_numbers_for_vendor: dict[str, set[str]]

    def vendor_known(self, name: str) -> bool:
        return norm_text(name) in self.vendors

    def po_for_vendor(self, vendor_name: str, po_number: str) -> bool:
        return po_number in self.po_numbers_for_vendor.get(norm_text(vendor_name), set())

    def find_line(self, po_number: str, description: str) -> POLine | None:
        return self.lines.get((po_number, norm_text(description)))

    def po_lines_for(self, po_number: str) -> list[dict[str, str]]:
        rows = [line for (number, _), line in self.lines.items() if number == po_number]
        return [
            {
                "po_number": line.po_number,
                "vendor_name": line.vendor_name,
                "property": line.property_name,
                "description": line.description,
                "quantity": f"{line.quantity:.2f}",
                "unit_price": f"{line.unit_price:.2f}",
                "quantity_received": f"{line.quantity_received:.2f}",
            }
            for line in rows
        ]


@dataclass(frozen=True)
class DemoCase:
    case_id: str
    filename: str
    expected: InvoiceExtraction
    recorded: InvoiceExtraction
    document_lines: list[str]
    expected_action: str
    expected_reason_codes: list[str]

    def pdf_bytes(self) -> bytes:
        return render_pdf(self.document_lines)

    def document_text(self) -> str:
        return "\n".join(self.document_lines)


def load_back_office() -> BackOffice:
    payload = json.loads(BACK_OFFICE_PATH.read_text(encoding="utf-8"))
    vendors = {norm_text(str(row["name"])): str(row["name"]) for row in payload["vendors"]}
    received = {
        (str(row["po_number"]), norm_text(str(row["description"]))): money(
            str(row["quantity_received"])
        )
        for row in payload["receipts"]
    }
    lines: dict[tuple[str, str], POLine] = {}
    po_numbers: dict[str, set[str]] = {}
    for purchase_order in payload["purchase_orders"]:
        po_number = str(purchase_order["po_number"])
        vendor_name = str(purchase_order["vendor_name"])
        property_name = str(purchase_order["property"])
        po_numbers.setdefault(norm_text(vendor_name), set()).add(po_number)
        for raw_line in purchase_order["lines"]:
            description = str(raw_line["description"])
            key = (po_number, norm_text(description))
            lines[key] = POLine(
                po_number=po_number,
                vendor_name=vendor_name,
                property_name=property_name,
                description=description,
                quantity=money(str(raw_line["quantity"])),
                unit_price=money(str(raw_line["unit_price"])),
                quantity_received=received.get(key, Decimal("0.00")),
            )
    return BackOffice(vendors=vendors, lines=lines, po_numbers_for_vendor=po_numbers)


def load_cases() -> list[DemoCase]:
    payload = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    return [_case(row) for row in payload["cases"]]


def case_by_filename(filename: str) -> DemoCase | None:
    for case in load_cases():
        if case.filename == filename:
            return case
    return None


def _object_list(value: object) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise ValueError("expected a list of objects")
    rows: list[dict[str, object]] = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("expected an object")
        rows.append({str(key): item[key] for key in item})
    return rows


def _string_list(value: object) -> list[str]:
    if not isinstance(value, list):
        raise ValueError("expected a list of strings")
    return [str(item) for item in value]


def _extraction(row: dict[str, object], overrides: dict[str, object]) -> InvoiceExtraction:
    lines = [
        LineItem(
            description=str(item["description"]),
            quantity=format_money(str(item["quantity"])),
            unit_price=format_money(str(item["unit_price"])),
            amount=format_money(str(item["amount"])),
        )
        for item in _object_list(row["lines"])
    ]
    extra = _string_list(row["extra_lines"])
    data: dict[str, object] = {
        "vendor_name": str(row["vendor_name"]),
        "invoice_number": str(row["invoice_number"]),
        "invoice_date": str(row["invoice_date"]),
        "po_number": str(row["po_number"]),
        "total": format_money(str(row["total"])),
        "line_items": [item.model_dump() for item in lines],
        "notes": " ".join(extra),
    }
    data.update(overrides)
    return InvoiceExtraction.model_validate(data)


def _case(row: dict[str, object]) -> DemoCase:
    overrides = row.get("recorded_overrides", {})
    if not isinstance(overrides, dict):
        raise ValueError(f"{row.get('id')} recorded_overrides must be an object")
    expected = _extraction(row, {})
    recorded = _extraction(row, overrides)
    return DemoCase(
        case_id=str(row["id"]),
        filename=str(row["filename"]),
        expected=expected,
        recorded=recorded,
        document_lines=_document_lines(expected, _string_list(row["extra_lines"])),
        expected_action=str(row["expected_action"]),
        expected_reason_codes=sorted(_string_list(row["expected_reason_codes"])),
    )


def _document_lines(extraction: InvoiceExtraction, extra_lines: list[str]) -> list[str]:
    lines = [
        *SAMPLE_HEADER,
        f"Vendor: {extraction.vendor_name}",
        f"Invoice number: {extraction.invoice_number}",
        f"Invoice date: {extraction.invoice_date}",
        f"PO: {extraction.po_number}",
    ]
    for item in extraction.line_items:
        lines.append(
            "Line: "
            f"{item.description} | qty {item.quantity} | "
            f"unit {item.unit_price} | amount {item.amount}"
        )
    lines.append(f"Total: {extraction.total}")
    lines.extend(extra_lines)
    return lines
