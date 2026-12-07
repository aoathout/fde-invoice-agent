"""Locate the repository root from this package."""

from pathlib import Path


def repo_root() -> Path:
    """Walk up from this file to the project that owns `pyproject.toml`."""

    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file():
            return parent
    raise RuntimeError("pyproject.toml not found above the invoice_agent package")
