"""Build the Excel analysis workbook. Cleaning and metrics are live formulas over the raw rows.
Only the blocks marked 'from Python' are pasted values.

openpyxl writes formulas without results: open the file in Excel (it recalculates on load) or
run it through LibreOffice before reading values with pandas.
"""
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L
from cleaning import RAW, OUT, ROOT, CHANNEL_MAP

NAVY, GRID = "1F2A44", Side(style="thin", color="D9DDE5")
F = lambda **k: Font(name="Arial", size=k.pop("size", 10), **k)
HEAD, SUB, YEL = (PatternFill("solid", fgColor=c) for c in (NAVY, "EEF1F6", "FFF7CC"))
USD, USD2, X2, PCT, INT = '$#,##0;($#,##0);"-"', '$#,##0.00;($#,##0.00);"-"', '0.00"x"', '0.0%', '#,##0;(#,##0);"-"'
BLUE, GREEN = "0000FF", "008000"
LEFT = {"Treatment", "What it holds", "Rule", "Channel", "campaign_id", "Why this value", "Unit", "Definition", "Clean channel"}
wb = Workbook()


def sheet(name, title, note, widths):
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    ws["A1"], ws["A2"] = title, note
    ws["A1"].font, ws["A2"].font = F(size=14, bold=True, color=NAVY), F(italic=True, color="5B6475")
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[L(i)].width = w
    return ws


def header(ws, row, names, col=1):
    for i, n in enumerate(names):
        c = ws.cell(row, col + i, n)
        c.font, c.fill = F(bold=True, color="FFFFFF"), HEAD
        c.alignment = Alignment(wrap_text=True, vertical="center", horizontal="left" if i == 0 or n in LEFT else "center" if n == "Status" else "right")
    ws.row_dimensions[row].height = 42


def put(ws, ref, v, fmt=None, bold=False, color="000000", fill=None, wrap=False):
    c = ws[ref]
    c.value, c.font = v, F(bold=bold, color=color)
    c.border = Border(bottom=GRID)
    if fmt: c.number_format = fmt
    if fill: c.fill = fill
    if wrap: c.alignment = Alignment(wrap_text=True, vertical="top")
    return c


# ------------------------------------------------------------------ inputs
ws = sheet("Inputs", "Inputs and definitions", "Blue text = typed input. Change a yellow cell and every sheet recalculates.", [34, 18, 80])
header(ws, 4, ["Input", "Value", "Why this value"])
inputs = [("Period start", pd.Timestamp("2026-11-01"), "mm/dd/yyyy", "Last full month in the request"),
          ("Period end", pd.Timestamp("2026-11-30"), "mm/dd/yyyy", "Includes Thanksgiving, Black Friday (Nov 27) and Cyber Monday (Nov 30)"),
          ("Spend unit check: maximum cost per click", 20, USD, "Normal cost per click is $0.80-$2.60. A row above $20 was exported in cents, so it is divided by 100"),
          ("Repeat-purchase window (days)", 90, INT, "Assumption: 90 days"),
          ("Last first-order date for repeat cohort", pd.Timestamp("2026-08-31"), "mm/dd/yyyy", "Gives every customer a full 90 days before Nov 30")]
for r, (a, v, f, why) in enumerate(inputs, 5):
    put(ws, f"A{r}", a); put(ws, f"B{r}", v, f, color=BLUE, fill=YEL); put(ws, f"C{r}", why, wrap=True)
START, END, MAXCPC, WINDOW, COHORT = (f"Inputs!$B${r}" for r in range(5, 10))
header(ws, 12, ["Metric", "Unit", "Definition"])
for r, row in enumerate([
    ("Valid order", "order", "One row per order_id, not cancelled, not fully refunded, not an internal test (coupon QA-TEST)"),
    ("Revenue", "USD", "net_revenue minus refund_amount, valid orders only. Already net of coupons; excludes sales tax and shipping"),
    ("Attributed revenue", "USD", "Revenue of valid orders whose last click within 30 days was a paid ad (source_last_click)"),
    ("ROAS", "x", "Attributed revenue / media spend. A revenue ratio, not profit"),
    ("Gross margin", "USD", "gross_margin minus margin_reversed. Assumes refunded kits go back to stock"),
    ("Margin after media", "USD", "Attributed gross margin - media spend. Before shipping, payment fees, salaries and overhead"),
    ("Break-even ROAS", "x", "Attributed revenue / attributed gross margin. At a 45% margin, 1 / 0.45 = 2.22x"),
    ("CPA", "USD", "Media spend / valid attributed orders"),
    ("New-customer CPA", "USD", "Media spend / valid attributed orders that are the customer's first. All spend is charged to new customers"),
    ("Break-even incrementality", "%", "Media spend / attributed gross margin: share of credited sales the ads must have caused to cover media"),
    ("90-day repeat rate", "%", "New customers with at least one more valid order, from any source, within 90 days / new customers")], 13):
    for c, v in zip("ABC", row): put(ws, f"{c}{r}", v, wrap=c == "C")
