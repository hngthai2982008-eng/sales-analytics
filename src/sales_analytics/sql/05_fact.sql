-- Grain: one row for each line of the workbook that survives the sheet overlap.
CREATE OR REPLACE TABLE fact_sales_line AS
WITH corrected AS (
    SELECT credit_line_key AS line_key, correction FROM correction_pair
    UNION ALL
    SELECT sale_line_key, correction FROM correction_pair
)
SELECT
    line.line_key,
    strftime(line.invoiced_at, '%Y%m%d')::INTEGER AS date_key,
    product.product_key,
    coalesce(line.customer_id, -1) AS customer_key,
    country.country_key,
    line_type.line_type_key,
    line.invoice_no,
    line.invoiced_at,
    line.quantity,
    line.unit_price_gbp,
    line.amount_gbp,
    -- Product units moved. Empty for postage, fees and other lines where quantity is not a product count.
    CASE
        WHEN moved.sale_line_key IS NOT NULL THEN -sale.quantity
        WHEN line.booked_type IN ('product_sale', 'product_credit') THEN line.quantity
    END AS units,
    line.is_repeated_line,
    -- Why a line is set aside as an invoice correction. Empty for every line that stands.
    corrected.correction,
    moved.sale_line_key IS NOT NULL AS was_booked_as_manual,
    line.source_sheet,
    line.source_row
FROM typed_line AS line
LEFT JOIN manual_credit_match AS moved ON moved.credit_line_key = line.line_key
LEFT JOIN typed_line AS sale ON sale.line_key = moved.sale_line_key
JOIN dim_product AS product ON product.stock_code = coalesce(sale.stock_code, line.stock_code)
JOIN dim_country AS country ON country.source_country = line.source_country
JOIN dim_line_type AS line_type
    ON line_type.line_type = CASE WHEN moved.sale_line_key IS NOT NULL THEN 'product_credit' ELSE line.booked_type END
LEFT JOIN corrected ON corrected.line_key = line.line_key;
