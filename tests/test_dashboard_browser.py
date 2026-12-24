"""Open the page in Chrome, move every filter and compare what it shows with SQL on the fact lines."""

from itertools import combinations_with_replacement
from pathlib import Path

import duckdb
import pytest
from axe_playwright_python.sync_playwright import Axe
from conftest import line, style_ledger
from playwright.sync_api import expect, sync_playwright

from sales_analytics import cli, dashboard

pytestmark = pytest.mark.browser
ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        chrome = playwright.chromium.launch(channel="chrome")
        yield chrome
        chrome.close()


@pytest.fixture
def open_page(browser, tmp_path):
    """Render a warehouse, open it, and fail the test if the page logs an error."""
    problems = []
    contexts = []

    def _open(con, **options):
        file = tmp_path / "index.html"
        file.write_text(dashboard.render(con), encoding="utf-8")
        context = browser.new_context(**{"viewport": {"width": 1280, "height": 900}, **options})
        contexts.append(context)
        page = context.new_page()
        page.on("pageerror", lambda error: problems.append(str(error)))
        page.on("console", lambda message: problems.append(message.text) if message.type in ("error", "warning") else None)
        page.goto(file.as_uri())
        expect(page.locator("#net[data-value]")).to_be_visible()
        return page

    yield _open
    for context in contexts:
        context.close()
    assert problems == []


@pytest.fixture
def small(build):
    months = [f"2010-{month:02d}" for month in range(1, 7)]
    rows = style_ledger(
        [f"{month}-20T09:00" for month in months for _ in range(6)],
        [f"{month}-02T09:00" for month in months for _ in range(20)],
    )
    rows += [
        line("800001", "40001", 3000, "7.00", "2010-03-03T09:00", customer=9001),
        line("C800002", "40001", -3000, "7.00", "2010-03-03T09:16", customer=9001),
        line("800003", "40001", 800, "7.125", "2010-04-05T09:00", customer=9002, country="France"),
        line("C800004", "40001", -800, "7.125", "2010-05-05T09:00", customer=9002, country="France"),
        line("800005", "40001", 800, "6.995", "2010-05-05T09:05", customer=9002, country="France"),
    ]
    return build(rows)


READ = """
(choices) => choices.map(([from, to, market, apart]) => {
  const set = (id, value) => { document.getElementById(id).value = value; };
  set("from", from); set("to", to); set("market", market);
  document.querySelector(`[name=corrections][value=${apart ? "apart" : "include"}]`).checked = true;
  document.getElementById("filters").dispatchEvent(new Event("change"));
  const value = (id) => Number(document.getElementById(id).dataset.value);
  const foot = [...document.querySelectorAll("#styles-table tfoot tr")].map((row) => row.cells[2].textContent);
  return {
    net: value("net"), credit: value("credit"), orders: value("orders"), held: value("held"), heldReversed: value("held-reversed"),
    timing: Number(document.getElementById("timing-table").dataset.total),
    listed: Number(document.getElementById("styles-table").dataset.listed),
    shown: document.getElementById("credit").value, total: foot[2],
  };
})
"""


def compare(page, con, choices):
    """Every figure on the page against a fresh query on the fact lines."""
    months = [key for (key,) in con.execute("SELECT DISTINCT month_start FROM dim_date ORDER BY 1").fetchall()]
    markets = page.locator("#market option").all_inner_texts()
    for choice, seen in zip(choices, page.evaluate(READ, choices)):
        first, last, market, apart = choice
        kept = "correction IS NULL" if apart else "TRUE"
        row = con.execute(
            f"""
            SELECT
                coalesce(sum(amount_gbp) FILTER ({kept}), 0) * 1000,
                coalesce(sum(credit_gbp) FILTER ({kept}), 0) * 1000,
                count(DISTINCT invoice_no) FILTER (line_type = 'product_sale' AND {kept}),
                coalesce(sum(credit_gbp), 0) * 1000,
                coalesce(sum(credit_gbp) FILTER ({kept} AND style_code IN (SELECT style_code FROM style_credit WHERE pattern <> 'No clear pattern')), 0) * 1000,
                count(*) FILTER (gross_gbp >= 5000),
                count(*) FILTER (gross_gbp >= 5000 AND correction = 'reversed_within_24h')
            FROM product_line
            WHERE month_start BETWEEN ? AND ? AND (? = 'All markets' OR market = ?)
            """,
            [months[first], months[last], markets[market + 1], markets[market + 1]],
        ).fetchone()
        expected = dict(zip(["net", "credit", "orders", "timing", "listed", "held", "heldReversed"], map(int, row)))
        assert {name: seen[name] for name in expected} == expected, f"{choice} {markets[market + 1]}"
        assert seen["shown"] == seen["total"], choice


