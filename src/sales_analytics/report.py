"""Write the evidence behind the published numbers as Markdown, straight from the SQL views."""

from . import checks, source


def reconciliation(con):
    results = checks.run(con)
    first_day, last_day, partial = con.execute(
        "SELECT min(calendar_date), max(calendar_date), bool_or(is_partial_month) "
        "FROM fact_sales_line JOIN dim_date USING (date_key)"
    ).fetchone()
    parts = [
        "# Reconciliation",
        "Written by `sales-analytics build`. Every total is computed from the ledger lines, in pounds sterling.",
        f"- Source: {source.CITATION} Licence: {source.LICENCE}.",
        f"- Archive SHA-256: `{source.ARCHIVE_SHA256}`",
        f"- Period: {first_day} to {last_day}{', so the last month is incomplete' if partial else ''}.",
        "## From the workbook to net product sales",
        table(["Step", "Lines", "Amount"], [(label, count(lines), pounds(amount)) for label, lines, amount in bridge(con)]),
        f"## Checks: {sum(check.passed for check in results)} of {len(results)} passed",
        table(
            ["Check", "Expected", "Found", "Result"],
            [(c.name, plain(c.expected), plain(c.actual), "passed" if c.passed else "FAILED") for c in results],
        ),
        "## Lines the model keeps and flags",
        table(
            ["Flag", "Lines", "Amount"],
            [
                (label, count(lines), pounds(amount))
                for label, lines, amount in con.execute(
                    """
                    SELECT 'Identical line repeated inside one invoice', count(*), coalesce(sum(amount_gbp), 0)
                    FROM fact_sales_line WHERE is_repeated_line
                    UNION ALL
                    SELECT 'Product line without a customer number', count(*), coalesce(sum(amount_gbp), 0)
                    FROM product_line WHERE customer_key = -1
                    UNION ALL
                    SELECT 'Manual credit counted against a sale of the same amount', count(*), coalesce(sum(amount_gbp), 0)
                    FROM fact_sales_line WHERE was_booked_as_manual
                    """
                ).fetchall()
            ],
        ),
    ]
    return "\n\n".join(parts) + "\n"


def bridge(con):
    """One row per step from the workbook total to net product sales."""
    workbook = con.execute("SELECT count(*), sum(quantity * unit_price) FROM raw_line").fetchone()
    ledger = con.execute("SELECT count(*), sum(amount_gbp) FROM fact_sales_line").fetchone()
    others = con.execute(
        """
        SELECT line_type_label, -count(*), -sum(amount_gbp)
        FROM fact_sales_line JOIN dim_line_type USING (line_type_key)
        WHERE NOT is_product_revenue
        GROUP BY line_type_key, line_type_label ORDER BY line_type_key
        """
    ).fetchall()
    net = con.execute("SELECT count(*), coalesce(sum(amount_gbp), 0) FROM product_line").fetchone()
    return [
        ("Workbook, both sheets", *workbook),
        ("Days that both sheets contain, counted once", ledger[0] - workbook[0], ledger[1] - workbook[1]),
        ("Lines in the fact table", *ledger),
        *others,
        ("Net product sales", *net),
    ]


