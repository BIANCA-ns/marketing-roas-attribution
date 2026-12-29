"""Generate the SYNTHETIC raw data for the Cedar Hollow Coffee Kits case.

Everything is simulated with a fixed seed. November 2026 is calibrated so that, once the
planted data-quality problems are removed, it reconciles to the case's reference figures:
    media spend $50,000 (search 20,000 / social 30,000)
    last-click attributed revenue $90,000 (search 42,000 / social 48,000)
    gross margin 45% of attributed revenue in each channel
June-October history, campaign splits, conversions, touchpoints and states are assumptions.

Run:  python scripts/01_generate_data.py
"""
from pathlib import Path
import numpy as np
import pandas as pd

SEED = 20261130
rng = np.random.default_rng(SEED)
ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)

# campaign_id: (channel, name, cost per click, click-through rate)
CAMPAIGNS = {
    "SRCH-BRAND": ("paid_search", "Brand Search", 0.90, 0.120),
    "SRCH-NONBRAND": ("paid_search", "Non-Brand Search", 2.10, 0.034),
    "SRCH-SHOPPING": ("paid_search", "Shopping Ads", 0.95, 0.011),
    "SOC-PROSPECT": ("paid_social", "Prospecting", 1.10, 0.010),
    "SOC-RETARGET": ("paid_social", "Retargeting", 1.00, 0.016),
    "SOC-HOLIDAY": ("paid_social", "Holiday Gift Video", 1.44, 0.009),
}
# November targets: spend, attributed revenue, gross margin $, orders, new-customer orders
NOV = {
    "SRCH-BRAND": (4000, 18000, 8460.00, 290, 78),
    "SRCH-NONBRAND": (10000, 14500, 6452.50, 232, 171),
    "SRCH-SHOPPING": (6000, 9500, 3987.50, 158, 120),
    "SOC-PROSPECT": (14000, 15400, 6930.00, 270, 232),
    "SOC-RETARGET": (6000, 19800, 8712.00, 330, 96),
    "SOC-HOLIDAY": (10000, 12800, 5958.00, 220, 170),
    "organic_search": (0, 37200, 17112.00, 620, 260),
    "email": (0, 46800, 21528.00, 780, 0),
    "direct": (0, 30000, 13800.00, 500, 140),
}
# History (assumption): monthly spend, and orders as a share of November's
HIST_SPEND = {
    "2026-06": dict(zip(CAMPAIGNS, (2900, 7000, 4100, 12000, 4000, 0))),
    "2026-07": dict(zip(CAMPAIGNS, (2800, 6900, 4000, 12200, 4100, 0))),
    "2026-08": dict(zip(CAMPAIGNS, (3000, 7300, 4300, 12700, 4200, 0))),
    "2026-09": dict(zip(CAMPAIGNS, (3200, 8000, 4700, 13300, 4600, 0))),
    "2026-10": dict(zip(CAMPAIGNS, (3500, 8800, 5200, 13800, 5200, 3500))),
}
HIST_VOLUME = {"2026-06": .72, "2026-07": .70, "2026-08": .74, "2026-09": .80, "2026-10": .88}
# relative chance that a customer first acquired here is the one who buys again
REPEAT_WEIGHT = {"SRCH-BRAND": 1.3, "SRCH-NONBRAND": 1.1, "SRCH-SHOPPING": .85, "SOC-PROSPECT": .7,
                 "SOC-RETARGET": 1.0, "SOC-HOLIDAY": .5, "organic_search": 1.3, "email": 1.2, "direct": 1.3}
COUPONS = {"SRCH-BRAND": ("BREW10", .30), "SRCH-NONBRAND": ("WELCOME10", .45), "SRCH-SHOPPING": ("WELCOME10", .50),
           "SOC-PROSPECT": ("WELCOME10", .60), "SOC-RETARGET": ("COMEBACK15", .65), "SOC-HOLIDAY": ("GIFT10", .40),
           "organic_search": ("WELCOME10", .20), "email": ("BREW10", .55), "direct": ("BREW10", .12)}
KIT_PRICES, KIT_MIX = np.array([34, 48, 68, 89, 119]), np.array([.24, .36, .22, .12, .06])

pop = pd.read_csv(ROOT / "data/external/census_state_population_2024.csv")
affinity = rng.lognormal(0, .22, len(pop))
state_p = (pop.population_2024 * affinity / (pop.population_2024 * affinity).sum()).to_numpy()


def split_exact(total, weights):
    """Split a dollar total by weights, in whole cents, summing exactly."""
    w = np.asarray(weights, float)
    cents = np.floor(w / w.sum() * round(total * 100)).astype(int)
    short = round(total * 100) - cents.sum()
    cents[np.argsort(-w)[:short]] += 1
    return cents / 100


