"""Build the star schema in DuckDB from raw ledger lines."""

from importlib.resources import files

import pyarrow as pa

SQL = files("sales_analytics") / "sql"

RAW_COLUMNS = """
    source_sheet TINYINT NOT NULL,
    source_row INTEGER NOT NULL,
    invoice VARCHAR NOT NULL,
    stock_code VARCHAR NOT NULL,
    description VARCHAR,
    quantity INTEGER NOT NULL,
    invoiced_at TIMESTAMP NOT NULL,
    unit_price DECIMAL(18, 3) NOT NULL,
    customer_id INTEGER,
    country VARCHAR NOT NULL
"""


class ReconciliationError(RuntimeError):
    """The data broke a rule the model depends on, so no numbers are published."""


def load_rows(con, rows):
    """Load ledger lines given as dictionaries. Used for tests and small samples."""
    con.execute(f"CREATE OR REPLACE TABLE raw_line ({RAW_COLUMNS})")
    numbered = pa.Table.from_pylist([{**row, "source_row": number} for number, row in enumerate(rows, start=2)])
    con.register("ledger", numbered)
    con.execute("INSERT INTO raw_line BY NAME SELECT * FROM ledger")
    con.unregister("ledger")


def build(con):
    """Run the SQL steps in order and stop at the first broken rule."""
    _run(con, "01_stage.sql")
    _stop_if_any(
        con,
        "SELECT invoice_no FROM sheet_overlap_mismatch",
        "The overlapping days differ between the two sheets, so neither copy can be dropped",
    )
    _run(con, "02_classify.sql")
    _stop_if_any(
        con,
        "SELECT stock_code FROM stock_code_class WHERE matching_patterns <> 1",
        "Stock codes without exactly one meaning in ref_stock_code_class",
    )
    _stop_if_any(
        con,
        "SELECT invoice_no FROM typed_line WHERE booked_type IS NULL",
        "Product lines whose prefix, quantity and price contradict each other",
    )
    _run(con, "03_credits.sql")
    _run(con, "04_dimensions.sql")
    _stop_if_any(
        con,
        "SELECT DISTINCT source_country FROM clean_line WHERE source_country NOT IN (SELECT source_country FROM ref_country)",
        "Countries missing from ref_country",
    )
    _name_styles(con)
    _run(con, "05_fact.sql")
    _run(con, "06_measures.sql")


def style_name(names):
    """Name a style by the words all of its variants share at the start and the end, or by its main variant."""
    names = list(dict.fromkeys(names))
    words = [name.split() for name in names]
    start, end = _common(words), _common([part[::-1] for part in words])[::-1]
    shortest = min(words, key=len)
    if len(start) + len(end) >= len(shortest):
        return " ".join(shortest)
    if max(len(start), len(end)) >= 2:
        return " … ".join(" ".join(part) for part in (start, end) if part)
    others = len(names) - 1
    return f"{names[0]} and {others} other{'s' if others > 1 else ''}"


def _common(words):
    shared = []
    for column in zip(*words):
        if len(set(column)) > 1:
            break
        shared.append(column[0])
    return shared


def _name_styles(con):
    variants = con.execute(
        """
        SELECT style_code, list(product_name ORDER BY coalesce(sold, 0) DESC, stock_code)
        FROM dim_product
        LEFT JOIN (
            SELECT stock_code, sum(amount_gbp) AS sold
            FROM typed_line WHERE booked_type = 'product_sale' GROUP BY stock_code
        ) USING (stock_code)
        WHERE sold IS NOT NULL OR product_name <> 'No sales description recorded'
        GROUP BY style_code
        """
    ).fetchall()
    con.execute("CREATE OR REPLACE TEMP TABLE style_label (style_code VARCHAR, label VARCHAR)")
    if variants:
        con.executemany("INSERT INTO style_label VALUES (?, ?)", [(code, style_name(names)) for code, names in variants])
    con.execute(
        """
        UPDATE dim_product SET style_name = coalesce(
            (SELECT label FROM style_label WHERE style_label.style_code = dim_product.style_code), product_name
        )
        """
    )


def _run(con, name):
    con.execute((SQL / name).read_text(encoding="utf-8"))


def _stop_if_any(con, query, message):
    found = [str(row[0]) for row in con.execute(f"SELECT * FROM ({query}) LIMIT 6").fetchall()]
    if found:
        raise ReconciliationError(f"{message}: {', '.join(found)}")
