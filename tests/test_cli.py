from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import duckdb
import pytest
from conftest import line

from sales_analytics import cli, source

SHARED_DAY = [
    line("100002", "10001", 3, "2.00", "2010-12-01T09:00", customer=2, sheet=sheet) for sheet in (1, 2)
]
LEDGER = [
    line("100001", "10001", 10, "2.00", "2010-11-01T09:00", sheet=1),
    *SHARED_DAY,
    line("100003", "10002", 1, "5.00", "2011-01-10T09:00", customer=None),
    line("C100004", "10001", -10, "2.00", "2011-01-20T09:00"),
    line("100003", "POST", 1, "4.00", "2011-01-10T09:00", customer=None),
]


def test_build_before_fetch_says_what_to_do(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["build"]) == 2
    assert "sales-analytics fetch" in capsys.readouterr().err


def test_fetch_keeps_a_download_that_is_already_right(packed_workbook, monkeypatch, capsys):
    folder = packed_workbook(LEDGER)
    monkeypatch.setattr(source, "URL", (folder / "nothing-to-download.zip").as_uri())

    assert cli.main(["fetch"]) == 0

    assert "nothing was downloaded" in capsys.readouterr().out


def test_fetch_replaces_a_damaged_download(packed_workbook, monkeypatch):
    folder = packed_workbook(LEDGER)
    archive = folder / cli.ARCHIVE
    published = archive.rename(folder / "published.zip")
    monkeypatch.setattr(source, "URL", published.as_uri())
    archive.write_bytes(published.read_bytes()[:100])

    assert cli.main(["fetch"]) == 0

    assert archive.read_bytes() == published.read_bytes()


def test_fetch_does_not_keep_a_file_that_differs(packed_workbook, monkeypatch, capsys):
    folder = packed_workbook(LEDGER)
    archive = folder / cli.ARCHIVE
    archive.unlink()
    changed = folder / "changed.zip"
    changed.write_bytes(b"a newer version")
    monkeypatch.setattr(source, "URL", changed.as_uri())

    assert cli.main(["fetch"]) == 1

    assert "SHA-256" in capsys.readouterr().err
    assert not list(archive.parent.iterdir())


@pytest.fixture
def interrupted():
    """The address of a local server that breaks off in the middle of its answer."""

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self.wfile.write(b"100\r\nonly the beginning")
            self.close_connection = True

        def log_message(self, *args):
            pass

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}/"
        server.shutdown()


@pytest.mark.parametrize("trouble", ["unreachable", "interrupted", "unreadable"])
def test_fetch_explains_what_went_wrong(trouble, tmp_path, monkeypatch, capsys, interrupted):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(source, "URL", interrupted if trouble == "interrupted" else (tmp_path / "missing.zip").as_uri())
    archive = tmp_path / cli.ARCHIVE
    if trouble == "unreadable":
        archive.mkdir(parents=True)

    assert cli.main(["fetch"]) == 1

    assert "Could not fetch the workbook" in capsys.readouterr().err
    assert not archive.is_file()


def test_build_turns_the_workbook_into_reports_dashboard_and_star_schema(packed_workbook):
    folder = packed_workbook(LEDGER)

    assert cli.main(["build"]) == 0

    # 10 x 2.00, 3 x 2.00 once although both sheets hold it, 1 x 5.00, minus the credit of 20.00.
    fact = folder / "data/star-schema/fact_sales_line.parquet"
    line_type = folder / "data/star-schema/dim_line_type.parquet"
    net = duckdb.sql(
        f"SELECT sum(amount_gbp)::DOUBLE FROM '{fact}' JOIN '{line_type}' USING (line_type_key) WHERE is_product_revenue"
    ).fetchall()
    assert net == [(11.0,)]
    assert "£11" in (folder / "reports/reconciliation.md").read_text(encoding="utf-8")
    assert "Cancelled or returned" in (folder / "reports/findings.md").read_text(encoding="utf-8")
    assert "<html" in (folder / "dashboard/index.html").read_text(encoding="utf-8")


def test_data_that_breaks_a_rule_changes_no_output(packed_workbook, capsys):
    folder = packed_workbook([*LEDGER, line("100009", "10001", 1, "2.00", "2010-12-01T09:00", customer=9, sheet=1)])
    earlier = folder / "dashboard/index.html"
    earlier.parent.mkdir()
    earlier.write_text("the last good version", encoding="utf-8")

    assert cli.main(["build"]) == 1

    assert "100009" in capsys.readouterr().err
    assert earlier.read_text(encoding="utf-8") == "the last good version"
    assert not (folder / "reports").exists()
