# Findings

Written by `sales-analytics build` from the SQL views named in each section. The README and the case study quote these numbers. The source marks cancellations and gives no reason, so “cancelled or returned” is as far as it goes.

## How much is cancelled or returned

`monthly_sales`, `product_line`. The source has no field for invoice corrections, so the model infers them: sale lines reversed in full within 24 hours, and credits followed within 24 hours by a new invoice to the same customer for the same product and units. Both lines of each pair are set aside, so net product sales stay the same.

|  | Gross product sales | Cancelled or returned | Rate |
| --- | --- | --- | --- |
| As booked | £19,700,954 | £758,663 | 3.85% |
| Reversed within 24 hours | £393,212 | £393,212 |  |
| Invoiced again within 24 hours | £45,922 | £45,922 |  |
| Without invoice corrections | £19,261,820 | £319,528 | 1.66% |

The credits include one manual entry of £38,970 that names no product. The model ties it to a sale of the same amount to the same customer in the 24 hours before. Without it, the rate as booked is 3.65%.

## How soon the credit follows the sale

`credit_timing`. The last two groups have no open sale with the same price and units to compare with.

| Credit follows | Credit lines | Amount | Share of all credits | Largest line |
| --- | --- | --- | --- | --- |
| Within 1 hour | 1,003 | £351,412 | 46.3% | £168,470 |
| 1 to 24 hours | 342 | £41,801 | 5.5% | £3,825 |
| Invoiced again within 24 hours | 386 | £45,922 | 6.1% | £6,539 |
| 1 to 7 days | 1,098 | £43,900 | 5.8% | £3,631 |
| 7 to 30 days | 1,774 | £50,870 | 6.7% | £1,326 |
| Over 30 days | 1,628 | £58,486 | 7.7% | £1,653 |
| Bought before, no matching sale | 9,947 | £131,613 | 17.3% | £2,433 |
| No identifiable earlier sale | 1,797 | £34,659 | 4.6% | £3,315 |

## The largest sales reversed within 24 hours

`credit_line`. The date is the date of the sale.

| Date | Product | Amount | Reversed after | Share of all credits |
| --- | --- | --- | --- | --- |
| 2011-12-09 | PAPER CRAFT , LITTLE BIRDIE | £168,470 | 12 minutes | 22.2% |
| 2011-01-18 | MEDIUM CERAMIC TOP STORAGE JAR | £77,184 | 16 minutes | 10.2% |
| 2011-06-10 | PICNIC BASKET WICKER SMALL | £38,970 | 3 minutes | 5.1% |
| 2011-09-20 | PANTRY CHOPPING BOARD | £3,825 | 1,331 minutes | 0.5% |
| 2010-10-28 | COLOUR GLASS. STAR T-LIGHT HOLDER | £3,168 | 3 minutes | 0.4% |

## Large order lines and the value reversed within 24 hours

`hold_rule`. How many sale lines reach each limit, and how much of the value reversed within 24 hours they hold. This describes what happened. The data cannot show whether a second look would have stopped these orders.

| Order line of at least | Lines | Of these, reversed within 24 hours | Their amount | Share of all value reversed within 24 hours |
| --- | --- | --- | --- | --- |
| £500 | 1,996 | 41 | £323,193 | 82.2% |
| £1,000 | 640 | 15 | £305,242 | 77.6% |
| £2,000 | 152 | 6 | £294,587 | 74.9% |
| £3,000 | 65 | 5 | £291,617 | 74.2% |
| £5,000 | 10 | 3 | £284,623 | 72.4% |
| £10,000 | 4 | 3 | £284,623 | 72.4% |

## Month by month

`monthly_rate`.

