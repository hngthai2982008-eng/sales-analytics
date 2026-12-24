"""Command line entry point: fetch the public workbook, then build and reconcile everything from it."""

import argparse
import sys
import time
from http.client import HTTPException
from pathlib import Path

import duckdb

from . import checks, dashboard, load, model, report, source

RAW = Path("data/raw/uci-online-retail-ii")
ARCHIVE = RAW / "online_retail_ii.zip"
WAREHOUSE = Path("data/warehouse.duckdb")
STAR_SCHEMA = Path("data/star-schema")
TABLES = ("fact_sales_line", *checks.DIMENSIONS)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="sales-analytics", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download the workbook from UCI (44 MB) and check its fingerprint")
    commands.add_parser("build", help="build the star schema, reconcile it, and write the reports and the dashboard")
    return {"fetch": fetch, "build": build}[parser.parse_args(argv).command]()


def fetch():
    try:
        if ARCHIVE.exists() and source.sha256(ARCHIVE) == source.ARCHIVE_SHA256:
            print(f"{ARCHIVE.as_posix()} is here and its fingerprint matches, so nothing was downloaded")
            return 0
        print(f"Downloading 44 MB from {source.URL}. UCI can be slow, so this may take a few minutes.")
        source.download(ARCHIVE, source.ARCHIVE_SHA256)
    except source.FingerprintError as problem:
        return _stop(problem)
    except (OSError, HTTPException) as problem:
        return _stop(f"Could not fetch the workbook: {problem}. UCI is sometimes unavailable, so try again later.")
    print(f"Saved to {ARCHIVE.as_posix()}, fingerprint matches")
    return 0


def build():
    if not ARCHIVE.exists():
        print(f"{ARCHIVE.as_posix()} is missing. Run `sales-analytics fetch` first.", file=sys.stderr)
        return 2
    started = time.perf_counter()
    WAREHOUSE.unlink(missing_ok=True)
    with duckdb.connect(WAREHOUSE) as con:
        try:
            load.load_workbook(con, source.unpack(ARCHIVE, RAW, source.ARCHIVE_SHA256))
            model.build(con)
        except (source.FingerprintError, model.ReconciliationError) as problem:
            return _stop(problem)
        results = checks.run(con)
        failed = [check for check in results if not check.passed]
        if failed:
            return _stop("\n".join(f"{c.name}: expected {c.expected}, found {c.actual}" for c in failed))

        # Everything below only runs on numbers that agree with the workbook.
        _write(Path("reports/reconciliation.md"), report.reconciliation(con))
        _write(Path("reports/findings.md"), report.findings(con))
        _write(Path("dashboard/index.html"), dashboard.render(con))
        STAR_SCHEMA.mkdir(parents=True, exist_ok=True)
        for table in TABLES:
            con.execute(f"COPY {table} TO '{(STAR_SCHEMA / table).as_posix()}.parquet' (FORMAT parquet)")
    print(f"{len(results)} of {len(results)} checks passed in {time.perf_counter() - started:.0f} s")
    print("Wrote reports/, dashboard/index.html and data/star-schema/")
    return 0


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _stop(problem):
    print(f"Stopped, nothing was published. {problem}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
