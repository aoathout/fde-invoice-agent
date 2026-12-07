"""HTTP API for intake, review, the journal, and the QuickBooks-shaped export."""

import json
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import Response

from invoice_agent.catalog import load_back_office
from invoice_agent.config import Settings
from invoice_agent.domain import InvoiceDetail, InvoiceExtraction, InvoiceSummary, QuickBooksBill
from invoice_agent.llm import LLMClient, build_client
from invoice_agent.paths import repo_root
from invoice_agent.store import Store
from invoice_agent.workflow import (
    WorkflowError,
    approve,
    edit,
    ingest_bytes,
    quickbooks_bills,
    reject,
    seed_samples,
    summarize,
)

CORS_ORIGINS = (
    "http://127.0.0.1:3000",
    "http://localhost:3000",
)
SQLITE_PREFIX = "sqlite:///"
PDF_MEDIA_TYPE = "application/pdf"
TEXT_MEDIA_TYPE = "text/plain; charset=utf-8"


def sqlite_path(database_url: str) -> Path:
    if not database_url.startswith(SQLITE_PREFIX):
        raise ValueError("DATABASE_URL must start with sqlite:/// for the local MVP")
    return Path(database_url.removeprefix(SQLITE_PREFIX))


def build_store(settings: Settings) -> Store:
    return Store(sqlite_path(settings.database_url))


def register_routes(
    app: FastAPI,
    settings: Settings,
    *,
    store_factory: Callable[[], Store] | None = None,
    client_factory: Callable[[], LLMClient] | None = None,
) -> None:
    def store() -> Store:
        if store_factory is not None:
            return store_factory()
        return build_store(settings)

    def client() -> LLMClient:
        if client_factory is not None:
            return client_factory()
        return build_client(settings)

    @app.post("/api/invoices", response_model=InvoiceSummary)
    def upload_invoice(file: UploadFile) -> InvoiceSummary:
        if settings.public_demo_read_only:
            raise HTTPException(
                status_code=403,
                detail="uploads are disabled in read-only demo mode",
            )
        filename = file.filename or "upload.pdf"
        data = file.file.read()
        try:
            invoice = ingest_bytes(
                store(),
                client(),
                model=settings.llm_model,
                filename=filename,
                data=data,
            )
        except WorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        return summarize(invoice)

    @app.get("/api/invoices", response_model=list[InvoiceSummary])
    def list_invoices() -> list[InvoiceSummary]:
        return [summarize(invoice) for invoice in store().list_invoices()]

    @app.get("/api/invoices/{invoice_id}", response_model=InvoiceDetail)
    def get_invoice(invoice_id: int) -> InvoiceDetail:
        current = store()
        invoice = current.get(invoice_id)
        if invoice is None:
            raise HTTPException(status_code=404, detail="invoice not found")
        office = load_back_office()
        po_number = invoice.extraction.po_number if invoice.extraction is not None else ""
        return InvoiceDetail(
            id=invoice.id,
            filename=invoice.filename,
            sha256=invoice.sha256,
            state=invoice.state,
            plain_text=invoice.plain_text,
            extraction=invoice.extraction,
            rules=invoice.rules,
            po_lines=office.po_lines_for(po_number) if po_number else [],
            ledger=current.try_ledger(invoice.id),
            audit=current.audit_trail(invoice.id),
        )

    @app.get("/api/invoices/{invoice_id}/file")
    def invoice_file(invoice_id: int) -> Response:
        current = store()
        invoice = current.get(invoice_id)
        if invoice is None:
            raise HTTPException(status_code=404, detail="invoice not found")
        body = current.document_body(invoice.sha256)
        if body is None:
            raise HTTPException(status_code=404, detail="file missing")
        media = PDF_MEDIA_TYPE if invoice.filename.lower().endswith(".pdf") else TEXT_MEDIA_TYPE
        return Response(content=body, media_type=media)

    @app.post("/api/invoices/{invoice_id}/approve", response_model=InvoiceSummary)
    def approve_invoice(invoice_id: int) -> InvoiceSummary:
        try:
            invoice = approve(store(), invoice_id)
        except WorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        return summarize(invoice)

    @app.post("/api/invoices/{invoice_id}/reject", response_model=InvoiceSummary)
    def reject_invoice(invoice_id: int) -> InvoiceSummary:
        try:
            invoice = reject(store(), invoice_id)
        except WorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        return summarize(invoice)

    @app.post("/api/invoices/{invoice_id}/edit", response_model=InvoiceSummary)
    def edit_invoice(invoice_id: int, extraction: InvoiceExtraction) -> InvoiceSummary:
        try:
            invoice = edit(store(), invoice_id, extraction)
        except WorkflowError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
        return summarize(invoice)

    @app.get("/api/ledger")
    def ledger() -> list[dict[str, object]]:
        current = store()
        rows: list[dict[str, object]] = []
        for invoice in current.list_posted():
            entry = current.ledger_for(invoice.id)
            rows.append(
                {
                    "invoice_id": invoice.id,
                    "filename": invoice.filename,
                    "source_ref": entry.source_ref,
                    "memo": entry.memo,
                    "amount": entry.amount,
                    "lines": [line.model_dump() for line in entry.lines],
                }
            )
        return rows

    @app.get("/api/export/quickbooks", response_model=list[QuickBooksBill])
    def export_quickbooks() -> list[QuickBooksBill]:
        return quickbooks_bills(store())

    @app.get("/api/eval/baseline")
    def eval_baseline() -> dict[str, object]:
        path = repo_root() / "evals" / "baselines" / "invoices.json"
        if not path.exists():
            raise HTTPException(status_code=404, detail="baseline not recorded yet")
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise HTTPException(status_code=500, detail="baseline was not an object")
        return payload


def seed_if_configured(settings: Settings, store: Store, client: LLMClient) -> None:
    if settings.seed_samples:
        seed_samples(store, client, model=settings.llm_model)


def lifespan_for(settings: Settings) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        seed_if_configured(settings, build_store(settings), build_client(settings))
        yield

    return lifespan
