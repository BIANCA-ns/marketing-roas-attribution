"""Inline the figures into one self-contained HTML dashboard (no external requests)."""
import json
from cleaning import ROOT
from dashboard_figures import BREAK_EVEN, CAMPAIGNS, ICONS, MONTHS, figures

f = figures()
monthly = f["monthly"].assign(month=lambda d: d.month.map(MONTHS)).round(2)
data = {"months": list(MONTHS.values()), "campaigns": CAMPAIGNS, "icons": ICONS, "monthly": monthly.to_dict("records"),
        "payback": f["payback"], "rules": f["rules"].to_dict("records"), "shift": f["shift"].to_dict("records"), "claims": f["claims"],
        "counted": round(float(monthly[monthly.month == "Nov 2026"].revenue.sum()), 2), "states": f["states"],
        "cut": f["cut_below"], "scale": f["scale_above"], "even": BREAK_EVEN}
html = (ROOT / "scripts/dashboard_template.html").read_text().replace("/*DATA*/", json.dumps(data, separators=(",", ":"), default=float))
(ROOT.parent / "web/index.html").write_text(html)
print("../web/index.html", len(html) // 1024, "KB")
