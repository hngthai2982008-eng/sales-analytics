-- Product revenue lines with the labels reports need. Every measure below starts here.
CREATE OR REPLACE VIEW product_line AS
SELECT
    fact.*,
    dim_date.month_start,
    dim_date.month_label,
    dim_country.market,
    dim_product.stock_code,
    dim_product.product_name,
    dim_product.style_code,
    dim_product.style_name,
    dim_line_type.line_type,
    CASE WHEN line_type = 'product_sale' THEN amount_gbp ELSE 0 END AS gross_gbp,
    CASE WHEN line_type = 'product_credit' THEN -amount_gbp ELSE 0 END AS credit_gbp
FROM fact_sales_line AS fact
JOIN dim_date USING (date_key)
JOIN dim_country USING (country_key)
JOIN dim_product USING (product_key)
JOIN dim_line_type USING (line_type_key)
WHERE is_product_revenue;

-- Orders are invoices, and an invoice has one date and one country, so orders add up across months
-- and markets. They do not add up across products: one order holds many.
CREATE OR REPLACE VIEW monthly_sales AS
SELECT
    month_start,
    month_label,
    market,
    sum(gross_gbp)::DECIMAL(18, 3) AS gross_gbp,
    sum(credit_gbp)::DECIMAL(18, 3) AS credit_gbp,
    sum(amount_gbp)::DECIMAL(18, 3) AS net_gbp,
    coalesce(sum(gross_gbp) FILTER (WHERE correction IS NOT NULL), 0)::DECIMAL(18, 3) AS corrected_gross_gbp,
    coalesce(sum(credit_gbp) FILTER (WHERE correction IS NOT NULL), 0)::DECIMAL(18, 3) AS corrected_credit_gbp,
    count(DISTINCT invoice_no) FILTER (WHERE line_type = 'product_sale') AS orders,
    sum(units)::BIGINT AS net_units
FROM product_line
GROUP BY ALL;

CREATE OR REPLACE TABLE credit_line AS
SELECT
    line.*,
    match.minutes_to_credit,
    CASE
        WHEN correction = 'invoiced_again' THEN 'Invoiced again within 24 hours'
        WHEN minutes_to_credit <= 60 THEN 'Within 1 hour'
        WHEN minutes_to_credit <= 24 * 60 THEN '1 to 24 hours'
        WHEN minutes_to_credit <= 7 * 24 * 60 THEN '1 to 7 days'
        WHEN minutes_to_credit <= 30 * 24 * 60 THEN '7 to 30 days'
        WHEN minutes_to_credit IS NOT NULL THEN 'Over 30 days'
        WHEN line.invoiced_at >= earlier.first_sold_at THEN 'Bought before, no matching sale'
        ELSE 'No identifiable earlier sale'
    END AS timing
FROM product_line AS line
LEFT JOIN credit_match AS match ON match.credit_line_key = line.line_key
LEFT JOIN (
    SELECT customer_key, product_key, min(invoiced_at) AS first_sold_at
    FROM product_line
    WHERE line_type = 'product_sale' AND customer_key <> -1
    GROUP BY customer_key, product_key
) AS earlier USING (customer_key, product_key)
WHERE line_type = 'product_credit';

CREATE OR REPLACE VIEW credit_timing AS
SELECT
    bucket.position,
    bucket.timing,
    count(line_key) AS credit_lines,
    coalesce(sum(credit_gbp), 0)::DECIMAL(18, 3) AS credit_gbp,
    max(credit_gbp) AS largest_credit_gbp
FROM (
    VALUES
        (1, 'Within 1 hour'), (2, '1 to 24 hours'), (3, 'Invoiced again within 24 hours'), (4, '1 to 7 days'),
        (5, '7 to 30 days'), (6, 'Over 30 days'), (7, 'Bought before, no matching sale'), (8, 'No identifiable earlier sale')
) AS bucket (position, timing)
LEFT JOIN credit_line USING (timing)
GROUP BY bucket.position, bucket.timing;

-- How many order lines reach a limit, and how much of the value reversed within 24 hours they hold.
-- Sales that were invoiced again are not in that value.
CREATE OR REPLACE VIEW hold_rule AS
SELECT
    threshold_gbp,
    count(*) FILTER (WHERE gross_gbp >= threshold_gbp) AS held_lines,
    count(*) FILTER (WHERE gross_gbp >= threshold_gbp AND correction = 'reversed_within_24h') AS held_corrections,
    coalesce(sum(gross_gbp) FILTER (WHERE gross_gbp >= threshold_gbp AND correction = 'reversed_within_24h'), 0)::DECIMAL(18, 3) AS held_reversed_gbp,
    coalesce(sum(gross_gbp) FILTER (WHERE correction = 'reversed_within_24h'), 0)::DECIMAL(18, 3) AS all_reversed_gbp
FROM (VALUES (500), (1000), (2000), (3000), (5000), (10000)) AS rule (threshold_gbp)
LEFT JOIN product_line ON line_type = 'product_sale'
GROUP BY threshold_gbp;

