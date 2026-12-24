"""Small hand-written ledgers. Every row is invented for the test that uses it."""

import io
import zipfile
from datetime import datetime

import duckdb
import pytest
from openpyxl import Workbook

from sales_analytics import cli, load, model, source


def line(invoice, code, quantity, price, at, customer=1001, sheet=2, description=None, country="United Kingdom"):
    return {
        "source_sheet": sheet,
        "invoice": invoice,
        "stock_code": code,
        "description": description or f"ITEM {code}",
        "quantity": quantity,
        "invoiced_at": datetime.fromisoformat(at),
        "unit_price": price,
        "customer_id": customer,
        "country": country,
    }


def style_ledger(credit_dates, sale_dates):
    rows = [line(f"1{n:05d}", "20001", 1, "50.00", at, customer=n) for n, at in enumerate(sale_dates)]
    rows += [line(f"C2{n:05d}", "20001", -1, "50.00", at, customer=n) for n, at in enumerate(credit_dates)]
    # A large ordinary product keeps the average credit rate low.
    rows += [line(f"3{n:05d}", "30001", 1, "5.00", "2010-06-15T09:00", customer=5000 + n) for n in range(2000)]
    return rows


@pytest.fixture
def build():
    """Build the whole model from a list of ledger lines, in memory."""

    connections = []

    def _build(rows):
        con = duckdb.connect()
        connections.append(con)
        model.load_rows(con, rows)
        model.build(con)
        return con

    yield _build
    for con in connections:
        con.close()


@pytest.fixture
def scalar():
    def _scalar(con, sql):
        return con.execute(sql).fetchone()[0]

    return _scalar


SHEET_HEADER = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price", "Customer ID", "Country"]


@pytest.fixture
def packed_workbook(tmp_path, monkeypatch):
    """Write ledger lines as a two-sheet workbook, zipped the way UCI ships it, and work from its folder."""

    def _pack(rows):
        book = Workbook()
        book.remove(book.active)
        for number, name in enumerate(load.SHEETS, start=1):
            sheet = book.create_sheet(name)
            sheet.append(SHEET_HEADER)
            for row in rows:
                if row["source_sheet"] == number:
                    invoice = row["invoice"]
                    sheet.append(
                        [
                            int(invoice) if invoice.isdigit() else invoice,
                            row["stock_code"], row["description"], row["quantity"], row["invoiced_at"],
                            float(row["unit_price"]), row["customer_id"], row["country"],
                        ]
                    )
        content = io.BytesIO()
        book.save(content)
        archive = tmp_path / cli.ARCHIVE
        archive.parent.mkdir(parents=True)
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr(source.WORKBOOK_NAME, content.getvalue())
        monkeypatch.setattr(source, "ARCHIVE_SHA256", source.sha256(archive))
        monkeypatch.chdir(tmp_path)
        return tmp_path

    return _pack
