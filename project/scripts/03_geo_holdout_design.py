"""Design a state-level holdout: matched pairs, random assignment, and the smallest effect it can detect.

Noise is measured with placebo tests: on past weeks, when no ads were switched off, assign states at
random within pairs many times and see how large an "effect" appears by chance.
"""
import json
import numpy as np
import pandas as pd
from cleaning import ROOT, OUT, load_orders, load_spend

rng = np.random.default_rng(511)
EXCLUDE = ["AK", "HI", "DC"]           # different shipping terms (AK, HI); DC shares its media market with MD and VA
MARGIN, SIMS = 0.45, 2000

pop = pd.read_csv(ROOT / "data/external/census_state_population_2024.csv").set_index("state")
o = load_orders()
hist = o[o.order_date < "2026-11-01"]                 # non-holiday history only
rev = hist.groupby("ship_state").revenue.sum()
g = pop[~pop.index.isin(EXCLUDE)].copy()
g["revenue_jun_oct"] = rev.reindex(g.index).fillna(0).round(2)
g["revenue_per_100k"] = (g.revenue_jun_oct / g.population_2024 * 1e5).round(2)

# pair neighbours in revenue rank, then flip a coin inside each pair
g = g.sort_values("revenue_jun_oct", ascending=False)
g["pair"] = np.arange(len(g)) // 2 + 1
coin = rng.integers(0, 2, g.pair.max())
g["group"] = ["Holdout (ads off)" if (i % 2) == coin[p - 1] else "Control (ads on)" for i, p in enumerate(g.pair)]
g.reset_index().to_csv(OUT / "geo_test_assignment.csv", index=False)

daily = (o[o.ship_state.isin(g.index)].pivot_table(index="order_date", columns="ship_state", values="revenue", aggfunc="sum")
         .reindex(columns=g.index).fillna(0))
daily.index = pd.to_datetime(daily.index)
daily = daily[daily.index < "2026-11-01"]
X = daily.to_numpy()
first = np.arange(0, X.shape[1], 2)
share_paid = {}
sp = load_spend(); sp = sp[(sp.date >= "2026-09-01") & (sp.date < "2026-11-01")]
att = o[(o.order_date >= "2026-09-01") & (o.order_date < "2026-11-01")]
rows = []
for weeks in (4, 6, 8):
    d = weeks * 7
    starts = range(d, X.shape[0] - d + 1, 7)
    fx = []
    for s in starts:
        pre, post = X[s - d:s].sum(0), X[s:s + d].sum(0)
        flip = rng.integers(0, 2, (SIMS // len(starts) + 1, len(first)))
        held = np.concatenate([first + flip, first + 1 - flip], axis=1)   # columns: holdout idx, control idx
        h, c = held[:, :len(first)], held[:, len(first):]
        expected = post[c].sum(1) * pre[h].sum(1) / pre[c].sum(1)
        fx.append(post[h].sum(1) - expected)
    sd = np.concatenate(fx).std()
    mde = 2.8 * sd                                     # 80% power, 5% two-sided: 1.96 + 0.84
    for ch in ("paid_search", "paid_social"):
        scale = d / 61 / 2                             # test length, half the country
        spend, attributed = sp[sp.channel == ch].spend.sum() * scale, att[att.channel == ch].revenue.sum() * scale
        rows.append({"weeks": weeks, "channel": "Search" if ch == "paid_search" else "Social", "placebo_sd": round(sd),
                     "min_detectable_revenue": round(mde), "holdout_attributed_revenue": round(attributed),
                     "holdout_spend": round(spend), "min_detectable_incrementality": round(mde / attributed, 3),
                     "min_detectable_iroas": round(mde / spend, 2), "break_even_iroas": round(1 / MARGIN, 2)})
power = pd.DataFrame(rows)
power.to_csv(OUT / "geo_test_power.csv", index=False)
if __name__ == "__main__":
    print(g.head(6)); print(g.groupby("group")[["population_2024", "revenue_jun_oct"]].sum()); print(power.to_string())
