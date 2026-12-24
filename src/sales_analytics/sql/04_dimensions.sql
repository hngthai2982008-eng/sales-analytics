CREATE OR REPLACE TABLE dim_line_type AS
SELECT *
FROM (
    VALUES
        (1, 'product_sale', 'Product sales', TRUE),
        (2, 'product_credit', 'Product sales cancelled or returned', TRUE),
        (3, 'postage', 'Postage and carriage', FALSE),
        (4, 'fee', 'Marketplace, bank and commission fees', FALSE),
        (5, 'discount', 'Discounts booked separately', FALSE),
        (6, 'manual', 'Manual entries', FALSE),
        (7, 'adjustment', 'Ledger adjustments', FALSE),
        (8, 'bad_debt', 'Bad debt', FALSE),
        (9, 'sample', 'Samples', FALSE),
        (10, 'gift_voucher', 'Gift vouchers', FALSE),
        (11, 'test', 'Test products', FALSE),
        (12, 'unpriced', 'Lines without a price', FALSE)
) AS line_type (line_type_key, line_type, line_type_label, is_product_revenue);

-- Whole calendar months, so that months without sales still show.
CREATE OR REPLACE TABLE dim_date AS
WITH span AS (
    SELECT min(invoiced_at)::DATE AS first_day, max(invoiced_at)::DATE AS last_day FROM clean_line
)
SELECT
    strftime(day, '%Y%m%d')::INTEGER AS date_key,
    day::DATE AS calendar_date,
    date_trunc('month', day)::DATE AS month_start,
    strftime(day, '%b %Y') AS month_label,
    month(day) AS month_number,
    quarter(day) AS quarter_number,
    year(day) AS calendar_year,
    date_trunc('month', day) = date_trunc('month', last_day) AND last_day < last_day(last_day) AS is_partial_month
FROM span, unnest(generate_series(
    date_trunc('month', first_day)::TIMESTAMP, last_day(last_day)::TIMESTAMP, INTERVAL 1 DAY
)) AS series (day);

CREATE OR REPLACE TABLE ref_country AS
SELECT *
FROM (
    VALUES
        ('United Kingdom', 'United Kingdom', 'United Kingdom'),
        ('EIRE', 'Ireland', 'Europe outside the UK'),
        ('Austria', 'Austria', 'Europe outside the UK'),
        ('Belgium', 'Belgium', 'Europe outside the UK'),
        ('Channel Islands', 'Channel Islands', 'Europe outside the UK'),
        ('Cyprus', 'Cyprus', 'Europe outside the UK'),
        ('Czech Republic', 'Czech Republic', 'Europe outside the UK'),
        ('Denmark', 'Denmark', 'Europe outside the UK'),
        ('European Community', 'European Community (country not given)', 'Europe outside the UK'),
        ('Finland', 'Finland', 'Europe outside the UK'),
        ('France', 'France', 'Europe outside the UK'),
        ('Germany', 'Germany', 'Europe outside the UK'),
        ('Greece', 'Greece', 'Europe outside the UK'),
        ('Iceland', 'Iceland', 'Europe outside the UK'),
        ('Italy', 'Italy', 'Europe outside the UK'),
        ('Lithuania', 'Lithuania', 'Europe outside the UK'),
        ('Malta', 'Malta', 'Europe outside the UK'),
        ('Netherlands', 'Netherlands', 'Europe outside the UK'),
        ('Norway', 'Norway', 'Europe outside the UK'),
        ('Poland', 'Poland', 'Europe outside the UK'),
        ('Portugal', 'Portugal', 'Europe outside the UK'),
        ('Spain', 'Spain', 'Europe outside the UK'),
        ('Sweden', 'Sweden', 'Europe outside the UK'),
        ('Switzerland', 'Switzerland', 'Europe outside the UK'),
        ('Australia', 'Australia', 'Rest of the world'),
        ('Bahrain', 'Bahrain', 'Rest of the world'),
        ('Bermuda', 'Bermuda', 'Rest of the world'),
        ('Brazil', 'Brazil', 'Rest of the world'),
        ('Canada', 'Canada', 'Rest of the world'),
        ('Hong Kong', 'Hong Kong', 'Rest of the world'),
        ('Israel', 'Israel', 'Rest of the world'),
        ('Japan', 'Japan', 'Rest of the world'),
        ('Korea', 'Korea', 'Rest of the world'),
        ('Lebanon', 'Lebanon', 'Rest of the world'),
        ('Nigeria', 'Nigeria', 'Rest of the world'),
        ('RSA', 'South Africa', 'Rest of the world'),
        ('Saudi Arabia', 'Saudi Arabia', 'Rest of the world'),
        ('Singapore', 'Singapore', 'Rest of the world'),
        ('Thailand', 'Thailand', 'Rest of the world'),
        ('USA', 'United States', 'Rest of the world'),
        ('United Arab Emirates', 'United Arab Emirates', 'Rest of the world'),
        ('West Indies', 'West Indies', 'Rest of the world'),
        ('Unspecified', 'Not specified', 'Not specified')
) AS country (source_country, country_name, market);

CREATE OR REPLACE TABLE dim_country AS
SELECT row_number() OVER (ORDER BY source_country)::INTEGER AS country_key, *
FROM ref_country
WHERE source_country IN (SELECT source_country FROM clean_line);

-- Sales without a customer number share one member, so that they are never dropped by a join.
CREATE OR REPLACE TABLE dim_customer AS
SELECT
    customer_id AS customer_key,
    customer_id::VARCHAR AS customer_label,
    TRUE AS is_recorded,
    min(invoiced_at) FILTER (WHERE booked_type = 'product_sale')::DATE AS first_sale_date
FROM typed_line
WHERE customer_id IS NOT NULL
GROUP BY customer_id
UNION ALL
SELECT -1, 'Not recorded', FALSE, NULL;

-- Product names come from priced lines only. Without a price, the description is often a note such as
-- "damages". Style names are filled in by the Python step, from the words a style's variants share.
CREATE OR REPLACE TABLE dim_product AS
WITH named AS (
    SELECT stock_code, description, count(*) AS uses, max(invoiced_at) AS last_used
    FROM typed_line
    WHERE booked_type <> 'unpriced' AND description IS NOT NULL
    GROUP BY stock_code, description
),
best AS (
    SELECT stock_code, arg_max(description, (uses, last_used, description)) AS product_name
    FROM named
    GROUP BY stock_code
)
SELECT
    row_number() OVER (ORDER BY code.stock_code)::INTEGER AS product_key,
    code.stock_code,
    coalesce(best.product_name, 'No sales description recorded') AS product_name,
    CASE
        WHEN regexp_matches(code.stock_code, '^[0-9]{5}[A-Z]{0,2}$') THEN left(code.stock_code, 5)
        ELSE code.stock_code
    END AS style_code,
    NULL::VARCHAR AS style_name,
    code.code_class
FROM stock_code_class AS code
LEFT JOIN best USING (stock_code);