header(ws, 26, ["Raw channel label", "Clean channel"])
for r, (k, v) in enumerate(CHANNEL_MAP.items(), 27):
    put(ws, f"A{r}", k, color=BLUE); put(ws, f"B{r}", v, color=BLUE)
MAP_K, MAP_V = f"Inputs!$A$27:$A${26 + len(CHANNEL_MAP)}", f"Inputs!$B$27:$B${26 + len(CHANNEL_MAP)}"

# ------------------------------------------------------------------ raw data + helper columns
o = pd.read_csv(RAW / "orders.csv", keep_default_na=False)
o["order_date"] = pd.to_datetime(o.order_date)
wo = wb.create_sheet("Orders")
raw_cols = list(o.columns)      # A..N
helpers = ["channel", "check", "valid", "revenue", "margin", "in_period", "valid_customer", "is_new", "credit",
           "repeat_orders_90d", "repeat_margin_90d"]      # O..Y
H = dict(zip(raw_cols + helpers, [L(i) for i in range(1, 30)]))
N = len(o) + 1
R = {k: f"Orders!${c}$2:${c}${N}" for k, c in H.items()}
wo.append(raw_cols + helpers)
for i, row in enumerate(o.itertuples(index=False), 2):
    c = {k: f"{v}{i}" for k, v in H.items()}
    wo.append(list(row) + [
        f"=INDEX({MAP_V},MATCH(TRIM({c['source_last_click']}),{MAP_K},0))",
        f'=IF(A{i}=A{i-1},"duplicate row",IF(UPPER(TRIM({c["coupon"]}))="QA-TEST","test order",IF({c["order_status"]}="cancelled","cancelled",IF({c["order_status"]}="refunded","fully refunded","valid"))))',
        f'=IF({c["check"]}="valid",1,0)',
        f"=IF({c['valid']}=1,{c['net_revenue']}-{c['refund_amount']},0)",
        f"=IF({c['valid']}=1,{c['gross_margin']}-{c['margin_reversed']},0)",
        f"=IF(AND({c['order_date']}>={START},{c['order_date']}<={END}),1,0)",
        f'=IF({c["valid"]}=1,{c["customer_id"]},"")',
        f"=IF(AND({c['valid']}=1,{c['new_customer']}=1),IF(MATCH({c['customer_id']},{R['valid_customer'][7:]},0)=ROW()-1,1,0),0)",
        f'=IF({c["campaign_last_click"]}<>"",{c["campaign_last_click"]},{c["channel"]})',
        f'=IF(AND({c["is_new"]}=1,{c["order_date"]}<={COHORT}),COUNTIFS({R["valid_customer"][7:]},{c["customer_id"]},{R["order_date"][7:]},">"&{c["order_date"]},{R["order_date"][7:]},"<="&{c["order_date"]}+{WINDOW}),0)',
        f'=IF({c["repeat_orders_90d"]}>0,SUMIFS({R["margin"][7:]},{R["valid_customer"][7:]},{c["customer_id"]},{R["order_date"][7:]},">"&{c["order_date"]},{R["order_date"][7:]},"<="&{c["order_date"]}+{WINDOW}),0)'])
s = pd.read_csv(RAW / "campaign_spend.csv"); s["date"] = pd.to_datetime(s.date)
wsp = wb.create_sheet("Spend")
sh = ["duplicate_upload", "in_cents", "clean_spend", "in_period", "month"]
wsp.append(list(s.columns) + sh)
SC = dict(zip(list(s.columns) + sh, "ABCDEFGHIJKL"))
M = len(s) + 1
S = {k: f"Spend!${c}$2:${c}${M}" for k, c in SC.items()}
for i, row in enumerate(s.itertuples(index=False), 2):
    wsp.append(list(row) + [f"=IF(AND(A{i}=A{i-1},C{i}=C{i-1},E{i}=E{i-1}),1,0)", f"=IF(E{i}/G{i}>{MAXCPC},1,0)",
                            f"=IF(H{i}=1,0,IF(I{i}=1,ROUND(E{i}/100,2),E{i}))", f"=IF(AND(A{i}>={START},A{i}<={END}),1,0)",
                            f'=TEXT(A{i},"yyyy-mm")'])
