"""Score the synthetic gold set through the real intake pipeline.

Placeholder rows are still skipped. Every other row is ingested with the
fixture provider, then scored on fields and on the automatic decision.
"""

import argparse
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError

from evals.models import BaselineFile, CaseScore, EvalReport, ExpectedExtraction, GoldCase
from invoice_agent.api import build_store
from invoice_agent.config import LLMProvider, Settings
from invoice_agent.domain import InvoiceExtraction, format_money
from invoice_agent.llm import build_client
from invoice_agent.paths import repo_root
from invoice_agent.workflow import ingest_bytes

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GOLD = REPO_ROOT / "evals" / "gold" / "invoices.jsonl"
DEFAULT_BASELINE = REPO_ROOT / "evals" / "baselines" / "invoices.json"
DEFAULT_RESULTS_DIR = REPO_ROOT / "evals" / "results"
RESULTS_JSON_NAME = "latest.json"
RESULTS_MARKDOWN_NAME = "latest.md"


class BaselineMismatchError(Exception):
    """The run's counts do not match the committed baseline."""

    def __init__(self, expected: BaselineFile, actual: EvalReport) -> None:
        self.expected = expected
        self.actual = actual
        super().__init__(
            "eval baseline mismatch: "
            f"expected cases={expected.case_count} fields={expected.correct_fields}/"
            f"{expected.total_fields} decisions={expected.decision_matches} "
            f"escaped={expected.escaped_bad_invoices}; "
            f"got cases={actual.case_count} fields={actual.correct_fields}/"
            f"{actual.total_fields} decisions={actual.decision_matches} "
            f"escaped={actual.escaped_bad_invoices}"
        )


def load_gold(path: Path) -> list[GoldCase]:
    """Load a JSONL gold file. Blank lines are ignored."""

    cases: list[GoldCase] = []
    text = path.read_text(encoding="utf-8")
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        try:
            cases.append(GoldCase.model_validate_json(line))
        except ValidationError as exc:
            raise ValueError(f"{path}:{line_number} is not a valid gold case") from exc
    if not cases:
        raise ValueError(f"{path} has no gold cases")
    return cases


def score_case(case: GoldCase) -> CaseScore:
    """Score a placeholder without running the pipeline."""

    if case.placeholder:
        return CaseScore(
            case_id=case.id,
            skipped=True,
            passed=None,
            reason="synthetic placeholder; not an accuracy measurement",
        )
    raise RuntimeError("non-placeholder cases are scored by run_eval")


def _fields(extraction: InvoiceExtraction | ExpectedExtraction | None) -> dict[str, str]:
    if isinstance(extraction, ExpectedExtraction):
        extraction = InvoiceExtraction.model_validate(extraction.model_dump())
    if extraction is None:
        return {}
    fields = {
        "vendor_name": extraction.vendor_name.strip(),
        "invoice_number": extraction.invoice_number.strip(),
        "invoice_date": extraction.invoice_date.strip(),
        "po_number": extraction.po_number.strip(),
        "total": format_money(extraction.total),
    }
    for index, item in enumerate(extraction.line_items):
        fields[f"line_{index}_description"] = item.description.strip()
        fields[f"line_{index}_quantity"] = format_money(item.quantity)
        fields[f"line_{index}_unit_price"] = format_money(item.unit_price)
        fields[f"line_{index}_amount"] = format_money(item.amount)
    return fields


def _state_for_action(action: str) -> str:
    if action == "post":
        return "posted"
    if action == "review":
        return "needs_review"
    if action == "reject":
        return "rejected"
    raise ValueError(f"unknown gold action {action}")


