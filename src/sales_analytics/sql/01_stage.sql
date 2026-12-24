-- One typed row per workbook row. Nothing is removed here, so the source total stays visible.
CREATE OR REPLACE TABLE stg_line AS
SELECT
    row_number() OVER (ORDER BY source_sheet, source_row)::INTEGER AS line_key,
    source_sheet,
    source_row,
    upper(trim(invoice)) AS invoice_no,
    regexp_extract(upper(trim(invoice)), '^([A-Z]?)', 1) AS invoice_prefix,
    TRY_CAST(regexp_extract(invoice, '([0-9]+)$', 1) AS INTEGER) AS invoice_seq,
    upper(trim(stock_code)) AS stock_code,
    nullif(trim(regexp_replace(description, '\s+', ' ', 'g')), '') AS description,
    quantity,
    invoiced_at,
    unit_price AS unit_price_gbp,
    customer_id,
    trim(country) AS source_country,
    (quantity * unit_price)::DECIMAL(18, 3) AS amount_gbp
FROM raw_line;

-- The two worksheets share a stretch of days. Find it instead of hard-coding it.
CREATE OR REPLACE TABLE sheet_overlap AS
SELECT starts_at, ends_at
FROM (
    SELECT
        min(invoiced_at) FILTER (WHERE source_sheet = 2) AS starts_at,
        max(invoiced_at) FILTER (WHERE source_sheet = 1) AS ends_at
    FROM stg_line
)
WHERE starts_at <= ends_at;

-- Rows of the shared days that only one sheet contains. The build stops unless this is empty,
-- because dropping one copy is only safe while both copies are identical.
CREATE OR REPLACE TABLE sheet_overlap_mismatch AS
WITH shared AS (
    SELECT
        source_sheet, invoice_no, stock_code, description, quantity,
        invoiced_at, unit_price_gbp, customer_id, source_country
    FROM stg_line
    JOIN sheet_overlap ON invoiced_at BETWEEN starts_at AND ends_at
)
(
    SELECT * EXCLUDE (source_sheet) FROM shared WHERE source_sheet = 1
    EXCEPT ALL
    SELECT * EXCLUDE (source_sheet) FROM shared WHERE source_sheet = 2
)
UNION ALL
(
    SELECT * EXCLUDE (source_sheet) FROM shared WHERE source_sheet = 2
    EXCEPT ALL
    SELECT * EXCLUDE (source_sheet) FROM shared WHERE source_sheet = 1
);

-- Keep the second sheet's copy of the shared days.
-- Identical lines inside one invoice stay: the source has no line number, and invoices often list
-- the same item more than once. They are flagged so their effect can be measured.
CREATE OR REPLACE TABLE clean_line AS
SELECT
    line.*,
    row_number() OVER (
        PARTITION BY
            invoice_no, stock_code, description, quantity,
            invoiced_at, unit_price_gbp, customer_id, source_country
        ORDER BY line_key
    ) > 1 AS is_repeated_line
FROM stg_line AS line
WHERE NOT EXISTS (
    SELECT 1
    FROM sheet_overlap
    WHERE line.source_sheet = 1 AND line.invoiced_at BETWEEN starts_at AND ends_at
);