for w, nraw, datecol in ((wo, len(raw_cols), "C"), (wsp, len(s.columns), "A")):
    w.freeze_panes, w.auto_filter.ref = "B2", w.dimensions
    for c in w[1]:
        c.font, c.fill = F(bold=True, color="FFFFFF"), HEAD if c.column <= nraw else PatternFill("solid", fgColor="257DE0")
        w.column_dimensions[c.column_letter].width = max(12, len(str(c.value)) + 4)
    for c in w[datecol][1:]: c.number_format = "mm/dd/yyyy"

# ------------------------------------------------------------------ results by campaign and channel
wc = sheet("Campaigns", "Channel and campaign results", "Cedar Hollow Coffee Kits (fictional company, synthetic data). Last click, 30-day window. All cells are formulas.",
           [24, 17] + [12] * 11 + [15] + [12] * 4)
cols = ["Campaign", "campaign_id", "Media spend", "Attributed revenue", "ROAS", "Gross margin", "Margin rate", "Margin after media",
        "Orders", "CPA", "New-customer orders", "New share", "New-customer CPA", "Break-even incrementality", "Clicks", "Cost per click", "Conversion rate"]
header(wc, 4, cols)
camps = [("Brand Search", "SRCH-BRAND"), ("Non-Brand Search", "SRCH-NONBRAND"), ("Shopping Ads", "SRCH-SHOPPING"), ("Search total", None),
         ("Prospecting", "SOC-PROSPECT"), ("Retargeting", "SOC-RETARGET"), ("Holiday Gift Video", "SOC-HOLIDAY"), ("Social total", None),
         ("Paid media total", None)]


def osum(field, key): return f'=SUMIFS({R[field]},{R["credit"]},{key},{R["in_period"]},1)'


for r, (name, cid) in enumerate(camps, 5):
    b = cid is None
    put(wc, f"A{r}", name, bold=b); put(wc, f"B{r}", cid or "")
    if cid:
        base = {"C": f'=SUMIFS({S["clean_spend"]},{S["campaign_id"]},$B{r},{S["in_period"]},1)', "D": osum("revenue", f"$B{r}"),
                "F": osum("margin", f"$B{r}"), "I": osum("valid", f"$B{r}"), "K": osum("is_new", f"$B{r}"),
                "O": f'=SUMIFS({S["clicks"]},{S["campaign_id"]},$B{r},{S["in_period"]},1,{S["duplicate_upload"]},0)'}
    else:
        rows = {"Search total": "{c}5:{c}7", "Social total": "{c}9:{c}11"}.get(name)
        base = {c: (f"=SUM({rows.format(c=c)})" if rows else f"={c}8+{c}12") for c in "CDFIKO"}
    base |= {"E": f"=D{r}/C{r}", "G": f"=F{r}/D{r}", "H": f"=F{r}-C{r}", "J": f"=C{r}/I{r}", "L": f"=K{r}/I{r}", "M": f"=C{r}/K{r}",
             "N": f"=C{r}/F{r}", "P": f"=C{r}/O{r}", "Q": f"=I{r}/O{r}"}
    fm = dict(C=USD, D=USD, E=X2, F=USD, G=PCT, H=USD, I=INT, J=USD2, K=INT, L=PCT, M=USD2, N='0%', O=INT, P=USD2, Q=PCT)
    for c, f in base.items():
        put(wc, f"{c}{r}", f, fm[c], bold=b, fill=SUB if b else None, color=GREEN if (cid and c in "CDFIKO") else "000000")
    if b:
        wc[f"A{r}"].fill = wc[f"B{r}"].fill = SUB
wc.conditional_formatting.add("H5:H13", CellIsRule(operator="lessThan", formula=["0"], font=Font(color="C62828")))
wc.freeze_panes = "C5"
put(wc, "A15", "How to read it", bold=True)
for r, tx in enumerate(["A campaign covers its media on the first order only when ROAS is above its break-even (about 2.22x at a 45% margin).",
                        "Break-even incrementality above 100% means the campaign loses money on the first order even if ads caused every credited sale.",
                        "Search beats Social on observed ROAS, but 43% of Search revenue is Brand Search: people already looking for the company."], 16):
    wc[f"A{r}"], wc[f"A{r}"].font = tx, F()
