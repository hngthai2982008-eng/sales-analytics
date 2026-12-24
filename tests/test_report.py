from decimal import Decimal

import pytest
from conftest import line, style_ledger

from sales_analytics import checks, dashboard, report


def test_the_bridge_walks_from_the_workbook_total_to_net_product_sales(build):
    con = build(
        [
            line("100002", "10001", 3, "2.00", "2010-12-01T09:00", customer=2, sheet=1),
            line("100002", "10001", 3, "2.00", "2010-12-01T09:00", customer=2, sheet=2),
            line("100003", "10002", 4, "5.00", "2011-01-10T09:00"),
            line("100003", "POST", 1, "4.50", "2011-01-10T09:00"),
            line("C100004", "10002", -1, "5.00", "2011-01-20T09:00"),
        ]
    )
    assert report.bridge(con) == [
        ("Workbook, both sheets", 5, Decimal("31.500")),
        ("Days that both sheets contain, counted once", -1, Decimal("-6.000")),
        ("Lines in the fact table", 4, Decimal("25.500")),
        ("Postage and carriage", -1, Decimal("-4.500")),
        ("Net product sales", 3, Decimal("21.000")),
    ]


def test_the_size_of_the_review_list_is_measured_against_the_average_rate(build):
    months = [f"2010-{month:02d}" for month in range(1, 11)]
    con = build(
        style_ledger(
            [f"{month}-20T09:00" for month in months for _ in range(4)],
            [f"{month}-02T09:00" for month in months for _ in range(12)],
        )
    )
    # 40 of 120 sales of 50.00 were credited; the other product sold 10,000.00 without credits.
    # Average rate 2,000 / 16,000 = 12.5%, so 6,000 of sales would normally see 750 credited.
    row = con.execute("SELECT styles, gross_gbp, credit_gbp, excess_gbp FROM persistent_summary").fetchone()
    assert row == (1, Decimal("6000.000"), Decimal("2000.000"), Decimal("1250.000"))


def test_the_largest_reversed_sales_carry_the_date_of_the_sale(build):
    con = build(
        [
            line("100001", "10001", 100, "6.00", "2011-09-20T11:05", description="CHOPPING BOARD"),
            line("C100002", "10001", -100, "6.00", "2011-09-21T09:16", description="CHOPPING BOARD"),
        ]
    )
    assert "| 2011-09-20 | CHOPPING BOARD | £600 | 1,331 minutes |" in report.findings(con)


def test_a_manual_entry_that_was_tied_to_a_sale_is_named_next_to_the_rate(build):
    con = build(
        [
            line("100001", "10001", 100, "6.00", "2011-06-10T15:28", customer=1),
            line("C100002", "M", -1, "600.00", "2011-06-10T15:31", customer=1),
            line("100003", "10001", 100, "4.00", "2011-06-11T09:00", customer=2),
            line("C100004", "10001", -10, "4.00", "2011-06-20T09:00", customer=2),
        ]
    )
    # Booked: 640 of 1,000. Without the manual entry the product credits are 40 of 1,000.
    assert "one manual entry of £600 that names no product" in report.findings(con)
    assert "Without it, the rate as booked is 4.00%." in report.findings(con)


SALE = line("100001", "10001", 1, "5.00", "2010-12-31T20:00")
CREDIT = line("C100002", "10001", -1, "5.00", "2011-01-01T08:00")


@pytest.mark.parametrize(
    ("rows", "expected"),
    [
        ([SALE], "| As booked | £5 | £0 | 0.00% |"),
        ([SALE, CREDIT], "| Without invoice corrections | £0 | £0 | – |"),
        ([CREDIT], "| As booked | £0 | £5 | – |"),
        ([line("100001", "10001", -4, "0.00", "2011-01-03T09:00")], "| As booked | £0 | £0 | – |"),
    ],
    ids=["no credits", "nothing left after corrections", "credits only", "no priced line"],
)
def test_a_rate_that_cannot_be_computed_shows_a_dash(build, rows, expected):
    con = build(rows)
    assert checks.failures(con) == []
    assert expected in report.findings(con)
    assert "Net product sales" in report.reconciliation(con)
    assert "<html" in dashboard.render(con)
