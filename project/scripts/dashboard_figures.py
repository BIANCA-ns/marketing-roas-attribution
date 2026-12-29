"""Figures, colors and icons shared by the Tableau workbook and the browser dashboard."""
import numpy as np
import pandas as pd
from cleaning import OUT, load_orders, load_spend, CHANNEL_LABEL

BG, CARD, TRACK, LIME, GREY, WHITE, SOFT, VIOLET = "#180c30", "#271745", "#3a2862", "#c8f531", "#9488b3", "#ffffff", "#cdc2e8", "#a98bff"
CAMPAIGNS = ["Brand Search", "Retargeting", "Shopping Ads", "Non-Brand Search", "Holiday Gift Video", "Prospecting"]
MONTHS = {"2026-06": "Jun 2026", "2026-07": "Jul 2026", "2026-08": "Aug 2026", "2026-09": "Sep 2026", "2026-10": "Oct 2026", "2026-11": "Nov 2026"}
RULES = {"last_click_30d": "Last click, 30 days", "last_click_7d": "Last click, 7 days",
         "linear_30d": "Linear, 30 days", "first_click_30d": "First click, 30 days"}
BREAK_EVEN = 1 / .45
ICONS = {  # 24 x 24 line icons
    "Brand Search": '<circle cx="10.5" cy="10.5" r="7"/><path d="M16 16l5 5M10.5 7.3l1 2.1 2.3.3-1.7 1.6.4 2.3-2-1.1-2 1.1.4-2.3-1.7-1.6 2.3-.3z"/>',
    "Non-Brand Search": '<circle cx="10.5" cy="10.5" r="7"/><path d="M16 16l5 5"/>',
    "Shopping Ads": '<path d="M5 8h14l1 13H4zM8.5 10V7a3.5 3.5 0 017 0v3"/>',
    "Retargeting": '<path d="M20 12a8 8 0 11-2.5-5.8M20 3v4.5h-4.5"/>',
    "Holiday Gift Video": '<path d="M4 11h16v10H4zM3 7h18v4H3zM12 7v14M12 7C9 7 7 6 7 4.500S10 2 12 7c2-5 5-4 5-2.500S15 7 12 7"/>',
    "Prospecting": '<path d="M4 10v4h3l8 5V5l-8 5zM18.500 9a4 4 0 010 6M8 14.500l1.500 5.500"/>',
    "Return": '<circle cx="12" cy="12" r="9"/><path d="M15 8.500c-1-1-5.500-1.500-5.500 1s5.500 1.500 5.500 4.200-4.700 2.300-6 .8M12 6v12"/>',
    "Credit": '<path d="M12 21v-7M12 14C12 9 5 10 5 4M12 14c0-5 7-4 7-10M2.500 6.500L5 4l2.500 2.500M16.500 6.500L19 4l2.500 2.500"/>',
    "Test": '<path d="M9 3h6M10 3v6L4.500 19a1.500 1.500 0 001.400 2h12.200a1.500 1.500 0 001.400-2L14 9V3M7.500 15h9"/>'}
# one square per state, placed roughly where the state is (48 states in the test)
GRID = """. . . . . . . . . . ME
. . . . . . . . . VT NH
WA ID MT ND MN IL WI MI NY RI MA
OR NV WY SD IA IN OH PA NJ CT .
CA UT CO NE MO KY WV VA MD DE .
. AZ NM KS AR TN NC SC . . .
. . . OK LA MS AL GA . . .
. . . TX . . . . FL . ."""


def icon(name, x, y, size, color, stroke=1.7):
    return (f'<g transform="translate({x - size / 2},{y - size / 2}) scale({size / 24})" fill="none" stroke="{color}" stroke-width="{stroke}" '
            f'stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</g>')


