# Case study: one reversed order can look like a return crisis

## The question

An online gift shop sees that 28% of its December sales were cancelled or returned. Over two years the rate is 3.85%. Should it look for bad products, or is something else going on?

The data is a public ledger from UCI with 1,067,371 invoice lines. It marks cancellations and gives no reason for any of them.

## First, the totals

The workbook has two sheets, one per year, and both contain 1 to 9 December 2010. Adding the sheets counts those days twice: 22,523 lines, £377,488. The build looks for shared days, confirms that both copies are identical and keeps one. From there, every step from the workbook total to net product sales is listed with its lines and its amount.

## Then, the pattern

Three order lines stood out. One paper craft item for £168,470 was cancelled after 12 minutes, storage jars for £77,184 after 16 and picnic baskets for £38,970 after 3. Together they are 37.5% of everything ever credited. The baskets were undone with a manual entry that names no product, so that link rests on the same customer and the same amount.

So the model looks for an earlier sale of the same product to the same customer, at the same price and in the same quantity. Then it looks at the time between the two. With the baskets, more than half of the credited value follows its sale within 24 hours.

The first version stopped there and gave a rate of 1.89%. Then the same £6,539 order line turned up twice, on 11 January and on 18 April 2011. In April the shop booked a credit for that line and, 12 minutes later, a new invoice for the same amount. That looks like a rewritten invoice, not like a return. The rule now covers both cases, and the rate is 1.66%.

## What came out

- Without invoice corrections, December 2011 falls from 28.29% to 1.12%. January 2011 falls from 13.62% to 2.06%.
- That paper craft item ranks fourth among the best sellers as booked. Without the reversed order it has no sales left.
- Only ten order lines in two years reached £5,000. Three of them were reversed, and they hold 72.4% of the value reversed within 24 hours. A second look would have meant ten checks. The ledger cannot show whether it would have stopped the three.
- 46 product styles keep being credited more than twice as often as the average. Together they are £36,560 above the average rate, which is worth a short review and no more.

## What the data cannot say

There is no reason code, so “invoice correction” is a reading of the timing. There is no cost either, so the project does not claim a saving. It is one shop between 2009 and 2011.

The next useful step would be a talk with the people who write the invoices. A reason code on each credit note would answer directly what this analysis has to infer.

## How it was built

Python reads the workbook, DuckDB builds a star schema in six SQL steps, and one HTML page shows the result. 25 checks run on every build. A second program in plain Python repeats the numbers from the workbook. The dashboard filters are compared with SQL in a real browser.

AI agents wrote the code and the text. A separate agent recounted the workbook with its own code. Its totals agreed, and its review corrected labels that said more than the data shows. One product had been listed as credited “after sales had ended” although a few sales came later.