def findings(con):
    gross, credit, corrected_gross, corrected_credit = totals(con)
    kept_gross, kept_credit = gross - corrected_gross, credit - corrected_credit
    kinds = con.execute(
        """
        SELECT
            CASE correction WHEN 'reversed_within_24h' THEN 'Reversed within 24 hours' ELSE 'Invoiced again within 24 hours' END,
            sum(gross_gbp), sum(credit_gbp)
        FROM product_line WHERE correction IS NOT NULL GROUP BY correction ORDER BY correction DESC
        """
    ).fetchall()
    parts = [
        "# Findings",
        "Written by `sales-analytics build` from the SQL views named in each section. The README and the case study quote "
        "these numbers. The source marks cancellations and gives no reason, so “cancelled or returned” is as far as it goes.",
        "## How much is cancelled or returned",
        "`monthly_sales`, `product_line`. The source has no field for invoice corrections, so the model infers them: sale lines "
        "reversed in full within 24 hours, and credits followed within 24 hours by a new invoice to the same customer for the same "
        "product and units. Both lines of each pair are set aside, so net product sales stay the same.",
        table(
            ["", "Gross product sales", "Cancelled or returned", "Rate"],
            [
                ("As booked", pounds(gross), pounds(credit), percent(ratio(credit, gross))),
                *[(name, pounds(sold), pounds(back), "") for name, sold, back in kinds],
                ("Without invoice corrections", pounds(kept_gross), pounds(kept_credit), percent(ratio(kept_credit, kept_gross))),
            ],
        ),
        *filter(None, [manual_entries(con)]),
        "## How soon the credit follows the sale",
        "`credit_timing`. The last two groups have no open sale with the same price and units to compare with.",
        table(
            ["Credit follows", "Credit lines", "Amount", "Share of all credits", "Largest line"],
            [
                (timing, count(lines), pounds(amount), percent(ratio(amount, credit), 1), pounds(largest))
                for timing, lines, amount, largest in con.execute(
                    "SELECT timing, credit_lines, credit_gbp, coalesce(largest_credit_gbp, 0) FROM credit_timing ORDER BY position"
                ).fetchall()
            ],
        ),
        "## The largest sales reversed within 24 hours",
        "`credit_line`. The date is the date of the sale.",
        table(
            ["Date", "Product", "Amount", "Reversed after", "Share of all credits"],
            [
                (day, name, pounds(amount), f"{count(minutes)} minutes", percent(ratio(amount, credit), 1))
                for day, name, amount, minutes in con.execute(
                    """
                    SELECT (invoiced_at - to_minutes(minutes_to_credit))::DATE, product_name, credit_gbp, minutes_to_credit
                    FROM credit_line WHERE correction = 'reversed_within_24h'
                    ORDER BY credit_gbp DESC, line_key LIMIT 5
                    """
                ).fetchall()
            ],
        ),
        "## Large order lines and the value reversed within 24 hours",
        "`hold_rule`. How many sale lines reach each limit, and how much of the value reversed within 24 hours they hold. This describes "
        "what happened. The data cannot show whether a second look would have stopped these orders.",
        table(
            ["Order line of at least", "Lines", "Of these, reversed within 24 hours", "Their amount", "Share of all value reversed within 24 hours"],
            [
                (pounds(threshold), count(held), count(soon), pounds(amount), percent(ratio(amount, total), 1))
                for threshold, held, soon, amount, total in con.execute("SELECT * FROM hold_rule ORDER BY threshold_gbp").fetchall()
            ],
        ),
        "## Month by month",
        "`monthly_rate`.",
        table(
            ["Month", "Gross product sales", "Cancelled or returned", "Rate as booked", "Rate without invoice corrections"],
            [
                (month, pounds(sold), pounds(back), percent(booked), percent(kept))
                for month, sold, back, booked, kept in con.execute(
                    """
                    SELECT month_label, gross_gbp, credit_gbp, rate_as_booked, rate_without_corrections
                    FROM monthly_rate ORDER BY month_start
                    """
                ).fetchall()
            ],
        ),
        "## Best sellers, as booked and without invoice corrections",
        "`product_rank`.",
        table(
            ["Rank as booked", "Product", "Gross as booked", "Gross without corrections", "Rank without corrections"],
            [
                (booked, name, pounds(sold), pounds(kept), count(rank) if rank else "no sales left")
                for booked, rank, name, sold, kept in con.execute(
                    """
                    SELECT rank_as_booked, rank_without_corrections, product_name, gross_gbp, gross_without_corrections_gbp
                    FROM product_rank ORDER BY rank_as_booked, stock_code LIMIT 10
                    """
                ).fetchall()
            ],
        ),
        *_styles(con),
        *_mix(con),
    ]
    return "\n\n".join(parts) + "\n"


def totals(con):
    """Gross and credited amount over the whole period, and how much of each is set aside as an invoice correction."""
    names = ("gross_gbp", "credit_gbp", "corrected_gross_gbp", "corrected_credit_gbp")
    return con.execute(f"SELECT {', '.join(f'coalesce(sum({name}), 0)' for name in names)} FROM monthly_sales").fetchone()


def manual_entries(con):
    """Names the credits that were booked without a product, because the model had to infer which sale they belong to."""
    entries, manual = con.execute(
        "SELECT count(*), coalesce(sum(credit_gbp), 0) FROM product_line WHERE was_booked_as_manual"
    ).fetchone()
    if not entries:
        return ""
    gross, credit, *_ = totals(con)
    one = entries == 1
    return (
        f"The credits include {'one manual entry' if one else f'{count(entries)} manual entries'} of {pounds(manual)} that "
        f"name{'s' if one else ''} no product. The model ties {'it' if one else 'each'} to a sale of the same amount to the same customer "
        f"in the 24 hours before. Without {'it' if one else 'them'}, the rate as booked is {percent(ratio(credit - manual, gross))}."
    )


