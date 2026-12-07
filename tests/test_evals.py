"""Gold-set scoring: placeholders skip, and the committed baseline matches a fresh run."""

import json
from pathlib import Path

import pytest

from evals.models import GOLD_SCHEMA_VERSION
from evals.runner import (
    DEFAULT_BASELINE,
    DEFAULT_GOLD,
    BaselineMismatchError,
    check_baseline,
    load_gold,
    run_eval,
    write_results,
)
from invoice_agent.constants import SYNTHETIC_MARKER


def test_committed_gold_matches_the_baseline(tmp_path: Path) -> None:
    cases = load_gold(DEFAULT_GOLD)
    assert cases
    assert all(case.schema_version == GOLD_SCHEMA_VERSION for case in cases)
    assert all(case.placeholder is False and case.synthetic is True for case in cases)
    assert all(SYNTHETIC_MARKER in case.notes for case in cases)

    report = run_eval(DEFAULT_GOLD)
    check_baseline(report, DEFAULT_BASELINE)
    assert report.escaped_bad_invoices == 0
    assert report.decision_matches == report.scored
    assert report.correct_fields < report.total_fields
    write_results(report, tmp_path)
    summary = json.loads((tmp_path / "latest.json").read_text(encoding="utf-8"))
    assert summary["escaped_bad_invoices"] == 0


def test_placeholder_rows_are_skipped(tmp_path: Path) -> None:
    real = load_gold(DEFAULT_GOLD)[0]
    placeholder = real.model_copy(
        update={
            "id": "synthetic-placeholder",
            "placeholder": True,
            "notes": "SYNTHETIC placeholder",
        }
    )
    gold_path = tmp_path / "gold.jsonl"
    gold_path.write_text(placeholder.model_dump_json() + "\n", encoding="utf-8")
    report = run_eval(gold_path)
    assert report.skipped_placeholders == 1
    assert report.scored == 0
    with pytest.raises(BaselineMismatchError):
        check_baseline(report, DEFAULT_BASELINE)