| Month | Gross product sales | Cancelled or returned | Rate as booked | Rate without invoice corrections |
| --- | --- | --- | --- | --- |
| Dec 2009 | £801,103 | £19,561 | 2.44% | 2.03% |
| Jan 2010 | £613,851 | £7,466 | 1.22% | 1.15% |
| Feb 2010 | £539,745 | £12,584 | 2.33% | 2.15% |
| Mar 2010 | £764,334 | £9,657 | 1.26% | 1.07% |
| Apr 2010 | £648,994 | £10,025 | 1.54% | 1.23% |
| May 2010 | £645,645 | £37,294 | 5.78% | 3.58% |
| Jun 2010 | £699,316 | £26,381 | 3.77% | 1.84% |
| Jul 2010 | £634,897 | £17,133 | 2.70% | 1.82% |
| Aug 2010 | £676,061 | £12,419 | 1.84% | 1.45% |
| Sep 2010 | £871,878 | £27,778 | 3.19% | 2.49% |
| Oct 2010 | £1,098,018 | £25,550 | 2.33% | 1.17% |
| Nov 2010 | £1,435,680 | £35,121 | 2.45% | 1.76% |
| Dec 2010 | £777,932 | £17,608 | 2.26% | 1.62% |
| Jan 2011 | £671,933 | £91,526 | 13.62% | 2.06% |
| Feb 2011 | £508,886 | £8,376 | 1.65% | 1.61% |
| Mar 2011 | £691,258 | £10,675 | 1.54% | 1.09% |
| Apr 2011 | £516,218 | £33,317 | 6.45% | 2.22% |
| May 2011 | £741,192 | £8,948 | 1.21% | 1.01% |
| Jun 2011 | £738,752 | £52,731 | 7.14% | 1.66% |
| Jul 2011 | £689,364 | £11,409 | 1.66% | 1.29% |
| Aug 2011 | £725,514 | £22,930 | 3.16% | 2.55% |
| Sep 2011 | £1,030,475 | £17,045 | 1.65% | 1.21% |
| Oct 2011 | £1,106,670 | £43,992 | 3.98% | 2.08% |
| Nov 2011 | £1,457,746 | £25,011 | 1.72% | 1.04% |
| Dec 2011 | £615,493 | £174,127 | 28.29% | 1.12% |

## Best sellers, as booked and without invoice corrections

`product_rank`.

| Rank as booked | Product | Gross as booked | Gross without corrections | Rank without corrections |
| --- | --- | --- | --- | --- |
| 1 | REGENCY CAKESTAND 3 TIER | £331,084 | £328,596 | 1 |
| 2 | WHITE HANGING HEART T-LIGHT HOLDER | £261,510 | £254,200 | 2 |
| 3 | JUMBO BAG RED RETROSPOT | £183,000 | £181,653 | 3 |
| 4 | PAPER CRAFT , LITTLE BIRDIE | £168,470 | £0 | no sales left |
| 5 | PARTY BUNTING | £148,396 | £148,309 | 4 |
| 6 | ASSORTED COLOUR BIRD ORNAMENT | £129,681 | £129,346 | 5 |
| 7 | PAPER CHAIN KIT 50'S CHRISTMAS | £117,884 | £117,048 | 6 |
| 8 | MEDIUM CERAMIC TOP STORAGE JAR | £81,701 | £4,501 | 970 |
| 9 | CHILLI LIGHTS | £80,873 | £80,437 | 7 |
| 10 | SMALL POPCORN HOLDER | £79,552 | £79,390 | 8 |

## Which styles keep being credited

`style_credit`, without invoice corrections. A style groups all stock codes with the same five digits, such as the colours, sizes or designs of one item. The rules for the three patterns are in `docs/measures.md`.

| Pattern | Styles | Credit lines | Gross | Cancelled or returned | Share of gross | Share of credits |
| --- | --- | --- | --- | --- | --- | --- |
| Late burst | 2 | 426 | £53,069 | £19,960 | 0.3% | 6.2% |
| No clear pattern | 3,912 | 12,799 | £17,952,808 | £242,174 | 93.2% | 75.8% |
| Persistent | 46 | 3,019 | £1,255,943 | £57,394 | 6.5% | 18.0% |

## How far the persistent styles sit above the average

`persistent_summary`. The 46 persistent styles sold £1,255,943 and had £57,394 credited. At the average rate, 1.66% and used here without rounding, it would be £20,834. That is £36,560 less over the whole period. It shows the size of the topic, not a saving that a review would bring.

## The listed styles

