# Measures

All amounts are in pounds sterling. Every figure uses product lines only. Postage, fees, discounts booked on their own and the other line types are listed in [the reconciliation](../reports/reconciliation.md).

## Definitions

| Measure | Definition | Where in the model |
| --- | --- | --- |
| Gross product sales | Amount of all product lines on normal invoices | `product_line.gross_gbp` |
| Cancelled or returned | Amount of all product lines on invoices that start with C, shown as a positive number | `product_line.credit_gbp` |
| Net product sales | Gross minus cancelled or returned | `product_line.amount_gbp` |
| Rate, or share of gross sales | Cancelled or returned ÷ gross, both from the same period | `monthly_rate` |
| Orders | Invoices with at least one product sale | `monthly_sales.orders` |
| Gross per order | Gross ÷ orders | Computed on the page |

A credit counts in the month it was booked, which can be later than the sale. A month's rate can therefore include credits for older sales.

Orders add up across months and markets, because an invoice has one date and one country. They do not add up across products, because one order holds many.

## Invoice corrections

Some credits look like a corrected invoice, not like goods coming back. The source has no field for that, so the model infers it from customer, product, price, units and time. Two cases count as a correction.

**Reversed within 24 hours.** A credit is tied to the latest sale that is still open to the same customer, for the same product, price and units. Each sale can be used once. If at most 24 hours lie between the two, both are a correction. £393,212 in 1,345 pairs.

**Invoiced again within 24 hours.** After a credit, the same customer gets a new invoice for the same product and units within 24 hours. £45,922 in 386 pairs. The price is different in 20 of them. In 207 pairs the credit also has an equal earlier sale. Those two are set aside together, and the new invoice counts. The other 179 have no such sale. There the credit is set aside together with the new invoice, which only happens when both amounts are equal.

Both lines of a pair are always set aside together and cancel to zero. Net product sales over the whole period stay the same. A single month can move when the two lines fall into different months.

A manual credit without a product counts too when it has the same customer and amount as a sale in the 24 hours before it and is worth at least £100. This happens once, for £38,970. That entry is part of “cancelled or returned” as booked. Without it, the booked rate would be 3.65% instead of 3.85%.

### How much the 24 hours matter

| Window | Set aside | Rate without corrections | Persistent styles |
| --- | ---: | ---: | ---: |
| 1 hour | £396,368 | 1.88% | 47 |
| 6 hours | £423,584 | 1.74% | 46 |
| **24 hours** | **£439,135** | **1.66%** | **46** |
| 3 days | £458,869 | 1.56% | 46 |
| 7 days | £487,678 | 1.41% | 44 |

The booked rate is 3.85% in every row. Most of the gap comes from the first hour, so the conclusion does not depend on the exact window. To check a row, run `uv run python scripts/recount.py --hours 1`.

Sometimes several equal sales are open. The credit then goes to the latest one. If it went to the oldest one, £416,599 would be set aside and the rate would be 1.77%.

The rule is strict in two ways. 689 credits worth £18,619 have another invoice for the same product in the same minute or up to 24 hours later, mostly in another quantity. They stay as credits. So do 355 credits worth £8,428 that come within 24 hours of a larger sale of the same product. Setting the first group aside as well would lower the rate to about 1.56%.

## How soon the credit follows the sale

`credit_timing` puts every credit into one of eight groups. The time runs from minute to minute, so a sale in the evening and a credit the next morning are less than 24 hours apart. A credit after exactly seven days is still in “1 to 7 days”. When a sale and a credit share a minute, the sale counts as the earlier one. The search for a new invoice after a credit reads such a tie the other way round, but none of its 386 pairs has one.

The five groups that give a time need an open sale with the same price and units. “Invoiced again within 24 hours” is the second kind of correction from above. The last two groups say only what is known:

- **Bought before, no matching sale.** The customer had bought the product, but in another quantity, at another price, or every equal sale was already used. Some may be returns of a part, but the ledger does not say so. 73 of them, worth £5,710, take back more units than the customer ever bought in this data.
- **No identifiable earlier sale.** The data has no earlier sale of the product to this customer, or the credit has no customer number. Credits in the first months can belong to sales made before the data starts.

## Order lines worth a second look

`hold_rule` counts the sale lines at or above a limit, how many of them were reversed within 24 hours, and which share of all value reversed within 24 hours they hold. Sales that were invoiced again are not in that value.

The result describes these two years. Three large reversals carry it, so another shop or period could look different. Whether a second look would have stopped them is not something a ledger can show.

## Products that keep being credited

`style_credit` works without invoice corrections. A style is every stock code with the same five digits, such as the colours, sizes or designs of one item. The view sorts 3,960 styles into three patterns.

| Pattern | Rule |
| --- | --- |
| Late burst | At least 20 credit lines. At least 60% of them fall into two consecutive months, and at least 95% of the sale lines came before those months. |
| Persistent | Not a late burst. At least 30 credit lines in six different months, 20 credited customers and £5,000 of sales. Credit lines per sale line are clearly above twice the average: the lower end of the 95% Wilson interval has to pass that mark. |
| No clear pattern | Everything else |

The interval works as a cautious score here. Lines of one customer are not independent, so it is not a statement about probability. A line can be credited in parts, so the count of credit lines is capped at the count of sale lines. The rule counts lines, not pounds. By value, 17 of the 46 styles are below twice the average rate, and two of those are below the average itself.

`persistent_summary` compares the credits of the persistent styles with what they would be at the average rate, without rounding it. The difference, £36,560, shows the size of the topic. It is not a saving that somebody can expect.

The limits are choices, and the list moves with them. Each row changes one limit.

| Limit | Persistent styles | Above the average rate |
| --- | ---: | ---: |
| **As published** | **46** | **£36,560** |
| 20 or 40 credit lines instead of 30 | 61 or 31 | £41,129 or £29,358 |
| 30 customers instead of 20 | 30 | £31,001 |
| £10,000 of sales instead of £5,000 | 38 | £32,864 |
| 1.5 or 2.5 times the average instead of 2 | 57 or 40 | £35,730 or £36,056 |
| Late burst only if all sales came before | 47 | £53,193 |

The last row moves Cherry Lights, which had 11 of its 1,038 sale lines during or after the burst.

## The same measures in DAX

For anyone who loads the Parquet files into Power BI. Power BI was not available here, so these have **not been run**. Compare the results with the dashboard before you use them.

```dax
Gross product sales =
CALCULATE ( SUM ( fact_sales_line[amount_gbp] ), dim_line_type[line_type] = "product_sale" )

Cancelled or returned =
- CALCULATE ( SUM ( fact_sales_line[amount_gbp] ), dim_line_type[line_type] = "product_credit" )

Net product sales =
CALCULATE ( SUM ( fact_sales_line[amount_gbp] ), dim_line_type[is_product_revenue] = TRUE () )

Rate = DIVIDE ( [Cancelled or returned], [Gross product sales] )

Rate without invoice corrections =
CALCULATE ( [Rate], KEEPFILTERS ( ISBLANK ( fact_sales_line[correction] ) ) )

Orders =
CALCULATE ( DISTINCTCOUNT ( fact_sales_line[invoice_no] ), dim_line_type[line_type] = "product_sale" )
```
