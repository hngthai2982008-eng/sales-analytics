-- What a stock code stands for. Every code must match exactly one pattern or the build stops.
CREATE OR REPLACE TABLE ref_stock_code_class AS
SELECT *
FROM (
    VALUES
        ('^[0-9]{5}[A-Z]{0,2}$', 'product', 'Five-digit product code with optional variant letters'),
        ('^DCGS', 'product', 'Products sold through the Dotcomgiftshop range'),
        ('^(PADS|SP1002)$', 'product', 'Products with a non-standard code'),
        ('^(POST|DOT|C2|C3)$', 'postage', 'Postage and carriage charged to customers'),
        ('^(AMAZONFEE|BANK CHARGES|CRUK)$', 'fee', 'Marketplace fees, bank charges and charity commission'),
        ('^D$', 'discount', 'Discounts booked as their own line'),
        ('^M$', 'manual', 'Manual entries that name no product'),
        ('^ADJUST2?$', 'adjustment', 'Stock and ledger adjustments'),
        ('^B$', 'bad_debt', 'Bad debt adjustments'),
        ('^S$', 'sample', 'Samples'),
        ('^GIFT', 'gift_voucher', 'Gift vouchers'),
        ('^TEST[0-9]+$', 'test', 'Test products')
) AS pattern (code_pattern, code_class, note);

CREATE OR REPLACE TABLE stock_code_class AS
SELECT
    code.stock_code,
    any_value(ref.code_class) AS code_class,
    count(ref.code_class) AS matching_patterns
FROM (SELECT DISTINCT stock_code FROM clean_line) AS code
LEFT JOIN ref_stock_code_class AS ref ON regexp_matches(code.stock_code, ref.code_pattern)
GROUP BY code.stock_code;

-- A product line is a sale or a credit only when prefix, quantity and price agree.
-- Anything else stays NULL and stops the build.
CREATE OR REPLACE TABLE typed_line AS
SELECT
    line.*,
    CASE
        WHEN unit_price_gbp = 0 THEN 'unpriced'
        WHEN code_class <> 'product' THEN code_class
        WHEN invoice_prefix = '' AND quantity > 0 AND unit_price_gbp > 0 THEN 'product_sale'
        WHEN invoice_prefix = 'C' AND quantity < 0 AND unit_price_gbp > 0 THEN 'product_credit'
    END AS booked_type
FROM clean_line AS line
JOIN stock_code_class USING (stock_code);
