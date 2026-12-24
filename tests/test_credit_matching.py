"""A credit note is tied to the sale it reverses, and each sale can be reversed once."""

import random
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

from conftest import line


def pairs(con):
    return con.execute(
        """
        SELECT credit.invoice_no, sale.invoice_no, minutes_to_credit
        FROM credit_match
        JOIN fact_sales_line AS credit ON credit.line_key = credit_line_key
        JOIN fact_sales_line AS sale ON sale.line_key = sale_line_key
        ORDER BY credit.invoice_no
        """
    ).fetchall()


def test_a_credit_reverses_the_latest_equal_sale_that_is_still_open(build):
    con = build(
        [
            line("100001", "10001", 5, "1.00", "2011-01-01T09:00"),
            line("100002", "10001", 5, "1.00", "2011-01-03T09:00"),
            line("C100003", "10001", -5, "1.00", "2011-01-03T10:00"),
            line("C100004", "10001", -5, "1.00", "2011-01-04T09:00"),
            line("C100005", "10001", -5, "1.00", "2011-01-05T09:00"),
        ]
    )
    assert pairs(con) == [("C100003", "100002", 60), ("C100004", "100001", 4320)]


def test_customer_price_and_quantity_must_all_agree(build):
    con = build(
        [
            line("100001", "10001", 5, "1.00", "2011-01-01T09:00", customer=1),
            line("C100002", "10001", -5, "1.00", "2011-01-01T10:00", customer=2),
            line("C100003", "10001", -5, "0.90", "2011-01-01T10:00", customer=1),
            line("C100004", "10001", -4, "1.00", "2011-01-01T10:00", customer=1),
            line("C100005", "10001", -5, "1.00", "2011-01-01T10:00", customer=None),
        ]
    )
    assert pairs(con) == []


def test_set_based_matching_agrees_with_a_simple_stack_on_random_ledgers(build):
    rng = random.Random(20261224)
    rows, open_sales, expected = [], defaultdict(list), {}
    at = datetime(2011, 1, 1)
    for number in range(100_000, 101_500):
        at += timedelta(minutes=rng.randint(1, 600))
        key = (rng.randint(1, 4), f"1000{rng.randint(1, 3)}", rng.randint(1, 2))
        customer, code, units = key
        if rng.random() < 0.45:
            invoice = f"C{number}"
            rows.append(line(invoice, code, -units, "2.00", at.isoformat(), customer=customer))
            if open_sales[key]:
                expected[invoice] = open_sales[key].pop()
        else:
            rows.append(line(str(number), code, units, "2.00", at.isoformat(), customer=customer))
            open_sales[key].append(str(number))

    found = {credit: sale for credit, sale, _ in pairs(build(rows))}

    assert len(expected) > 400
    assert found == expected


def test_same_day_reversals_are_flagged_on_both_sides_and_leave_net_unchanged(build, scalar):
    con = build(
        [
            line("100001", "10001", 80995, "2.08", "2011-12-09T09:15"),
            line("C100002", "10001", -80995, "2.08", "2011-12-09T09:27"),
            line("100003", "10001", 3, "2.00", "2011-12-01T09:00"),
            line("C100004", "10001", -3, "2.00", "2011-12-02T09:00"),
            line("100005", "10001", 7, "2.00", "2011-12-01T09:00"),
            line("C100006", "10001", -7, "2.00", "2011-12-02T09:01"),
        ]
    )
    flagged = con.execute("SELECT invoice_no FROM fact_sales_line WHERE correction = 'reversed_within_24h' ORDER BY 1").fetchall()
    assert flagged == [("100001",), ("100003",), ("C100002",), ("C100004",)]  # exactly 24 hours still counts

    everything = scalar(con, "SELECT sum(amount_gbp) FROM fact_sales_line")
    without = scalar(con, "SELECT sum(amount_gbp) FROM fact_sales_line WHERE correction IS NULL")
    assert everything == without == Decimal("0.000")


def test_a_manual_credit_that_cancels_a_product_sale_is_moved_to_that_product(build):
    con = build(
        [
            line("556444", "22502", 60, "649.50", "2011-06-10T15:28", customer=15098),
            line("C556445", "M", -1, "38970.00", "2011-06-10T15:31", customer=15098),
            line("C556446", "M", -1, "38970.00", "2011-06-10T15:32", customer=15098),
            line("556447", "22503", 1, "20.00", "2011-06-10T15:40", customer=15098),
            line("C556448", "M", -1, "20.00", "2011-06-10T15:45", customer=15098),
        ]
    )
    rows = con.execute(
        """
        SELECT invoice_no, line_type, stock_code, correction IS NOT NULL, was_booked_as_manual
        FROM fact_sales_line JOIN dim_line_type USING (line_type_key) JOIN dim_product USING (product_key)
        ORDER BY invoice_no
        """
    ).fetchall()
    assert rows == [
        ("556444", "product_sale", "22502", True, False),
        ("556447", "product_sale", "22503", False, False),
        ("C556445", "product_credit", "22502", True, True),
        ("C556446", "manual", "M", False, False),
        ("C556448", "manual", "M", False, False),  # too small to link on the amount alone
    ]


