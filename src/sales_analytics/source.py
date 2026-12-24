"""Fetch the public dataset and refuse anything that is not the exact file this project was built on."""

import hashlib
import shutil
import urllib.request
import zipfile
from pathlib import Path

URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
PAGE = "https://archive.ics.uci.edu/dataset/502/online+retail+ii"
CITATION = (
    "Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository. "
    "https://doi.org/10.24432/C5CG6D"
)
LICENCE = "CC BY 4.0"
ARCHIVE_SHA256 = "572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb"
WORKBOOK_NAME = "online_retail_II.xlsx"


class FingerprintError(RuntimeError):
    """The file differs from the one the published numbers come from."""


def sha256(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def check(archive, expected_sha256):
    found = sha256(archive)
    if found != expected_sha256:
        raise FingerprintError(
            f"The archive has SHA-256 {found}, expected {expected_sha256}. "
            "Download it again. If UCI has published a new version, the results need a fresh review."
        )


def download(target, expected_sha256=ARCHIVE_SHA256):
    """Download next to `target` and move the file there only if it is the expected one."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    try:
        with urllib.request.urlopen(URL, timeout=60) as response, open(partial, "wb") as handle:
            shutil.copyfileobj(response, handle)
        check(partial, expected_sha256)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)


def unpack(archive, folder, expected_sha256=ARCHIVE_SHA256):
    """Check the archive, then write its single workbook into `folder` and return the path."""
    check(archive, expected_sha256)
    with zipfile.ZipFile(archive) as bundle:
        if bundle.namelist() != [WORKBOOK_NAME]:
            raise FingerprintError(f"Expected only {WORKBOOK_NAME} in the archive, found {bundle.namelist()}")
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        workbook = folder / WORKBOOK_NAME
        with bundle.open(WORKBOOK_NAME) as packed, open(workbook, "wb") as handle:
            shutil.copyfileobj(packed, handle)
    return workbook
