# Which campaign deserves more budget?

Marketing return and attribution analysis for a US coffee-kit store. **Tools: Excel, Tableau**, with Python for data generation and independent checks.

> **Synthetic data.** Cedar Hollow Coffee Kits is a fictional company. Orders, customers, ad spend and invoices are simulated with a fixed seed. The only real dataset is state population from the US Census Bureau.

![Return page: which ads pay for themselves](docs/images/tableau-1-return.jpg)

<details><summary>The other two pages: Credit and Test</summary>

![Credit page: who really made the sale](docs/images/tableau-2-credit.jpg)
![Test page: how to find out for real](docs/images/tableau-3-test.jpg)

</details>

**Start here:** [one-page summary](docs/executive_summary.pdf) · [Excel analysis](excel/marketing_roas_analysis.xlsx) · [Tableau workbook](tableau/marketing_return.twbx) · [interactive dashboard](https://bianca-ns.github.io/marketing-roas-attribution/web/)

## The question

In November 2026 the company spent $50,000 on search and social ads. Marketing reported $90,000 in attributed revenue. Finance asked whether that covered the product and media costs, and where the next budget should go.

## The answer

| November 2026, last click | Spend | Attributed revenue | ROAS | CPA | New-customer CPA | Margin after media |
|---|---:|---:|---:|---:|---:|---:|
| Search | $20,000 | $42,000 | 2.10x | $29.41 | $54.20 | −$1,100 |
| Social | $30,000 | $48,000 | 1.60x | $36.59 | $60.24 | −$8,400 |
| **Total** | **$50,000** | **$90,000** | **1.80x** | **$33.33** | **$57.67** | **−$9,500** |

1. **Neither channel paid for itself on the first order.** At a 45% gross margin, break-even ROAS is 2.22x.
2. **Brand Search carries the Search result.** Without it, Search returns 1.50x, below Social.
3. **The ranking depends on the credit rule.** Under first click, Search returns 1.97x and Social 1.99x.
4. **Self-reported platform numbers would overstate sales.** If each platform credited itself with every order it touched, the two would claim $150,459, which is 67% more than last click.
5. **Repeat purchases do not close the gap in 90 days.** Margin per new customer reaches $34.57 (Search) and $31.06 (Social), against acquisition costs of $49.82 and $57.54.

**Recommendation:** do not move budget to Search on this evidence. Let the holiday campaign end, hold the rest flat and run a state holdout on Social.

## The dashboard

| Page | Question | Main chart, and why |
|---|---|---|
| Return | Which ads pay for themselves? | Bars of margin back per $1 against a $1.00 line, because the line is the decision |
| Credit | Who really made the sale? | Slope chart, because the finding is a change of order between credit rules |
| Test | How do we find out for real? | Tile map, because the test is run by state |

The Month control changes the ring, the money list and the campaign bars. Customer payback always covers June to August buyers, the ones with 90 full days of history. The Tableau and browser versions read the same figures.

## Metric definitions

| Metric | Definition |
|---|---|
| Valid order | Unique `order_id`, not cancelled, not fully refunded, not an internal test |
| Revenue | `net_revenue − refund_amount`: after coupons, before sales tax and shipping |
| Attributed revenue | Revenue of valid orders whose last click within 30 days was a paid ad |
| ROAS | Attributed revenue ÷ media spend |
| CPA | Media spend ÷ valid attributed orders |
| New-customer CPA | Media spend ÷ valid attributed first orders |
| Margin after media | Attributed gross margin − media spend. Not net profit: shipping, payment fees, salaries and overhead are missing |
| Break-even share | Media spend ÷ attributed gross margin: the share of credited sales ads must have caused to pay for the media |

**Attribution rule.** Last click, 30-day window, same rule for both channels. First click, linear and a 7-day window are shown for comparison.

## Why attributed is not incremental

A last-click rule records which ad came right before the purchase. It does not record what the shopper would have done without the ad. Someone who types "Cedar Hollow coffee" and clicks the ad at the top was probably on the way to the store already.

In a large field experiment at eBay, [Blake, Nosko and Tadelis](https://www.nber.org/papers/w20171) found no measurable short-term benefit from brand-keyword ads. That result does not transfer automatically to a small store, but it is a good reason to test Brand Search before giving it more money.

## Proposed experiment: state holdout

- **Design:** 48 states in 24 pairs with similar June–October revenue. A coin flip in each pair decides which state stops seeing Social ads. Alaska, Hawaii and DC are left out. See [geo_test_assignment.csv](data/processed/geo_test_assignment.csv).
- **Dates:** January 11 to March 7, 2027 (8 weeks), compared with the 8 weeks before it. The comparison period includes the holidays, so the matched states matter.
- **Outcome:** total store revenue by state, not attributed revenue.
- **Precision:** noise was measured with placebo tests on past weeks. An 8-week test would have a margin of error of about ±0.67x on incremental ROAS.
- **Decision rule:** cut Social below about 1.55x, scale it above about 2.89x, extend the test in between.
- **Watch for:** people who see ads in one state and buy in another, and campaigns changed during the test.

Simulated orders are less noisy than real ones. Repeat the sizing with real data before running a test.

## Data

| File | One row is | Rows |
|---|---|---:|
| `data/raw/orders.csv` | an order as exported, with problems | 17,137 |
| `data/raw/campaign_spend.csv` | a campaign on a day | 959 |
| `data/raw/touchpoints.csv` | an ad click, ad view or visit before a November order | 6,814 |
| `data/raw/media_invoices.csv` | a monthly invoice per channel | 12 |
| `data/external/census_state_population_2024.csv` | a state or DC | 51 |

**Problems planted and fixed**

| Problem | Treatment |
|---|---|
| Duplicate order rows from webhook retries | Keep the first row per `order_id` |
| Internal test orders, cancellations, full refunds | Exclude |
| Partial refunds | Subtract the refund from revenue and margin |
| Mixed channel labels (`google / cpc`, `Paid Social`…) | Map to one label |
| Existing customers flagged as new (75) | Treat as returning |
| One day of ad spend uploaded twice | Count once |
| One spend row exported in cents | Divide by 100 |

Left uncleaned, November attributed revenue would read $96,309 instead of $90,000.

**What comes from the case brief and what I assumed.** The brief gives November spend, attributed revenue and ROAS by channel, and the overall 45% margin. I assumed everything else: the 45% margin within each channel, campaign splits, order counts (needed for CPA), new customers, June–October history, touchpoints and states.

## Validation

The Excel `Validation` sheet runs 60 checks and all pass:

- 11 against the brief's reference figures
- 12 against monthly media invoices
- 37 against a separate pandas calculation, including channel revenue rebuilt from the touchpoint log

The data was built to match the reference figures, so these checks test the cleaning and the formulas. They do not prove anything about a real business.

## Reproduce

```bash
pip install -r requirements.txt
python scripts/01_generate_data.py          # raw data, fixed seed
python scripts/02_attribution_models.py     # credit rules from touchpoints
python scripts/03_geo_holdout_design.py     # state assignment and test precision
python scripts/05_validate.py               # independent figures for the Validation sheet
python scripts/04_build_excel.py            # Excel workbook
python scripts/06_build_images.py           # Tableau backgrounds and icons (needs Chrome)
python scripts/07_build_tableau.py          # tidy tables and Tableau workbook
python scripts/08_build_dashboard.py        # browser dashboard
```

Open the rebuilt workbook in Excel and save it, then run `python scripts/05_validate.py --compare` to list any failed check.

## Limits

- Attribution is observational. No figure here measures what ads caused.
- November includes Thanksgiving, Black Friday and Cyber Monday, so its results do not describe a normal month.
- Refunded kits are assumed to return to stock. If they cannot be resold, margin is lower.
- About 3% of November orders have no tracked click. They keep the store's own last-click source under every rule.
- The Tableau workbook is generated by script. It was opened in Tableau Public 2026.3 on Windows: the page buttons and the Month control work, and the Return page matched pandas for June, July and November. The images above are from that session, on a screen at 125% scale; text looks smaller at 100%.

## Sources

- US Census Bureau, *Annual Estimates of the Resident Population*, July 1, 2024 (NST-EST2024-POP), read from the [State of Hawaii copy](https://files.hawaii.gov/dbedt/census/popestimate/2024/state-pop/NST-EST2024-POP.pdf). The 51 rows add up to the published US total, 340,110,988.
- Blake, T., Nosko, C., & Tadelis, S. (2015). Consumer Heterogeneity and Paid Search Effectiveness: A Large-Scale Field Experiment. *Econometrica*, 83, 155–174.