| Pattern | Style | Name | Gross | Credited | Rate | Credit lines | Months with credits | Sale lines | Customers credited | Last sale |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Late burst | 79323 | CHERRY LIGHTS | £48,646 | £17,440 | 35.9% | 402 | 14 | 1,038 | 146 | 2011-02-11 |
| Late burst | 79341 | WILLOW BRANCH LIGHTS. | £4,424 | £2,520 | 57.0% | 24 | 4 | 80 | 22 | 2010-04-20 |
| Persistent | 22423 | REGENCY CAKESTAND 3 TIER | £328,596 | £14,083 | 4.3% | 322 | 22 | 3,950 | 185 | 2011-12-09 |
| Persistent | 22138 | BAKING SET 9 PIECE RETROSPOT | £45,872 | £3,959 | 8.6% | 202 | 21 | 1,932 | 174 | 2011-12-09 |
| Persistent | 21843 | RED RETROSPOT CAKE STAND | £63,478 | £3,558 | 5.6% | 143 | 21 | 1,521 | 103 | 2011-12-09 |
| Persistent | 71477 | COLOUR GLASS. STAR T-LIGHT HOLDER | £40,196 | £2,652 | 6.6% | 61 | 24 | 824 | 39 | 2011-12-08 |
| Persistent | 21735 | TWO DOOR CURIO CABINET | £11,113 | £2,536 | 22.8% | 38 | 13 | 262 | 32 | 2011-09-16 |
| Persistent | 21314 | SMALL GLASS HEART TRINKET POT | £24,173 | £1,806 | 7.5% | 64 | 23 | 1,073 | 46 | 2011-12-09 |
| Persistent | 82483 | WOOD 2 DRAWER CABINET WHITE FINISH | £28,892 | £1,388 | 4.8% | 83 | 25 | 1,144 | 55 | 2011-12-08 |
| Persistent | 21527 | RED RETROSPOT TRADITIONAL TEAPOT | £25,072 | £1,318 | 5.3% | 112 | 16 | 852 | 74 | 2011-05-15 |
| Persistent | 37449 | CERAMIC CAKE STAND + HANGING CAKES | £21,405 | £1,276 | 6.0% | 65 | 22 | 475 | 38 | 2011-12-07 |
| Persistent | 85066 | CREAM SWEETHEART MINI CHEST | £38,778 | £1,172 | 3.0% | 52 | 20 | 944 | 38 | 2011-12-09 |
| Persistent | 22776 | SWEETHEART CAKESTAND 3 TIER | £17,481 | £1,171 | 6.7% | 48 | 15 | 690 | 46 | 2011-12-09 |
| Persistent | 22617 | BAKING SET SPACEBOY DESIGN | £20,572 | £1,148 | 5.6% | 67 | 18 | 952 | 66 | 2011-12-09 |
| Persistent | 22236 | CAKE STAND 3 TIER MAGIC GARDEN | £13,978 | £1,121 | 8.0% | 47 | 16 | 422 | 41 | 2011-11-23 |
| Persistent | 22618 | COOKING SET RETROSPOT | £6,882 | £1,104 | 16.0% | 37 | 11 | 242 | 31 | 2011-05-06 |
| Persistent | 22061 | LARGE CAKE STAND HANGING STRAWBERY | £19,151 | £1,050 | 5.5% | 63 | 20 | 524 | 43 | 2011-12-09 |
| Persistent | 21258 | VICTORIAN SEWING BOX LARGE | £21,111 | £1,021 | 4.8% | 37 | 15 | 527 | 24 | 2011-12-09 |
| Persistent | 85063 | CREAM SWEETHEART MAGAZINE RACK | £5,393 | £993 | 18.4% | 36 | 14 | 180 | 28 | 2010-11-18 |
| Persistent | 22960 | JAM MAKING SET WITH JARS | £38,333 | £915 | 2.4% | 84 | 13 | 1,166 | 68 | 2011-12-09 |
| Persistent | 21232 | STRAWBERRY CERAMIC TRINKET BOX | £49,362 | £914 | 1.9% | 185 | 25 | 2,515 | 101 | 2011-12-09 |
| Persistent | 35004 | SET OF 3 … FLYING DUCKS | £25,639 | £871 | 3.4% | 68 | 16 | 806 | 28 | 2011-12-09 |
| Persistent | 22634 | CHILDS BREAKFAST SET SPACEBOY | £15,927 | £797 | 5.0% | 49 | 17 | 506 | 43 | 2011-12-09 |
| Persistent | 84949 | SILVER HANGING T-LIGHT HOLDER | £19,105 | £794 | 4.2% | 66 | 21 | 712 | 43 | 2011-12-08 |
| Persistent | 75049 | LARGE CIRCULAR MIRROR MOBILE | £13,169 | £794 | 6.0% | 54 | 19 | 355 | 21 | 2011-12-07 |
| Persistent | 35400 | WOODEN BOX ADVENT CALENDAR | £14,053 | £762 | 5.4% | 44 | 13 | 427 | 41 | 2011-11-23 |
| Persistent | 22720 | SET OF 3 CAKE TINS PANTRY DESIGN | £38,148 | £735 | 1.9% | 72 | 12 | 1,397 | 56 | 2011-12-09 |
| Persistent | 85042 | ANTIQUE LILY FAIRY LIGHTS | £12,200 | £718 | 5.9% | 59 | 13 | 295 | 29 | 2010-11-16 |
| Persistent | 85048 | 15CM CHRISTMAS GLASS BALL 20 LIGHTS | £21,241 | £687 | 3.2% | 49 | 14 | 527 | 45 | 2011-12-09 |
| Persistent | 22467 | GUMBALL COAT RACK | £28,271 | £658 | 2.3% | 63 | 21 | 1,132 | 39 | 2011-12-09 |
| Persistent | 22847 | BREAD BIN DINER STYLE IVORY | £18,199 | £641 | 3.5% | 32 | 11 | 478 | 28 | 2011-12-08 |
| Persistent | 22169 | FAMILY ALBUM WHITE PICTURE FRAME | £19,394 | £602 | 3.1% | 32 | 17 | 701 | 25 | 2011-12-08 |
| Persistent | 23243 | SET OF TEA COFFEE SUGAR TINS PANTRY | £23,509 | £541 | 2.3% | 34 | 7 | 473 | 31 | 2011-12-09 |
| Persistent | 85232 | STACKING TINS | £20,030 | £508 | 2.5% | 49 | 14 | 942 | 40 | 2011-12-08 |
| Persistent | 37495 | FAIRY CAKE BIRTHDAY CANDLE SET | £5,736 | £493 | 8.6% | 33 | 18 | 332 | 29 | 2011-12-08 |
| Persistent | 22360 | GLASS JAR ENGLISH CONFECTIONERY | £7,531 | £490 | 6.5% | 38 | 18 | 435 | 26 | 2011-12-08 |
| Persistent | 22456 | NATURAL SLATE CHALKBOARD LARGE | £21,578 | £472 | 2.2% | 51 | 20 | 839 | 42 | 2011-12-09 |
| Persistent | 85047 | WHITE BEADED GARLAND STRING 20LIGHT | £6,671 | £438 | 6.6% | 41 | 10 | 241 | 27 | 2011-01-27 |
| Persistent | 22667 | RECIPE BOX RETROSPOT | £13,651 | £426 | 3.1% | 38 | 12 | 867 | 34 | 2011-12-09 |
| Persistent | 22168 | ORGANISER WOOD ANTIQUE WHITE | £5,493 | £373 | 6.8% | 30 | 14 | 313 | 25 | 2011-04-12 |
| Persistent | 21231 | SWEETHEART CERAMIC TRINKET BOX | £24,218 | £359 | 1.5% | 71 | 24 | 1,536 | 46 | 2011-12-08 |
| Persistent | 23169 | CLASSIC GLASS COOKIE JAR | £6,646 | £354 | 5.3% | 33 | 8 | 316 | 27 | 2011-12-06 |
| Persistent | 21658 | GLASS BEURRE DISH | £9,284 | £340 | 3.7% | 50 | 22 | 531 | 27 | 2011-08-11 |
| Persistent | 22198 | LARGE POPCORN HOLDER | £12,774 | £339 | 2.7% | 61 | 16 | 655 | 36 | 2011-02-21 |
| Persistent | 21539 | RED RETROSPOT BUTTER DISH | £13,631 | £329 | 2.4% | 48 | 18 | 729 | 37 | 2011-11-01 |
| Persistent | 22649 | STRAWBERRY FAIRY CAKE TEAPOT | £11,591 | £328 | 2.8% | 37 | 15 | 502 | 26 | 2011-12-05 |
| Persistent | 22064 | PINK DOUGHNUT TRINKET POT | £10,645 | £221 | 2.1% | 39 | 19 | 719 | 20 | 2011-12-09 |
| Persistent | 84945 | MULTI COLOUR SILVER T-LIGHT HOLDER | £17,768 | £142 | 0.8% | 32 | 14 | 663 | 29 | 2011-12-09 |

## Where the sales are

Without invoice corrections.

- The top fifth of products, 944 of 4,720, brought in 77.7% of gross sales.

- September to November brought in 36.9% of gross sales over the 24 complete months.
