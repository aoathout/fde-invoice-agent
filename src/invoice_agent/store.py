"""SQLite store for documents, decisions, the audit chain, and the journal.

Local demo uses SQLite so `uv run invoice-agent` needs no database server.
Postgres remains the hosted target; see docs/DECISIONS.md.
"""

import json
import sqlite3
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from invoice_agent.domain import (
    AuditEvent,
    InvoiceExtraction,
    InvoiceState,
    LedgerEntry,
    LedgerLine,
    RuleResult,
    duplicate_key,
    format_money,
    money,
)

EXPENSE_ACCOUNT = "6100 Repairs and Maintenance"
AP_ACCOUNT = "2000 Accounts Payable"
GENESIS_HASH = "0" * 64
DEBIT = "debit"
CREDIT = "credit"


class StoredDocument:
    def __init__(self, sha256_hex: str, filename: str, plain_text: str, body: bytes) -> None:
        self.sha256 = sha256_hex
        self.filename = filename
        self.plain_text = plain_text
        self.body = body


class StoredInvoice:
    def __init__(
        self,
        invoice_id: int,
        sha256_hex: str,
        filename: str,
        state: str,
        plain_text: str,
        extraction: InvoiceExtraction | None,
        rules: list[RuleResult],
    ) -> None:
        self.id = invoice_id
        self.sha256 = sha256_hex
        self.filename = filename
        self.state = state
        self.plain_text = plain_text
        self.extraction = extraction
        self.rules = rules


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS documents (
                    sha256 TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    body BLOB NOT NULL,
                    plain_text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS invoices (
                    id INTEGER PRIMARY KEY,
                    sha256 TEXT NOT NULL UNIQUE REFERENCES documents(sha256),
                    state TEXT NOT NULL,
                    extraction_json TEXT,
                    rules_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_events (
                    id INTEGER PRIMARY KEY,
                    invoice_id INTEGER NOT NULL,
                    seq INTEGER NOT NULL,
                    prev_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(invoice_id, seq)
                );
                CREATE TABLE IF NOT EXISTS ledger_entries (
                    id INTEGER PRIMARY KEY,
                    invoice_id INTEGER NOT NULL UNIQUE,
                    source_ref TEXT NOT NULL UNIQUE,
                    memo TEXT NOT NULL,
                    amount TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ledger_lines (
                    id INTEGER PRIMARY KEY,
                    entry_id INTEGER NOT NULL,
                    account TEXT NOT NULL,
                    side TEXT NOT NULL,
                    amount TEXT NOT NULL
                );
                """
            )

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def get_by_sha(self, sha256_hex: str) -> StoredInvoice | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT invoices.id
                FROM invoices
                WHERE invoices.sha256 = ?
                """,
                (sha256_hex,),
            ).fetchone()
        if row is None:
            return None
        return self.get(int(row["id"]))

    def get(self, invoice_id: int) -> StoredInvoice | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT invoices.id, invoices.sha256, invoices.state,
                       invoices.extraction_json, invoices.rules_json,
                       documents.filename, documents.plain_text
                FROM invoices
                JOIN documents ON documents.sha256 = invoices.sha256
                WHERE invoices.id = ?
                """,
                (invoice_id,),
            ).fetchone()
        if row is None:
            return None
        return _invoice_from_row(row)

    def list_invoices(self) -> list[StoredInvoice]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT invoices.id, invoices.sha256, invoices.state,
                       invoices.extraction_json, invoices.rules_json,
                       documents.filename, documents.plain_text
                FROM invoices
                JOIN documents ON documents.sha256 = invoices.sha256
                ORDER BY invoices.id
                """
            ).fetchall()
        return [_invoice_from_row(row) for row in rows]

    def document_body(self, sha256_hex: str) -> bytes | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT body FROM documents WHERE sha256 = ?",
                (sha256_hex,),
            ).fetchone()
        if row is None:
            return None
        body = row["body"]
        if isinstance(body, bytes):
            return body
        return bytes(body)

    def duplicate_keys(self, *, exclude_sha: str) -> set[str]:
        keys: set[str] = set()
        for invoice in self.list_invoices():
            if invoice.sha256 == exclude_sha or invoice.extraction is None:
                continue
            if invoice.state == InvoiceState.REJECTED.value:
                continue
            keys.add(duplicate_key(invoice.extraction))
        return keys

    def insert_invoice(
        self,
        *,
        sha256_hex: str,
        filename: str,
        body: bytes,
        plain_text: str,
        state: str,
        extraction: InvoiceExtraction | None,
        rules: list[RuleResult],
    ) -> StoredInvoice:
        extraction_json = extraction.model_dump_json() if extraction is not None else None
        rules_json = json.dumps([rule.model_dump() for rule in rules])
        created_at = _now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO documents (sha256, filename, body, plain_text, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (sha256_hex, filename, body, plain_text, created_at),
            )
            cursor = conn.execute(
                """
                INSERT INTO invoices (sha256, state, extraction_json, rules_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (sha256_hex, state, extraction_json, rules_json, created_at),
            )
            invoice_id = _inserted_id(cursor)
        stored = self.get(invoice_id)
        if stored is None:
            raise RuntimeError("inserted invoice was not readable")
        return stored

    def update_invoice(
        self,
        invoice_id: int,
        *,
        state: str,
        extraction: InvoiceExtraction | None,
        rules: list[RuleResult],
    ) -> StoredInvoice:
        extraction_json = extraction.model_dump_json() if extraction is not None else None
        rules_json = json.dumps([rule.model_dump() for rule in rules])
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE invoices
                SET state = ?, extraction_json = ?, rules_json = ?
                WHERE id = ?
                """,
                (state, extraction_json, rules_json, invoice_id),
            )
        stored = self.get(invoice_id)
        if stored is None:
            raise RuntimeError(f"invoice {invoice_id} disappeared during update")
        return stored

    def append_audit(
        self,
        invoice_id: int,
        *,
        actor: str,
        action: str,
        payload: dict[str, object],
    ) -> AuditEvent:
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        created_at = _now()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT seq, event_hash
                FROM audit_events
                WHERE invoice_id = ?
                ORDER BY seq DESC
                LIMIT 1
                """,
                (invoice_id,),
            ).fetchone()
            if row is None:
                seq = 1
                prev_hash = GENESIS_HASH
            else:
                seq = int(row["seq"]) + 1
                prev_hash = str(row["event_hash"])
            event_hash = sha256(f"{prev_hash}{encoded}{action}{actor}".encode()).hexdigest()
            conn.execute(
                """
                INSERT INTO audit_events (
                    invoice_id, seq, prev_hash, event_hash, actor, action, payload_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (invoice_id, seq, prev_hash, event_hash, actor, action, encoded, created_at),
            )
        return AuditEvent(
            seq=seq,
            actor=actor,
            action=action,
            payload=payload,
            event_hash=event_hash,
            created_at=created_at,
        )

    def audit_trail(self, invoice_id: int) -> list[AuditEvent]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT seq, actor, action, payload_json, event_hash, created_at, prev_hash
                FROM audit_events
                WHERE invoice_id = ?
                ORDER BY seq
                """,
                (invoice_id,),
            ).fetchall()
        events: list[AuditEvent] = []
        previous = GENESIS_HASH
        for row in rows:
            payload = json.loads(str(row["payload_json"]))
            if not isinstance(payload, dict):
                raise RuntimeError("audit payload was not an object")
            prev_hash = str(row["prev_hash"])
            if prev_hash != previous:
                raise RuntimeError(f"audit chain broken at seq {row['seq']}")
            action = str(row["action"])
            actor = str(row["actor"])
            encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"))
            expected = sha256(f"{prev_hash}{encoded}{action}{actor}".encode()).hexdigest()
            event_hash = str(row["event_hash"])
            if expected != event_hash:
                raise RuntimeError(f"audit hash mismatch at seq {row['seq']}")
            events.append(
                AuditEvent(
                    seq=int(row["seq"]),
                    actor=actor,
                    action=action,
                    payload=payload,
                    event_hash=event_hash,
                    created_at=str(row["created_at"]),
                )
            )
            previous = event_hash
        return events

    def post_journal(self, invoice: StoredInvoice) -> LedgerEntry:
        if invoice.extraction is None:
            raise RuntimeError("cannot post an invoice without an extraction")
        amount = format_money(invoice.extraction.total)
        memo = f"{invoice.extraction.vendor_name} {invoice.extraction.invoice_number}"
        created_at = _now()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM ledger_entries WHERE source_ref = ?",
                (invoice.sha256,),
            ).fetchone()
            if existing is None:
                cursor = conn.execute(
                    """
                    INSERT INTO ledger_entries (invoice_id, source_ref, memo, amount, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (invoice.id, invoice.sha256, memo, amount, created_at),
                )
                entry_id = _inserted_id(cursor)
                conn.executemany(
                    """
                    INSERT INTO ledger_lines (entry_id, account, side, amount)
                    VALUES (?, ?, ?, ?)
                    """,
                    [
                        (entry_id, EXPENSE_ACCOUNT, DEBIT, amount),
                        (entry_id, AP_ACCOUNT, CREDIT, amount),
                    ],
                )
        return self.ledger_for(invoice.id)

    def ledger_for(self, invoice_id: int) -> LedgerEntry:
        with self._connect() as conn:
            entry = conn.execute(
                """
                SELECT id, source_ref, memo, amount
                FROM ledger_entries
                WHERE invoice_id = ?
                """,
                (invoice_id,),
            ).fetchone()
            if entry is None:
                raise RuntimeError(f"invoice {invoice_id} has no journal entry")
            line_rows = conn.execute(
                """
                SELECT account, side, amount
                FROM ledger_lines
                WHERE entry_id = ?
                ORDER BY id
                """,
                (int(entry["id"]),),
            ).fetchall()
        lines = [
            LedgerLine(
                account=str(row["account"]),
                side=str(row["side"]),
                amount=str(row["amount"]),
            )
            for row in line_rows
        ]
        _assert_balanced(lines)
        return LedgerEntry(
            source_ref=str(entry["source_ref"]),
            memo=str(entry["memo"]),
            amount=str(entry["amount"]),
            lines=lines,
        )

    def try_ledger(self, invoice_id: int) -> LedgerEntry | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM ledger_entries WHERE invoice_id = ?",
                (invoice_id,),
            ).fetchone()
        if row is None:
            return None
        return self.ledger_for(invoice_id)

    def list_posted(self) -> list[StoredInvoice]:
        posted = InvoiceState.POSTED.value
        return [invoice for invoice in self.list_invoices() if invoice.state == posted]