put(wc, "S4", "Chart data", bold=True); put(wc, "T4", "ROAS", bold=True); put(wc, "U4", "Margin after media", bold=True)
for r, src in enumerate((5, 10, 7, 6, 11, 9), 5):
    put(wc, f"S{r}", f"=A{src}"); put(wc, f"T{r}", f"=E{src}", X2); put(wc, f"U{r}", f"=H{src}", USD)
wc.column_dimensions["S"].width = 20
for pos, title, c in (("A20", "ROAS by campaign (break-even is about 2.22x)", 20), ("H20", "Margin after media, first order", 21)):
    ch = BarChart(); ch.type, ch.style, ch.title, ch.legend = "bar", 10, title, None
    ch.add_data(Reference(wc, min_col=c, min_row=5, max_row=10)); ch.set_categories(Reference(wc, min_col=19, min_row=5, max_row=10))
    ch.series[0].graphicalProperties.solidFill = "257DE0"; ch.series[0].invertIfNegative = False
    ch.dataLabels = DataLabelList(); ch.dataLabels.showVal = True
    for a in ("showSerName", "showCatName", "showLegendKey", "showPercent"): setattr(ch.dataLabels, a, False)
    ch.title.overlay = False; ch.roundedCorners = False; ch.gapWidth = 60
    ch.x_axis.delete = ch.y_axis.delete = False; ch.x_axis.scaling.orientation = "maxMin"; ch.x_axis.tickLblPos = "low"
    if c == 21: ch.y_axis.scaling.min, ch.y_axis.scaling.max = -10000, 6000
    ch.y_axis.majorGridlines = None; ch.height, ch.width = 8.5, 17
    wc.add_chart(ch, pos)

# ------------------------------------------------------------------ customers
wn = sheet("Customers", "New customers and repeat purchase", "Top: November orders. Bottom: customers first acquired June-August, followed for 90 days.", [28] + [16] * 9)
header(wn, 4, ["November, by last click", "Orders", "New-customer orders", "Returning orders", "New revenue", "Returning revenue", "New share of revenue"])
chs = [("Search", "paid_search"), ("Social", "paid_social"), ("Organic search", "organic_search"), ("Email", "email"), ("Direct", "direct")]
for r, (n, k) in enumerate(chs, 5):
    put(wn, f"A{r}", n)
    for c, f, fmt in (("B", f'=SUMIFS({R["valid"]},{R["channel"]},"{k}",{R["in_period"]},1)', INT), ("C", f'=SUMIFS({R["is_new"]},{R["channel"]},"{k}",{R["in_period"]},1)', INT),
                      ("D", f"=B{r}-C{r}", INT), ("E", f'=SUMIFS({R["revenue"]},{R["channel"]},"{k}",{R["in_period"]},1,{R["is_new"]},1)', USD),
                      ("F", f'=SUMIFS({R["revenue"]},{R["channel"]},"{k}",{R["in_period"]},1,{R["is_new"]},0)', USD), ("G", f"=E{r}/(E{r}+F{r})", PCT)):
        put(wn, f"{c}{r}", f, fmt)
put(wn, "A10", "Company total", bold=True, fill=SUB)
for c in "BCDEF": put(wn, f"{c}10", f"=SUM({c}5:{c}9)", USD if c in "EF" else INT, True, fill=SUB)
put(wn, "G10", "=E10/(E10+F10)", PCT, True, fill=SUB)
header(wn, 14, ["June-August cohort", "New customers", "Bought again in 90 days", "Repeat rate", "First-order margin per customer", "Repeat margin per customer",
                "90-day margin per customer", "Media spend Jun-Aug", "New-customer CPA", "Gap after 90 days"])
for r, (n, k) in enumerate(chs[:2], 15):
    cond = f'{R["channel"]},"{k}",{R["is_new"]},1,{R["order_date"]},"<="&{COHORT}'
    put(wn, f"A{r}", n)
    for c, f, fmt in (("B", f"=COUNTIFS({cond})", INT), ("C", f'=COUNTIFS({cond},{R["repeat_orders_90d"]},">0")', INT), ("D", f"=C{r}/B{r}", PCT),
                      ("E", f'=SUMIFS({R["margin"]},{cond})/B{r}', USD2), ("F", f'=SUMIFS({R["repeat_margin_90d"]},{cond})/B{r}', USD2), ("G", f"=E{r}+F{r}", USD2),
                      ("H", f'=SUMIFS({S["clean_spend"]},{S["channel"]},"{k}",{S["date"]},"<="&{COHORT})', USD), ("I", f"=H{r}/B{r}", USD2), ("J", f"=G{r}-I{r}", USD2)):
        put(wn, f"{c}{r}", f, fmt)