def daily_weights(days, paid=True):
    dow = np.array([1.10, 1.05, 1.0, 1.0, .98, .90, .97])[days.dayofweek]
    w = dow * rng.normal(1, .07, len(days))
    if days[0].month == 11:                      # Thanksgiving week, Black Friday, Cyber Monday
        w *= np.where(days.day >= 20, 1.25, 1.0)
        w *= pd.Series(days.day).map({26: .8, 27: 2.1, 28: 1.5, 29: 1.4, 30: 2.2}).fillna(1).to_numpy()
    return w


# ---------------------------------------------------------------- media spend
months = list(HIST_SPEND) + ["2026-11"]
spend_rows = []
for m in months:
    days = pd.date_range(m + "-01", periods=pd.Period(m).days_in_month)
    for cid, (channel, name, cpc, ctr) in CAMPAIGNS.items():
        total = NOV[cid][0] if m == "2026-11" else HIST_SPEND[m][cid]
        if not total:
            continue
        run = days[days.day >= 19] if (cid == "SOC-HOLIDAY" and m == "2026-10") else days
        for d, s in zip(run, split_exact(total, daily_weights(run))):
            clicks = max(1, rng.poisson(s / cpc))
            spend_rows.append((d, channel, cid, name, s, int(clicks / (ctr * rng.normal(1, .06))), clicks))
spend = pd.DataFrame(spend_rows, columns="date channel campaign_id campaign_name spend impressions clicks".split())

# Billing file: what finance paid. Independent of the platform export, so it stays clean.
inv = spend.assign(invoice_month=spend.date.dt.strftime("%Y-%m")).groupby(["invoice_month", "channel"]).spend.sum()
inv = inv.round(2).rename("amount_billed").reset_index()
inv.insert(0, "invoice_id", [f"INV-{m.replace('-', '')}-{'S' if c == 'paid_search' else 'M'}"
                             for m, c in zip(inv.invoice_month, inv.channel)])

# ---------------------------------------------------------------- orders
orders, pool, next_customer = [], {}, 20000      # pool: customer -> (first source, state)
legacy = {f"C{i:06d}": rng.choice(pop.state, p=state_p) for i in range(1, 9001)}  # customers from before June


def order_values(n, source, revenue=None, margin=None):
    code, share = COUPONS[source]
    used = rng.random(n) < share
    price = rng.choice(KIT_PRICES, n, p=KIT_MIX) + 0.0
    disc = np.where(used, .15 if "15" in code else .10, 0)
    net = price * (1 - disc) * rng.normal(1, .02, n)
    if revenue is None:
        revenue = n * NOV[source][1] / NOV[source][3] * rng.normal(1.0, .015)
    net = split_exact(revenue, net)
    rate = NOV[source][2] / NOV[source][1]
    gm = split_exact(margin if margin else revenue * rate, net * (1 - .9 * disc) * rng.normal(1, .05, n))
    return net, gm, np.where(used, code, "")


for m in months:
    days = pd.date_range(m + "-01", periods=pd.Period(m).days_in_month)
    known = list(pool)
    kw = np.array([REPEAT_WEIGHT[pool[c][0]] for c in known]) if known else np.array([])
    used_this_month = set()
    for src, (sp, rev, gm, n, n_new) in NOV.items():
        nov = m == "2026-11"
        if src == "SOC-HOLIDAY" and m not in ("2026-10", "2026-11"):
            continue
        if not nov:
            vol = HIST_VOLUME[m] * rng.normal(1, .02)
            if src in CAMPAIGNS:                  # history is a little more efficient than November
                vol = (HIST_SPEND[m][src] / sp) ** .72 * rng.normal(1, .02)
            n, n_new = round(n * vol), round(n_new * vol)
        run = days[days.day >= 19] if (src == "SOC-HOLIDAY" and m == "2026-10") else days
        net, gmv, coupon = order_values(n, src, rev if nov else None, gm if nov else None)
        dates = rng.choice(run, n, p=(lambda w: w / w.sum())(daily_weights(run)))
        is_new = np.zeros(n, int); is_new[rng.choice(n, n_new, replace=False)] = 1
        for i in range(n):
            if is_new[i]:
                next_customer += 1
                cust = f"C{next_customer:06d}"
                pool[cust] = (src, rng.choice(pop.state, p=state_p))
                state = pool[cust][1]
            else:
                # share of repeat buyers whose first order is inside the file grows with time
                share_known = min(.26, .055 * months.index(m))
                while True:
                    if known and rng.random() < share_known:
                        cust = known[rng.choice(len(known), p=kw / kw.sum())]
                        state = pool[cust][1]
                    else:
                        cust = f"C{rng.integers(1, 9001):06d}"
                        state = legacy[cust]
                    if cust not in used_this_month:
                        break
            used_this_month.add(cust)
            secs = int(np.clip(rng.normal(14.5, 4.2), 0, 23.9) * 3600)
            orders.append([cust, pd.Timestamp(dates[i]) + pd.Timedelta(seconds=secs), net[i], gmv[i], coupon[i],
                           CAMPAIGNS[src][0] if src in CAMPAIGNS else src, src if src in CAMPAIGNS else "",
                           is_new[i], state, "completed", 0.0])

