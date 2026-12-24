"""Reconciliation: every published total has to agree with the workbook and with itself."""

from dataclasses import dataclass

DIMENSIONS = {
    "dim_date": "date_key",
    "dim_product": "product_key",
    "dim_customer": "customer_key",
    "dim_country": "country_key",
    "dim_line_type": "line_type_key",
}


@dataclass(frozen=True)
class Check:
    name: str
    expected: object
    actual: object

    @property
    def passed(self):
        return self.expected == self.actual


def failures(con):
    return [check for check in run(con) if not check.passed]


def run(con):
    def one(sql):
        return con.execute(sql).fetchone()[0]

    fact_rows, fact_total = con.execute("SELECT count(*), sum(amount_gbp) FROM fact_sales_line").fetchone()
    # Found by comparing the two sheets, so a line the model forgets to drop shows up as a difference.
    in_both_sheets = """
        FROM (
            SELECT * EXCLUDE (source_sheet, source_row) FROM raw_line WHERE source_sheet = 1
            INTERSECT ALL
            SELECT * EXCLUDE (source_sheet, source_row) FROM raw_line WHERE source_sheet = 2
        )
    """

    checks = [
        Check(
            "workbook total equals the typed total",
            one("SELECT sum(quantity * unit_price) FROM raw_line"),
            one("SELECT sum(amount_gbp) FROM stg_line"),
        ),
        Check(
            "workbook rows minus the shared days equal the fact rows",
            one("SELECT count(*) FROM raw_line") - one(f"SELECT count(*) {in_both_sheets}"),
            fact_rows,
        ),
        Check(
            "workbook total minus the shared days equals the fact total",
            one("SELECT sum(quantity * unit_price) FROM raw_line")
            - one(f"SELECT coalesce(sum(quantity * unit_price), 0) {in_both_sheets}"),
            fact_total,
        ),
    ]

    for table, key in DIMENSIONS.items():
        checks.append(
            Check(f"{table} has one row per key", one(f"SELECT count(DISTINCT {key}) FROM {table}"), one(f"SELECT count(*) FROM {table}"))
        )
        checks.append(
            Check(f"every line finds its {table} row", 0, one(f"SELECT count(*) FROM fact_sales_line ANTI JOIN {table} USING ({key})"))
        )

    joins = " ".join(f"JOIN {table} USING ({key})" for table, key in DIMENSIONS.items())
    joined_rows, joined_total = con.execute(f"SELECT count(*), sum(amount_gbp) FROM fact_sales_line {joins}").fetchone()
    checks += [
        Check("joining every dimension keeps the row count", fact_rows, joined_rows),
        Check("joining every dimension keeps the total", fact_total, joined_total),
    ]

    revenue = "FROM fact_sales_line JOIN dim_line_type USING (line_type_key) WHERE is_product_revenue"
    net = one(f"SELECT coalesce(sum(amount_gbp), 0) {revenue}")
    checks += [
        Check("months and markets add up to net product revenue", net, one("SELECT coalesce(sum(net_gbp), 0) FROM monthly_sales")),
        Check(
            "orders add up across months and markets",
            one("SELECT count(DISTINCT invoice_no) FROM product_line WHERE line_type = 'product_sale'"),
            one("SELECT coalesce(sum(orders), 0) FROM monthly_sales"),
        ),
        Check(
            "credit timing groups add up to all product credits",
            one("SELECT coalesce(sum(credit_gbp), 0) FROM product_line"),
            one("SELECT coalesce(sum(credit_gbp), 0) FROM credit_timing"),
        ),
        Check(
            "styles add up to net product revenue without invoice corrections",
            one("SELECT coalesce(sum(amount_gbp), 0) FROM product_line WHERE correction IS NULL"),
            one("SELECT coalesce(sum(gross_gbp - credit_gbp), 0) FROM style_credit"),
        ),
        Check(
            "invoice corrections leave net product revenue unchanged",
            net,
            one("SELECT coalesce(sum(amount_gbp), 0) FROM product_line WHERE correction IS NULL"),
        ),
        Check("no sale is reversed twice", 0, one("SELECT count(*) - count(DISTINCT sale_line_key) FROM credit_match")),
        Check("no credit is matched twice", 0, one("SELECT count(*) - count(DISTINCT credit_line_key) FROM credit_match")),
        Check(
            "matched pairs share a customer, cancel to zero and run forwards in time",
            0,
            one(
                """
                SELECT count(*)
                FROM credit_match
                JOIN fact_sales_line AS credit ON credit.line_key = credit_line_key
                JOIN fact_sales_line AS sale ON sale.line_key = sale_line_key
                WHERE credit.customer_key <> sale.customer_key
                    OR credit.product_key <> sale.product_key
                    OR credit.amount_gbp + sale.amount_gbp <> 0
                    OR credit.units + sale.units <> 0
                    OR credit.invoiced_at < sale.invoiced_at
                """
            ),
        ),
        Check(
            "no line belongs to two invoice corrections",
            one("SELECT 2 * count(*) FROM correction_pair"),
            one(
                """
                SELECT count(DISTINCT line_key)
                FROM (SELECT credit_line_key AS line_key FROM correction_pair UNION ALL SELECT sale_line_key FROM correction_pair)
                """
            ),
        ),
        Check(
            "both lines of every invoice correction cancel to zero",
            0,
            one(
                """
                SELECT count(*)
                FROM correction_pair
                JOIN fact_sales_line AS credit ON credit.line_key = credit_line_key
                JOIN fact_sales_line AS sale ON sale.line_key = sale_line_key
                WHERE credit.amount_gbp + sale.amount_gbp <> 0 OR credit.product_key <> sale.product_key
                """
            ),
        ),
    ]
    return checks
