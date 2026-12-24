import pytest
from conftest import line

from sales_analytics import model


@pytest.mark.parametrize(
    ("invoice", "code", "quantity", "price", "expected"),
    [
        ("100001", "85123A", 6, "2.55", "product_sale"),
        ("100001", "85123a", 6, "2.55", "product_sale"),
        ("100001", "DCGS0058", 1, "0.83", "product_sale"),
        ("C100002", "85123A", -1, "2.55", "product_credit"),
        ("100003", "POST", 1, "18.00", "postage"),
        ("C100003", "POST", -1, "18.00", "postage"),
        ("100003", "DOT", 1, "18.00", "postage"),
        ("C100004", "AMAZONFEE", -1, "500.00", "fee"),
        ("C100004", "BANK CHARGES", -1, "15.00", "fee"),
        ("C100005", "D", -1, "10.00", "discount"),
        ("100006", "M", 1, "10.00", "manual"),
        ("A100007", "B", 1, "-900.00", "bad_debt"),
        ("100008", "ADJUST", 1, "4.00", "adjustment"),
        ("C100009", "S", -1, "30.00", "sample"),
        ("100010", "GIFT_0001_20", 1, "16.67", "gift_voucher"),
        ("100011", "TEST001", 5, "4.50", "test"),
        ("100012", "85123A", -20, "0.00", "unpriced"),
        ("100012", "POST", 1, "0.00", "unpriced"),
    ],
)
def test_each_line_gets_the_type_an_analyst_would_expect(build, scalar, invoice, code, quantity, price, expected):
    con = build([line(invoice, code, quantity, price, "2011-02-01T10:00")])
    assert scalar(con, "SELECT line_type FROM fact_sales_line JOIN dim_line_type USING (line_type_key)") == expected


def test_a_stock_code_nobody_has_classified_stops_the_build(build):
    with pytest.raises(model.ReconciliationError, match="MYSTERY"):
        build([line("100001", "MYSTERY", 1, "5.00", "2011-02-01T10:00")])


def test_a_product_line_with_an_impossible_sign_stops_the_build(build):
    with pytest.raises(model.ReconciliationError, match="100001"):
        build([line("100001", "85123A", -3, "2.55", "2011-02-01T10:00")])
