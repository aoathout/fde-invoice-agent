"""Write the committed sample PDFs, fixture responses, gold file, and eval baseline."""

import json

from evals.runner import run_eval
from invoice_agent.catalog import load_cases
from invoice_agent.extract import EXTRACTION_SCHEMA, build_extraction_prompt
from invoice_agent.llm import LLMRequest, StoredCompletion, request_hash
from invoice_agent.paths import repo_root
from invoice_agent.pdftext import pdf_plain_text

GOLD_NOTE = "SYNTHETIC authored invoice for the Cedar Ridge demo. Not from FATURA."


def main() -> None:
    root = repo_root()
    invoice_dir = root / "samples" / "invoices"
    fixture_dir = root / "fixtures" / "llm"
    invoice_dir.mkdir(parents=True, exist_ok=True)
    fixture_dir.mkdir(parents=True, exist_ok=True)
    gold_lines: list[str] = []
    for case in load_cases():
        pdf = case.pdf_bytes()
        if pdf_plain_text(pdf) != case.document_text():
            raise RuntimeError(f"{case.filename} text did not round-trip")
        (invoice_dir / case.filename).write_bytes(pdf)
        request = LLMRequest(
            prompt=build_extraction_prompt(case.document_text()),
            model="fixture",
            schema_name=EXTRACTION_SCHEMA,
        )
        stored = StoredCompletion(
            text=case.recorded.model_dump_json(),
            model="fixture",
            input_tokens=0,
            output_tokens=0,
            cost_usd="0",
        )
        (fixture_dir / f"{request_hash(request)}.json").write_text(
            stored.model_dump_json(),
            encoding="utf-8",
        )
        gold = {
            "schema_version": 1,
            "id": case.case_id,
            "synthetic": True,
            "placeholder": False,
            "split": "gold",
            "notes": GOLD_NOTE,
            "input": {"source": "samples", "document_name": case.filename},
            "expected_extraction": case.expected.model_dump(),
            "expected_decision": {
                "action": case.expected_action,
                "reason_codes": case.expected_reason_codes,
            },
        }
        gold_lines.append(json.dumps(gold, separators=(",", ":")))
    gold_path = root / "evals" / "gold" / "invoices.jsonl"
    gold_path.write_text("\n".join(gold_lines) + "\n", encoding="utf-8")
    report = run_eval(gold_path)
    baseline = {
        "gold_file": gold_path.name,
        "case_count": report.case_count,
        "skipped_placeholders": report.skipped_placeholders,
        "scored": report.scored,
        "correct_fields": report.correct_fields,
        "total_fields": report.total_fields,
        "decision_matches": report.decision_matches,
        "escaped_bad_invoices": report.escaped_bad_invoices,
        "note": (
            "Synthetic gold set scored offline with recorded fixtures. "
            "One date is intentionally ungrounded, so field accuracy is not 100%. "
            "This is not a live-model measurement."
        ),
    }
    baseline_path = root / "evals" / "baselines" / "invoices.json"
    baseline_path.write_text(json.dumps(baseline, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(baseline, indent=2))


if __name__ == "__main__":
    main()
