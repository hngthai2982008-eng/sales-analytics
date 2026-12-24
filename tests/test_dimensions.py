import pytest
from conftest import line

from sales_analytics.model import style_name


def test_lines_without_a_customer_share_one_named_member(build):
    con = build(
        [
            line("100001", "10001", 1, "1.00", "2011-01-01T09:00", customer=None),
            line("100002", "10001", 1, "1.00", "2011-01-01T09:00", customer=17850),
        ]
    )
    rows = con.execute(
        "SELECT customer_label, count(*) FROM fact_sales_line JOIN dim_customer USING (customer_key) GROUP BY 1 ORDER BY 1"
    ).fetchall()
    assert rows == [("17850", 1), ("Not recorded", 1)]


def test_a_month_the_data_does_not_finish_is_marked_partial(build):
    con = build(
        [
            line("100001", "10001", 1, "1.00", "2011-10-31T09:00"),
            line("100002", "10001", 1, "1.00", "2011-12-09T12:50"),
        ]
    )
    partial = con.execute("SELECT DISTINCT month_start::VARCHAR FROM dim_date WHERE is_partial_month").fetchall()
    assert partial == [("2011-12-01",)]


def test_products_take_their_most_used_sales_description(build, scalar):
    con = build(
        [
            line("100001", "10001", 1, "1.00", "2011-01-01T09:00", description="RED  MUG "),
            line("100002", "10001", 1, "1.00", "2011-01-02T09:00", description="RED MUG"),
            line("100003", "10001", 1, "1.00", "2011-01-03T09:00", description="RED MUG CHIPPED"),
            line("100004", "10001", -9, "0.00", "2011-01-04T09:00", description="damages"),
        ]
    )
    assert scalar(con, "SELECT product_name FROM dim_product WHERE stock_code = '10001'") == "RED MUG"


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["PINK CHERRY LIGHTS", "WHITE CHERRY LIGHTS", "GOLD CHERRY LIGHTS"], "CHERRY LIGHTS"),
        (["EDWARDIAN PARASOL NATURAL", "EDWARDIAN PARASOL BLACK"], "EDWARDIAN PARASOL"),
        (["REGENCY CAKESTAND 3 TIER"], "REGENCY CAKESTAND 3 TIER"),
        (["PARTY BUNTING", "TEA TIME PARTY BUNTING"], "PARTY BUNTING"),
        (["SET OF 3 BLACK FLYING DUCKS", "SET OF 3 GOLD FLYING DUCKS"], "SET OF 3 … FLYING DUCKS"),
        (["RED MUG", "RED TIN MUG"], "RED MUG"),
        (["BLUE MUG", "WOODEN FRAME"], "BLUE MUG and 1 other"),
        (["RED BOWL", "RED SPOT PLATE"], "RED BOWL and 1 other"),
    ],
)
def test_style_names_keep_the_words_the_variants_share(names, expected):
    assert style_name(names) == expected