def daily_table():
    """One row per campaign and day: spend plus the results credited to it by last click."""
    o, s = load_orders(), load_spend()
    paid = o[o.campaign_last_click != ""]
    key = ["date", "campaign_id"]
    res = (paid.rename(columns={"order_date": "date", "campaign_last_click": "campaign_id"})
           .groupby(key).agg(attributed_revenue=("revenue", "sum"), gross_margin=("margin", "sum"),
                             orders=("order_id", "size"), new_customer_orders=("is_new", "sum")).reset_index())
    names = s.drop_duplicates("campaign_id")[["campaign_id", "campaign_name", "channel"]]
    d = s[["date", "campaign_id", "spend", "impressions", "clicks"]].merge(res, on=key, how="outer").fillna(0).merge(names, on="campaign_id")
    d["channel"], d["month"] = d.channel.map(CHANNEL_LABEL), d.date.str[:7]
    money, counts = ["spend", "attributed_revenue", "gross_margin"], ["impressions", "clicks", "orders", "new_customer_orders"]
    d[money], d[counts] = d[money].round(2), d[counts].astype(int)
    return d[["date", "month", "channel", "campaign_id", "campaign_name", "spend", "impressions", "clicks", "attributed_revenue",
              "gross_margin", "orders", "new_customer_orders"]].sort_values(key)


def figures():
    """Everything the three pages show, taken from the processed tables."""
    d = daily_table(); d.to_csv(OUT / "campaign_daily.csv", index=False)
    a = pd.read_csv(OUT / "attribution_models.csv"); a = a[a.spend > 0]
    a = a.melt(["channel", "campaign", "spend"], list(RULES), "credit_rule", "credited_revenue")
    a["credit_rule"], a["credited_revenue"] = a.credit_rule.map(RULES), a.credited_revenue.round(2)
    a.to_csv(OUT / "attribution_long.csv", index=False)

    m = d.groupby(["month", "campaign_name", "channel"])[["spend", "attributed_revenue", "gross_margin", "orders", "new_customer_orders"]].sum().round(2).reset_index()
    m.columns = ["month", "campaign", "channel", "spend", "revenue", "margin", "orders", "new"]
    full = pd.MultiIndex.from_product([MONTHS, CAMPAIGNS], names=["month", "campaign"])
    channel = m.drop_duplicates("campaign").set_index("campaign").channel
    m = m.drop(columns="channel").set_index(["month", "campaign"]).reindex(full).fillna(0).reset_index()
    m["channel"] = m.campaign.map(channel)

    r = a.groupby(["credit_rule", "channel"])[["spend", "credited_revenue"]].sum().reset_index()
    p = a.pivot(index=["campaign", "channel"], columns="credit_rule", values="credited_revenue")
    shift = (p["First click, 30 days"] - p["Last click, 30 days"]).round(2).rename("move").reset_index().sort_values("move", ascending=False)
    claims = pd.read_csv(OUT / "platform_style_claims.csv").set_index("channel").claimed_revenue.to_dict()

    # customers first acquired June to August, followed for 90 days
    o, s = load_orders(), load_spend(); o["day"] = pd.to_datetime(o.order_date)
    pay = []
    for ch in ("paid_search", "paid_social"):
        c = o[(o.is_new == 1) & (o.channel == ch) & (o.order_date <= "2026-08-31")]
        x = c[["customer_id", "day"]].merge(o[["customer_id", "day", "margin"]], on="customer_id", suffixes=("", "_2"))
        gap = (x.day_2 - x.day).dt.days
        pay.append({"channel": CHANNEL_LABEL[ch], "customers": len(c), "margin": round(c.margin.sum() + x.margin[(gap > 0) & (gap <= 90)].sum(), 2),
                    "spend": round(s[(s.channel == ch) & (s.date <= "2026-08-31")].spend.sum(), 2)})
    geo = pd.read_csv(OUT / "geo_test_assignment.csv")
    off = set(geo[geo.group.str.startswith("Holdout")].state)
    states = [{"state": st, "col": x, "row": y, "off": st in off} for y, row in enumerate(GRID.split("\n")) for x, st in enumerate(row.split()) if st != "."]
    assert {x["state"] for x in states} == set(geo.state)
    w = pd.read_csv(OUT / "geo_test_power.csv"); w = w[(w.weeks == 8) & (w.channel == "Social")].iloc[0]
    error = 1.96 * w.placebo_sd / w.holdout_spend
    return dict(monthly=m, rules=r, shift=shift, claims=claims, payback=pay, states=states,
                cut_below=float(np.round(BREAK_EVEN - error, 2)), scale_above=float(np.round(BREAK_EVEN + error, 2)))


if __name__ == "__main__":
    for k, v in figures().items(): print(f"--- {k}\n{v}")
