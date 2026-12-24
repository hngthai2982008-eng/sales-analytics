# What the return rate hides

[![Tests](https://github.com/hngthai2982008-eng/sales-analytics/actions/workflows/tests.yml/badge.svg)](https://github.com/hngthai2982008-eng/sales-analytics/actions/workflows/tests.yml)

Two years of sales from a UK online gift shop, taken from the raw Excel ledger to a checked data model and a one-page dashboard.

![Dashboard: net product sales, cancelled or returned, and the monthly charts](docs/images/dashboard.png)

The ledger says that 3.85% of product sales were cancelled or returned. Three order lines make up 37.5% of that value, and each of them was reversed within 16 minutes. With all invoice corrections set aside, the rate is 1.66%.

| | As booked | Without invoice corrections |
| --- | ---: | ---: |
| Gross product sales | £19,700,954 | £19,261,820 |
| Cancelled or returned | £758,663 | £319,528 |
| Rate over the whole period | 3.85% | 1.66% |
| Rate in December 2011 | 28.29% | 1.12% |

An invoice correction is a sale reversed in full within 24 hours, or a credit followed within 24 hours by a new invoice for the same goods. The ledger has no field for this, so the model infers it. [Measures](docs/measures.md) has the exact rule and shows how the result changes with a shorter or longer window.

One of the three large reversals, for £38,970, was booked as a manual entry that names no product. The model ties it to a sale by customer and amount. Without that link, the booked rate would be 3.65%.

## What the numbers support

1. **Report invoice corrections apart from returns.** Otherwise one reversed order can look like a return crisis, as in December 2011.
2. **Ask for a second look at order lines from £5,000.** That was 10 lines in two years. Three of them were reversed within 24 hours, and they hold 72.4% of all value reversed that fast. The ledger cannot show whether a second look would have stopped them.
3. **Read a sample of credit notes for the 46 product styles that keep being credited.** At the average rate their credits would have been £36,560 lower over the whole period. That is worth a short review, not a large project.
4. **Leave Cherry Lights and Willow Branch Lights aside.** Most of their credits came within two months, when at least 95% of their sales had already been made.

![Order lines of £500 or more by date and value. Three very large ones were reversed within minutes.](docs/images/large-orders.png)

## Look at it

Open `dashboard/index.html` in a browser. It is one static HTML file with its own data. It works offline and sends nothing anywhere. It is not a Power BI report, but the build also writes the star schema as Parquet files that Power BI can load.

## Rebuild it

You need [uv](https://docs.astral.sh/uv/), which brings its own Python, and a 44 MB download from UCI. The download can take from a few seconds to a few minutes.

```sh
uv sync
uv run sales-analytics fetch
uv run sales-analytics build
```

`fetch` downloads the workbook and stops if it is not the exact file these numbers come from. `build` takes less than a minute. It runs 25 reconciliation checks before it writes anything, so a failed check leaves the last good reports in place.

```mermaid
flowchart LR
    A[UCI workbook<br>2 sheets] -->|fingerprint| B[Typed lines]
    B -->|shared days<br>counted once| C[Classified lines]
    C -->|credits tied<br>to sales| D[(Star schema)]
    D --> E{25 checks}
    E -->|all pass| F[Dashboard]
    E -->|all pass| G[Reports]
    E -->|all pass| H[Parquet files]
    E -->|any fails| I[Stop]
```

## How the numbers were checked

- **Both sheets contain 1 to 9 December 2010.** Adding them up counts 22,523 lines twice, worth £377,488. The build finds the shared days, confirms that both copies are identical and keeps one.
- **Every total walks back to the workbook.** [The reconciliation](reports/reconciliation.md) starts at £19,287,251 and accounts for each step down to £18,942,292 of net product sales.
- **A second program gets the same numbers.** `scripts/recount.py` uses plain Python and another Excel reader. It agrees with the model to a tenth of a penny on the totals, all 25 months, the timing of credits and both product lists.
- **The dashboard is compared with SQL.** A test moves the filters in Chrome through 126 combinations on a small ledger and 350 on the full data.
- **The page was checked too.** The tests run axe in light and dark mode at widths from 360 to 1440 pixels. Lighthouse 13.9.1 on a local server scored 96 to 98 for mobile performance over four runs, 100 on desktop, and 100 for accessibility and best practices. SEO is 91 because the page blocks every network request, so Lighthouse cannot look for a robots.txt.
- **The tests were tested.** Fifteen realistic mistakes, such as counting the shared days twice or joining on the wrong key, were planted in copies of the project. At least one test failed for each.

```sh
uv run pytest
uv run pytest -m full_data
```

The first command runs 108 tests on small hand-written ledgers in about a minute. It needs Google Chrome. The second repeats the recount and the dashboard comparison on the real workbook, after a build. These checks ran on Windows 11 with Python 3.12. The [workflow](.github/workflows/tests.yml) repeats the first command on Ubuntu after every push.

## Limits

- The source marks a cancellation and gives no reason. A cancelled order and a returned parcel look the same, and “invoice correction” is an interpretation of the timing.
- It is one shop, from December 2009 to 9 December 2011. The last month is incomplete.
- There is no cost, margin or stock level, so nothing here says what a return costs.
- 227,214 product lines have no customer number. Their 332 credits cannot be tied to a sale.
- Some credits in the first months may belong to sales made before the data starts.

## Find your way

| Path | What it holds |
| --- | --- |
| `src/sales_analytics/sql/` | The model, in six SQL files that run in order |
| `reports/` | Reconciliation and findings, written by the build |
| [docs/data.md](docs/data.md) | Source, cleaning decisions, star schema and data dictionary |
| [docs/measures.md](docs/measures.md) | What each figure means and how sensitive it is |
| [docs/case-study.md](docs/case-study.md) | The short story of the project |

## Credits

Data: Chen, D. (2012). Online Retail II [Dataset]. UCI Machine Learning Repository. [doi.org/10.24432/C5CG6D](https://doi.org/10.24432/C5CG6D). Licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The reports and the dashboard here are aggregated and changed from the original. The workbook itself is not included.

Built with AI assistance. AI agents wrote the code and the text, and a separate agent reviewed the totals.