cols = ("customer_id order_ts net_revenue gross_margin coupon source_last_click campaign_last_click "
        "new_customer ship_state order_status refund_amount").split()
o = pd.DataFrame(orders, columns=cols)

# ---- planted problems. Valid revenue is unchanged by every one of them once cleaned.
# 1. Partial refunds: gross the order up, then record the refund, so net of refund is the target.
part = rng.choice(o.index, int(len(o) * .018), replace=False)
rate = o.loc[part, "gross_margin"] / o.loc[part, "net_revenue"]
ref = (o.loc[part, "net_revenue"] * rng.uniform(.15, .5, len(part))).round(2)
o.loc[part, "refund_amount"] = ref
o.loc[part, "net_revenue"] = (o.loc[part, "net_revenue"] + ref).round(2)
o["margin_reversed"] = 0.0
o.loc[part, "margin_reversed"] = (ref * rate).round(2)
o.loc[part, "gross_margin"] = (o.loc[part, "gross_margin"] + o.loc[part, "margin_reversed"]).round(2)
o.loc[part, "order_status"] = "partially_refunded"


def extra(frac, status):
    """Additional orders that must NOT count (cancelled, fully refunded, internal tests)."""
    e = o[o.order_status == "completed"].sample(int(len(o) * frac), random_state=int(rng.integers(1e9))).copy()
    e["customer_id"] = [f"C{900000 + int(x):06d}" for x in rng.choice(90000, len(e), replace=False)]
    e["order_ts"] += pd.to_timedelta(rng.integers(-300, 300, len(e)), unit="min")
    e["order_ts"] = e.order_ts.where(e.order_ts.dt.strftime("%Y-%m").isin(months), e.order_ts - pd.Timedelta(hours=6))
    e["order_ts"] = e.order_ts.clip(lower=pd.Timestamp("2026-06-01 00:05"))
    e["net_revenue"] = (e.net_revenue * rng.uniform(.8, 1.3, len(e))).round(2)
    e["gross_margin"] = (e.net_revenue * .45).round(2)
    e["order_status"] = status
    if status == "refunded":
        e["refund_amount"], e["margin_reversed"] = e.net_revenue, e.gross_margin
    if status == "test":
        e["customer_id"], e["coupon"], e["order_status"] = "TEST-QA", "QA-TEST", "completed"
    return e


o = pd.concat([o, extra(.022, "cancelled"), extra(.026, "refunded"), extra(.0025, "test")])
o = o.sort_values(["order_ts", "customer_id"]).reset_index(drop=True)
o.insert(0, "order_id", [f"CH-{100001 + i}" for i in range(len(o))])
# 2. new_customer wrongly set to 1 for some customers who already ordered in the file
later = o[(o.duplicated("customer_id")) & (o.new_customer == 0) & (o.order_status == "completed")
          & (o.customer_id != "TEST-QA")].index
later = [i for i in later if ((o.customer_id == o.customer_id[i]) & (o.index < i)
                              & o.order_status.isin(["completed", "partially_refunded"])).any()]
o.loc[rng.choice(later, 75, replace=False), "new_customer"] = 1
# 3. inconsistent channel labels and coupon casing
labels = {"paid_search": ["paid_search", "Paid Search", "google / cpc", "PAID_SEARCH"],
          "paid_social": ["paid_social", "Paid Social", "facebook / paid", "paid-social"],
          "organic_search": ["organic_search", "Organic Search"], "email": ["email", "Email"],
          "direct": ["direct", "(direct)"]}
clean_channel = o.source_last_click.copy()
o["source_last_click"] = [rng.choice(labels[c], p=[.82] + [.18 / (len(labels[c]) - 1)] * (len(labels[c]) - 1))
                          for c in o.source_last_click]
low = rng.random(len(o)) < .04
o.loc[low, "coupon"] = o.loc[low, "coupon"].str.lower() + " "
o["coupon"] = o.coupon.where(o.coupon.str.strip() != "", "")

