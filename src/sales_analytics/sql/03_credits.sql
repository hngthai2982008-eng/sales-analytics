-- Pair each closing line with the latest opening line that is still open in its group.
--
-- An opening line opens a bracket and a closing line closes one. The running balance gives the bracket
-- depth, so a closing line belongs to the latest opening line at the depth it closes. A closing line
-- that pushes the balance to a new low has nothing left to close and stays unpaired.
-- `events` names a table with line_key, invoiced_at, opens, grp and seq (the order inside a group).
CREATE OR REPLACE TEMP MACRO close_latest(events) AS TABLE
WITH balance AS (
    SELECT
        *,
        sum(CASE WHEN opens THEN 1 ELSE -1 END)
            OVER (PARTITION BY grp ORDER BY seq ROWS UNBOUNDED PRECEDING) AS running
    FROM query_table(events)
),
lowest AS (
    SELECT
        *,
        least(0, min(running) OVER (PARTITION BY grp ORDER BY seq ROWS UNBOUNDED PRECEDING)) AS low,
        least(0, coalesce(
            min(running) OVER (PARTITION BY grp ORDER BY seq ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0
        )) AS low_before
    FROM balance
),
levelled AS (
    SELECT
        *,
        running - low + CASE WHEN opens THEN 0 ELSE 1 END AS level
    FROM lowest
    WHERE opens OR low = low_before
),
paired AS (
    SELECT
        line_key,
        opens,
        invoiced_at,
        last_value(CASE WHEN opens THEN line_key END IGNORE NULLS) OVER previous AS opening_line_key,
        last_value(CASE WHEN opens THEN invoiced_at END IGNORE NULLS) OVER previous AS opened_at
    FROM levelled
    WINDOW previous AS (
        PARTITION BY grp, level ORDER BY seq ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING
    )
)
SELECT
    opening_line_key,
    line_key AS closing_line_key,
    date_diff('minute', opened_at, invoiced_at) AS minutes_between
FROM paired
WHERE NOT opens;

-- Tie each product credit to an equal earlier sale: same customer, product, price and units,
-- latest open sale first, and every sale used once at most.
CREATE OR REPLACE TEMP TABLE sale_then_credit AS
SELECT
    line_key,
    invoiced_at,
    booked_type = 'product_sale' AS opens,
    dense_rank() OVER (ORDER BY customer_id, stock_code, unit_price_gbp, abs(quantity)) AS grp,
    row_number() OVER (
        PARTITION BY customer_id, stock_code, unit_price_gbp, abs(quantity)
        ORDER BY invoiced_at, booked_type = 'product_credit', invoice_seq, line_key
    ) AS seq
FROM typed_line
WHERE booked_type IN ('product_sale', 'product_credit') AND customer_id IS NOT NULL;

CREATE OR REPLACE TABLE equal_credit_match AS
SELECT
    closing_line_key AS credit_line_key,
    opening_line_key AS sale_line_key,
    minutes_between AS minutes_to_credit
FROM close_latest('sale_then_credit');

-- A manual credit names no product. Link one to a product
-- sale only when customer and amount agree, it follows within 24 hours, and it is at least GBP 100,
-- so that small amounts cannot match by coincidence.
CREATE OR REPLACE TABLE manual_credit_match AS
WITH candidate AS (
    SELECT
        credit.line_key AS credit_line_key,
        sale.line_key AS sale_line_key,
        date_diff('minute', sale.invoiced_at, credit.invoiced_at) AS minutes_to_credit,
        row_number() OVER (PARTITION BY credit.line_key ORDER BY sale.invoiced_at DESC, sale.line_key DESC) AS sale_rank,
        row_number() OVER (PARTITION BY sale.line_key ORDER BY credit.invoiced_at, credit.line_key) AS credit_rank
    FROM typed_line AS credit
    JOIN typed_line AS sale
        ON sale.customer_id = credit.customer_id
        AND sale.amount_gbp = -credit.amount_gbp
        AND sale.invoiced_at BETWEEN credit.invoiced_at - INTERVAL 24 HOUR AND credit.invoiced_at
    WHERE
        credit.booked_type = 'manual'
        AND credit.invoice_prefix = 'C'
        AND credit.amount_gbp <= -100
        AND sale.booked_type = 'product_sale'
        AND sale.line_key NOT IN (SELECT sale_line_key FROM equal_credit_match)
)
SELECT credit_line_key, sale_line_key, minutes_to_credit
FROM candidate
WHERE sale_rank = 1 AND credit_rank = 1;

CREATE OR REPLACE TABLE credit_match AS
SELECT *, FALSE AS was_booked_as_manual FROM equal_credit_match
UNION ALL
SELECT *, TRUE AS was_booked_as_manual FROM manual_credit_match;

-- Invoice corrections, inferred from the timing. Each pair cancels to zero.
-- 1. The sale was reversed in full within 24 hours.
CREATE OR REPLACE TABLE correction_pair AS
SELECT credit_line_key, sale_line_key, 'reversed_within_24h' AS correction
FROM credit_match
WHERE minutes_to_credit <= 24 * 60;

-- 2. The customer was invoiced again for the same product and units within 24 hours of the credit,
-- sometimes at another price. If the credit has an equal earlier sale, those two are the pair and the new
-- invoice counts. If not, the credit is paired with the new invoice, but only when the amounts agree.
CREATE OR REPLACE TEMP TABLE credit_then_sale AS
SELECT
    line_key,
    invoiced_at,
    booked_type = 'product_credit' AS opens,
    dense_rank() OVER (ORDER BY customer_id, stock_code, abs(quantity)) AS grp,
    row_number() OVER (
        PARTITION BY customer_id, stock_code, abs(quantity)
        ORDER BY invoiced_at, booked_type = 'product_sale', invoice_seq, line_key
    ) AS seq
FROM typed_line
WHERE
    booked_type IN ('product_sale', 'product_credit')
    AND customer_id IS NOT NULL
    AND line_key NOT IN (SELECT credit_line_key FROM correction_pair)
    AND line_key NOT IN (SELECT sale_line_key FROM correction_pair);

INSERT INTO correction_pair
SELECT credit.line_key, coalesce(reversed.sale_line_key, again.line_key), 'invoiced_again'
FROM close_latest('credit_then_sale') AS pair
JOIN typed_line AS credit ON credit.line_key = pair.opening_line_key
JOIN typed_line AS again ON again.line_key = pair.closing_line_key
LEFT JOIN credit_match AS reversed ON reversed.credit_line_key = credit.line_key
WHERE
    pair.minutes_between <= 24 * 60
    AND (
        reversed.sale_line_key IS NOT NULL
        OR (again.amount_gbp = -credit.amount_gbp AND again.line_key NOT IN (SELECT sale_line_key FROM credit_match))
    );
