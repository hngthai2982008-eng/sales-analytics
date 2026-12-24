# Data

## Source

| | |
| --- | --- |
| Dataset | Chen, D. (2012). Online Retail II. UCI Machine Learning Repository. [doi.org/10.24432/C5CG6D](https://doi.org/10.24432/C5CG6D) |
| Page | [archive.ics.uci.edu/dataset/502](https://archive.ics.uci.edu/dataset/502/online+retail+ii), read on 24 December 2026 |
| Licence | Creative Commons Attribution 4.0 (CC BY 4.0) |
| Content | All transactions of a UK-based online gift shop from 1 December 2009 to 9 December 2011. Many customers are wholesalers. |
| File | One workbook, two sheets, 1,067,371 lines, eight columns |
| Fingerprint | SHA-256 of the archive: `572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb` |

`sales-analytics fetch` keeps a download only if its fingerprint matches. The workbook stays in `data/`, which Git ignores.

## Cleaning decisions

Nothing is removed quietly. Lines that are not product sales stay in the fact table with their own type, and [the reconciliation](../reports/reconciliation.md) lists what each type is worth.

| Question | Decision |
| --- | --- |
| What is one row? | One line of the workbook. The source has no line number, so the sheet and row are kept for tracing. |
| Which days are in both sheets? | 1 to 9 December 2010. The build finds them, checks that both copies are identical and keeps the second sheet's copy. This removes 22,523 lines worth £377,488. If the copies differ, the build stops. |
| Are repeated lines duplicates? | Unknown. 11,812 lines repeat another line of the same invoice, worth £54,228. An invoice can list an item twice, so they stay and carry a flag. |
| Which currency? | Pounds sterling for every country, as UCI states. Nothing is converted. Whether prices include VAT is not stated. |
| Which dates? | The invoice time, to the minute. The source names no time zone, so times are taken as they are. |
| What is a cancellation? | An invoice number that starts with C. All of its product lines have a negative quantity. |
| How are returns separated from cancellations? | They are not. The source does not say which is which. |
| What about discounts? | 173 lines with code D are discounts booked on their own, worth £12,880. They name no product, so they stay outside product sales. A lower price on a normal line is already in its amount. |
| What about postage, fees and the like? | Every stock code has to match exactly one pattern in `02_classify.sql`. An unknown code stops the build. |
| What does a zero price mean? | 6,024 lines have no price. 4,275 of them have no description either, and others carry a note such as “damages” or “check”. 70 name a customer and look like free items. They carry no amount, so they count as neither sales nor credits. |
| What if the customer is missing? | 227,214 product lines have no customer number. They share the member “Not recorded”, so no join can drop them. |
| What about country names? | Mapped by hand to a readable name and one of four markets. A new country stops the build. |

One credit was moved. On 10 June 2011 a customer was invoiced £38,970 for picnic baskets. Three minutes later a manual entry that names no product credited the same amount to the same customer. The model counts it against the baskets and marks it with `was_booked_as_manual`. This is an inference. Without it, the booked rate would be 3.65% instead of 3.85%.

## Star schema

One fact table and five dimensions. Each dimension filters the fact table in one direction, and all joins use whole-number keys.

```mermaid
erDiagram
    dim_date ||--o{ fact_sales_line : date_key
    dim_product ||--o{ fact_sales_line : product_key
    dim_customer ||--o{ fact_sales_line : customer_key
    dim_country ||--o{ fact_sales_line : country_key
    dim_line_type ||--o{ fact_sales_line : line_type_key
```

The country belongs to the invoice line and not to the customer, because a few customers have invoices in more than one country.

### fact_sales_line · 1,044,848 rows

| Column | Type | Meaning |
| --- | --- | --- |
| `line_key` | integer | Unique line. Numbered in the order of the workbook. |
| `date_key` | integer | Day of the invoice as YYYYMMDD |
| `product_key` | integer | Product. For postage, fees and other lines it is the code used in the source. |
| `customer_key` | integer | Customer number, or -1 when not recorded |
| `country_key` | integer | Country on the invoice |
| `line_type_key` | integer | What kind of line it is |
| `invoice_no` | text | Invoice number. C marks a cancellation, A a bad debt adjustment. |
| `invoiced_at` | timestamp | Invoice time, to the minute |
| `quantity` | integer | Units as booked, negative on cancellations |
| `unit_price_gbp` | decimal | Price per unit in pounds |
| `amount_gbp` | decimal | `quantity` × `unit_price_gbp`, negative on cancellations |
| `units` | integer | Product units moved. Empty when the quantity does not count products. |
| `is_repeated_line` | boolean | Same as an earlier line of the same invoice |
| `correction` | text | `reversed_within_24h` or `invoiced_again` on both lines of an invoice correction. Empty on every line that stands. |
| `was_booked_as_manual` | boolean | A manual credit without a product, counted against a sale with the same customer and amount |
| `source_sheet`, `source_row` | integer | Where the line is in the workbook |

### dim_date · 761 rows

| Column | Meaning |
| --- | --- |
| `date_key`, `calendar_date` | One row per day of every month in the data, also days without sales |
| `month_start`, `month_label`, `month_number` | Month for sorting and for showing |
| `quarter_number`, `calendar_year` | Calendar quarter and year |
| `is_partial_month` | True for December 2011, which ends on the 9th |

### dim_product · 5,131 rows

| Column | Meaning |
| --- | --- |
| `product_key`, `stock_code` | One row per stock code, in capitals |
| `product_name` | The description used most often on priced lines |
| `style_code`, `style_name` | Stock codes with the same first five digits form one style. The name keeps the words they have in common at the start and the end. |
| `code_class` | Product, postage, fee, discount, manual entry and so on |

### dim_customer · 5,943 rows

| Column | Meaning |
| --- | --- |
| `customer_key`, `customer_label` | The source's customer number. It holds no names or addresses. |
| `is_recorded` | False for the single “Not recorded” member |
| `first_sale_date` | First product sale in the data. Earlier orders are unknown. |

### dim_country · 43 rows

| Column | Meaning |
| --- | --- |
| `country_key`, `source_country` | Country as written in the source |
| `country_name` | Readable name, for example Ireland for EIRE |
| `market` | United Kingdom, Europe outside the UK, Rest of the world, Not specified |

### dim_line_type · 12 rows

| Column | Meaning |
| --- | --- |
| `line_type_key`, `line_type`, `line_type_label` | Product sale, product credit, postage, fee and so on |
| `is_product_revenue` | True for product sales and product credits. Every sales figure uses only these. |

## Loading the star schema into Power BI

The dashboard in this project is a static HTML page. Power BI was not available on the build machine, so no report file is included and these steps have not been tried in Power BI.

`sales-analytics build` writes the six tables to `data/star-schema/` as Parquet files. The model was reviewed against a Power BI design checklist:

| Checklist item | State |
| --- | --- |
| Facts and dimensions are separate, with one grain | Yes, and tested |
| Relationships are one-to-many with a single filter direction | Yes. Five relationships from dimension to fact. |
| Keys are whole numbers and unique in each dimension | Yes, checked on every build |
| No line without a dimension row | Yes, checked on every build |
| A date table without gaps | Yes. Mark `dim_date` as the date table, using `calendar_date`. |
| Keys hidden from report authors | To do in Power BI. Hide all `_key` columns. |
| Columns with many distinct values left out | To do in Power BI. `line_key`, `source_sheet` and `source_row` are for tracing and can be dropped. |
| Measures documented | [Measures](measures.md) |
