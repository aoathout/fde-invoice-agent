"""Eval runner stub.

Placeholder rows are skipped on purpose, so a green run is not an accuracy
claim. Adding a real case changes the counts and fails the committed baseline
until that baseline is updated on purpose.
"""

import argparse
import sys
from pathlib import Path

from pydantic import ValidationError

from evals.models import BaselineFile, CaseScore, EvalReport, GoldCase

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GOLD = REPO_ROOT / "evals" / "gold" / "placeholder.jsonl"
DEFAULT_BASELINE = REPO_ROOT / "evals" / "baselines" / "placeholder.json"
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
            f"expected {expected.case_count} cases, "
            f"{expected.skipped_placeholders} skipped, {expected.scored} scored; "
            f"got {actual.case_count} cases, "
            f"{actual.skipped_placeholders} skipped, {actual.scored} scored"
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
    """Score one case. Placeholders are skipped. Real scorers are not written yet."""

    if case.placeholder:
        return CaseScore(
            case_id=case.id,
            skipped=True,
            passed=None,
            reason="synthetic placeholder; not an accuracy measurement",
        )
    return CaseScore(
        case_id=case.id,
        skipped=False,
        passed=False,
        reason="no task scorer is implemented yet",
    )


def run_eval(gold_path: Path) -> EvalReport:
    """Score every row in `gold_path` and return the summary."""

    scores = [score_case(case) for case in load_gold(gold_path)]
    skipped = sum(1 for score in scores if score.skipped)
    scored = sum(1 for score in scores if not score.skipped)
    return EvalReport(
        gold_file=gold_path.name,
        case_count=len(scores),
        skipped_placeholders=skipped,
        scored=scored,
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
        "",
        "Skipped rows are synthetic placeholders. This report is not an accuracy number.",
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