-- Which styles keep being credited once invoice corrections are set aside.
-- "Persistent" needs enough evidence: 30 credit lines in six different months, 20 customers, sales of
-- GBP 5,000, and credit lines per sale line whose lower 95% bound is still more than twice the average.
CREATE OR REPLACE TABLE style_credit AS
WITH line AS (
    SELECT * FROM product_line WHERE correction IS NULL
),
average AS (
    SELECT
        count(*) FILTER (WHERE line_type = 'product_credit')
            / count(*) FILTER (WHERE line_type = 'product_sale') AS credit_line_rate
    FROM line
),
style AS (
    SELECT
        style_code,
        any_value(style_name) AS style_name,
        count(DISTINCT stock_code) AS variants,
        sum(gross_gbp)::DECIMAL(18, 3) AS gross_gbp,
        sum(credit_gbp)::DECIMAL(18, 3) AS credit_gbp,
        count(*) FILTER (WHERE line_type = 'product_sale') AS sale_lines,
        count(*) FILTER (WHERE line_type = 'product_credit') AS credit_lines,
        count(DISTINCT month_start) FILTER (WHERE line_type = 'product_credit') AS credit_months,
        count(DISTINCT customer_key) FILTER (WHERE line_type = 'product_credit' AND customer_key <> -1) AS crediting_customers,
        max(invoiced_at) FILTER (WHERE line_type = 'product_sale')::DATE AS last_sale_date
    FROM line
    GROUP BY style_code
),
by_month AS (
    SELECT style_code, month_start, count(*) AS credit_lines
    FROM line
    WHERE line_type = 'product_credit'
    GROUP BY style_code, month_start
),
busiest AS (
    SELECT
        this.style_code,
        max(this.credit_lines + coalesce(next.credit_lines, 0)) AS peak_credit_lines,
        arg_max(this.month_start, (this.credit_lines + coalesce(next.credit_lines, 0), this.month_start)) AS peak_start
    FROM by_month AS this
    LEFT JOIN by_month AS next
        ON next.style_code = this.style_code AND next.month_start = this.month_start + INTERVAL 1 MONTH
    GROUP BY this.style_code
),
sold_before_peak AS (
    SELECT style_code, count(*) AS sale_lines_before_peak
    FROM line
    JOIN busiest USING (style_code)
    WHERE line_type = 'product_sale' AND invoiced_at < peak_start
    GROUP BY style_code
),
rated AS (
    SELECT
        style.*,
        peak_start,
        coalesce(peak_credit_lines / nullif(credit_lines, 0), 0) AS peak_share,
        coalesce(sale_lines_before_peak / nullif(sale_lines, 0), 0) AS sold_before_peak_share,
        -- Wilson lower bound. One sale can be credited in parts, so the count is capped at the sale lines.
        least(credit_lines, sale_lines) / nullif(sale_lines, 0) AS p,
        sale_lines AS n
    FROM style
    LEFT JOIN busiest USING (style_code)
    LEFT JOIN sold_before_peak USING (style_code)
)
SELECT
    * EXCLUDE (p, n),
    credit_gbp / nullif(gross_gbp, 0) AS credit_value_rate,
    credit_lines / nullif(sale_lines, 0) AS credit_line_rate_style,
    average.credit_line_rate AS credit_line_rate_average,
    (p + 1.9208 / n - 1.96 * sqrt(p * (1 - p) / n + 0.9604 / (n * n))) / (1 + 3.8416 / n) AS credit_line_rate_low,
    CASE
        WHEN credit_lines < 20 THEN 'No clear pattern'
        WHEN peak_share >= 0.6 AND sold_before_peak_share >= 0.95 THEN 'Late burst'
        WHEN credit_lines >= 30 AND credit_months >= 6 AND crediting_customers >= 20 AND gross_gbp >= 5000
            AND credit_line_rate_low > 2 * average.credit_line_rate THEN 'Persistent'
        ELSE 'No clear pattern'
    END AS pattern
FROM rated, average;

-- One row per month over all markets: the rate by value as booked, and once invoice corrections are set aside.
CREATE OR REPLACE VIEW monthly_rate AS
SELECT
    month_start,
    month_label,
    sum(gross_gbp)::DECIMAL(18, 3) AS gross_gbp,
    sum(credit_gbp)::DECIMAL(18, 3) AS credit_gbp,
    sum(corrected_credit_gbp)::DECIMAL(18, 3) AS corrected_credit_gbp,
    sum(credit_gbp) / nullif(sum(gross_gbp), 0) AS rate_as_booked,
    sum(credit_gbp - corrected_credit_gbp) / nullif(sum(gross_gbp - corrected_gross_gbp), 0) AS rate_without_corrections
FROM monthly_sales
GROUP BY month_start, month_label;

-- Best sellers as booked, next to their rank once invoice corrections are set aside.
CREATE OR REPLACE VIEW product_rank AS
WITH product AS (
    SELECT
        stock_code,
        any_value(product_name) AS product_name,
        sum(gross_gbp)::DECIMAL(18, 3) AS gross_gbp,
        coalesce(sum(gross_gbp) FILTER (WHERE correction IS NULL), 0)::DECIMAL(18, 3) AS gross_without_corrections_gbp
    FROM product_line
    WHERE line_type = 'product_sale'
    GROUP BY stock_code
)
SELECT
    rank() OVER (ORDER BY gross_gbp DESC) AS rank_as_booked,
    CASE
        WHEN gross_without_corrections_gbp > 0 THEN rank() OVER (ORDER BY gross_without_corrections_gbp DESC)
    END AS rank_without_corrections,
    product.*
FROM product;

-- How far the persistent styles sit above the average rate by value, in pounds. A measure of size, not a saving.
CREATE OR REPLACE VIEW persistent_summary AS
WITH average AS (
    SELECT sum(credit_gbp) / sum(gross_gbp) AS credit_value_rate FROM style_credit
)
SELECT
    count(*) AS styles,
    sum(gross_gbp)::DECIMAL(18, 3) AS gross_gbp,
    sum(credit_gbp)::DECIMAL(18, 3) AS credit_gbp,
    any_value(average.credit_value_rate) AS average_value_rate,
    sum(credit_gbp - average.credit_value_rate * gross_gbp)::DECIMAL(18, 3) AS excess_gbp
FROM style_credit, average
WHERE pattern = 'Persistent';
