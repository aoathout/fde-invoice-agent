"use client";

import { useCallback, useEffect, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000";

type Summary = {
  id: number;
  filename: string;
  state: string;
  vendor_name: string;
  invoice_number: string;
  total: string;
  reason_codes: string[];
};

type Rule = {
  code: string;
  passed: boolean;
  message: string;
  evidence: string;
  field: string;
};

type Line = {
  description: string;
  quantity: string;
  unit_price: string;
  amount: string;
};

type Extraction = {
  vendor_name: string;
  invoice_number: string;
  invoice_date: string;
  po_number: string;
  currency: string;
  total: string;
  line_items: Line[];
  notes: string;
};

type Detail = {
  id: number;
  filename: string;
  state: string;
  plain_text: string;
  extraction: Extraction | null;
  rules: Rule[];
  po_lines: Array<Record<string, string>>;
  ledger: { amount: string; memo: string; lines: Array<{ account: string; side: string; amount: string }> } | null;
  audit: Array<{ seq: number; actor: string; action: string }>;
};

type Baseline = {
  correct_fields: number;
  total_fields: number;
  decision_matches: number;
  case_count: number;
  escaped_bad_invoices: number;
  note: string;
};

export default function Home() {
  const [invoices, setInvoices] = useState<Summary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [draft, setDraft] = useState<Extraction | null>(null);
  const [error, setError] = useState("");
  const [baseline, setBaseline] = useState<Baseline | null>(null);

  const loadList = useCallback(async () => {
    const response = await fetch(`${API_BASE}/api/invoices`);
    if (!response.ok) {
      throw new Error(`invoice list returned ${response.status}`);
    }
    const rows = (await response.json()) as Summary[];
    setInvoices(rows);
    setSelectedId((current) => current ?? rows[0]?.id ?? null);
  }, []);

  useEffect(() => {
    // The queue lives on the API, which is not running at build time.
    // eslint-disable-next-line react-hooks/set-state-in-effect -- load after mount
    void loadList().catch((reason: unknown) => {
      setError(reason instanceof Error ? reason.message : "API is not reachable");
    });
    void fetch(`${API_BASE}/api/eval/baseline`)
      .then(async (response) => {
        if (response.ok) {
          setBaseline((await response.json()) as Baseline);
        }
      })
      .catch(() => undefined);
  }, [loadList]);

  useEffect(() => {
    if (selectedId === null) {
      return;
    }
    void fetch(`${API_BASE}/api/invoices/${selectedId}`)
      .then(async (response) => {
        if (!response.ok) {
          throw new Error(`detail returned ${response.status}`);
        }
        const body = (await response.json()) as Detail;
        setDetail(body);
        setDraft(body.extraction);
      })
      .catch((reason: unknown) => {
        setError(reason instanceof Error ? reason.message : "Could not load the invoice");
      });
  }, [selectedId]);

  async function upload(file: File) {
    const body = new FormData();
    body.append("file", file);
    const response = await fetch(`${API_BASE}/api/invoices`, { method: "POST", body });
    if (!response.ok) {
      setError(await response.text());
      return;
    }
    const created = (await response.json()) as Summary;
    await loadList();
    setSelectedId(created.id);
  }

  async function act(path: "approve" | "reject") {
    if (selectedId === null) {
      return;
    }
    const response = await fetch(`${API_BASE}/api/invoices/${selectedId}/${path}`, { method: "POST" });
    if (!response.ok) {
      setError(await response.text());
      return;
    }
    setError("");
    await loadList();
    setSelectedId(selectedId);
    const refreshed = await fetch(`${API_BASE}/api/invoices/${selectedId}`);
    setDetail((await refreshed.json()) as Detail);
  }

  async function saveEdit() {
    if (selectedId === null || draft === null) {
      return;
    }
    const response = await fetch(`${API_BASE}/api/invoices/${selectedId}/edit`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(draft),
    });
    if (!response.ok) {
      setError(await response.text());
      return;
    }
    setError("");
    await loadList();
    const refreshed = await fetch(`${API_BASE}/api/invoices/${selectedId}`);
    const body = (await refreshed.json()) as Detail;
    setDetail(body);
    setDraft(body.extraction);
  }

  const failedFields = new Set(
    (detail?.rules ?? []).filter((rule) => !rule.passed).map((rule) => rule.field),
  );

  return (
    <main className="mx-auto max-w-6xl px-4 py-8">
      <p className="text-sm font-medium text-stone-500">Cedar Ridge Property Management · AP</p>
      <h1 className="mt-1 text-3xl font-medium text-stone-900">Invoice intake</h1>
      <p className="mt-2 max-w-3xl text-stone-700">
        The model extracts. Rules decide. Clean invoices post. Everything else waits here.
      </p>
      {baseline ? (
        <p className="mt-3 text-sm text-stone-600">
          Offline gold set: {baseline.correct_fields}/{baseline.total_fields} fields exact,{" "}
          {baseline.decision_matches}/{baseline.case_count} decisions match,{" "}
          {baseline.escaped_bad_invoices} bad invoices auto-posted.
        </p>
      ) : null}
      {error ? <p className="mt-3 text-sm text-red-700">{error}</p> : null}

      <label className="mt-6 block text-sm font-medium text-stone-800">
        Drop a PDF or text invoice
        <input
          className="mt-2 block w-full text-sm"
          type="file"
          accept=".pdf,.txt,application/pdf,text/plain"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) {
              void upload(file);
            }
          }}
        />
      </label>

      <div className="mt-8 grid gap-6 lg:grid-cols-[18rem_1fr]">
        <ul className="space-y-2">
          {invoices.map((invoice) => (
            <li key={invoice.id}>
              <button
                type="button"
                className={`w-full rounded border px-3 py-2 text-left text-sm ${
                  invoice.id === selectedId ? "border-stone-900 bg-white" : "border-stone-200 bg-stone-50"
                }`}
                onClick={() => setSelectedId(invoice.id)}
              >
                <span className="font-medium">{invoice.vendor_name || invoice.filename}</span>
                <span className="mt-1 block text-stone-600">
                  {invoice.invoice_number || "no number"} · {invoice.total || "—"} · {invoice.state}
                </span>
                {invoice.reason_codes.length > 0 ? (
                  <span className="mt-1 block text-amber-800">{invoice.reason_codes.join(", ")}</span>
                ) : null}
              </button>
            </li>
          ))}
        </ul>

        {detail && draft ? (
          <section className="rounded border border-stone-200 bg-white p-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-xl font-medium">{detail.filename}</h2>
              <div className="flex gap-2">
                <button type="button" className="rounded bg-stone-900 px-3 py-1.5 text-sm text-white" onClick={() => void act("approve")}>
                  Approve
                </button>
                <button type="button" className="rounded border border-stone-400 px-3 py-1.5 text-sm" onClick={() => void act("reject")}>
                  Reject
                </button>
              </div>
            </div>
            <div className="mt-4 grid gap-4 lg:grid-cols-2">
              <pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded bg-stone-50 p-3 text-xs text-stone-800">
                {detail.plain_text}
              </pre>
              <div className="space-y-3 text-sm">
                <Field
                  label="Vendor"
                  value={draft.vendor_name}
                  flagged={failedFields.has("vendor_name")}
                  onChange={(value) => setDraft({ ...draft, vendor_name: value })}
                />
                <Field
                  label="Invoice number"
                  value={draft.invoice_number}
                  flagged={failedFields.has("invoice_number")}
                  onChange={(value) => setDraft({ ...draft, invoice_number: value })}
                />
                <Field
                  label="Date"
                  value={draft.invoice_date}
                  flagged={failedFields.has("invoice_date")}
                  onChange={(value) => setDraft({ ...draft, invoice_date: value })}
                />
                <Field
                  label="PO"
                  value={draft.po_number}
                  flagged={failedFields.has("po_number")}
                  onChange={(value) => setDraft({ ...draft, po_number: value })}
                />
                <Field
                  label="Total"
                  value={draft.total}
                  flagged={failedFields.has("total")}
                  onChange={(value) => setDraft({ ...draft, total: value })}
                />
                {draft.line_items.map((line, index) => (
                  <div key={`${line.description}-${index}`} className="rounded border border-stone-200 p-2">
                    <p className="font-medium">{line.description}</p>
                    <div className="mt-2 grid grid-cols-3 gap-2">
                      <Field
                        label="Qty"
                        value={line.quantity}
                        flagged={failedFields.has("quantity")}
                        onChange={(value) => updateLine(draft, index, "quantity", value, setDraft)}
                      />
                      <Field
                        label="Unit"
                        value={line.unit_price}
                        flagged={failedFields.has("unit_price")}
                        onChange={(value) => updateLine(draft, index, "unit_price", value, setDraft)}
                      />
                      <Field
                        label="Amount"
                        value={line.amount}
                        flagged={failedFields.has("amount")}
                        onChange={(value) => updateLine(draft, index, "amount", value, setDraft)}
                      />
                    </div>
                  </div>
                ))}
                <button type="button" className="rounded border border-stone-400 px-3 py-1.5" onClick={() => void saveEdit()}>
                  Save edit and re-check
                </button>
              </div>
            </div>
            <h3 className="mt-6 text-sm font-medium uppercase tracking-wide text-stone-500">Rules</h3>
            <ul className="mt-2 space-y-1 text-sm">
              {detail.rules.filter((rule) => !rule.passed).map((rule) => (
                <li key={`${rule.code}-${rule.evidence}`} className="text-red-800">
                  {rule.code}: {rule.message} {rule.evidence}
                </li>
              ))}
              {detail.rules.every((rule) => rule.passed) ? <li className="text-green-800">All rules passed.</li> : null}
            </ul>
            {detail.po_lines.length > 0 ? (
              <div className="mt-4 text-sm">
                <h3 className="font-medium text-stone-700">Purchase order</h3>
                {detail.po_lines.map((line) => (
                  <p key={`${line.po_number}-${line.description}`} className="text-stone-700">
                    {line.property} · {line.description} · qty {line.quantity} received {line.quantity_received} · unit {line.unit_price}
                  </p>
                ))}
              </div>
            ) : null}
            {detail.ledger ? (
              <p className="mt-4 text-sm text-stone-700">
                Journal {detail.ledger.memo}: {detail.ledger.lines.map((line) => `${line.side} ${line.account} ${line.amount}`).join("; ")}
              </p>
            ) : null}
            <p className="mt-3 text-xs text-stone-500">
              Audit: {detail.audit.map((event) => `${event.seq}:${event.action}`).join(" · ")}
            </p>
          </section>
        ) : (
          <p className="text-sm text-stone-600">Select an invoice. Start the API if this list is empty.</p>
        )}
      </div>
      <p className="mt-8 text-sm">
        <a className="text-blue-700 underline" href={`${API_BASE}/api/export/quickbooks`}>
          Download the QuickBooks-style export
        </a>
      </p>
    </main>
  );
}

function updateLine(
  draft: Extraction,
  index: number,
  key: "quantity" | "unit_price" | "amount",
  value: string,
  setDraft: (next: Extraction) => void,
) {
  const lineItems = draft.line_items.map((line, lineIndex) =>
    lineIndex === index ? { ...line, [key]: value } : line,
  );
  setDraft({ ...draft, line_items: lineItems });
}

function Field({
  label,
  value,
  flagged,
  onChange,
}: {
  label: string;
  value: string;
  flagged: boolean;
  onChange: (value: string) => void;
}) {
  return (
    <label className="block">
      <span className="text-xs text-stone-500">{label}</span>
      <input
        className={`mt-1 w-full rounded border px-2 py-1 ${flagged ? "border-red-500 bg-red-50" : "border-stone-300"}`}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}
