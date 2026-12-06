"""The eval skeleton loads the placeholder gold row and matches its baseline."""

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
from invoice_agent.synth import PLACEHOLDER_VENDOR_NAME


def test_placeholder_gold_is_synthetic_and_unscored(tmp_path: Path) -> None:
    cases = load_gold(DEFAULT_GOLD)
    assert len(cases) == 1
    case = cases[0]
    assert case.schema_version == GOLD_SCHEMA_VERSION
    assert case.placeholder is True
    assert case.synthetic is True
    assert SYNTHETIC_MARKER in case.notes
    assert case.expected_extraction.vendor_name == PLACEHOLDER_VENDOR_NAME
    assert case.expected_decision.action == "review"

    report = run_eval(DEFAULT_GOLD)
    assert report.case_count == 1
    assert report.skipped_placeholders == 1
    assert report.scored == 0
    check_baseline(report, DEFAULT_BASELINE)
    write_results(report, tmp_path)
    assert (tmp_path / "latest.json").exists()
    assert "not an accuracy number" in (tmp_path / "latest.md").read_text(encoding="utf-8")


def test_a_real_case_misses_the_placeholder_baseline(tmp_path: Path) -> None:
    gold_path = tmp_path / "gold.jsonl"
    real = load_gold(DEFAULT_GOLD)[0].model_copy(
        update={"id": "not-a-placeholder", "placeholder": False, "synthetic": True}
    )
    gold_path.write_text(real.model_dump_json() + "\n", encoding="utf-8")

    report = run_eval(gold_path)
    assert report.scored == 1
    assert report.cases[0].passed is False
    with pytest.raises(BaselineMismatchError):
        check_baseline(report, DEFAULT_BASELINE)