wn["A18"] = "Repeat orders count from any source, so they are not all caused by the first ad. New-customer CPA charges all channel spend to new customers, which is conservative."
wn["A18"].font = F(italic=True, color="5B6475")

# ------------------------------------------------------------------ trend
wt = sheet("Trend", "Monthly spend and return", "June-October history is an assumption added to the case; only November is calibrated to the reference figures.", [12] + [15] * 9)
header(wt, 4, ["Month", "Search spend", "Search revenue", "Search ROAS", "Social spend", "Social revenue", "Social ROAS", "Total spend", "Total revenue", "Total ROAS"])
months = ["2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
for r, m in enumerate(months, 5):
    put(wt, f"A{r}", m)
    y, mo = m.split("-")
    for (sc, rc, xc), k in ((("B", "C", "D"), "paid_search"), (("E", "F", "G"), "paid_social")):
        put(wt, f"{sc}{r}", f'=SUMIFS({S["clean_spend"]},{S["channel"]},"{k}",{S["month"]},$A{r})', USD)
        put(wt, f"{rc}{r}", f'=SUMIFS({R["revenue"]},{R["channel"]},"{k}",{R["order_date"]},">="&DATE({y},{int(mo)},1),{R["order_date"]},"<"&DATE({y},{int(mo)}+1,1))', USD)
        put(wt, f"{xc}{r}", f"={rc}{r}/{sc}{r}", X2)
    put(wt, f"H{r}", f"=B{r}+E{r}", USD); put(wt, f"I{r}", f"=C{r}+F{r}", USD); put(wt, f"J{r}", f"=I{r}/H{r}", X2)
put(wt, "A12", "Oct to Nov", bold=True)
put(wt, "H12", "=H10-H9", USD); put(wt, "I12", "=I10-I9", USD); put(wt, "J12", "=I12/H12", X2, True)
wt["A13"] = "Row 12 is the extra attributed revenue per extra dollar. Holiday demand also moved in November, so this is a warning sign, not a causal estimate."
wt["A13"].font = F(italic=True, color="5B6475")
lc = LineChart(); lc.title, lc.height, lc.width, lc.roundedCorners = "ROAS by month (last click)", 8.5, 18, False
for c, colr in ((4, "257DE0"), (7, "F47230")):
    lc.add_data(Reference(wt, min_col=c, min_row=4, max_row=10), titles_from_data=True)
    sr = lc.series[-1]; sr.graphicalProperties.line.solidFill = colr; sr.graphicalProperties.line.width = 25400; sr.smooth = False
lc.set_categories(Reference(wt, min_col=1, min_row=5, max_row=10))
lc.title.overlay = lc.legend.overlay = False; lc.legend.position = "b"
lc.x_axis.delete = lc.y_axis.delete = False; lc.y_axis.scaling.min = 0; lc.y_axis.number_format = '0.0"x"'
wt.add_chart(lc, "A16")

# ------------------------------------------------------------------ attribution (from Python)
am = pd.read_csv(OUT / "attribution_models.csv"); cl = pd.read_csv(OUT / "platform_style_claims.csv")
wa = sheet("Attribution", "Same orders, different credit rules", "Revenue columns pasted from Python (02_attribution_models.py). ROAS and totals are formulas.", [28, 32] + [15] * 9)
header(wa, 4, ["Campaign or source", "Channel", "Media spend", "Last click, 30 days", "First click, 30 days", "Linear, 30 days", "Last click, 7 days", "ROAS last click", "ROAS first click", "ROAS linear", "ROAS last click 7 days"])
order = ["SRCH-BRAND", "SRCH-NONBRAND", "SRCH-SHOPPING", "SOC-PROSPECT", "SOC-RETARGET", "SOC-HOLIDAY", "organic_search", "email", "direct", "none"]
am = am.set_index("credit").loc[order]
VAL = ["spend", "last_click_30d", "first_click_30d", "linear_30d", "last_click_7d"]
for r, row in enumerate(am.itertuples(), 5):
    put(wa, f"A{r}", row.campaign); put(wa, f"B{r}", row.channel)
    for c, k in zip("CDEFG", VAL): put(wa, f"{c}{r}", float(getattr(row, k)), USD, color=BLUE)
    if row.spend:
        for c, k in zip("HIJK", "DEFG"): put(wa, f"{c}{r}", f"={k}{r}/C{r}", X2)
for r, n in ((15, "Search"), (16, "Social")):
    put(wa, f"A{r}", f"{n} total", bold=True, fill=SUB); put(wa, f"B{r}", n, bold=True, fill=SUB)
    for c in "CDEFG": put(wa, f"{c}{r}", f"=SUMIFS({c}$5:{c}$14,$B$5:$B$14,$B{r})", USD, True, fill=SUB)
    for c, k in zip("HIJK", "DEFG"): put(wa, f"{c}{r}", f"={k}{r}/C{r}", X2, True, fill=SUB)
put(wa, "A17", "All orders", bold=True, fill=SUB); put(wa, "B17", "", fill=SUB)
for c in "CDEFG": put(wa, f"{c}17", f"=SUM({c}5:{c}14)", USD, True, fill=SUB)
wa["A18"] = "Every model splits the same revenue, so the 'All orders' totals must match."; wa["A18"].font = F(italic=True, color="5B6475")
header(wa, 21, ["If each platform graded itself", "Rule", "Orders claimed", "Revenue claimed", "Last-click revenue", "Overclaim"])
for r, (row, ref) in enumerate(zip(cl.itertuples(), ("D15", "D16")), 22):
    put(wa, f"A{r}", row.channel); put(wa, f"B{r}", row.rule); put(wa, f"C{r}", int(row.claimed_orders), INT, color=BLUE)
    put(wa, f"D{r}", float(row.claimed_revenue), USD, color=BLUE); put(wa, f"E{r}", f"={ref}", USD); put(wa, f"F{r}", f"=D{r}/E{r}-1", PCT)
put(wa, "A24", "Sum of claims", bold=True, fill=SUB); put(wa, "B24", "", fill=SUB)
for c, f in (("C", INT), ("D", USD), ("E", USD)): put(wa, f"{c}24", f"=SUM({c}22:{c}23)", f, True, fill=SUB)
put(wa, "F24", "=D24/E24-1", PCT, True, fill=SUB)

# ------------------------------------------------------------------ incrementality scenario
wi = sheet("Incrementality", "What if only part of the credited sales was caused by ads?", "Type your own share in the yellow cells. Defaults are 100% (every credited sale caused by the ad), not an estimate.", [24] + [18] * 7)
header(wi, 4, ["Campaign", "Media spend", "Attributed margin", "Assumed incremental share", "Incremental margin after media", "Incremental ROAS", "Share needed to break even", "Can it break even on the first order?"])
for r, src in enumerate((5, 6, 7, 9, 10, 11), 5):
    put(wi, f"A{r}", f"=Campaigns!A{src}", color=GREEN); put(wi, f"B{r}", f"=Campaigns!C{src}", USD, color=GREEN); put(wi, f"C{r}", f"=Campaigns!F{src}", USD, color=GREEN)
    put(wi, f"D{r}", 1.0, "0%", color=BLUE, fill=YEL); put(wi, f"E{r}", f"=C{r}*D{r}-B{r}", USD)
    put(wi, f"F{r}", f"=Campaigns!D{src}*D{r}/B{r}", X2); put(wi, f"G{r}", f"=B{r}/C{r}", "0%")
    put(wi, f"H{r}", f'=IF(G{r}<=1,"Yes, if "&TEXT(G{r},"0%")&" is incremental","No")')
put(wi, "A11", "Total", bold=True, fill=SUB)
for c in "BCE": put(wi, f"{c}11", f"=SUM({c}5:{c}10)", USD, True, fill=SUB)
put(wi, "G11", "=B11/C11", "0%", True, fill=SUB)
wi.column_dimensions["H"].width = 32
gp = pd.read_csv(OUT / "geo_test_power.csv")
put(wi, "A14", "State holdout: smallest effect the test can detect (from Python, 03_geo_holdout_design.py)", bold=True)
header(wi, 15, ["Test", "Weeks", "Spend switched off", "Attributed revenue at stake", "Smallest detectable revenue loss", "Smallest detectable iROAS", "Margin of error on iROAS (95%)", "Break-even iROAS"])
for r, row in enumerate(gp.sort_values(["channel", "weeks"]).itertuples(), 16):
    put(wi, f"A{r}", f"{row.channel} ads off in half the states"); put(wi, f"B{r}", int(row.weeks), INT, color=BLUE)
    for c, v in (("C", row.holdout_spend), ("D", row.holdout_attributed_revenue), ("E", row.min_detectable_revenue)): put(wi, f"{c}{r}", int(v), USD, color=BLUE)
    put(wi, f"F{r}", f"=E{r}/C{r}", X2); put(wi, f"G{r}", f"=1.96*{int(row.placebo_sd)}/C{r}", '"+/- "0.00"x"'); put(wi, f"H{r}", "=1/0.45", X2)
wi.column_dimensions["A"].width = 32

# ------------------------------------------------------------------ data quality
wq = sheet("Data quality", "From raw export to valid revenue", "November, orders credited to paid ads. Formulas over the Orders and Spend sheets.", [44, 14, 18, 62])
header(wq, 4, ["Step", "Rows", "Revenue", "Treatment"])
paid = lambda extra, f=None: (f'=COUNTIFS({R["channel"]},"paid*",{R["in_period"]},1{extra})' if f is None else f'=SUMIFS({R[f]},{R["channel"]},"paid*",{R["in_period"]},1{extra})')
put(wq, "A5", "Raw export", bold=True); put(wq, "B5", paid(""), INT, True); put(wq, "C5", paid("", "net_revenue"), USD2, True); put(wq, "D5", "Every row in the file")
for r, (k, tx) in enumerate((("duplicate row", "Same order_id sent twice by the checkout webhook: keep the first"), ("test order", "Coupon QA-TEST: remove"),
                             ("cancelled", "Never shipped: remove"), ("fully refunded", "Remove from revenue, margin and conversions")), 6):
    cond = f',{R["check"]},"{k}"'
    put(wq, f"A{r}", f"less: {k}"); put(wq, f"B{r}", "=-" + paid(cond)[1:], INT); put(wq, f"C{r}", "=-" + paid(cond, "net_revenue")[1:], USD2); put(wq, f"D{r}", tx).alignment = Alignment(indent=1)
put(wq, "A10", "less: partial refunds"); put(wq, "C10", "=-" + paid(f',{R["valid"]},1', "refund_amount")[1:], USD2); put(wq, "D10", "Order stays valid; the refunded amount is subtracted"); put(wq, "B10", 0, INT)
put(wq, "A11", "Valid attributed revenue", bold=True, fill=SUB); put(wq, "B11", "=SUM(B5:B10)", INT, True, fill=SUB); put(wq, "C11", "=SUM(C5:C10)", USD2, True, fill=SUB); put(wq, "D11", "Must equal Campaigns!D13", fill=SUB)
header(wq, 14, ["Other checks, whole file", "Rows", "Amount", "Treatment"])
nov_raw = f'SUMIFS({S["spend"]},{S["in_period"]},1)'
for r, (a, b, c, d) in enumerate((
        ("Media rows uploaded twice", f'=SUM({S["duplicate_upload"]})', f'=SUMIFS({S["spend"]},{S["duplicate_upload"]},1)', "Same date, campaign and amount as the row above: counted once"),
        ("Media rows exported in cents", f'=SUM({S["in_cents"]})', f'=SUMIFS({S["spend"]},{S["in_cents"]},1)', "Cost per click above the limit in Inputs: divided by 100"),
        ("Orders with a non-standard channel label", f'=SUMPRODUCT(--NOT(EXACT({R["source_last_click"]},{R["channel"]})))', None, "Mapped with the table in Inputs"),
        ("Customers wrongly flagged as new", f'=SUMIFS({R["new_customer"]},{R["valid"]},1)-SUM({R["is_new"]})', None, "They already had a valid order in the file: treated as returning")), 15):
    put(wq, f"A{r}", a); put(wq, f"B{r}", b, INT); put(wq, f"C{r}", c, USD2); put(wq, f"D{r}", d).alignment = Alignment(indent=1)

# ------------------------------------------------------------------ validation (Python values are filled by 05_validate.py)
wv = sheet("Validation", "Does the result agree with independent sources?", "Workbook figures are live formulas. Reference = the case brief's answer key. Python = separate pandas calculation (05_validate.py).", [46, 16, 16, 14, 12])
header(wv, 4, ["Check against the reference figures", "Workbook", "Reference", "Difference", "Status"])
refs = [("Total media spend", "C13", 50000, USD2), ("Attributed revenue", "D13", 90000, USD2), ("ROAS", "E13", 1.8, X2), ("Gross margin", "F13", 40500, USD2),
        ("Margin after media", "H13", -9500, USD2), ("Search spend", "C8", 20000, USD2), ("Search attributed revenue", "D8", 42000, USD2), ("Search ROAS", "E8", 2.1, X2),
        ("Social spend", "C12", 30000, USD2), ("Social attributed revenue", "D12", 48000, USD2), ("Social ROAS", "E12", 1.6, X2)]


def check(r, name, f, ref, fmt, tol=0.01, green=True):
    put(wv, f"A{r}", name); put(wv, f"B{r}", f, fmt, color=GREEN); put(wv, f"C{r}", ref, fmt, color=BLUE)
    put(wv, f"D{r}", f"=ROUND(B{r}-C{r},4)", '0.00'); put(wv, f"E{r}", f'=IF(ABS(D{r})<={tol},"OK","CHECK")').alignment = Alignment(horizontal="center")


for r, (n, c, v, f) in enumerate(refs, 5): check(r, n, f"=Campaigns!{c}", v, f)
inv = pd.read_csv(RAW / "media_invoices.csv")
header(wv, 18, ["Check against media invoices", "Workbook", "Invoice", "Difference", "Status"])
for r, row in enumerate(inv.itertuples(), 19):
    check(r, f"{row.invoice_id} ({row.channel})", f'=SUMIFS({S["clean_spend"]},{S["channel"]},"{row.channel}",{S["month"]},"{row.invoice_month}")', float(row.amount_billed), USD2)
r0 = 19 + len(inv) + 2
header(wv, r0, ["Check against Python (pandas)", "Workbook", "Python", "Difference", "Status"])
pv = ROOT / "data/processed/python_check.csv"
if pv.exists():
    for r, row in enumerate(pd.read_csv(pv).itertuples(), r0 + 1):
        check(r, row.metric, f"={row.cell}", float(row.value), USD2 if row.kind == "usd" else INT if row.kind == "int" else "0.0000", 0.05 if row.kind == "usd" else 0.0001)
last = wv.max_row
put(wv, "G4", "Checks passed", bold=True); put(wv, "H4", f'=COUNTIF(E5:E{last},"OK")&" of "&(COUNTIF(E5:E{last},"OK")+COUNTIF(E5:E{last},"CHECK"))', bold=True)
wv.column_dimensions["G"].width = 16
for w, rng_ in ((wv, f"E5:E{last}"),):
    w.conditional_formatting.add(rng_, CellIsRule(operator="equal", formula=['"OK"'], font=Font(color="006C10", bold=True)))
    w.conditional_formatting.add(rng_, CellIsRule(operator="equal", formula=['"CHECK"'], font=Font(color="C62828", bold=True)))

# ------------------------------------------------------------------ cover
ws = sheet("Read me", "Which campaign deserves more budget?", "Cedar Hollow Coffee Kits is a fictional US company. All company data is synthetic.", [30, 95])
wb.move_sheet("Read me", -(len(wb.sheetnames) - 1))
header(ws, 4, ["Sheet", "What it holds"])
for r, (a, b) in enumerate([("Campaigns", "Main table: spend, ROAS, CPA, margin after media, new customers, break-even incrementality"),
                            ("Customers", "New and returning orders in November; 90-day repeat purchase for the June-August cohort"),
                            ("Trend", "Six months of spend and ROAS by channel"), ("Attribution", "The same revenue under four credit rules, and what each platform would claim"),
                            ("Incrementality", "What-if calculator (yellow cells) and holdout test sensitivity"), ("Data quality", "Raw export to valid revenue, step by step"),
                            ("Validation", "Comparison with the reference figures, media invoices and an independent Python calculation"),
                            ("Inputs", "Period, thresholds, metric definitions, channel map"), ("Orders, Spend", "Raw rows (dark headers) plus formula columns (blue headers)")], 5):
    put(ws, f"A{r}", a, bold=True); put(ws, f"B{r}", b, wrap=True)
ws["A15"] = "Text colors: blue = typed or pasted value, black = formula, green = link to another sheet."; ws["A15"].font = F(italic=True, color="5B6475")

del wb["Sheet"]
wb._sheets = [wb[n] for n in ("Read me", "Campaigns", "Customers", "Trend", "Attribution", "Incrementality", "Data quality", "Validation", "Inputs", "Orders", "Spend")]
for w in wb.worksheets[:9]:
    w.page_setup.orientation, w.page_setup.fitToWidth, w.page_setup.fitToHeight = "landscape", 1, 0
    w.sheet_properties.pageSetUpPr.fitToPage = True
path = ROOT / "excel" / "marketing_roas_analysis.xlsx"
wb.save(path); print("saved", path.name, "orders", len(o), "spend", len(s))