def corrections(con):
    return dict(con.execute("SELECT invoice_no, correction FROM fact_sales_line WHERE correction IS NOT NULL").fetchall())


def test_a_credit_that_is_invoiced_again_is_set_aside_with_the_sale_it_reverses(build, scalar):
    con = build(
        [
            line("540815", "85220", 10, "2.10", "2011-01-11T12:55"),
            line("C550456", "85220", -10, "2.10", "2011-04-18T13:08"),
            line("550461", "85220", 10, "1.90", "2011-04-18T13:20"),
        ]
    )
    assert corrections(con) == {"540815": "invoiced_again", "C550456": "invoiced_again"}
    # What remains is the new invoice, and net sales are what they were.
    assert scalar(con, "SELECT sum(gross_gbp) FROM product_line WHERE correction IS NULL") == Decimal("19.000")
    assert scalar(con, "SELECT sum(amount_gbp) FROM product_line") == Decimal("19.000")


def test_a_partial_credit_that_is_invoiced_again_is_set_aside_with_the_new_invoice(build, scalar):
    con = build(
        [
            line("100001", "10001", 20, "2.00", "2011-01-11T09:00"),
            line("C100002", "10001", -10, "2.00", "2011-02-01T09:00"),
            line("100003", "10001", 10, "2.00", "2011-02-01T09:05"),
        ]
    )
    assert corrections(con) == {"C100002": "invoiced_again", "100003": "invoiced_again"}
    assert scalar(con, "SELECT sum(gross_gbp) FROM product_line WHERE correction IS NULL") == Decimal("40.000")


def test_a_partial_credit_invoiced_again_at_another_price_stays_a_credit(build):
    con = build(
        [
            line("100001", "10001", 20, "2.00", "2011-01-11T09:00"),
            line("C100002", "10001", -10, "2.00", "2011-02-01T09:00"),
            line("100003", "10001", 10, "1.80", "2011-02-01T09:05"),
        ]
    )
    assert corrections(con) == {}


def test_a_later_order_or_another_quantity_is_not_the_same_sale_invoiced_again(build):
    con = build(
        [
            line("100001", "10001", 10, "2.00", "2011-01-11T09:00", customer=1),
            line("C100002", "10001", -10, "2.00", "2011-02-01T09:00", customer=1),
            line("100003", "10001", 10, "2.00", "2011-02-02T09:01", customer=1),
            line("100004", "10001", 10, "2.00", "2011-01-11T09:00", customer=2),
            line("C100005", "10001", -10, "2.00", "2011-02-01T09:00", customer=2),
            line("100006", "10001", 9, "2.00", "2011-02-01T09:05", customer=2),
        ]
    )
    assert corrections(con) == {}


def test_one_new_invoice_explains_one_credit(build):
    con = build(
        [
            line("100001", "10001", 10, "2.00", "2011-01-11T09:00"),
            line("100002", "10001", 10, "2.00", "2011-01-12T09:00"),
            line("C100003", "10001", -10, "2.00", "2011-02-01T09:00"),
            line("C100004", "10001", -10, "2.00", "2011-02-01T09:01"),
            line("100005", "10001", 10, "2.00", "2011-02-01T09:05"),
        ]
    )
    assert corrections(con) == {"100001": "invoiced_again", "C100004": "invoiced_again"}


def test_a_new_invoice_that_is_reversed_itself_explains_nothing(build):
    con = build(
        [
            line("100001", "10001", 10, "2.00", "2011-01-11T09:00"),
            line("C100002", "10001", -10, "2.00", "2011-02-01T09:00"),
            line("100003", "10001", 10, "2.00", "2011-02-01T09:05"),
            line("C100004", "10001", -10, "2.00", "2011-02-01T09:10"),
        ]
    )
    assert corrections(con) == {"100003": "reversed_within_24h", "C100004": "reversed_within_24h"}


def test_no_line_belongs_to_two_corrections(build, scalar):
    """A chain of credits and new invoices, the way repeated price changes look in the ledger."""
    con = build(
        [
            line("100001", "10001", 10, "2.00", "2011-01-01T09:00"),
            line("C100002", "10001", -10, "2.00", "2011-02-01T09:00"),
            line("100003", "10001", 10, "1.80", "2011-02-01T09:05"),
            line("C100004", "10001", -10, "1.80", "2011-03-01T09:00"),
            line("100005", "10001", 10, "1.60", "2011-03-01T09:05"),
        ]
    )
    assert sorted(corrections(con)) == ["100001", "100003", "C100002", "C100004"]
    assert scalar(con, "SELECT sum(amount_gbp) FROM product_line WHERE correction IS NULL") == Decimal("16.000")