def _styles(con):
    summary = con.execute(
        """
        SELECT pattern, count(*), sum(credit_lines), sum(gross_gbp), sum(credit_gbp),
            sum(gross_gbp) / nullif(sum(sum(gross_gbp)) OVER (), 0), sum(credit_gbp) / nullif(sum(sum(credit_gbp)) OVER (), 0)
        FROM style_credit GROUP BY pattern ORDER BY pattern
        """
    ).fetchall()
    listed = con.execute(
        """
        SELECT pattern, style_code, style_name, gross_gbp, credit_gbp, credit_value_rate, credit_lines, credit_months, sale_lines,
            crediting_customers, last_sale_date
        FROM style_credit WHERE pattern <> 'No clear pattern' ORDER BY pattern, credit_gbp DESC
        """
    ).fetchall()
    styles, gross, credit, average, excess = con.execute("SELECT * FROM persistent_summary").fetchone()
    parts = [
        "## Which styles keep being credited",
        "`style_credit`, without invoice corrections. A style groups all stock codes with the same five digits, such as the colours, "
        "sizes or designs of one item. The rules for the three patterns are in `docs/measures.md`.",
        table(
            ["Pattern", "Styles", "Credit lines", "Gross", "Cancelled or returned", "Share of gross", "Share of credits"],
            [
                (name, count(n), count(lines), pounds(sold), pounds(back), percent(of_gross, 1), percent(of_credit, 1))
                for name, n, lines, sold, back, of_gross, of_credit in summary
            ],
        ),
    ]
    if styles:
        parts += [
            "## How far the persistent styles sit above the average",
            f"`persistent_summary`. The {count(styles)} persistent styles sold {pounds(gross)} and had {pounds(credit)} credited. "
            f"At the average rate, {percent(average)} and used here without rounding, it would be {pounds(credit - excess)}. That is "
            f"{pounds(excess)} less over the whole period. It shows the size of the topic, not a saving that a review would bring.",
        ]
    if listed:
        parts += [
            "## The listed styles",
            table(
                ["Pattern", "Style", "Name", "Gross", "Credited", "Rate", "Credit lines", "Months with credits", "Sale lines", "Customers credited", "Last sale"],
                [
                    (pattern, code, name, pounds(sold), pounds(back), percent(rate, 1), count(lines), months, count(sales), count(customers), last)
                    for pattern, code, name, sold, back, rate, lines, months, sales, customers, last in listed
                ],
            ),
        ]
    return parts


def _mix(con):
    top, products, share = con.execute(
        """
        SELECT count(*) FILTER (WHERE fifth = 1), count(*),
            sum(gross_without_corrections_gbp) FILTER (WHERE fifth = 1) / nullif(sum(gross_without_corrections_gbp), 0)
        FROM (
            SELECT *, ntile(5) OVER (ORDER BY gross_without_corrections_gbp DESC, stock_code) AS fifth
            FROM product_rank WHERE gross_without_corrections_gbp > 0
        )
        """
    ).fetchone()
    autumn, months = con.execute(
        """
        SELECT sum(gross_gbp - corrected_gross_gbp) FILTER (WHERE month(month_start) IN (9, 10, 11))
            / nullif(sum(gross_gbp - corrected_gross_gbp), 0), count(DISTINCT month_start)
        FROM monthly_sales
        WHERE month_start NOT IN (SELECT month_start FROM dim_date WHERE is_partial_month)
        """
    ).fetchone()
    return [
        "## Where the sales are",
        "Without invoice corrections.",
        f"- The top fifth of products, {count(top)} of {count(products)}, brought in {percent(share, 1)} of gross sales.",
        f"- September to November brought in {percent(autumn, 1)} of gross sales over the {months} complete months.",
    ]


def table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    lines += ["| " + " | ".join(str(cell).replace("|", "/") for cell in row) + " |" for row in rows]
    return "\n".join(lines)


def pounds(amount):
    return f"{'-' if round(amount) < 0 else ''}£{abs(round(amount)):,}"


def ratio(part, whole):
    """A share, or nothing when there is nothing to divide by."""
    return part / whole if whole else None


def percent(share, digits=2):
    return "–" if share is None else f"{100 * float(share):.{digits}f}%"


def count(number):
    return f"{number:,}"


def plain(value):
    return f"{value:,}" if value is not None else "none"
