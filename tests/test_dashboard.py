"""The dashboard computes in the browser, so the data it carries has to add up to the SQL totals."""

import json
import re

from conftest import line, style_ledger

from sales_analytics import dashboard

LEDGER = [
    # January, United Kingdom: one large order reversed after ten minutes, one that stood.
    line("100001", "10001", 1000, "6.00", "2011-01-03T09:00", customer=1),
    line("C100002", "10001", -1000, "6.00", "2011-01-03T09:10", customer=1),
    line("100003", "10001", 100, "6.005", "2011-01-04T09:00", customer=2),
    line("100003", "10002", 10, "2.00", "2011-01-04T09:00", customer=2),
    # A credit in February for the January sale, and a sale abroad.
    line("C100004", "10002", -10, "2.00", "2011-02-10T09:00", customer=2),
    line("100005", "10002", 5, "2.00", "2011-02-11T09:00", customer=3, country="France"),
    # An order that only has a corrected line must not count as an order without corrections.
    line("100006", "10001", 1, "6.00", "2011-02-12T09:00", customer=4),
    line("C100007", "10001", -1, "6.00", "2011-02-12T09:05", customer=4),
    line("100008", "POST", 1, "9.99", "2011-02-12T09:00", customer=4),
]


def thousandths(con, sql):
    return int(con.execute(sql).fetchone()[0] * 1000)


def test_months_and_markets_add_up_to_the_sql_totals(build, scalar):
    con = build(LEDGER)
    monthly = dashboard.payload(con)["monthly"]
    assert sum(row["gross"] for row in monthly) == thousandths(con, "SELECT sum(gross_gbp) FROM product_line")
    assert sum(row["credit"] for row in monthly) == thousandths(con, "SELECT sum(credit_gbp) FROM product_line")
    assert sum(row["correctedCredit"] for row in monthly) == 6_006_000
    assert sum(row["orders"] for row in monthly) == 4
    assert sum(row["ordersKept"] for row in monthly) == 2


def test_listed_styles_never_exceed_the_total_and_timing_covers_every_credit(build):
    months = [f"2010-{month:02d}" for month in range(1, 11)]
    con = build(
        style_ledger(
            [f"{month}-20T09:00" for month in months for _ in range(4)],
            [f"{month}-02T09:00" for month in months for _ in range(12)],
        )
    )
    data = dashboard.payload(con)
    assert [style["code"] for style in data["styles"]] == ["20001"]
    assert sum(row["gross"] for row in data["styleMonthly"]) == 6_000_000
    assert sum(row["credit"] for row in data["styleMonthly"]) == 2_000_000
    assert sum(row["credit"] for row in data["timing"]) == 2_000_000


def test_large_order_lines_are_the_ones_the_hold_rule_counts(build):
    con = build(LEDGER)
    lines = dashboard.payload(con)["largeLines"]
    held, corrected = con.execute("SELECT held_lines, held_corrections FROM hold_rule WHERE threshold_gbp = 500").fetchone()
    assert (len(lines), sum(row["reversed"] for row in lines)) == (held, corrected) == (2, 1)


MANUAL = [
    line("100001", "10001", 100, "6.00", "2011-06-10T15:28", customer=1),
    line("C100002", "M", -1, "600.00", "2011-06-10T15:31", customer=1),
    line("100003", "10001", 100, "4.00", "2011-06-11T09:00", customer=2),
    line("C100004", "10001", -10, "4.00", "2011-06-20T09:00", customer=2),
]


def test_the_page_names_a_manual_entry_that_counts_as_a_credit(build):
    page = dashboard.render(build(MANUAL))
    assert "one manual entry of £600 that names no product" in page
    assert "Without it, the rate as booked is 4.00%." in page


def test_the_page_is_silent_about_manual_entries_when_none_was_counted(build):
    assert "manual entry" not in dashboard.render(build(LEDGER))


def test_a_peak_that_rests_on_a_manual_entry_says_so(build):
    reversed_order = [
        [line(f"10{n}001", "10001", 100, "6.00", f"2011-0{n}-05T09:00", customer=n), line(f"C10{n}002", "10001", -100, "6.00", f"2011-0{n}-05T09:10", customer=n)]
        for n in (3, 4)
    ]
    text = dashboard.peaks(build([*MANUAL, *reversed_order[0], *reversed_order[1]]))
    assert text.startswith("Credits were highest in June 2011, March 2011 and April 2011.")
    assert text.endswith("In June 2011 it was credited by a manual entry without a product, matched by customer and amount.")


def test_the_page_needs_nothing_from_the_network(build):
    page = dashboard.render(build(LEDGER))
    assert "default-src 'none'" in page
    assert not re.search(r"<(?:script|link|img)[^>]+(?:src|href)=[\"']?https?:", page)


def test_a_product_name_cannot_break_out_of_the_page(build):
    con = build([line("100001", "10001", 1000, "6.00", "2011-01-03T09:00", description="</script><b>LAMP</b> & CO")])
    page = dashboard.render(con)
    assert page.count("</script>") == 2
    data = json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', page, re.S)[1])
    assert data["products"] == ["</script><b>lamp</b> & Co"]
