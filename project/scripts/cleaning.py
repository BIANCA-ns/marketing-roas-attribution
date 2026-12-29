"""Cleaning rules in pandas. The Excel workbook applies the same rules with formulas,
written separately, so the two results can be compared (see 05_validate.py)."""
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data/raw", ROOT / "data/processed"
OUT.mkdir(parents=True, exist_ok=True)
START, END = "2026-11-01", "2026-11-30"
CHANNEL_MAP = {
    "google / cpc": "paid_search", "paid search": "paid_search", "paid_search": "paid_search",
    "facebook / paid": "paid_social", "paid social": "paid_social", "paid-social": "paid_social",
    "paid_social": "paid_social", "organic search": "organic_search", "organic_search": "organic_search",
    "email": "email", "direct": "direct", "(direct)": "direct"}
CHANNEL_LABEL = {"paid_search": "Search", "paid_social": "Social", "organic_search": "Organic search",
                 "email": "Email", "direct": "Direct", "none": "No click in window"}


def load_orders(valid_only=True):
    o = pd.read_csv(RAW / "orders.csv", keep_default_na=False)
    o["order_ts"] = pd.to_datetime(o.order_date + " " + o.order_time)
    o["channel"] = o.source_last_click.str.strip().str.lower().map(CHANNEL_MAP)
    assert o.channel.notna().all(), "unmapped channel label"
    o["coupon"] = o.coupon.str.strip().str.upper()
    reason = pd.Series("valid", index=o.index)
    reason[o.order_status == "refunded"] = "fully refunded"
    reason[o.order_status == "cancelled"] = "cancelled"
    reason[o.coupon == "QA-TEST"] = "test order"
    reason[o.duplicated("order_id")] = "duplicate row"
    o["status_check"] = reason
    ok = o.status_check == "valid"
    o["revenue"] = (o.net_revenue - o.refund_amount).where(ok, 0).round(2)
    o["margin"] = (o.gross_margin - o.margin_reversed).where(ok, 0).round(2)
    # a customer is new only if flagged new AND this is their first valid order in the file
    first = ok & ~o[ok].duplicated("customer_id").reindex(o.index, fill_value=True)
    o["is_new"] = ((o.new_customer == 1) & first).astype(int)
    return o[ok].copy() if valid_only else o


def load_spend():
    s = pd.read_csv(RAW / "campaign_spend.csv").drop_duplicates()
    cents = s.spend / s.clicks > 20          # normal cost per click is $0.80-$2.60
    s.loc[cents, "spend"] = s.spend[cents] / 100
    s["spend"] = s.spend.round(2)
    return s


def in_period(d):
    return d.between(START, END)
