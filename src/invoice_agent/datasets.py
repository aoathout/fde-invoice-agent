"""Catalog of invoice datasets. The files themselves stay out of git.

Licenses below were read from each source's metadata on 6 Dec 2026. A source
with no license is listed and refused. See docs/PLAN.md for the original links
and the caveats that still apply.
"""

import argparse
import hashlib
import subprocess
import sys
import urllib.request
from dataclasses import dataclass
from pathlib import Path

FATURA_ZENODO_RECORD_URL = "https://zenodo.org/records/10371464"
FATURA_ZENODO_FILE_URL = "https://zenodo.org/api/records/10371464/files/FATURA2.zip/content"
FATURA_ZENODO_MD5 = "4c9404462f22c5241eb1a290a02eb2a2"
FATURA_ZENODO_SIZE_NOTE = "690.7 MB zip (md5 from Zenodo metadata, not hashed locally)"
FATURA2_HF_URL = "https://huggingface.co/datasets/tasiam/FATURA2-invoices"
FATURA2_HF_REPO = "tasiam/FATURA2-invoices"
KATANAML_URL = "https://huggingface.co/datasets/katanaml-org/invoices-donut-data-v1"
KATANAML_REPO = "katanaml-org/invoices-donut-data-v1"
MYCHEN76_URL = "https://huggingface.co/datasets/mychen76/invoices-and-receipts_ocr_v1"
MYCHEN76_REPO = "mychen76/invoices-and-receipts_ocr_v1"

CC_BY_4 = "cc-by-4.0"
MIT_LICENSE = "mit"
DOWNLOAD_CHUNK_BYTES = 1024 * 1024
URL_OPEN_TIMEOUT_SECONDS = 120
HTTP_USER_AGENT = "fde-invoice-agent-dataset-download/0.1"
DATA_DIR_NAME = "data"
RAW_DIR_NAME = "raw"
LICENSE_BLOCK_EXIT_CODE = 2


class DatasetLicenseError(Exception):
    """Refusing to download a dataset whose license is unset or unknown."""


class ChecksumError(Exception):
    """A downloaded file did not match the published checksum."""


@dataclass(frozen=True)
class DatasetSource:
    """One external invoice dataset. `license_id` is None when we could not confirm it."""

    key: str
    title: str
    url: str
    license_id: str | None
    size_note: str
    hf_repo: str | None = None
    zenodo_file_url: str | None = None
    zenodo_md5: str | None = None

    @property
    def download_allowed(self) -> bool:
        return self.license_id is not None


DATASET_SOURCES: tuple[DatasetSource, ...] = (
    DatasetSource(
        key="fatura-zenodo",
        title="FATURA on Zenodo (10,000 synthetic invoices, 50 layouts)",
        url=FATURA_ZENODO_RECORD_URL,
        license_id=CC_BY_4,
        size_note=FATURA_ZENODO_SIZE_NOTE,
        zenodo_file_url=FATURA_ZENODO_FILE_URL,
        zenodo_md5=FATURA_ZENODO_MD5,
    ),
    DatasetSource(
        key="fatura2",
        title="FATURA2 mirror on Hugging Face",
        url=FATURA2_HF_URL,
        license_id=CC_BY_4,
        size_note="about 343 MB on the Hub",
        hf_repo=FATURA2_HF_REPO,
    ),
    DatasetSource(
        key="katanaml",
        title="katanaml invoices-donut-data-v1",
        url=KATANAML_URL,
        license_id=MIT_LICENSE,
        size_note="Hub card; smaller than FATURA",
        hf_repo=KATANAML_REPO,
    ),
    DatasetSource(
        key="mychen76",
        title="mychen76 invoices-and-receipts OCR v1",
        url=MYCHEN76_URL,
        license_id=None,
        size_note="about 282 MB; Hub metadata has no license field",
        hf_repo=MYCHEN76_REPO,
    ),
)


def source_by_key(key: str) -> DatasetSource:
    for source in DATASET_SOURCES:
        if source.key == key:
            return source
    known = ", ".join(source.key for source in DATASET_SOURCES)
    raise KeyError(f"unknown dataset {key!r}; known keys: {known}")


def require_known_license(source: DatasetSource) -> None:
    if source.license_id is None:
        raise DatasetLicenseError(
            f"{source.key} has no confirmed license ({source.url}). "
            "Read the dataset card before downloading it."
        )