def run_eval(gold_path: Path) -> EvalReport:
    """Ingest the gold files in order and score fields plus the automatic decision."""

    cases = load_gold(gold_path)
    scores: list[CaseScore] = []
    correct_fields = 0
    total_fields = 0
    decision_matches = 0
    escaped_bad = 0
    with tempfile.TemporaryDirectory() as temporary:
        settings = Settings(
            _env_file=None,
            database_url=f"sqlite:///{temporary}/eval.sqlite",
            llm_cache_dir=Path(temporary) / "cache",
            llm_cost_log=Path(temporary) / "cost.jsonl",
            llm_fixture_dir=repo_root() / "fixtures" / "llm",
            seed_samples=False,
            daily_spend_cap_usd=Decimal("0"),
            llm_provider=LLMProvider.FIXTURE,
            llm_model="fixture",
        )
        store = build_store(settings)
        client = build_client(settings)
        for case in cases:
            if case.placeholder:
                scores.append(score_case(case))
                continue
            document = repo_root() / "samples" / "invoices" / case.input.document_name
            invoice = ingest_bytes(
                store,
                client,
                model=settings.llm_model,
                filename=case.input.document_name,
                data=document.read_bytes(),
            )
            expected_fields = _fields(case.expected_extraction)
            actual_fields = _fields(invoice.extraction)
            keys = set(expected_fields) | set(actual_fields)
            hits = sum(1 for key in keys if expected_fields.get(key) == actual_fields.get(key))
            correct_fields += hits
            total_fields += len(keys)
            expected_state = _state_for_action(case.expected_decision.action)
            expected_codes = sorted(case.expected_decision.reason_codes)
            actual_codes = sorted(rule.code for rule in invoice.rules if not rule.passed)
            decision_ok = invoice.state == expected_state and actual_codes == expected_codes
            if decision_ok:
                decision_matches += 1
            if case.expected_decision.action != "post" and invoice.state == "posted":
                escaped_bad += 1
            scores.append(
                CaseScore(
                    case_id=case.id,
                    skipped=False,
                    passed=decision_ok and hits == len(keys),
                    reason=(
                        f"fields {hits}/{len(keys)}; "
                        f"decision {'match' if decision_ok else 'mismatch'} "
                        f"({invoice.state}: {', '.join(actual_codes) or 'none'})"
                    ),
                )
            )
    skipped = sum(1 for score in scores if score.skipped)
    scored = sum(1 for score in scores if not score.skipped)
    return EvalReport(
        gold_file=gold_path.name,
        case_count=len(scores),
        skipped_placeholders=skipped,
        scored=scored,
        correct_fields=correct_fields,
        total_fields=total_fields,
        decision_matches=decision_matches,
        escaped_bad_invoices=escaped_bad,
        cases=scores,
    )


def render_markdown(report: EvalReport) -> str:
    """A short summary. Placeholder runs say so in the first paragraph."""

    lines = [
        "# Eval run",
        "",
        f"Gold file: `{report.gold_file}`",
        "",
        f"- Cases: {report.case_count}",
        f"- Skipped placeholders: {report.skipped_placeholders}",
        f"- Scored: {report.scored}",
        f"- Field exact matches: {report.correct_fields}/{report.total_fields}",
        f"- Decision matches: {report.decision_matches}",
        f"- Escaped bad invoices: {report.escaped_bad_invoices}",
        "",
        "Field accuracy is exact match on vendor, number, date, PO, total, and each line.",
        "Escaped bad invoices are cases that should not auto-post and did.",
        "",
        "| Case | Skipped | Passed | Reason |",
        "| --- | --- | --- | --- |",
    ]
    for case in report.cases:
        passed = "" if case.passed is None else str(case.passed).lower()
        skipped = "yes" if case.skipped else "no"
        lines.append(f"| {case.case_id} | {skipped} | {passed} | {case.reason} |")
    lines.append("")
    return "\n".join(lines)


def write_results(report: EvalReport, results_dir: Path) -> None:
    """Write JSON and Markdown summaries. Both are gitignored."""

    results_dir.mkdir(parents=True, exist_ok=True)
    json_path = results_dir / RESULTS_JSON_NAME
    markdown_path = results_dir / RESULTS_MARKDOWN_NAME
    json_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    markdown_path.write_text(render_markdown(report), encoding="utf-8")


def check_baseline(report: EvalReport, baseline_path: Path) -> None:
    """Fail when the run's counts differ from the committed baseline."""

    expected = BaselineFile.model_validate_json(baseline_path.read_text(encoding="utf-8"))
    matches = (
        report.gold_file == expected.gold_file
        and report.case_count == expected.case_count
        and report.skipped_placeholders == expected.skipped_placeholders
        and report.scored == expected.scored
        and report.correct_fields == expected.correct_fields
        and report.total_fields == expected.total_fields
        and report.decision_matches == expected.decision_matches
        and report.escaped_bad_invoices == expected.escaped_bad_invoices
    )
    if not matches:
        raise BaselineMismatchError(expected, report)


def main(argv: list[str] | None = None) -> int:
    """Run the gold file and, with `--check-baseline`, compare counts."""

    parser = argparse.ArgumentParser(description="Run the invoice-agent eval skeleton.")
    parser.add_argument("--gold", type=Path, default=DEFAULT_GOLD)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--results-dir", type=Path, default=DEFAULT_RESULTS_DIR)
    parser.add_argument("--check-baseline", action="store_true")
    args = parser.parse_args(argv)
    report = run_eval(args.gold)
    write_results(report, args.results_dir)
    print(render_markdown(report))
    if args.check_baseline:
        try:
            check_baseline(report, args.baseline)
        except BaselineMismatchError as exc:
            print(str(exc), file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
