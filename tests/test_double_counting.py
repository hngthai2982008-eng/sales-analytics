"""The two ways this dataset gets counted twice: overlapping sheets and duplicated keys."""

from decimal import Decimal

import pytest
from conftest import line

from sales_analytics import checks, model

FIRST_SHEET_ONLY = [line("100001", "10001", 10, "1.00", "2010-11-30T10:00", sheet=1)]
SHARED = [
    ("100002", "10002", 4, "2.50", "2010-12-01T09:00"),
    ("C100003", "10002", -1, "2.50", "2010-12-05T09:00"),
]
SECOND_SHEET_ONLY = [line("100004", "10003", 1, "7.00", "2010-12-10T10:00", sheet=2)]


def ledger():
    return (
        FIRST_SHEET_ONLY
        + [line(*row, sheet=1) for row in SHARED]
        + [line(*row, sheet=2) for row in SHARED]
        + SECOND_SHEET_ONLY
    )


def test_lines_present_in_both_sheets_count_once(build, scalar):
    con = build(ledger())

    naive = scalar(con, "SELECT sum(quantity * unit_price) FROM raw_line")
    clean = scalar(con, "SELECT sum(amount_gbp) FROM fact_sales_line")

    assert clean == Decimal("24.500")  # 10.00 + 10.00 - 2.50 + 7.00
    assert naive - clean == Decimal("7.500")  # the shared lines, counted a second time


def test_the_checks_notice_when_the_shared_days_are_not_removed(build, monkeypatch):
    """The expected total has to come from the two sheets, not from what the model happened to drop."""
    run = model._run

    def forget_the_shared_days(con, name):
        run(con, name)
        if name == "01_stage.sql":
            con.execute("INSERT INTO clean_line SELECT *, FALSE FROM stg_line ANTI JOIN clean_line USING (line_key)")

    monkeypatch.setattr(model, "_run", forget_the_shared_days)
    failed = {check.name: check for check in checks.failures(build(ledger()))}

    assert failed["workbook rows minus the shared days equal the fact rows"].expected == 4
    total = failed["workbook total minus the shared days equals the fact total"]
    assert (total.expected, total.actual) == (Decimal("24.500"), Decimal("32.000"))


def test_sheets_that_disagree_about_the_same_days_stop_the_build(build):
    rows = ledger()
    rows[1] = line("100002", "10002", 5, "2.50", "2010-12-01T09:00", sheet=1)

    with pytest.raises(model.ReconciliationError, match="overlap"):
        build(rows)


def test_identical_lines_inside_one_invoice_are_kept_and_flagged(build, scalar):
    row = line("100001", "10001", 2, "3.00", "2011-01-05T10:00")
    con = build([row, dict(row), line("100001", "10002", 1, "1.00", "2011-01-05T10:00")])

    assert scalar(con, "SELECT sum(amount_gbp) FROM fact_sales_line") == Decimal("13.000")
    assert scalar(con, "SELECT count(*) FROM fact_sales_line WHERE is_repeated_line") == 1


def test_a_duplicated_product_key_is_reported_with_the_inflated_total(build):
    con = build(ledger())
    assert checks.failures(con) == []

    con.execute("INSERT INTO dim_product SELECT * FROM dim_product WHERE stock_code = '10003'")

    failed = {check.name: check for check in checks.failures(con)}
    assert "dim_product has one row per key" in failed
    assert "joining every dimension keeps the total" in failed
    assert failed["joining every dimension keeps the total"].actual == Decimal("31.500")
    assert failed["joining every dimension keeps the total"].expected == Decimal("24.500")