def test_every_filter_agrees_with_sql(open_page, small):
    page = open_page(small)
    count = page.locator("#from option").count()
    markets = page.locator("#market option").count()
    choices = [
        [first, last, market, apart]
        for first, last in combinations_with_replacement(range(count), 2)
        for market in range(-1, markets - 1)
        for apart in (False, True)
    ]
    assert len(choices) == 126
    compare(page, small, choices)


@pytest.mark.full_data
def test_the_published_dashboard_agrees_with_sql(open_page):
    with duckdb.connect(ROOT / cli.WAREHOUSE) as con:
        page = open_page(con)
        single = [[month, month, market, apart] for month in range(25) for market in range(-1, 4) for apart in (False, True)]
        growing = [[0, last, market, apart] for last in range(25) for market in (-1, 1) for apart in (False, True)]
        compare(page, con, single + growing)


def test_the_threshold_agrees_with_sql(open_page, small):
    page = open_page(small)
    slider = page.locator("#threshold")
    slider.focus()
    page.keyboard.press("Home")
    for limit in (500, 750, 1000, 1500, 2000, 3000, 4000, 5000, 7500, 10000, 15000, 20000, 30000):
        held, held_reversed = small.execute(
            "SELECT count(*), count(*) FILTER (correction = 'reversed_within_24h') FROM product_line WHERE gross_gbp >= ?", [limit]
        ).fetchone()
        assert slider.get_attribute("aria-valuetext") == f"£{limit:,}"
        assert (page.locator("#held").inner_text(), page.locator("#held-reversed").inner_text()) == (str(held), str(held_reversed))
        page.keyboard.press("ArrowRight")


def test_the_last_month_can_never_be_before_the_first(open_page, small):
    page = open_page(small)
    page.select_option("#from", label="May 2010")
    page.select_option("#to", label="Feb 2010")
    assert page.locator("#scope").inner_text() == "Feb 2010, all markets"
    page.get_by_role("button", name="Reset").click()
    expect(page.locator("#scope")).to_contain_text("Jan 2010 to Jun 2010")


def test_months_can_be_read_with_the_keyboard(open_page, small):
    page = open_page(small)
    page.locator("#months-chart").focus()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("End")
    spoken = page.locator("#months-chart [role=status]").inner_text()
    assert spoken.startswith("Jun 2010") and "Cancelled or returned £300" in spoken


def test_a_selection_without_sales_says_so(open_page, build):
    page = open_page(
        build(
            [
                line("100001", "10001", 1, "10.00", "2010-01-05T09:00"),
                line("100002", "10001", 1, "10.00", "2010-03-05T09:00", country="France"),
            ]
        )
    )
    page.select_option("#from", label="Feb 2010")
    page.select_option("#to", label="Feb 2010")
    assert page.locator("#net").inner_text() == "£0"
    assert page.locator("#rate").inner_text() == "–"
    assert page.locator("#orders-note").inner_text() == "No orders in this selection"


@pytest.mark.parametrize("width", [360, 390, 768, 1440])
@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_no_sideways_scrolling_and_no_accessibility_violations(open_page, small, width, scheme):
    page = open_page(small, viewport={"width": width, "height": 800}, color_scheme=scheme)
    page.get_by_text("Show the months as a table").click()
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    violations = Axe().run(page).response["violations"]
    assert [(rule["id"], [node["target"] for node in rule["nodes"]][:3]) for rule in violations] == []
