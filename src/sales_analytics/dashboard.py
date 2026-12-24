"""Render the dashboard as one HTML file that carries its own data and needs no network."""

import json
import string
from html import escape
from importlib.resources import files

from . import source
from .report import count, manual_entries, percent, pounds, ratio, totals

WEB = files("sales_analytics") / "web"
SMALLEST_LARGE_LINE = 500


def payload(con):
    """Everything the page needs. Amounts are whole thousandths of a pound, so sums in the browser are exact."""

    def rows(sql):
        cursor = con.execute(sql)
        names = [column[0] for column in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]

    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE dash_month AS
        SELECT DISTINCT month_start, month_label, is_partial_month, dense_rank() OVER (ORDER BY month_start) - 1 AS month
        FROM dim_date
        """
    )
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE dash_market AS
        SELECT market, row_number() OVER (ORDER BY sum(gross_gbp) DESC, market) - 1 AS position
        FROM product_line GROUP BY market
        """
    )
    con.execute(
        """
        CREATE OR REPLACE TEMP TABLE dash_line AS
        SELECT
            line.*, dash_month.month, dash_market.position AS market_position,
            line_type = 'product_sale' AS is_sale,
            (gross_gbp * 1000)::BIGINT AS gross,
            (credit_gbp * 1000)::BIGINT AS credit
        FROM product_line AS line JOIN dash_month USING (month_start) JOIN dash_market USING (market)
        """
    )
    con.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE dash_large_line AS
        SELECT line_key, invoiced_at, month, market_position, gross, correction, product_name
        FROM dash_line WHERE is_sale AND gross >= {SMALLEST_LARGE_LINE * 1000}
        """
    )
    amounts = """
        sum(gross)::BIGINT AS gross,
        sum(credit)::BIGINT AS credit,
        coalesce(sum(gross) FILTER (WHERE correction IS NOT NULL), 0)::BIGINT AS correctedGross,
        coalesce(sum(credit) FILTER (WHERE correction IS NOT NULL), 0)::BIGINT AS correctedCredit
    """
    products = [name for (name,) in con.execute("SELECT DISTINCT product_name FROM dash_large_line ORDER BY 1").fetchall()]
    large = rows(
        """
        SELECT
            strftime(invoiced_at, '%Y-%m-%d') AS day, month, market_position AS market, gross,
            coalesce(correction = 'reversed_within_24h', FALSE)::INTEGER AS reversed, minutes_to_credit AS minutes, product_name AS product
        FROM dash_large_line
        LEFT JOIN credit_match ON sale_line_key = line_key AND correction = 'reversed_within_24h'
        ORDER BY invoiced_at, line_key
        """
    )
    position = {name: number for number, name in enumerate(products)}
    return {
        "months": rows("SELECT month_label AS label, strftime(month_start, '%Y-%m') AS key FROM dash_month ORDER BY month"),
        "lastDay": con.execute("SELECT strftime(max(calendar_date), '%Y-%m-%d') FROM fact_sales_line JOIN dim_date USING (date_key)").fetchone()[0],
        "lastMonthIsPartial": con.execute("SELECT bool_or(is_partial_month) FROM dim_date").fetchone()[0],
        "markets": [name for (name,) in con.execute("SELECT market FROM dash_market ORDER BY position").fetchall()],
        "monthly": rows(
            f"""
            SELECT month, market_position AS market, {amounts},
                coalesce(sum(gross) FILTER (WHERE correction = 'reversed_within_24h'), 0)::BIGINT AS reversedGross,
                count(DISTINCT invoice_no) FILTER (WHERE is_sale) AS orders,
                count(DISTINCT invoice_no) FILTER (WHERE is_sale AND correction IS NULL) AS ordersKept
            FROM dash_line GROUP BY ALL ORDER BY ALL
            """
        ),
        "timingLabels": [name for (name,) in con.execute("SELECT timing FROM credit_timing ORDER BY position").fetchall()],
        "timing": rows(
            """
            SELECT month, market_position AS market, credit_timing.position - 1 AS bucket,
                count(*) AS lines, sum(line.credit)::BIGINT AS credit
            FROM dash_line AS line JOIN credit_line USING (line_key) JOIN credit_timing USING (timing)
            GROUP BY ALL ORDER BY ALL
            """
        ),
        "styles": [
            {**style, "name": display_name(style["name"])}
            for style in rows(
                """
                SELECT style_code AS code, style_name AS name, pattern, strftime(last_sale_date, '%Y-%m-%d') AS lastSale
                FROM style_credit WHERE pattern <> 'No clear pattern' ORDER BY credit_gbp DESC, style_code
                """
            )
        ],
        "styleMonthly": rows(
            f"""
            SELECT style_code AS style, month, market_position AS market, {amounts},
                count(*) FILTER (WHERE is_sale) AS saleLines,
                count(*) FILTER (WHERE NOT is_sale) AS creditLines,
                count(*) FILTER (WHERE is_sale AND correction IS NOT NULL) AS correctedSaleLines,
                count(*) FILTER (WHERE NOT is_sale AND correction IS NOT NULL) AS correctedCreditLines
            FROM dash_line
            WHERE style_code IN (SELECT style_code FROM style_credit WHERE pattern <> 'No clear pattern')
            GROUP BY ALL ORDER BY ALL
            """
        ),
        "products": [display_name(name) for name in products],
        "largeLines": [{**line, "product": position[line["product"]]} for line in large],
    }


def display_name(name):
    """The source writes names in capitals. This changes the case and stray spaces, never the words."""
    return string.capwords(name).replace(" ,", ",")


def summary(con):
    """The opening sentences, for the whole period and all markets."""
    gross, credit, corrected_gross, corrected_credit = totals(con)
    if not gross:
        return "This ledger holds no product sales."
    kept = ratio(credit - corrected_credit, gross - corrected_gross)
    top = con.execute(
        """
        SELECT count(*), sum(credit_gbp), max(minutes_to_credit)
        FROM (SELECT * FROM credit_line WHERE correction = 'reversed_within_24h' ORDER BY credit_gbp DESC, line_key LIMIT 3)
        """
    ).fetchone()
    sentences = [f"{percent(ratio(credit, gross))} of product sales were cancelled or returned."]
    if top[0] == 3:
        sentences.append(
            f"Three order lines, each reversed within {count(top[2])} minutes, make up {percent(top[1] / credit, 1)} of that value."
        )
    if kept is not None:
        sentences.append(f"With all invoice corrections set aside, the rate is {percent(kept)}.")
    return " ".join(sentences)


def peaks(con):
    """Say what the three highest months for credits have in common, if one order line dominates each of them."""
    months = con.execute(
        """
        SELECT strftime(month_start, '%B %Y'), max(credit_gbp) FILTER (WHERE correction = 'reversed_within_24h') / sum(credit_gbp),
            arg_max(was_booked_as_manual, credit_gbp) FILTER (WHERE correction = 'reversed_within_24h')
        FROM credit_line GROUP BY month_start ORDER BY sum(credit_gbp) DESC, month_start LIMIT 3
        """
    ).fetchall()
    if len(months) < 3 or any(share is None or share < 0.5 for _, share, _ in months):
        return ""
    (first, a, _), (second, b, _), (third, c, _) = months
    text = (
        f"Credits were highest in {first}, {second} and {third}. A single order line, reversed within a day, "
        f"makes up {percent(a, 0)}, {percent(b, 0)} and {percent(c, 0)} of the credits in those months."
    )
    manual = [month for month, _, booked_as_manual in months if booked_as_manual]
    if manual:
        text += f" In {' and '.join(manual)} it was credited by a manual entry without a product, matched by customer and amount."
    return text


def advice(con):
    """What the whole period suggests doing. Each point carries the measurement it rests on."""
    points = []
    highest = con.execute(
        """
        SELECT strftime(month_start, '%B %Y'), rate_as_booked, rate_without_corrections
        FROM monthly_rate WHERE rate_as_booked > rate_without_corrections ORDER BY rate_as_booked DESC, month_start LIMIT 1
        """
    ).fetchone()
    if highest:
        month, booked, kept = highest
        points.append(
            f"<strong>Report invoice corrections apart from returns.</strong> With them, {month} reads as {percent(booked)} "
            f"cancelled or returned. Without them it is {percent(kept)}."
        )
    held, soon, amount = con.execute(
        "SELECT held_lines, held_corrections, held_reversed_gbp FROM hold_rule WHERE threshold_gbp = 5000"
    ).fetchone()
    if soon:
        points.append(
            f"<strong>Ask for a second look at order lines from £5,000.</strong> That was {count(held)} lines in the whole period. "
            f"{count(soon)} of them, worth {pounds(amount)}, were reversed within 24 hours."
        )
    styles, *_, excess = con.execute("SELECT * FROM persistent_summary").fetchone()
    if styles:
        (first,) = con.execute(
            "SELECT style_name FROM style_credit WHERE pattern = 'Persistent' ORDER BY credit_gbp DESC, style_code LIMIT 1"
        ).fetchone()
        points.append(
            f"<strong>Read a sample of credit notes for the {count(styles)} persistent styles</strong>, starting with "
            f"{escape(display_name(first))}. At the average rate their credits would have been "
            f"{pounds(excess)} lower over the whole period. That is worth a short review, not a large project."
        )
    burst = [
        escape(display_name(name).rstrip("."))
        for (name,) in con.execute(
            "SELECT style_name FROM style_credit WHERE pattern = 'Late burst' ORDER BY credit_gbp DESC, style_code"
        ).fetchall()
    ]
    if burst:
        points.append(
            f"<strong>Leave {' and '.join(burst)} aside.</strong> Most of their credits came within two months, "
            "when at least 95% of their sales had already been made."
        )
    return "".join(f"<li>{point}</li>" for point in points)


def render(con):
    data = {name: _pack(value) if name in PACKED else value for name, value in payload(con).items()}
    parts = {
        "css": (WEB / "style.css").read_text(encoding="utf-8"),
        "js": (WEB / "app.js").read_text(encoding="utf-8"),
        "summary": summary(con),
        "peaks": peaks(con),
        "advice": advice(con),
        "manual": manual_entries(con),
        "citation": source.CITATION,
        "licence": source.LICENCE,
        "page": source.PAGE,
        # "<" is escaped so that no product name can close the script element.
        "data": json.dumps(data, separators=(",", ":"), ensure_ascii=False).replace("<", "\\u003c"),
    }
    page = (WEB / "index.html").read_text(encoding="utf-8")
    for name, text in parts.items():
        page = page.replace("{{" + name + "}}", text)
    return page


PACKED = ("monthly", "timing", "styleMonthly", "largeLines")


def _pack(rows):
    """Name the columns once instead of in every row. This cuts the page to a third."""
    return {"columns": list(rows[0]) if rows else [], "rows": [list(row.values()) for row in rows]}
