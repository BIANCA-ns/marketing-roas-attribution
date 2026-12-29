# Which ads pay for themselves?

A marketing return and attribution analysis for **Cedar Hollow Coffee Kits**, a fictional US online store. Built with **Tableau and Excel**, with Python for data generation and independent checks. Company data is synthetic; state population comes from the US Census Bureau.

**[Open the interactive dashboard](https://bianca-ns.github.io/marketing-roas-attribution/web/)** (runs in the browser, no Tableau needed)

[![Return page of the dashboard: two of six campaigns bring back more than the $1.00 they cost](project/docs/images/tableau-1-return.jpg)](https://bianca-ns.github.io/marketing-roas-attribution/web/)

**Question.** In November 2026 the store spent $50,000 on search and social ads, and marketing reported $90,000 in attributed revenue. Did the ads cover the product and media costs, and where should the next budget go?

**Answer.** Not on the first order. Return on ad spend (ROAS) was 1.80x, and at a 45% gross margin it takes 2.22x to break even, so the ads lost $9,500. Only Brand Search and Retargeting paid for themselves. Search looks better than Social (2.10x against 1.60x), but that lead depends on Brand Search and on the last-click rule. Under first click the two channels are nearly tied.

**Recommendation.** Do not move budget to Search on this evidence. Let the holiday campaign end, hold the rest flat, and pause Social ads in 24 of 48 matched states to measure what they really add. Attributed revenue shows which ad came before a sale, not which ad caused it.

## Where to look

| If you have | Open |
|---|---|
| 1 minute | [One-page summary (PDF)](project/docs/executive_summary.pdf) |
| 5 minutes | [Full write-up: scope, metric definitions, test design, limits](project/README.md) |
| Excel | [Workbook with live formulas](project/excel/marketing_roas_analysis.xlsx) (download to open) |
| Tableau | [Packaged workbook](project/tableau/marketing_return.twbx), with its data included |
| Time for the code | [Python scripts](project/scripts) and [independent check](project/scripts/05_validate.py) |

## Can the numbers be trusted?

- All 60 checks in the Excel `Validation` sheet pass: 11 against the case reference figures, 12 against monthly media invoices and 37 against a separate pandas calculation.
- Channel revenue was also rebuilt from the ad click log and matches. The log covers 97% of November orders; the other 3% have no tracked click and keep the source the store recorded.
- Cleaning matters here. With the duplicates, refunds and test orders left in, November attributed revenue would read $96,309 instead of $90,000.

The data was built to match the reference figures, so these checks test the cleaning and the formulas, not a real business.

## Folders

- `project/` has the analysis: Excel, Tableau, Python, data, documents and images.
- `web/` has the source of the [interactive dashboard](https://bianca-ns.github.io/marketing-roas-attribution/web/), a single HTML file.

To rebuild everything, run the commands in [Reproduce](project/README.md#reproduce) from inside `project/`.
