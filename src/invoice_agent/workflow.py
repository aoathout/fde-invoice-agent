"""Intake, decision, and human review.

Auto-post happens only when every rule passes. Approve and reject are human
actions and are written to the audit chain before the journal changes.
"""

from hashlib import sha256

from invoice_agent.catalog import BackOffice, DemoCase, load_back_office, load_cases
from invoice_agent.domain import (
    InvoiceExtraction,
    InvoiceState,
    InvoiceSummary,
    QuickBooksBill,
    ReasonCode,
    failed_reason_codes,
    format_money,
)
from invoice_agent.extract import PROMPT_VERSION, extract_invoice
from invoice_agent.llm import LLMClient, request_hash
from invoice_agent.pdftext import plain_text
from invoice_agent.rules import extraction_failed, validate_invoice
from invoice_agent.store import EXPENSE_ACCOUNT, Store, StoredInvoice

ACTOR_SYSTEM = "system"
ACTOR_REVIEWER = "reviewer"
ACTION_INTAKE = "intake"
ACTION_EXTRACTION = "extraction"
ACTION_DECISION = "decision"
ACTION_POST = "post"
ACTION_APPROVE = "human_approve"
ACTION_REJECT = "human_reject"
ACTION_EDIT = "human_edit"


class WorkflowError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        self.status_code = status_code
        self.detail = detail
        super().__init__(detail)


def ingest_bytes(
    store: Store,
    client: LLMClient,
    *,
    model: str,
    filename: str,
    data: bytes,
    back_office: BackOffice | None = None,
) -> StoredInvoice:
    if not data:
        raise WorkflowError(400, "empty file")
    office = back_office if back_office is not None else load_back_office()
    digest = sha256(data).hexdigest()
    existing = store.get_by_sha(digest)
    if existing is not None:
        return existing
    text = plain_text(filename, data)
    extraction, request, error = extract_invoice(text, client, model=model)
    if extraction is None:
        rules = [extraction_failed(error or "unreadable model output")]
        state = InvoiceState.NEEDS_REVIEW.value
    else:
        rules = validate_invoice(
            extraction,
            text,
            office,
            store.duplicate_keys(exclude_sha=digest),
        )
        state = (
            InvoiceState.POSTED.value
            if all(rule.passed for rule in rules)
            else InvoiceState.NEEDS_REVIEW.value
        )
    invoice = store.insert_invoice(
        sha256_hex=digest,
        filename=filename,
        body=data,
        plain_text=text,
        state=state,
        extraction=extraction,
        rules=rules,
    )
    store.append_audit(
        invoice.id,
        actor=ACTOR_SYSTEM,
        action=ACTION_INTAKE,
        payload={"filename": filename, "sha256": digest},
    )
    store.append_audit(
        invoice.id,
        actor=ACTOR_SYSTEM,
        action=ACTION_EXTRACTION,
        payload={
            "prompt_version": PROMPT_VERSION,
            "request_hash": request_hash(request),
            "model": model,
            "parsed": extraction is not None,
        },
    )
    store.append_audit(
        invoice.id,
        actor=ACTOR_SYSTEM,
        action=ACTION_DECISION,
        payload={
            "state": state,
            "reason_codes": failed_reason_codes(rules),
        },
    )
    if state == InvoiceState.POSTED.value:
        store.post_journal(invoice)
        store.append_audit(
            invoice.id,
            actor=ACTOR_SYSTEM,
            action=ACTION_POST,
            payload={"source_ref": digest},
        )
    return invoice


def approve(store: Store, invoice_id: int, *, actor: str = ACTOR_REVIEWER) -> StoredInvoice:
    invoice = _require(store, invoice_id)
    if invoice.state != InvoiceState.NEEDS_REVIEW.value:
        raise WorkflowError(409, f"invoice is {invoice.state}, not awaiting review")
    if invoice.extraction is None:
        raise WorkflowError(409, "cannot approve an invoice that failed extraction")
    updated = store.update_invoice(
        invoice.id,
        state=InvoiceState.POSTED.value,
        extraction=invoice.extraction,
        rules=invoice.rules,
    )
    store.post_journal(updated)
    store.append_audit(
        invoice.id,
        actor=actor,
        action=ACTION_APPROVE,
        payload={"reason_codes": failed_reason_codes(invoice.rules), "source_ref": invoice.sha256},
    )
    return updated


