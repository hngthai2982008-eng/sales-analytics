# Reconciliation

Written by `sales-analytics build`. Every total is computed from the ledger lines, in pounds sterling.

- Source: Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5CG6D Licence: CC BY 4.0.

- Archive SHA-256: `572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb`

- Period: 2009-12-01 to 2011-12-09, so the last month is incomplete.

## From the workbook to net product sales

| Step | Lines | Amount |
| --- | --- | --- |
| Workbook, both sheets | 1,067,371 | £19,287,251 |
| Days that both sheets contain, counted once | -22,523 | -£377,488 |
| Lines in the fact table | 1,044,848 | £18,909,762 |
| Postage and carriage | -3,771 | -£433,411 |
| Marketplace, bank and commission fees | -152 | £264,936 |
| Discounts booked separately | -173 | £12,880 |
| Manual entries | -1,395 | £43,966 |
| Ledger adjustments | -70 | -£7,566 |
| Bad debt | -6 | £147,614 |
| Samples | -102 | £6,001 |
| Gift vouchers | -78 | -£1,687 |
| Test products | -14 | -£204 |
| Lines without a price | -6,024 | £0 |
| Net product sales | 1,033,063 | £18,942,292 |

## Checks: 25 of 25 passed

| Check | Expected | Found | Result |
| --- | --- | --- | --- |
| workbook total equals the typed total | 19,287,250.568 | 19,287,250.568 | passed |
| workbook rows minus the shared days equal the fact rows | 1,044,848 | 1,044,848 | passed |
| workbook total minus the shared days equals the fact total | 18,909,762.118 | 18,909,762.118 | passed |
| dim_date has one row per key | 761 | 761 | passed |
| every line finds its dim_date row | 0 | 0 | passed |
| dim_product has one row per key | 5,131 | 5,131 | passed |
| every line finds its dim_product row | 0 | 0 | passed |
| dim_customer has one row per key | 5,943 | 5,943 | passed |
| every line finds its dim_customer row | 0 | 0 | passed |
| dim_country has one row per key | 43 | 43 | passed |
| every line finds its dim_country row | 0 | 0 | passed |
| dim_line_type has one row per key | 12 | 12 | passed |
| every line finds its dim_line_type row | 0 | 0 | passed |
| joining every dimension keeps the row count | 1,044,848 | 1,044,848 | passed |
| joining every dimension keeps the total | 18,909,762.118 | 18,909,762.118 | passed |
| months and markets add up to net product revenue | 18,942,291.517 | 18,942,291.517 | passed |
| orders add up across months and markets | 39,516 | 39,516 | passed |
| credit timing groups add up to all product credits | 758,662.940 | 758,662.940 | passed |
| styles add up to net product revenue without invoice corrections | 18,942,291.517 | 18,942,291.517 | passed |
| invoice corrections leave net product revenue unchanged | 18,942,291.517 | 18,942,291.517 | passed |
| no sale is reversed twice | 0 | 0 | passed |
| no credit is matched twice | 0 | 0 | passed |
| matched pairs share a customer, cancel to zero and run forwards in time | 0 | 0 | passed |
| no line belongs to two invoice corrections | 3,462 | 3,462 | passed |
| both lines of every invoice correction cancel to zero | 0 | 0 | passed |

## Lines the model keeps and flags

| Flag | Lines | Amount |
| --- | --- | --- |
| Identical line repeated inside one invoice | 11,812 | £54,228 |
| Product line without a customer number | 227,214 | £2,569,367 |
| Manual credit counted against a sale of the same amount | 1 | -£38,970 |
