"""Independent check. Recomputes the metrics in pandas from the raw files and writes them next to the
workbook cell that should hold the same number. With --compare it also reads the calculated workbook."""
import sys
import pandas as pd
from cleaning import RAW, OUT, ROOT, load_orders, load_spend, in_period

o, s = load_orders(), load_spend()
nov, sp = o[in_period(o.order_date)], s[in_period(s.date)]
rows = []
add = lambda metric, cell, value, kind: rows.append((metric, cell, round(float(value), 4), kind))
for cid, r in {"SRCH-BRAND": 5, "SRCH-NONBRAND": 6, "SRCH-SHOPPING": 7, "SOC-PROSPECT": 9, "SOC-RETARGET": 10, "SOC-HOLIDAY": 11}.items():
    q, z = nov[nov.campaign_last_click == cid], sp[sp.campaign_id == cid].spend.sum()
    add(f"{cid} spend", f"Campaigns!C{r}", z, "usd"); add(f"{cid} attributed revenue", f"Campaigns!D{r}", q.revenue.sum(), "usd")
    add(f"{cid} margin after media", f"Campaigns!H{r}", q.margin.sum() - z, "usd"); add(f"{cid} CPA", f"Campaigns!J{r}", z / len(q), "usd")
    add(f"{cid} new-customer orders", f"Campaigns!K{r}", q.is_new.sum(), "int")
add("Company revenue, all sources", "Customers!E10+Customers!F10", nov.revenue.sum(), "usd")
o["day"] = pd.to_datetime(o.order_date)
for ch, r in (("paid_search", 15), ("paid_social", 16)):
    c = o[(o.is_new == 1) & (o.channel == ch) & (o.order_date <= "2026-08-31")]
    x = c[["customer_id", "day"]].merge(o[["customer_id", "day", "margin"]], on="customer_id", suffixes=("", "_2"))
    gap = (x.day_2 - x.day).dt.days
    x = x[(gap > 0) & (gap <= 90)]
    add(f"{ch} 90-day repeat rate", f"Customers!D{r}", x.customer_id.nunique() / len(c), "ratio")
    add(f"{ch} 90-day margin per new customer", f"Customers!G{r}", (c.margin.sum() + x.margin.sum()) / len(c), "usd")
# last click rebuilt from the touchpoint log, not from the store's own field
am = pd.read_csv(OUT / "attribution_models.csv").groupby("channel").last_click_30d.sum()
add("Search revenue rebuilt from touchpoints", "Campaigns!D8", am["Search"], "usd")
add("Social revenue rebuilt from touchpoints", "Campaigns!D12", am["Social"], "usd")
pd.DataFrame(rows, columns=["metric", "cell", "value", "kind"]).to_csv(OUT / "python_check.csv", index=False)
print(f"{len(rows)} figures written to python_check.csv")

if "--compare" in sys.argv:
    from openpyxl import load_workbook
    v = load_workbook(ROOT / "excel/marketing_roas_analysis.xlsx", data_only=True)["Validation"]
    res = [(r[0].value, r[4].value) for r in v.iter_rows(min_row=5) if r[4].value in ("OK", "CHECK")]
    bad = [n for n, st in res if st != "OK"]
    print(f"workbook: {len(res) - len(bad)} of {len(res)} checks OK", bad)
    sys.exit(bool(bad) or not res)
