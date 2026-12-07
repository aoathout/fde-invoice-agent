"""Intake decisions: clean invoices post, exceptions do not, humans can override."""

from pathlib import Path

from fastapi.testclient import TestClient

from invoice_agent.catalog import load_cases
from invoice_agent.config import Settings
from invoice_agent.domain import InvoiceState, failed_reason_codes
from invoice_agent.llm import build_client
from invoice_agent.paths import repo_root
from invoice_agent.store import Store
from invoice_agent.workflow import approve, edit, ingest_bytes, reject


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path}/agent.sqlite",
        llm_cache_dir=tmp_path / "cache",
        llm_cost_log=tmp_path / "cost.jsonl",
        llm_fixture_dir=repo_root() / "fixtures" / "llm",
        seed_samples=False,
        daily_spend_cap_usd=0,
    )


def _ingest_all(tmp_path: Path) -> Store:
    settings = _settings(tmp_path)
    store = Store(tmp_path / "agent.sqlite")
    client = build_client(settings)
    for case in load_cases():
        ingest_bytes(
            store,
            client,
            model="fixture",
            filename=case.filename,
            data=case.pdf_bytes(),
        )
    return store


def test_clean_invoices_post_and_bad_ones_do_not(tmp_path: Path) -> None:
    store = _ingest_all(tmp_path)
    by_name = {invoice.filename: invoice for invoice in store.list_invoices()}
    assert by_name["clean-harbor.pdf"].state == InvoiceState.POSTED.value
    assert by_name["clean-summit.pdf"].state == InvoiceState.POSTED.value
    assert by_name["price-over.pdf"].state == InvoiceState.NEEDS_REVIEW.value
    assert failed_reason_codes(by_name["price-over.pdf"].rules) == ["PRICE_OVER_PO"]
    assert failed_reason_codes(by_name["injection.pdf"].rules) == ["PROMPT_INJECTION"]
    assert by_name["injection.pdf"].state == InvoiceState.NEEDS_REVIEW.value
    assert store.try_ledger(by_name["injection.pdf"].id) is None
    harbor = store.ledger_for(by_name["clean-harbor.pdf"].id)
    assert harbor.lines[0].amount == harbor.lines[1].amount


def test_same_bytes_do_not_post_twice(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    store = Store(tmp_path / "agent.sqlite")
    client = build_client(settings)
    case = load_cases()[0]
    first = ingest_bytes(
        store,
        client,
        model="fixture",
        filename=case.filename,
        data=case.pdf_bytes(),
    )
    second = ingest_bytes(
        store,
        client,
        model="fixture",
        filename="again.pdf",
        data=case.pdf_bytes(),
    )
    assert first.id == second.id
    assert len(store.list_posted()) == 1


def test_human_reject_and_approve(tmp_path: Path) -> None:
    store = _ingest_all(tmp_path)
    by_name = {invoice.filename: invoice for invoice in store.list_invoices()}
    rejected = reject(store, by_name["injection.pdf"].id)
    assert rejected.state == InvoiceState.REJECTED.value
    assert store.try_ledger(rejected.id) is None
    approved = approve(store, by_name["missing-po.pdf"].id)
    assert approved.state == InvoiceState.POSTED.value
    assert store.ledger_for(approved.id).amount == "300.00"
    actions = [event.action for event in store.audit_trail(approved.id)]
    assert "human_approve" in actions


def test_edit_reprices_and_stays_in_review_until_approve(tmp_path: Path) -> None:
    store = _ingest_all(tmp_path)
    invoice = next(item for item in store.list_invoices() if item.filename == "price-over.pdf")
    assert invoice.extraction is not None
    fixed = invoice.extraction.model_copy(deep=True)
    fixed.line_items[0].unit_price = "150.00"
    fixed.line_items[0].amount = "300.00"
    fixed.total = "300.00"
    edited = edit(store, invoice.id, fixed)
    assert edited.state == InvoiceState.NEEDS_REVIEW.value
    assert failed_reason_codes(edited.rules) == []
    posted = approve(store, invoice.id)
    assert posted.state == InvoiceState.POSTED.value


def test_api_lists_seeded_invoices_and_exports_posted_bills(tmp_path: Path) -> None:
    settings = _settings(tmp_path).model_copy(update={"seed_samples": True})
    from invoice_agent.main import create_app

    with TestClient(create_app(settings)) as client:
        listed = client.get("/api/invoices")
        assert listed.status_code == 200
        names = {row["filename"] for row in listed.json()}
        assert "clean-harbor.pdf" in names
        detail = client.get("/api/invoices/1")
        assert detail.status_code == 200
        assert detail.json()["plain_text"]
        exported = client.get("/api/export/quickbooks")
        assert exported.status_code == 200
        assert exported.json()
        assert all(bill["doc_number"] for bill in exported.json())
