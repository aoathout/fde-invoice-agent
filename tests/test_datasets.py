"""Dataset catalog: known licenses can proceed, missing licenses cannot."""

from pathlib import Path

import pytest

from invoice_agent.datasets import (
    LICENSE_BLOCK_EXIT_CODE,
    DatasetLicenseError,
    default_destination,
    main,
    require_known_license,
    source_by_key,
)


def test_fatura_sources_have_licenses() -> None:
    fatura2 = source_by_key("fatura2")
    zenodo = source_by_key("fatura-zenodo")
    require_known_license(fatura2)
    require_known_license(zenodo)
    assert fatura2.license_id == "cc-by-4.0"
    assert zenodo.zenodo_md5


def test_mychen76_is_refused(tmp_path: Path) -> None:
    source = source_by_key("mychen76")
    with pytest.raises(DatasetLicenseError):
        require_known_license(source)
    assert main(["--download", "mychen76", "--dest", str(tmp_path)]) == LICENSE_BLOCK_EXIT_CODE


def test_catalog_says_not_to_commit(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    output = capsys.readouterr().out
    assert "not committed" in output
    assert "gitignored" in output
    assert "mychen76" in output


def test_default_destination_is_under_data_raw(tmp_path: Path) -> None:
    dest = default_destination(source_by_key("fatura2"), tmp_path)
    assert dest.parts[-3:] == ("data", "raw", "fatura2")
