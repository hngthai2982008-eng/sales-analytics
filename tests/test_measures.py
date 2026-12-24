from decimal import Decimal

import pytest
from conftest import line, style_ledger


@pytest.mark.parametrize(
    ("sold_at", "credited_at", "expected"),
    [
        ("2011-01-01T09:00", "2011-01-01T10:00", "Within 1 hour"),
        ("2011-01-01T09:00", "2011-01-01T10:01", "1 to 24 hours"),
        ("2011-01-01T09:00", "2011-01-02T09:00", "1 to 24 hours"),
        ("2011-01-01T09:00", "2011-01-02T09:01", "1 to 7 days"),
        ("2011-01-01T09:00", "2011-01-08T09:00", "1 to 7 days"),
        ("2011-01-01T09:00", "2011-01-08T09:01", "7 to 30 days"),
        ("2011-01-01T09:00", "2011-01-31T09:00", "7 to 30 days"),
        ("2011-01-01T09:00", "2011-02-01T09:00", "Over 30 days"),
    ],
)
def test_credits_are_grouped_by_how_soon_they_follow_the_sale(build, scalar, sold_at, credited_at, expected):
    con = build(
        [
            line("100001", "10001", 5, "1.00", sold_at),
            line("C100002", "10001", -5, "1.00", credited_at),
        ]
    )
    assert scalar(con, "SELECT timing FROM credit_timing WHERE credit_lines > 0") == expected


def test_a_credit_that_is_invoiced_again_has_its_own_group(build, scalar):
    con = build(
        [
            line("100001", "10001", 5, "1.00", "2011-01-01T09:00"),
            line("C100002", "10001", -5, "1.00", "2011-03-01T09:00"),
            line("100003", "10001", 5, "0.90", "2011-03-01T09:10"),
        ]
    )
    assert scalar(con, "SELECT timing FROM credit_timing WHERE credit_lines > 0") == "Invoiced again within 24 hours"


def test_credits_without_an_equal_sale_say_what_is_known(build):
    con = build(
        [
            line("100001", "10001", 5, "1.00", "2011-01-01T09:00", customer=1),
            line("C100002", "10001", -2, "1.00", "2011-01-05T09:00", customer=1),
            line("C100003", "10001", -5, "1.00", "2011-01-05T09:00", customer=2),
            line("C100004", "10001", -5, "1.00", "2011-01-05T09:00", customer=None),
        ]
    )
    rows = con.execute("SELECT timing, credit_lines, credit_gbp FROM credit_timing WHERE credit_lines > 0 ORDER BY 1").fetchall()
    assert rows == [
        ("Bought before, no matching sale", 1, Decimal("2.000")),
        ("No identifiable earlier sale", 2, Decimal("10.000")),
    ]


def test_an_order_is_an_invoice_that_sells_a_product(build):
    con = build(
        [
            line("100001", "10001", 1, "10.00", "2011-01-01T09:00"),
            line("100001", "10002", 1, "5.00", "2011-01-01T09:00"),
            line("100001", "POST", 1, "3.00", "2011-01-01T09:00"),
            line("100002", "POST", 1, "3.00", "2011-01-01T09:00"),
            line("C100003", "10001", -1, "10.00", "2011-01-05T09:00"),
        ]
    )
    row = con.execute("SELECT orders, gross_gbp, credit_gbp, net_gbp FROM monthly_sales").fetchone()
    assert row == (1, Decimal("15.000"), Decimal("10.000"), Decimal("5.000"))


def test_the_hold_rule_counts_large_lines_and_those_reversed_within_24_hours(build):
    con = build(
        [
            line("100001", "10001", 1000, "6.00", "2011-01-01T09:00", customer=1),
            line("C100002", "10001", -1000, "6.00", "2011-01-01T09:10", customer=1),
            line("100003", "10001", 900, "6.00", "2011-02-01T09:00", customer=2),
            line("100004", "10001", 10, "6.00", "2011-02-01T09:00", customer=3),
            line("C100005", "10001", -10, "6.00", "2011-02-01T10:00", customer=3),
        ]
    )
    row = con.execute(
        "SELECT held_lines, held_corrections, held_reversed_gbp, all_reversed_gbp FROM hold_rule WHERE threshold_gbp = 5000"
    ).fetchone()
    assert row == (2, 1, Decimal("6000.000"), Decimal("6060.000"))


def test_a_burst_of_credits_after_most_sales_has_its_own_name(build, scalar):
    # Four late sales, so 116 of 120 came before the burst. The product was still sold now and then.
    con = build(style_ledger(["2010-05-10T09:00"] * 40, ["2010-01-10T09:00"] * 116 + ["2010-08-10T09:00"] * 4))
    assert scalar(con, "SELECT pattern FROM style_credit WHERE style_code = '20001'") == "Late burst"


def test_credits_spread_over_time_and_customers_are_called_persistent(build, scalar):
    months = [f"2010-{month:02d}" for month in range(1, 11)]
    con = build(
        style_ledger(
            [f"{month}-20T09:00" for month in months for _ in range(4)],
            [f"{month}-02T09:00" for month in months for _ in range(12)],
        )
    )
    assert scalar(con, "SELECT pattern FROM style_credit WHERE style_code = '20001'") == "Persistent"


@pytest.mark.parametrize(("credited_months", "expected"), [(1, "No clear pattern"), (5, "No clear pattern"), (6, "Persistent")])
def test_only_credits_in_six_different_months_are_called_persistent(build, scalar, credited_months, expected):
    con = build(
        style_ledger(
            [f"2010-{1 + n % credited_months:02d}-20T09:00" for n in range(42)],
            [f"2010-{month:02d}-02T09:00" for month in range(1, 11) for _ in range(12)],
        )
    )
    assert scalar(con, "SELECT pattern FROM style_credit WHERE style_code = '20001'") == expected


def test_a_few_credits_are_not_enough_to_call_a_pattern(build, scalar):
    con = build(style_ledger(["2010-03-10T09:00", "2010-06-10T09:00"], ["2010-02-10T09:00"] * 120))
    assert scalar(con, "SELECT pattern FROM style_credit WHERE style_code = '20001'") == "No clear pattern"


def test_a_reversed_order_does_not_make_a_best_seller(build):
    con = build(
        [
            line("100001", "10001", 1000, "9.00", "2011-01-01T09:00", customer=1),
            line("C100002", "10001", -1000, "9.00", "2011-01-01T09:12", customer=1),
            line("100003", "10002", 10, "9.00", "2011-01-01T10:00", customer=2),
        ]
    )
    rows = con.execute(
        "SELECT stock_code, rank_as_booked, rank_without_corrections FROM product_rank ORDER BY rank_as_booked"
    ).fetchall()
    assert rows == [("10001", 1, None), ("10002", 2, 1)]


def test_the_monthly_rate_is_given_with_and_without_corrections(build):
    con = build(
        [
            line("100001", "10001", 10, "10.00", "2011-01-01T09:00", customer=1),
            line("C100002", "10001", -10, "10.00", "2011-01-01T09:12", customer=1),
            line("100003", "10002", 10, "10.00", "2011-01-02T09:00", customer=2),
            line("C100004", "10002", -1, "10.00", "2011-01-20T09:00", customer=2),
        ]
    )
    # As booked 110 of 200 came back. Without the ten-minute mistake it is 10 of 100.
    assert con.execute("SELECT rate_as_booked, rate_without_corrections FROM monthly_rate").fetchall() == [(0.55, 0.10)]
