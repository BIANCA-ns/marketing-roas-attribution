"""Rebuild attribution from touchpoints: same orders, same window, different credit rules."""
import numpy as np
import pandas as pd
from cleaning import RAW, OUT, load_orders, load_spend, in_period, CHANNEL_LABEL

o = load_orders()
o["prev_ts"] = o.sort_values("order_ts").groupby("customer_id").order_ts.shift()
nov = o[in_period(o.order_date)].copy()
nov["store_credit"] = np.where(nov.campaign_last_click != "", nov.campaign_last_click, nov.channel)
t = pd.read_csv(RAW / "touchpoints.csv", keep_default_na=False, parse_dates=["timestamp"])
t["credit"] = np.where(t.campaign_id != "", t.campaign_id, t.channel)

j = nov[["order_id", "customer_id", "order_ts", "prev_ts", "revenue"]].merge(t, on="customer_id")
j["age"] = (j.order_ts - j.timestamp).dt.total_seconds() / 86400
j = j[(j.age > 0) & (j.age <= 30) & ~(j.timestamp <= j.prev_ts)].sort_values(["order_id", "timestamp"])
clicks = j[j.touch_type == "click"]


def tally(c):
    """c has order_id, credit, share. Orders without a tracked click keep the store's own source."""
    miss = nov[~nov.order_id.isin(c.order_id)]
    c = pd.concat([c[["order_id", "credit", "share"]],
                   pd.DataFrame({"order_id": miss.order_id, "credit": miss.store_credit, "share": 1.0})])
    c = c.merge(nov[["order_id", "revenue"]], on="order_id")
    return (c.revenue * c.share).groupby(c.credit).sum()


last = clicks.groupby("order_id").tail(1).assign(share=1.0)
first = clicks.groupby("order_id").head(1).assign(share=1.0)
linear = clicks.assign(share=1 / clicks.groupby("order_id").order_id.transform("size"))
w7 = clicks[clicks.age <= 7].groupby("order_id").tail(1).assign(share=1.0)
# in the 7-day view an order whose clicks are all older than 7 days has no click left to credit
older = clicks[~clicks.order_id.isin(w7.order_id)].drop_duplicates("order_id").assign(credit="none", share=1.0)
models = pd.DataFrame({"last_click_30d": tally(last), "first_click_30d": tally(first), "linear_30d": tally(linear),
                       "last_click_7d": tally(pd.concat([w7, older]))}).fillna(0)

# "Platform-style" claim: each platform credits itself with any order it touched, ignoring the other one
rules = {"paid_search": (j.channel == "paid_search") & (j.touch_type == "click"),
         "paid_social": (j.channel == "paid_social") & (((j.touch_type == "click") & (j.age <= 7))
                                                         | ((j.touch_type == "view") & (j.age <= 1)))}
claims = {k: j[m].drop_duplicates("order_id") for k, m in rules.items()}

spend = load_spend(); spend = spend[in_period(spend.date)]
names = spend.drop_duplicates("campaign_id").set_index("campaign_id")
models = models.round(6).rename_axis("credit").reset_index()
models["channel"] = models.credit.map(names.channel).fillna(models.credit).map(CHANNEL_LABEL)
models["campaign"] = models.credit.map(names.campaign_name).fillna(models.channel)
models["spend"] = models.credit.map(spend.groupby("campaign_id").spend.sum()).fillna(0).round(2)
models.to_csv(OUT / "attribution_models.csv", index=False)

pd.DataFrame([{"channel": CHANNEL_LABEL[k], "claimed_orders": len(v), "claimed_revenue": round(v.revenue.sum(), 2),
               "rule": "any click, 30 days" if k == "paid_search" else "any click, 7 days, or view, 1 day"}
              for k, v in claims.items()]).to_csv(OUT / "platform_style_claims.csv", index=False)

tracked = nov.order_id.isin(clicks.order_id)
chk = last.merge(nov[["order_id", "store_credit"]], on="order_id")
both = set(claims["paid_search"].order_id) & set(claims["paid_social"].order_id)
stats = pd.Series({"valid_orders": len(nov), "orders_with_tracked_click": int(tracked.sum()),
                   "tracked_share": round(tracked.mean(), 4),
                   "last_click_matches_store": round((chk.credit == chk.store_credit).mean(), 4),
                   "orders_claimed_by_both": len(both),
                   "revenue_claimed_by_both": round(nov[nov.order_id.isin(both)].revenue.sum(), 2)}, name="value")
stats.rename_axis("metric").to_csv(OUT / "attribution_checks.csv")
if __name__ == "__main__":
    print(models.to_string()); print(models.iloc[:, 1:5].sum()); print(models.groupby("channel")[list(models.columns[1:5])].sum())
    print(pd.read_csv(OUT / "platform_style_claims.csv").to_string()); print(stats)
