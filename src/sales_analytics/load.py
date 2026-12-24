"""Read the UCI workbook into the raw_line table without changing a value."""

import fastexcel

from .model import RAW_COLUMNS, ReconciliationError

SHEETS = ("Year 2009-2010", "Year 2010-2011")
# Without these, a sheet whose invoices all look like numbers would come back as 489434.0.
TYPES = {
    "Invoice": "string",
    "StockCode": "string",
    "Description": "string",
    "Quantity": "float",
    "InvoiceDate": "datetime",
    "Price": "float",
    "Customer ID": "float",
    "Country": "string",
}


def load_workbook(con, path):
    book = fastexcel.read_excel(path)
    if tuple(book.sheet_names) != SHEETS:
        raise ReconciliationError(f"Expected the sheets {SHEETS}, found {book.sheet_names}")
    con.execute(f"CREATE OR REPLACE TABLE raw_line ({RAW_COLUMNS})")
    for number, name in enumerate(SHEETS, start=1):
        con.register("sheet", book.load_sheet(name, dtypes=TYPES).to_arrow())
        _refuse_lossy_numbers(con, name)
        con.execute(
            f"""
            INSERT INTO raw_line
            SELECT
                {number}, row_number() OVER () + 1, "Invoice", "StockCode", "Description", "Quantity",
                "InvoiceDate", "Price", "Customer ID", "Country"
            FROM sheet
            """
        )
        con.unregister("sheet")


def _refuse_lossy_numbers(con, name):
    """Excel stores every number as a float. Whole units and thousandths of a pound must survive the cast."""
    lossy = con.execute(
        """
        SELECT count(*) FROM sheet
        WHERE "Quantity" <> round("Quantity")
            OR "Customer ID" <> round("Customer ID")
            OR abs("Price" * 1000 - round("Price" * 1000)) > 1e-6
        """
    ).fetchone()[0]
    if lossy:
        raise ReconciliationError(f"{lossy} rows in {name} would lose precision")