def reject(store: Store, invoice_id: int, *, actor: str = ACTOR_REVIEWER) -> StoredInvoice:
    invoice = _require(store, invoice_id)
    if invoice.state != InvoiceState.NEEDS_REVIEW.value:
        raise WorkflowError(409, f"invoice is {invoice.state}, not awaiting review")
    updated = store.update_invoice(
        invoice.id,
        state=InvoiceState.REJECTED.value,
        extraction=invoice.extraction,
        rules=invoice.rules,
    )
    store.append_audit(
        invoice.id,
        actor=actor,
        action=ACTION_REJECT,
        payload={"reason_codes": failed_reason_codes(invoice.rules)},
    )
    return updated


def edit(
    store: Store,
    invoice_id: int,
    extraction: InvoiceExtraction,
    *,
    actor: str = ACTOR_REVIEWER,
    back_office: BackOffice | None = None,
) -> StoredInvoice:
    """Replace the extraction and re-run rules. Editing does not post."""

    invoice = _require(store, invoice_id)
    if invoice.state != InvoiceState.NEEDS_REVIEW.value:
        raise WorkflowError(409, f"invoice is {invoice.state}, not awaiting review")
    office = back_office if back_office is not None else load_back_office()
    rules = validate_invoice(
        extraction,
        invoice.plain_text,
        office,
        store.duplicate_keys(exclude_sha=invoice.sha256),
    )
    # A reviewer may type a corrected price that is not printed on the page.
    ungrounded = ReasonCode.UNGROUNDED_FIELD.value
    rules = [rule for rule in rules if rule.code != ungrounded or rule.passed]
    updated = store.update_invoice(
        invoice.id,
        state=InvoiceState.NEEDS_REVIEW.value,
        extraction=extraction,
        rules=rules,
    )
    store.append_audit(
        invoice.id,
        actor=actor,
        action=ACTION_EDIT,
        payload={"reason_codes": failed_reason_codes(rules)},
    )
    return updated


def seed_samples(store: Store, client: LLMClient, *, model: str) -> list[StoredInvoice]:
    seeded: list[StoredInvoice] = []
    for case in load_cases():
        seeded.append(
            ingest_bytes(
                store,
                client,
                model=model,
                filename=case.filename,
                data=case.pdf_bytes(),
            )
        )
    return seeded


def summarize(invoice: StoredInvoice) -> InvoiceSummary:
    extraction = invoice.extraction
    return InvoiceSummary(
        id=invoice.id,
        filename=invoice.filename,
        state=invoice.state,
        vendor_name=extraction.vendor_name if extraction is not None else "",
        invoice_number=extraction.invoice_number if extraction is not None else "",
        total=format_money(extraction.total) if extraction is not None else "",
        reason_codes=failed_reason_codes(invoice.rules),
    )


def quickbooks_bills(store: Store) -> list[QuickBooksBill]:
    """Build a QuickBooks-shaped export from posted journal entries only."""

    bills: list[QuickBooksBill] = []
    for invoice in store.list_posted():
        if invoice.extraction is None:
            continue
        ledger = store.ledger_for(invoice.id)
        property_name = ""
        for rule in invoice.rules:
            if "property " in rule.evidence:
                property_name = rule.evidence.split("property ", 1)[1].split(";", 1)[0].strip()
                break
        note = f"source {ledger.source_ref}"
        if property_name:
            note = f"property {property_name}; {note}"
        bills.append(
            QuickBooksBill(
                vendor_name=invoice.extraction.vendor_name,
                doc_number=invoice.extraction.invoice_number,
                txn_date=invoice.extraction.invoice_date,
                total=ledger.amount,
                private_note=note,
                lines=[
                    {
                        "description": item.description,
                        "amount": item.amount,
                        "account": EXPENSE_ACCOUNT,
                    }
                    for item in invoice.extraction.line_items
                ],
            )
        )
    return bills


def _require(store: Store, invoice_id: int) -> StoredInvoice:
    invoice = store.get(invoice_id)
    if invoice is None:
        raise WorkflowError(404, "invoice not found")
    return invoice


def case_expected_codes(case: DemoCase) -> list[str]:
    return case.expected_reason_codes
