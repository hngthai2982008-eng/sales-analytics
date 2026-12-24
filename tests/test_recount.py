"""The published numbers against a second implementation that shares no code with the model."""

import json
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

from sales_analytics import cli

ROOT = Path(__file__).parent.parent


@pytest.mark.full_data
def test_a_recount_in_plain_python_agrees_with_the_model():
    run = subprocess.run([sys.executable, "scripts/recount.py"], cwd=ROOT, check=True, capture_output=True, text=True)
    recount = json.loads(run.stdout)

    with duckdb.connect(ROOT / cli.WAREHOUSE, read_only=True) as con:

        def rows(sql):
            return [[int(value) if index else value for index, value in enumerate(row)] for row in con.execute(sql).fetchall()]

        def row(sql):
            return [int(value) for value in con.execute(sql).fetchone()]

        def rate(kept):
            return con.execute(f"SELECT round(sum(credit_gbp) / sum(gross_gbp), 6) FROM product_line WHERE {kept}").fetchone()[0]

        def styles(pattern):
            return [code for (code,) in con.execute("SELECT style_code FROM style_credit WHERE pattern = ? ORDER BY 1", [pattern]).fetchall()]

        model = {
            "workbook": row("SELECT count(*), sum(quantity * unit_price) * 1000 FROM raw_line"),
            "shared_days": row(
                "SELECT count(*), sum(amount_gbp) * 1000 FROM stg_line WHERE line_key NOT IN (SELECT line_key FROM fact_sales_line)"
            ),
            "ledger": row("SELECT count(*), sum(amount_gbp) * 1000 FROM fact_sales_line"),
            "product_lines": row("SELECT count(*), sum(amount_gbp) * 1000 FROM product_line"),
            "orders": row("SELECT sum(orders) FROM monthly_sales")[0],
            "reversed_within_24h": row("SELECT count(*), sum(credit_gbp) * 1000 FROM credit_line WHERE correction = 'reversed_within_24h'"),
            "invoiced_again": row("SELECT count(*), sum(credit_gbp) * 1000 FROM credit_line WHERE correction = 'invoiced_again'"),
            "rate_as_booked": rate("TRUE"),
            "rate_without_corrections": rate("correction IS NULL"),
            "months": {
                month: amounts
                for month, *amounts in rows(
                    """
                    SELECT strftime(month_start, '%Y-%m'), sum(gross_gbp) * 1000, sum(credit_gbp) * 1000,
                        sum(corrected_gross_gbp) * 1000, sum(corrected_credit_gbp) * 1000
                    FROM monthly_sales GROUP BY month_start ORDER BY month_start
                    """
                )
            },
            "timing": {name: amounts for name, *amounts in rows("SELECT timing, credit_lines, credit_gbp * 1000 FROM credit_timing")},
            "from_5000": row("SELECT held_lines, held_corrections, held_reversed_gbp * 1000 FROM hold_rule WHERE threshold_gbp = 5000"),
            "persistent": styles("Persistent"),
            "late_burst": styles("Late burst"),
        }
    assert recount == model