# ---------------------------------------------------------------- touchpoints (November orders, 30-day look-back)
P_CID = list(CAMPAIGNS)
UPPER = {  # which earlier touches tend to precede each last click: (options, weights, mean count)
    "SRCH-BRAND": (["SOC-PROSPECT", "SOC-HOLIDAY", "SRCH-NONBRAND", "organic_search", "email"], [.30, .24, .14, .20, .12], 1.1),
    "SRCH-NONBRAND": (["SOC-PROSPECT", "SOC-HOLIDAY", "organic_search", "SRCH-NONBRAND"], [.25, .15, .35, .25], .5),
    "SRCH-SHOPPING": (["SRCH-NONBRAND", "SOC-HOLIDAY", "organic_search"], [.40, .20, .40], .5),
    "SOC-PROSPECT": (["SOC-PROSPECT", "SOC-HOLIDAY", "organic_search"], [.60, .20, .20], .3),
    "SOC-RETARGET": (["SRCH-NONBRAND", "SOC-PROSPECT", "SOC-HOLIDAY", "organic_search", "email", "SRCH-SHOPPING"], [.24, .22, .10, .20, .14, .10], 1.5),
    "SOC-HOLIDAY": (["SOC-PROSPECT", "SOC-HOLIDAY", "organic_search"], [.35, .45, .20], .3),
    "organic_search": (["SOC-PROSPECT", "SOC-HOLIDAY", "SRCH-NONBRAND", "organic_search"], [.22, .18, .20, .40], .5),
    "email": (["email", "SRCH-BRAND", "SOC-RETARGET", "organic_search"], [.60, .12, .13, .15], .8),
    "direct": (["organic_search", "SRCH-BRAND", "SOC-PROSPECT", "SOC-HOLIDAY", "email"], [.35, .20, .15, .10, .20], .7),
}
touch = []
valid = o[(o.customer_id != "TEST-QA")].sort_values("order_ts").copy()
valid["src"] = np.where(valid.campaign_last_click != "", valid.campaign_last_click, clean_channel[valid.index])
valid["prev"] = valid.groupby("customer_id").order_ts.shift()
for r in valid[valid.order_ts >= "2026-11-01"].itertuples():
    if rng.random() < .04:                       # consent opt-outs and blocked cookies: no journey tracked
        continue
    start = r.order_ts - pd.Timedelta(days=30)
    if pd.notna(r.prev):
        start = max(start, r.prev + pd.Timedelta(minutes=5))
    span = (r.order_ts - start).total_seconds()
    last_gap = min(rng.exponential(.45) * 86400 + 120, span * .4)
    if r.src in CAMPAIGNS and rng.random() < .10:  # some paid clicks convert after more than a week
        last_gap = min(rng.uniform(7.2, 20) * 86400, span * .8)
    def add(src, gap, kind="click"):
        touch.append((r.customer_id, r.order_ts - pd.Timedelta(seconds=int(gap)),
                      CAMPAIGNS[src][0] if src in CAMPAIGNS else src, src if src in CAMPAIGNS else "", kind))
    add(r.src, last_gap)
    opts, w, mean = UPPER[r.src]
    for _ in range(min(rng.poisson(mean), 4)):
        add(rng.choice(opts, p=np.array(w) / sum(w)), rng.uniform(last_gap + 60, span * .98))
    if rng.random() < (.30 if r.src in ("email", "direct", "organic_search", "SRCH-BRAND") else .16):
        add(rng.choice(["SOC-RETARGET", "SOC-HOLIDAY", "SOC-PROSPECT"], p=[.55, .25, .20]),
            rng.uniform(60, min(86000, span * .9)), "view")
t = pd.DataFrame(touch, columns="customer_id timestamp channel campaign_id touch_type".split())
t["timestamp"] = t.timestamp.dt.floor("s")
t = t.sort_values(["customer_id", "timestamp"]).reset_index(drop=True)

# 4. duplicate order rows (checkout webhook retries): exact copies
dup = o[o.order_status == "completed"].sample(frac=.011, random_state=SEED)
o = pd.concat([o, dup]).sort_values(["order_id"], kind="stable").reset_index(drop=True)
o.insert(2, "order_date", o.order_ts.dt.strftime("%Y-%m-%d"))
o.insert(3, "order_time", o.order_ts.dt.strftime("%H:%M:%S"))
o = o.drop(columns="order_ts")
# 5. platform export: one day uploaded twice (Nov 17, Prospecting), one row in cents (Sep 9, Non-Brand)
d = spend[(spend.date == "2026-11-17") & (spend.campaign_id == "SOC-PROSPECT")]
c = (spend.date == "2026-09-09") & (spend.campaign_id == "SRCH-NONBRAND")
spend.loc[c, "spend"] = (spend.loc[c, "spend"] * 100).round(0)
spend = pd.concat([spend, d]).sort_values(["date", "campaign_id"], kind="stable")
spend["date"] = spend.date.dt.strftime("%Y-%m-%d")

spend.to_csv(RAW / "campaign_spend.csv", index=False)
inv.to_csv(RAW / "media_invoices.csv", index=False)
o.to_csv(RAW / "orders.csv", index=False)
t.to_csv(RAW / "touchpoints.csv", index=False)
print(f"spend {len(spend)} | invoices {len(inv)} | orders {len(o)} | touchpoints {len(t)}")