def _invoice_from_row(row: sqlite3.Row) -> StoredInvoice:
    raw_extraction = row["extraction_json"]
    extraction = (
        InvoiceExtraction.model_validate_json(str(raw_extraction))
        if raw_extraction is not None
        else None
    )
    raw_rules = json.loads(str(row["rules_json"]))
    if not isinstance(raw_rules, list):
        raise RuntimeError("rules_json was not a list")
    rules = [RuleResult.model_validate(item) for item in raw_rules]
    return StoredInvoice(
        invoice_id=int(row["id"]),
        sha256_hex=str(row["sha256"]),
        filename=str(row["filename"]),
        state=str(row["state"]),
        plain_text=str(row["plain_text"]),
        extraction=extraction,
        rules=rules,
    )


def _assert_balanced(lines: list[LedgerLine]) -> None:
    debits = sum((money(line.amount) for line in lines if line.side == DEBIT), start=money("0"))
    credits = sum((money(line.amount) for line in lines if line.side == CREDIT), start=money("0"))
    if debits != credits:
        raise RuntimeError(f"unbalanced journal: debits {debits} credits {credits}")


def _inserted_id(cursor: sqlite3.Cursor) -> int:
    row_id = cursor.lastrowid
    if row_id is None:
        raise RuntimeError("sqlite insert did not return an id")
    return int(row_id)


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()