def default_destination(source: DatasetSource, repo_root: Path) -> Path:
    return repo_root / DATA_DIR_NAME / RAW_DIR_NAME / source.key


def format_catalog() -> str:
    """Human-readable catalog. Downloads are opt-in and land in a gitignored directory."""

    lines = [
        "Invoice datasets are not committed.",
        "Downloads go to data/raw/<key>/, which is gitignored. Do not commit them.",
        "Check each dataset's license on its own page before reuse.",
        "",
    ]
    for source in DATASET_SOURCES:
        license_label = source.license_id if source.license_id is not None else "unset"
        download_label = "yes" if source.download_allowed else "no"
        lines.extend(
            [
                source.key,
                f"  {source.title}",
                f"  {source.url}",
                f"  license: {license_label}",
                f"  size: {source.size_note}",
                f"  download: {download_label}",
                "",
            ]
        )
    lines.append(
        "Download one source with: uv run python scripts/download_datasets.py --download <key>"
    )
    return "\n".join(lines)


def download(source: DatasetSource, dest: Path) -> None:
    """Download `source` into `dest`. Refuses when the license is unknown."""

    require_known_license(source)
    if source.zenodo_file_url is not None:
        _download_zenodo(source, dest)
        return
    if source.hf_repo is not None:
        _download_huggingface(source, dest)
        return
    raise ValueError(f"{source.key} has no download method")


def _download_zenodo(source: DatasetSource, dest: Path) -> None:
    if source.zenodo_file_url is None or source.zenodo_md5 is None:
        raise ValueError(f"{source.key} is missing a Zenodo file URL or checksum")
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        source.zenodo_file_url,
        headers={"User-Agent": HTTP_USER_AGENT},
    )
    digest = hashlib.md5()
    with (
        urllib.request.urlopen(request, timeout=URL_OPEN_TIMEOUT_SECONDS) as response,
        dest.open("wb") as handle,
    ):
        while True:
            chunk = response.read(DOWNLOAD_CHUNK_BYTES)
            if not chunk:
                break
            handle.write(chunk)
            digest.update(chunk)
    actual = digest.hexdigest()
    if actual != source.zenodo_md5:
        dest.unlink(missing_ok=True)
        raise ChecksumError(f"{source.key} md5 {actual} != {source.zenodo_md5}")
    print(f"Wrote {dest} (md5 {actual}). Attribute FATURA under {source.license_id}.")


def _download_huggingface(source: DatasetSource, dest: Path) -> None:
    if source.hf_repo is None:
        raise ValueError(f"{source.key} has no Hugging Face repo id")
    dest.mkdir(parents=True, exist_ok=True)
    script = (
        "from huggingface_hub import snapshot_download\n"
        "import sys\n"
        "snapshot_download(repo_id=sys.argv[1], repo_type='dataset', local_dir=sys.argv[2])\n"
    )
    subprocess.run(
        ["uvx", "--from", "huggingface_hub", "python", "-c", script, source.hf_repo, str(dest)],
        check=True,
    )
    print(f"Wrote {dest}. License: {source.license_id}. Do not commit this directory.")


def repo_root() -> Path:
    """Walk up from this file to the project that owns `pyproject.toml`."""

    for parent in Path(__file__).resolve().parents:
        if (parent / "pyproject.toml").is_file():
            return parent
    raise RuntimeError("pyproject.toml not found above datasets.py")


def main(argv: list[str] | None = None) -> int:
    """List datasets, or download one when `--download` is set."""

    parser = argparse.ArgumentParser(
        description="List or download invoice datasets. Nothing is committed."
    )
    parser.add_argument(
        "--download",
        choices=[source.key for source in DATASET_SOURCES],
        help="Download this source into data/raw/ (gitignored).",
    )
    parser.add_argument(
        "--dest",
        type=Path,
        default=None,
        help="Override the download directory. Defaults to data/raw/<key> from the repo root.",
    )
    args = parser.parse_args(argv)
    if args.download is None:
        print(format_catalog())
        return 0

    source = source_by_key(args.download)
    dest = args.dest if args.dest is not None else default_destination(source, repo_root())
    try:
        download(source, dest)
    except DatasetLicenseError as exc:
        print(str(exc), file=sys.stderr)
        return LICENSE_BLOCK_EXIT_CODE
    return 0
