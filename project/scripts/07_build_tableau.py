"""Build the packaged three-page Tableau workbook (.twbx).

One small extract feeds every chart; the `view` column says which chart a row belongs to.
Rounded bars, rings and state tiles are polygons whose length or angle is calculated in Tableau
as SUM(value) / SUM(base), so they follow the Month control. Checked in Tableau Public 2026.3.
Run 06_build_images.py first.
"""
import math
import tempfile
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr
import pandas as pd
from tableauhyperapi import (Connection, CreateMode, HyperProcess, Inserter, NULLABLE, SchemaName,
                             SqlType, TableDefinition, TableName, Telemetry)
from cleaning import ROOT
from dashboard_figures import BG, CARD, TRACK, LIME, GREY, WHITE, SOFT, VIOLET, CAMPAIGNS, MONTHS, BREAK_EVEN, figures

NAME = "marketing_return"
DS = "federated.marketingreturn"
FONT, INK, DARK = "Arial", WHITE, "#2b1a4d"
FEATURES = ["BasicButtonObject", "BasicButtonObjectTextSupport", "SetMembershipControl", "SheetIdentifierTracking",
            "SortTagCleanup", "WindowsPersistSimpleIdentifiers", "ZoneBackgroundTransparency"]
F = figures()

# ====================== data ======================
# x, y: position in pixels inside the chart (y grows upward). kx, ky: pixels added per unit of n / base.
COLS = [("view", "Chart", "string"), ("month", "Month", "string"), ("item", "Item", "string"), ("channel", "Channel", "string"),
        ("part", "Shape part", "string"), ("tone", "Color group", "string"), ("order", "Sort order", "integer"), ("vertex", "Shape vertex", "integer"),
        ("x", "Shape x", "real"), ("y", "Shape y", "real"), ("kx", "Stretch x", "real"), ("ky", "Stretch y", "real"),
        ("n", "Value", "real"), ("base", "Base", "real"), ("sales", "Sales credited", "real")]
UNIT, BASELINE = 124, 14          # Return page: pixels per $1, and height of the bars' floor inside the chart


def rounded(x0, y0, x1, y1, r, stretch=None):
    """Outline of a rounded rectangle: (x, y, moves). Corners on the stretching side carry moves = 1."""
    pts = []
    for cx, cy, start in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)):
        for a in range(start, start + 91, 10):
            px, py = cx + r * math.cos(math.radians(a)), cy + r * math.sin(math.radians(a))
            side = {"up": start in (0, 90), "right": start in (0, 270), "left": start in (90, 180), None: False}[stretch]
            pts.append((px, py, int(side)))
    return pts


def build_rows():
    rows = []
    add = lambda view, **kw: rows.append({"view": view, **kw})
    circle = lambda cx, cy, r: [(cx + r * math.sin(a / 18 * math.pi), cy + r * math.cos(a / 18 * math.pi)) for a in range(36)]
    # ---- Return
    for key, g in F["monthly"].groupby("month"):
        month = MONTHS[key]
        spend, margin, sales = g.spend.sum(), g.margin.sum(), g.revenue.sum()
        # ring: x is the radius, kx the share of the arc already travelled
        for part, tone in (("back", "Back"), ("rest", "Not back")):
            for v in range(122):
                t = v if v <= 60 else 121 - v
                add("ring", month=month, part=part, tone=tone, vertex=v, x=104 if v <= 60 else 80, kx=t / 60, n=margin, base=spend)
        add("ring", month=month, part="center", tone="Back", vertex=0, x=0, kx=0, n=margin, base=spend)
        for i, v in enumerate((sales, margin, -spend), 1): add("money", month=month, order=i, n=v, base=1)
        add("left", month=month, order=1, n=margin - spend, base=1)
        for i, (ch, q) in enumerate(g.groupby("channel"), 1): add("channels", month=month, order=i, item=ch, n=q.margin.sum() - q.spend.sum(), base=1)
        for r in g.itertuples():
            i = CAMPAIGNS.index(r.campaign); x = 50 + 99 * i
            kw = dict(month=month, item=r.campaign, channel=r.channel, order=i + 1, n=r.margin, base=r.spend, sales=r.revenue)
            for part, pts in (("circle", circle(x, 42, 38.5)), ("badge", circle(x + 27, 16, 12))):
                for v, (px, py) in enumerate(pts): add("stories", **kw, part=part, vertex=v, x=px, y=py)
            add("stories", **kw, part="mark", vertex=0, x=x + 27, y=16)
            outline_points = rounded(x - 17, 0, x + 17, 0, 17, "up") if r.spend else []      # no ads, no bar
            for v, (px, py, up) in enumerate(outline_points):
                add("bars", **kw, part="bar", vertex=v, x=px, y=BASELINE + py, ky=UNIT if up else 0)
            add("bars", **kw, part="label", vertex=0, x=x, y=BASELINE + 16, ky=UNIT)
            add("roas", **kw)
    k = 194 / 60
    for i, p in enumerate(F["payback"]):
        top = 440 - 236 * i
        cost, earned = (p["spend"], p["customers"]), (p["margin"], p["customers"])
        for j, (tone, (n, b)) in enumerate((("Cost", cost), ("Margin", earned))):
            y = top - 54 - 60 * j
            for v, (px, py, right) in enumerate(rounded(6, y - 8, 6, y + 8, 8, "right")):
                add("payback", item=p["channel"], part=f"{tone} bar", tone=tone, vertex=v, x=px, y=py, kx=k if right else 0, n=n, base=b)
            add("payback", item=p["channel"], part="value", tone=tone, vertex=0, x=174, y=y + 26, n=n, base=b)
        add("payback", item=p["channel"], part="short", tone="Cost", vertex=0, x=97, y=top - 150, n=p["spend"] - p["margin"], base=p["customers"])
    # ---- Credit
    spots = {"Last click, 30 days": 1, "Linear, 30 days": 2, "First click, 30 days": 3}
    for r in F["rules"].itertuples():
        if r.credit_rule in spots:
            add("rules", item=r.credit_rule, channel=r.channel, order=spots[r.credit_rule], x=spots[r.credit_rule], n=r.credited_revenue, base=r.spend)
    k = 98 / F["shift"].move.abs().max()
    for i, r in enumerate(F["shift"].itertuples()):
        y, up = 426 - 78 * i, r.move > 0
        zero, side = 200, "right" if up else "left"
        for v, (px, py, end) in enumerate(rounded(zero, y - 13, zero, y + 13, min(13, k * abs(r.move) / 2), side)):
            add("shift", item=r.campaign, channel=r.channel, part="bar", vertex=v, x=px, y=py, kx=k if end else 0, n=r.move, base=1)
        add("shift", item=r.campaign, channel=r.channel, part="label", vertex=0, x=zero + (46 if up else -46), y=y, kx=k, n=r.move, base=1)
    for ch, v in F["claims"].items(): add("claims", order=1, item=ch, tone=ch, n=v, base=1)
    now = F["monthly"][F["monthly"].month == "2026-11"]
    add("claims", order=2, item="Counted once", tone="Counted once", n=now.revenue.sum(), base=1)
    # ---- Test
    for s in F["states"]:
        x, y = 8 + 59 * s["col"], 448 - 56 * s["row"] - 49
        tone = "Ads off" if s["off"] else "Ads on"
        pts = [(a, b) for a, b, _ in rounded(x, y, x + 52, y + 49, 11)]
        if s["off"]:                      # hollow tile: outer outline, then the inner one backwards
            inner = [(a, b) for a, b, _ in rounded(x + 2, y + 2, x + 50, y + 47, 9)]
            pts = pts + pts[:1] + inner[:1] + inner[:0:-1] + inner[:1]
        for v, (px, py) in enumerate(pts): add("states", item=s["state"], part="tile", tone=tone, vertex=v, x=px, y=py, n=1, base=1)
        add("states", item=s["state"], part="label", tone=tone, vertex=0, x=x + 26, y=y + 25, n=1, base=1)
    return pd.DataFrame(rows).reindex(columns=[c for c, *_ in COLS]).fillna({"kx": 0, "ky": 0, "y": 0, "x": 0, "sales": 0})


def write_hyper(path, data):
    kinds = {"string": SqlType.text(), "integer": SqlType.big_int(), "real": SqlType.double()}
    cast = {"string": str, "integer": int, "real": float}
    table = TableDefinition(TableName("Extract", "Extract"), [TableDefinition.Column(c, kinds[t], NULLABLE) for c, _, t in COLS])
    with HyperProcess(Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters={"log_config": ""}) as hyper:
        with Connection(hyper.endpoint, str(path), CreateMode.CREATE_AND_REPLACE) as con:
            con.catalog.create_schema(SchemaName("Extract"))
            con.catalog.create_table(table)
            with Inserter(con, table) as ins:
                ins.add_rows([[None if pd.isna(v) else cast[t](v) for v, (_, _, t) in zip(row, COLS)]
                              for row in data.itertuples(index=False, name=None)])
                ins.execute()


# ====================== fields ======================
# Numbers are turned into text by formula, so they look the same whatever the computer's regional settings.
RATIO = "(IF ZN(SUM([base])) = 0 THEN 0 ELSE SUM([n]) / SUM([base]) END)"


def whole(expr):
    v = f"INT(ROUND(ABS({expr})))"
    return f"(IF {v} >= 1000 THEN STR(INT({v} / 1000)) + ',' + RIGHT('00' + STR({v} % 1000), 3) ELSE STR({v}) END)"


def two(expr):
    v = f"INT(ROUND(100 * {expr} + 0.000001))"
    return f"(STR(INT({v} / 100)) + '.' + RIGHT('0' + STR({v} % 100), 2))"


ANGLE = "(2 * PI() * (IF MIN([part]) = 'rest' THEN [ratio] + (1 - [ratio]) * AVG([kx]) ELSE [ratio] * AVG([kx]) END))"
SIGNED = f"(IF SUM([n]) < 0 THEN '\u2212' ELSE '' END) + '$' + {whole('SUM([n])')}"
YTEXT = "AVG([y]) + AVG([ky]) * [ratio]"
CALCS = {  # name: (caption, type, formula, table calculation?)
    "ratio": ("Value per base", "real", RATIO, False),
    "in_month": ("In selected month", "boolean", "[month] = [Parameters].[Month]", False),
    "px": ("Position x", "real", "AVG([x]) + AVG([kx]) * [ratio]", False),
    "py": ("Position y", "real", YTEXT, False),
    "py2": ("Position y (labels)", "real", YTEXT + " + 0", False),
    "ring_x": ("Ring x", "real", f"120 + AVG([x]) * SIN({ANGLE})", False),
    "ring_y": ("Ring y", "real", f"120 + AVG([x]) * COS({ANGLE})", False),
    "ring_y2": ("Ring y (label)", "real", f"120 + AVG([x]) * COS({ANGLE}) + 0", False),
    "cents": ("Cents back per $1", "string", "IF MIN([part]) = 'center' THEN STR(INT(ROUND(100 * [ratio]))) + '\u00a2' ELSE '' END", False),
    "status": ("Pays for itself?", "string", "IF ZN(SUM([base])) = 0 THEN 'No ads' ELSEIF SUM([n]) >= SUM([base]) THEN 'Yes' ELSE 'No' END", False),
    "glyph": ("Badge", "string", "IF MIN([part]) <> 'mark' THEN '' ELSEIF [status] = 'Yes' THEN '\u2713' ELSEIF [status] = 'No' THEN '\u2715' ELSE '\u2013' END", False),
    "back_text": ("Margin back per $1", "string", f"IF MIN([part]) <> 'label' THEN '' ELSEIF [status] = 'No ads' THEN 'No ads' ELSE '$' + {two('[ratio]')} END", False),
    "back_tip": ("Margin back", "string", f"IF [status] = 'No ads' THEN 'No ads this month' ELSE '$' + {two('[ratio]')} END", False),
    "roas_text": ("ROAS", "string", f"IF ZN(SUM([base])) = 0 THEN '' ELSE 'ROAS ' + {two('(SUM([sales]) / SUM([base]))')} + 'x' END", False),
    "money_text": ("Dollars", "string", SIGNED, False),
    "pay_text": ("Per customer", "string", f"IF MIN([part]) = 'value' THEN '$' + {two('[ratio]')} ELSE '' END", False),
    "short_text": ("Still short", "string", f"IF MIN([part]) = 'short' THEN 'Still $' + {two('[ratio]')} + ' short' ELSE '' END", False),
    # the label sits above or below the dot, on the side away from the other line
    "above": ("ROAS label above", "string", f"IF (MIN([channel]) = 'Search') = (MIN([order]) < 3) THEN {two('[ratio]')} + 'x' ELSE ' ' END", False),
    "below": ("ROAS label below", "string", f"IF (MIN([channel]) = 'Search') = (MIN([order]) < 3) THEN ' ' ELSE {two('[ratio]')} + 'x' END", False),
    "ratio2": ("Value per base (dots)", "real", "[ratio] + 0", False),
    "shift_text": ("Credit change", "string", "IF MIN([part]) <> 'label' THEN '' ELSE (IF SUM([n]) < 0 THEN '\u2212$' ELSE '+$' END) + "
                   "STR(INT(INT(ROUND(ABS(SUM([n])) / 100)) / 10)) + '.' + STR(INT(ROUND(ABS(SUM([n])) / 100)) % 10) + 'K' END", False),
    "claim_name": ("Platform", "string", "IF MIN([order]) = 1 THEN MIN([item]) ELSE '' END", False),
    "on_name": ("State with ads", "string", "IF MIN([part]) = 'label' AND MIN([tone]) = 'Ads on' THEN MIN([item]) ELSE '' END", False),
    "off_name": ("State without ads", "string", "IF MIN([part]) = 'label' AND MIN([tone]) = 'Ads off' THEN MIN([item]) ELSE '' END", False),
}
USES_RATIO = [k for k, v in CALCS.items() if "[ratio]" in v[2]]
USES_STATUS = [k for k, v in CALCS.items() if "[status]" in v[2]]
TYPES = {c: t for c, _, t in COLS}
DIMS = {c for c, _, t in COLS if t == "string"} | {"order", "vertex", "in_month"}
MONTH_PARAM = ("<column caption='Month' datatype='string' name='[Month]' param-domain-type='list' role='measure' type='nominal' value='&quot;Nov 2026&quot;'>"
               "<calculation class='tableau' formula='&quot;Nov 2026&quot;'/><members>"
               + "".join(f"<member value='&quot;{m}&quot;'/>" for m in MONTHS.values()) + "</members></column>")


def column_xml(f):
    if f in CALCS:
        caption, dtype, formula, table_calc = CALCS[f]
        role, kind = ("dimension", "nominal") if dtype == "boolean" else ("measure", "nominal") if dtype == "string" else ("measure", "quantitative")
        inner = "<table-calc ordering-type='Columns'/>" if table_calc else ""
        return (f"<column caption={quoteattr(caption)} datatype='{dtype}' name='[{f}]' role='{role}' type='{kind}'>"
                f"<calculation class='tableau' formula={quoteattr(formula)}>{inner}</calculation></column>")
    caption = next(cap for c, cap, _ in COLS if c == f)
    role, kind = ("dimension", "ordinal" if TYPES[f] == "integer" else "nominal") if f in DIMS else ("measure", "quantitative")
    return f"<column caption={quoteattr(caption)} datatype='{TYPES[f]}' name='[{f}]' role='{role}' type='{kind}'/>"


def inst(f):
    if f == "in_month":
        kind, key, deriv, inner = "nominal", "[none:in_month:nk]", "None", ""
    elif f in CALCS:
        kind, code = ("nominal", "nk") if CALCS[f][1] == "string" else ("quantitative", "qk")
        key, deriv = f"[usr:{f}:{code}]", "User"
        inner = "<table-calc ordering-type='Columns'/>" if CALCS[f][3] else ""
    elif f in DIMS:
        kind, code = ("ordinal", "ok") if TYPES[f] == "integer" else ("nominal", "nk")
        key, deriv, inner = f"[none:{f}:{code}]", "None", ""
    elif f in ("x", "y", "kx", "ky"):
        kind, key, deriv, inner = "quantitative", f"[avg:{f}:qk]", "Avg", ""
    else:
        kind, key, deriv, inner = "quantitative", f"[sum:{f}:qk]", "Sum", ""
    return key, f"<column-instance column='[{f}]' derivation='{deriv}' name='{key}' pivot='key' type='{kind}'>{inner}</column-instance>"


ref = lambda f: f"[{DS}].{inst(f)[0]}"
uid = lambda s: "{" + str(uuid.uuid5(uuid.NAMESPACE_URL, "marketing-return/" + s)).upper() + "}"


# ====================== worksheets ======================
def member(field, value, group=None):
    key = inst(field)[0]
    shared = f" filter-group='{group}'" if group else ""
    if field == "in_month":
        body = (f"<groupfilter function='member' level='{key}' member='true' user:ui-domain='relevant' "
                "user:ui-enumeration='inclusive' user:ui-marker='enumerate'/>")
    elif value is None:
        body = f"<groupfilter function='level-members' level='{key}' user:ui-enumeration='all' user:ui-marker='enumerate'/>"
    else:
        body = (f"<groupfilter function='member' level='{key}' member='&quot;{escape(value)}&quot;' user:ui-domain='database' "
                "user:ui-enumeration='inclusive' user:ui-marker='enumerate'/>")
    return f"<filter class='categorical' column='{ref(field)}'{shared}>{body}</filter>"


IN_MONTH = ("in_month", True, None)
fmt = lambda attr, value, **kw: "<format attr='%s'%s value='%s'/>" % (attr, "".join(f" {k.strip('_')}='{v}'" for k, v in kw.items()), value)
rule = lambda element, *formats: f"<style-rule element='{element}'>{''.join(formats)}</style-rule>"


def run(content, size=11, color=INK, bold=False):
    b = " bold='true'" if bold else ""
    return f"<run{b} fontcolor='{color}' fontname='{FONT}' fontsize='{size}'>{escape(content)}</run>"


def field_run(f, **kw):
    return run(f"<{ref(f)}>", **kw)


def pane(mark, enc=(), label=None, color=None, axis=None, size=None, halign=None, valign=None, tooltip=None, pid=None, reflines=""):
    e = "".join(f"<{kind} column='{ref(f)}'/>" for kind, f in enc)
    marks = [fmt("mark-labels-show", "true" if label else "false")]
    if label:
        marks.append(fmt("mark-labels-cull", "false"))
    if color:
        marks.append(fmt("mark-color", color))
    if size:
        marks.append(fmt("size", size))
    align = [fmt("text-align", halign)] if halign else []
    align += [fmt("vertical-align", valign)] if valign else []
    attrs = (f" id='{pid}'" if pid is not None else "") + (f" {axis[0]}-axis-name='{ref(axis[1])}'" if axis else "")
    tip = f"<customized-tooltip><formatted-text>{tooltip}</formatted-text></customized-tooltip>" if tooltip else ""
    text = f"<customized-label><formatted-text>{label}</formatted-text></customized-label>" if label else ""
    cell = rule("cell", *align) if align else ""
    dl = rule("datalabel", fmt("font-family", FONT), fmt("color-mode", "user"), *align) if label else ""
    return (f"<pane{attrs} selection-relaxation-option='selection-relaxation-allow'><view><breakdown value='auto'/></view><mark class='{mark}'/>"
            f"<encodings>{e}</encodings>{reflines}{tip}{text}<style>{cell}{dl}{rule('mark', *marks)}</style></pane>")


def axis_range(f, scope, low, high, **kw):
    extra = "".join(f" {k.replace('_', '-')}='{v}'" for k, v in kw.items())
    return (f"<encoding attr='space' class='0' field='{ref(f)}' field-type='quantitative' max='{high}' min='{low}' "
            f"range-type='fixed' scope='{scope}' type='space'{extra}/>")


HIDE_LINES = [rule(e, fmt("line-visibility", "off", scope="rows"), fmt("line-visibility", "off", scope="cols"))
              for e in ("gridline", "zeroline")]
HIDE_LINES += [rule(e, fmt("stroke-size", "0", scope="rows"), fmt("stroke-size", "0", scope="cols"),
                    fmt("line-visibility", "off", scope="rows"), fmt("line-visibility", "off", scope="cols"))
               for e in ("table-div", "header-div")]
HIDE_LINES += [rule(e, fmt("border-width", "0"), fmt("border-style", "none")) for e in ("pane", "header")]
NO_LABELS = rule("worksheet", fmt("display-field-labels", "false", scope="rows"), fmt("display-field-labels", "false", scope="cols"),
                 fmt("font-family", FONT), fmt("color", INK))
NO_BANDS = rule("pane", fmt("band-size", "0", scope="rows"), fmt("band-size", "0", scope="cols"))
hide_axis = lambda f, scope: fmt("display", "false", class_="0", field=ref(f), scope=scope)
hide_header = lambda f: rule("label", fmt("display", "false", field=ref(f)))


def worksheet(name, view, rows, cols, panes, filters=(), extra=(), axis=(), fields=()):
    filters = [("view", view, None), *filters]
    used = list(dict.fromkeys([*fields, *[f[0] for f in filters]]))
    needed = list(dict.fromkeys([*used, *(["ratio"] if set(used) & set(USES_RATIO) else []), *(["status"] if set(used) & set(USES_STATUS) else []),
                                *[c for c, *_ in COLS]]))
    deps = "".join(column_xml(f) for f in needed) + "".join(inst(f)[1] for f in used)
    slices = "".join(f"<column>{ref(f[0])}</column>" for f in filters)
    param = f"<datasource-dependencies datasource='Parameters'>{MONTH_PARAM}</datasource-dependencies>" if "in_month" in used else ""
    param_source = "<datasource name='Parameters'/>" if param else ""
    plain = rule("table", fmt("background-color", CARD)) + NO_BANDS
    style = rule("axis", *axis) if axis else ""
    return f"""<worksheet name={quoteattr(name)}>
<table><view>
<datasources><datasource caption='Marketing return' name='{DS}'/>{param_source}</datasources>{param}
<datasource-dependencies datasource='{DS}'>{deps}</datasource-dependencies>
{''.join(member(*f) for f in filters)}<slices>{slices}</slices><aggregation value='true'/></view>
<style>{style}{''.join(extra)}{NO_LABELS}{plain}{''.join(HIDE_LINES)}</style>
<panes>{''.join(panes)}</panes>
<rows>{rows}</rows><cols>{cols}</cols></table>
<simple-id uuid='{uid(name)}'/></worksheet>"""


def tip(*lines):
    out = []
    for i, parts in enumerate(lines):
        out += ([run("\u00c6\n", 10)] if i else []) + parts
    return "".join(out)


NO_AXIS_LINE = fmt("line-visibility", "off", scope="rows") + fmt("stroke-size", "0", scope="rows")


def refline(i, axis, value):
    return (f"<reference-line axis-column='{ref(axis)}' enable-instant-analytics='true' formula='constant' id='refline{i}' label-type='none' "
            f"scope='per-table' value='{value}' value-column='{ref(axis)}' z-order='{i + 1}'/>")


def line_style(color, pattern="solid"):
    return rule("refline", *[f"<format attr='{a}' id='refline0' value='{v}'/>" for a, v in
                             (("stroke-size", "1"), ("stroke-color", color), ("line-pattern-only", pattern), ("line-visibility", "on"))])


def shapes(name, view, w, h, polygons, texts=None, filters=(), x="px", y="py", y2="py2", reflines="", extra=(), more=()):
    """Polygons on a pixel canvas of w x h, with an optional second layer of text on top."""
    fields = [x, y, *[f for _, f in polygons["enc"]], *more]
    axis = [axis_range(x, "cols", 0, w), axis_range(y, "rows", 0, h), hide_axis(x, "cols"), hide_axis(y, "rows")]
    on_tip = [("tooltip", f) for f in more]      # a tooltip line is dropped unless its field is on the marks
    base = pane("Polygon", polygons["enc"] + on_tip, tooltip=polygons.get("tip"), axis=("y", y) if texts else None, pid=1 if texts else None, reflines=reflines)
    if not texts:
        return worksheet(name, view, ref(y), ref(x), [base], filters, extra, axis, fields)
    fields += [y2, *[f for _, f in texts["enc"]]]
    axis += [axis_range(y2, "rows", 0, h, fold="true", synchronized="true"), hide_axis(y2, "rows")]
    top = pane("Text", texts["enc"] + on_tip, label=texts["label"], tooltip=polygons.get("tip"), axis=("y", y2), pid=2, halign="center", valign="center")
    return worksheet(name, view, f"({ref(y)} + {ref(y2)})", ref(x), [pane("Automatic", pid=0), base, top], filters, extra, axis, fields)


def table(name, view, f, size, color=WHITE, bold=True, halign="right", by="rows", filters=()):
    """A plain list of texts, one per value of the sort order."""
    rows, cols = (ref("order"), "") if by == "rows" else ("", ref("order"))
    return worksheet(name, view, rows, cols, [pane("Text", [("text", f)], label=field_run(f, size=size, color=color, bold=bold), halign=halign, valign="center")],
                     filters, [hide_header("order")], fields=["order", f])


CAMPAIGN_TIP = tip([field_run("item", size=11, bold=True, color=DARK)], [run("Margin back per $1: ", 10, DARK), field_run("back_tip", size=10, bold=True, color=DARK)],
                   [field_run("roas_text", size=10, color=DARK)])
ITEM_TIP = tip([field_run("item", size=11, bold=True, color=DARK)])
outline = lambda color, detail=("item", "part"): [("color", color), *[("lod", d) for d in detail], ("path", "vertex")]
SHEETS = {
    "Ring": shapes("Ring", "ring", 240, 240, {"enc": outline("tone", ("part",)), "tip": tip([run("Margin back for each $1 of ads", 10, DARK)])},
                   {"enc": [("lod", "part"), ("text", "cents")], "label": field_run("cents", size=30, bold=True)}, [IN_MONTH], "ring_x", "ring_y", "ring_y2"),
    "Money": table("Money", "money", "money_text", 12, filters=[IN_MONTH]),
    "Left over": table("Left over", "left", "money_text", 18, filters=[IN_MONTH]),
    "By channel": table("By channel", "channels", "money_text", 10, filters=[IN_MONTH]),
    "Campaign rings": shapes("Campaign rings", "stories", 612, 84, {"enc": outline("status"), "tip": CAMPAIGN_TIP},
                             {"enc": [("lod", "item"), ("lod", "part"), ("text", "glyph")], "label": field_run("glyph", size=11, bold=True, color=BG)},
                             [IN_MONTH], more=("back_tip", "roas_text")),
    "Margin per dollar": shapes("Margin per dollar", "bars", 612, 350, {"enc": outline("status"), "tip": CAMPAIGN_TIP},
                                {"enc": [("lod", "item"), ("lod", "part"), ("text", "back_text")], "label": field_run("back_text", size=13, bold=True)},
                                [IN_MONTH], more=("back_tip", "roas_text"), reflines=refline(0, "py", BASELINE + UNIT),
                                extra=[line_style(WHITE, "dashed")]),
    "ROAS": table("ROAS", "roas", "roas_text", 8, SOFT, False, "center", "cols", [IN_MONTH]),
    "Payback": shapes("Payback", "payback", 212, 456, {"enc": outline("tone"), "tip": ITEM_TIP},
                      {"enc": [("lod", "item"), ("lod", "part"), ("lod", "tone"), ("text", "pay_text"), ("text", "short_text")],
                       "label": field_run("pay_text", size=12, bold=True) + field_run("short_text", size=11, bold=True)}),
    "Shift": shapes("Shift", "shift", 400, 452, {"enc": outline("channel"), "tip": ITEM_TIP},
                    {"enc": [("lod", "item"), ("lod", "part"), ("text", "shift_text")], "label": field_run("shift_text", size=11, bold=True)},
                    reflines=refline(0, "px", 200), extra=[line_style(GREY)]),
    "States": shapes("States", "states", 660, 456, {"enc": outline("tone"), "tip": tip([field_run("item", size=11, bold=True, color=DARK)], [field_run("tone", size=10, color=DARK)])},
                     {"enc": [("lod", "item"), ("lod", "part"), ("lod", "tone"), ("text", "on_name"), ("text", "off_name")],
                      "label": field_run("on_name", size=11, bold=True, color=BG) + field_run("off_name", size=11, bold=True, color=SOFT)}),
}
gap = lambda n: "".join(run("\u00c6\n", 10) for _ in range(n))
RULE_TIP = tip([field_run("item", size=11, bold=True, color=DARK)], [field_run("channel", size=10, color=DARK), run(" ROAS: ", 10, DARK), field_run("above", size=10, bold=True, color=DARK), field_run("below", size=10, bold=True, color=DARK)])
SHEETS["ROAS by rule"] = worksheet("ROAS by rule", "rules", f"({ref('ratio')} + {ref('ratio2')})", ref("x"),
    [pane("Automatic", pid=0),
     pane("Line", [("color", "channel"), ("lod", "order")], axis=("y", "ratio"), pid=1, size="2.2", tooltip=RULE_TIP),
     pane("Circle", [("color", "channel"), ("lod", "order"), ("lod", "item"), ("text", "above"), ("text", "below")], axis=("y", "ratio2"), pid=2, size="1.8",
          label=field_run("above", size=13, bold=True) + gap(3) + field_run("below", size=13, bold=True), halign="center", valign="center", tooltip=RULE_TIP)],
    axis=[axis_range("x", "cols", .6, 3.4), axis_range("ratio", "rows", 1.45, 2.25), axis_range("ratio2", "rows", 1.45, 2.25, fold="true", synchronized="true"),
          hide_axis("x", "cols"), hide_axis("ratio", "rows"), hide_axis("ratio2", "rows")],
    fields=["ratio", "ratio2", "x", "channel", "order", "item", "above", "below"])
SHEETS["Platform claims"] = worksheet("Platform claims", "claims", ref("n"), ref("order"),
    [pane("Bar", [("color", "tone"), ("text", "claim_name"), ("tooltip", "money_text")], label=field_run("claim_name", size=11, bold=True, color=BG), size="1.5", halign="center", valign="center",
          tooltip=tip([field_run("tone", size=11, bold=True, color=DARK)], [field_run("money_text", size=10, color=DARK)]))],
    extra=[hide_header("order")], axis=[axis_range("n", "rows", 0, 155000), hide_axis("n", "rows"), NO_AXIS_LINE], fields=["n", "order", "tone", "claim_name", "money_text"])

# ====================== dashboards (1300 x 760, floating objects) ======================
W, H = 1300, 760
PAGES = [("Return", "Which ads pay for themselves?", "bg-return"), ("Credit", "Who really made the sale?", "bg-credit"), ("Test", "How do we find out for real?", "bg-test")]


class Page:
    def __init__(self, index):
        self.index, self.zones, self.sheets, self.next = index, [], [], 2
        self.image(PAGES[index][2], 0, 0, W, H)
        self.text(30, 14, 800, 54, run(PAGES[index][1], 22, WHITE, True))
        self.text(30, 732, 480, 26, run("Cedar Hollow Coffee Kits. Fictional company, synthetic data.", 8, SOFT))
        for i, (target, *_) in enumerate(PAGES):
            self.button(target, 436 + i * 143, i == index)

    def zone(self, x, y, w, h, attrs="", inner="", bg=None):
        px = lambda v, total: round(v * 100000 / total)
        style = [fmt("border-color", "#000000"), fmt("border-style", "none"), fmt("border-width", "0"), fmt("margin", "0"), fmt("padding", "0")]
        if bg:
            style.append(fmt("background-color", bg))
        self.zones.append(f"<zone h='{px(h, H)}' id='{self.next}' {attrs} w='{px(w, W)}' x='{px(x, W)}' y='{px(y, H)}'>{inner}"
                          f"<zone-style>{''.join(style)}</zone-style></zone>")
        self.next += 1

    def text(self, x, y, w, h, *runs, align="left"):
        code = {"left": "0", "center": "1", "right": "2"}[align]
        inner = "".join(r.replace("<run", f"<run fontalignment='{code}'", 1) for r in runs)
        self.zone(x, y, w, h, "type-v2='text'", f"<formatted-text>{inner}</formatted-text>")

    def image(self, name, x, y, w, h):
        self.zone(x, y, w, h, f"is-centered='1' is-scaled='1' param='Image/{name}.png' type-v2='bitmap'")

    def sheet(self, name, x, y, w, h):
        self.sheets.append(name)
        self.zone(x, y, w, h, f"name={quoteattr(name)} show-title='false'")

    def button(self, target, x, active):
        """A see-through button over the menu drawn in the background; wide, because Tableau shortens captions early."""
        self.zone(x, 682, 142, 46, "type-v2='dashboard-object'",
                  f"<button action='tabdoc:goto-sheet window-id=&quot;{uid('window ' + target)}&quot;' button-type='text'><button-visual-state>"
                  f"<caption>{target}</caption><button-caption-font-style fontcolor='{BG if active else WHITE}' fontname='{FONT}' fontsize='10' bold='{'true' if active else 'false'}'/>"
                  f"{fmt('background-color', '#00000000')}</button-visual-state></button>")

    def xml(self):
        name = PAGES[self.index][0]
        param = self.index == 0
        root = "<zone h='100000' id='1' type-v2='layout-basic' w='100000' x='0' y='0'><zone-style>" + fmt("background-color", BG) + "</zone-style></zone>"
        control = rule("parameter-ctrl", fmt("color", WHITE), fmt("background-color", TRACK), fmt("font-size", "11"), fmt("font-family", FONT)) if param else ""
        sources = ("<datasources><datasource name='Parameters'/></datasources>"
                   f"<datasource-dependencies datasource='Parameters'>{MONTH_PARAM}</datasource-dependencies>") if param else ""
        return f"""<dashboard name='{name}'><style>{rule('table', fmt('background-color', BG))}{control}</style>
<size maxheight='{H}' maxwidth='{W}' minheight='{H}' minwidth='{W}' sizing-mode='fixed'/>
{sources}<zones>{root}{''.join(self.zones)}</zones><simple-id uuid='{uid('dashboard ' + name)}'/></dashboard>"""


def build_pages():
    one, two, three = Page(0), Page(1), Page(2)
    title = lambda page, x, y, w, content, align="left": page.text(x, y, w, 30, run(content, 10, SOFT), align=align)
    # Return
    one.zone(1096, 28, 170, 30, "mode='compact' param='[Parameters].[Month]' show-title='false' type-v2='paramctrl'", bg=TRACK)
    title(one, 40, 104, 284, "Every $1 of ads brought back", "center")
    one.sheet("Ring", 62, 132, 240, 240)
    one.text(122, 283, 120, 28, run("in margin", 10, SOFT), align="center")
    for y, label in ((388, "Sales credited"), (426, "Margin on them"), (464, "Spent on ads")): one.text(54, y, 134, 30, run(label, 9, SOFT))
    one.sheet("Money", 186, 384, 118, 114)
    one.text(54, 528, 100, 32, run("Left over", 10, WHITE, True)); one.sheet("Left over", 150, 520, 154, 46)
    for y, label in ((580, "Search"), (608, "Social")): one.text(54, y, 90, 28, run(label, 10, SOFT))
    one.sheet("By channel", 178, 578, 126, 56)
    title(one, 374, 104, 420, "Margin back for each $1, by campaign")
    one.sheet("Campaign rings", 378, 148, 612, 84)
    one.sheet("Margin per dollar", 378, 276, 612, 350)
    for i, c in enumerate(CAMPAIGNS):
        x = 428 + 99 * i
        one.image("icon-" + c.lower().replace(" ", "-"), x - 39, 151, 78, 78)
        first, _, rest = c.partition(" ")
        one.text(x - 56, 233, 112, 52, run(first, 9, WHITE, True), *([run("\u00c6\n", 9), run(rest, 9, WHITE, True)] if rest else []), align="center")
    one.text(764, 612 - UNIT - 27, 220, 24, run("Pays for itself: $1.00", 10, WHITE), align="right")
    one.sheet("ROAS", 378.5, 626, 594, 24)
    one.text(1042, 104, 220, 30, run("New customer at 90 days", 9, SOFT))
    one.sheet("Payback", 1040, 180, 212, 456)
    for i, p in enumerate(F["payback"]):
        y = 186 + 236 * i
        one.text(1042, y - 24, 150, 36, run(p["channel"], 15, WHITE, True))
        one.text(1042, y + 18, 124, 26, run("Cost to win", 9, SOFT)); one.text(1042, y + 78, 124, 26, run("Margin earned", 9, SOFT))
    one.text(870, 732, 400, 26, run("Sales credited to the last click within 30 days", 8, SOFT), align="right")
    # Credit
    two.text(1100, 26, 170, 32, run("Nov 2026", 12, SOFT), align="right")
    title(two, 58, 104, 460, "Change the rule and the lead disappears")
    two.text(58, 128, 460, 28, run("Sales credited per $1 of ads (ROAS)", 9, SOFT))
    two.sheet("ROAS by rule", 64, 166, 460, 420)
    r = F["rules"].assign(roas=lambda d: d.credited_revenue / d.spend).query("credit_rule == 'Last click, 30 days'").set_index("channel").roas
    for ch, color in (("Search", WHITE), ("Social", VIOLET)):
        two.text(34, 166 + (2.25 - r[ch]) / .8 * 420 - 15, 82, 30, run(ch, 10, color, True), align="right")
    for x, a, b in ((130, "Last click", "gets it all"), (294, "Shared", "equally"), (458, "First click", "gets it all")):
        two.text(x - 70, 592, 140, 54, run(a, 10, WHITE, True), run("\u00c6\n", 10), run(b, 9, SOFT), align="center")
    title(two, 598, 104, 390, "Who opens the door, who closes the sale")
    two.text(598, 128, 390, 28, run("Credit gained or lost under first click", 9, SOFT))
    two.sheet("Shift", 586, 170, 400, 452)
    for i, s in enumerate(F["shift"].itertuples()):
        y = 196 + 78 * i - 14
        if s.move > 0: two.text(592, y, 182, 28, run(s.campaign, 10, WHITE), align="right")
        else: two.text(798, y, 182, 28, run(s.campaign, 10, WHITE))
    two.text(598, 626, 260, 28, run("\u25cf ", 12, WHITE), run("Search     ", 10, WHITE), run("\u25cf ", 12, VIOLET), run("Social", 10, WHITE))
    title(two, 1036, 104, 220, "If each platform"); title(two, 1036, 126, 220, "graded itself")
    two.sheet("Platform claims", 1030, 214, 220, 356)
    claimed = sum(F["claims"].values()); counted = F["monthly"].query("month == '2026-11'").revenue.sum()
    height = lambda v: 570 - v / 155000 * 356
    for x, v, label in ((1085, claimed, "They claim"), (1195, counted, "Counted once")):
        two.text(x - 55, height(v) - 40, 110, 38, run(f"${v / 1000:.0f}K", 15, WHITE, True), align="center")
        two.text(x - 61, 574, 122, 28, run(label, 9, SOFT), align="center")
    two.text(1030, 612, 220, 34, run(f"{claimed / counted * 100 - 100:.0f}% too much", 14, WHITE, True), align="center")
    # Test
    title(three, 58, 104, 640, "Turn Social ads off in half the states, then compare")
    three.sheet("States", 84, 150, 660, 456)
    on = sum(not s["off"] for s in F["states"])
    three.text(88, 616, 560, 30, run("\u25a0 ", 13, VIOLET), run(f"Ads on: {on} states       ", 10, WHITE), run("\u25a1 ", 13, GREY), run(f"Ads off: {len(F['states']) - on} states", 10, WHITE))
    three.text(838, 94, 170, 44, run("8 weeks", 19, WHITE, True)); three.text(1010, 104, 232, 30, run("Jan 11 to Mar 7, 2027", 11, SOFT), align="right")
    for i in range(8): three.text(842 + i * 50, 157, 44, 30, run(str(i + 1), 12, BG, True), align="center")
    three.text(838, 212, 400, 30, run("Measure all store sales, by state", 11, SOFT))
    title(three, 838, 300, 410, "Agree on the answer before the test")
    three.text(838, 322, 400, 26, run("Extra sales caused by each $1 of ads", 9, SOFT))
    lo, hi = F["cut_below"], F["scale_above"]; at = lambda v: 842 + v / 4.4 * 396
    three.text(at(BREAK_EVEN) - 100, 345, 200, 24, run(f"Break-even ${BREAK_EVEN:.2f}", 9, WHITE), align="center")
    for a, b, label, color in ((0, lo, "Cut", BG), (lo, hi, "Keep testing", WHITE), (hi, 4.4, "Spend more", BG)):
        three.text((at(a) + at(b)) / 2 - 60, 392, 120, 30, run(label, 9, color, True), align="center")
    for v in (lo, hi): three.text(at(v) - 45, 438, 90, 32, run(f"${v:.2f}", 12, WHITE, True), align="center")
    title(three, 838, 528, 200, "In January")
    for i, (a, b) in enumerate((("Let holiday", "ads end"), ("Keep Search", "as it is"), ("Test Social", "first"))):
        three.text(877 + i * 142, 576, 118, 50, run(a, 8, WHITE, True), run("\u00c6\n", 8), run(b, 8, WHITE, True))
    return [one, two, three]


def windows(pages):
    cards = ("<cards><edge name='left'><strip size='160'><card type='pages'/><card type='filters'/><card type='marks'/></strip></edge>"
             "<edge name='top'><strip size='2147483647'><card type='columns'/></strip><strip size='2147483647'><card type='rows'/></strip>"
             "<strip size='31'><card type='title'/></strip></edge></cards>")
    out = ""
    for i, page in enumerate(pages):
        name = PAGES[i][0]
        views = "".join(f"<viewpoint name={quoteattr(s)}><zoom type='entire-view'/></viewpoint>" for s in page.sheets)
        top = " maximized='true'" if i == 0 else ""
        out += f"<window class='dashboard'{top} name='{name}'><viewpoints>{views}</viewpoints><active id='-1'/><simple-id uuid='{uid('window ' + name)}'/></window>"
    out += "".join(f"<window class='worksheet' hidden='true' name={quoteattr(n)}>{cards}<simple-id uuid='{uid('window ' + n)}'/></window>" for n in SHEETS)
    return f"<windows source-height='30'>{out}</windows>"


def palette(field, mapping):
    maps = "".join(f"<map to='{c}'><bucket>&quot;{v}&quot;</bucket></map>" for v, c in mapping.items())
    return f"<encoding attr='color' field='{inst(field)[0]}' type='palette'>{maps}</encoding>"


def workbook():
    kinds = {"string": ("129", "Count"), "integer": ("20", "Sum"), "real": ("5", "Sum")}
    metadata = "".join(
        f"<metadata-record class='column'><remote-name>{c}</remote-name><remote-type>{kinds[t][0]}</remote-type><local-name>[{c}]</local-name>"
        f"<parent-name>[Extract]</parent-name><remote-alias>{c}</remote-alias><ordinal>{i}</ordinal><local-type>{t}</local-type>"
        f"<aggregation>{kinds[t][1]}</aggregation><contains-null>true</contains-null></metadata-record>" for i, (c, _, t) in enumerate(COLS))
    yes_no = {"Yes": LIME, "No": GREY, "No ads": TRACK}
    tones = {"Back": LIME, "Not back": TRACK, "Cost": GREY, "Margin": LIME, "Search": WHITE, "Social": VIOLET, "Counted once": LIME, "Ads on": VIOLET, "Ads off": GREY}
    colors = palette("status", yes_no) + palette("tone", tones) + palette("channel", {"Search": WHITE, "Social": VIOLET})
    pages = build_pages()
    colored = "".join(inst(f)[1] for f in ("status", "tone", "channel"))
    return f"""<?xml version='1.0' encoding='utf-8' ?>
<workbook locale='en_US' original-version='18.1' source-build='2024.1.0 (20241.24.0312.1557)' source-platform='win' version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>
<document-format-change-manifest>{''.join(f'<{f} />' for f in FEATURES)}</document-format-change-manifest>
<preferences><preference name='ui.encoding.shelf.height' value='24'/><preference name='ui.shelf.height' value='26'/></preferences>
<datasources><datasource hasconnection='false' inline='true' name='Parameters' version='18.1'><aliases enabled='yes'/>{MONTH_PARAM}</datasource>
<datasource caption='Marketing return' inline='true' name='{DS}' version='18.1'>
<connection class='federated'><named-connections><named-connection caption='{NAME}' name='hyper.marketingreturn'>
<connection authentication='auth-none' author-locale='en_US' class='hyper' dbname='Data/{NAME}.hyper' default-settings='yes' schema='Extract' sslmode='' tablename='Extract' username='tableau_internal_user'/>
</named-connection></named-connections>
<relation connection='hyper.marketingreturn' name='Extract' table='[Extract].[Extract]' type='table'/>
<metadata-records>{metadata}</metadata-records></connection>
<aliases enabled='yes'/>
{''.join(column_xml(c) for c, *_ in COLS)}{''.join(column_xml(c) for c in CALCS)}{colored}
<layout dim-ordering='alphabetic' dim-percentage='0.5' measure-ordering='alphabetic' measure-percentage='0.4' show-structure='true'/>
<style><style-rule element='mark'>{colors}</style-rule></style>
</datasource></datasources>
<worksheets>{''.join(SHEETS.values())}</worksheets>
<dashboards>{''.join(p.xml() for p in pages)}</dashboards>
{windows(pages)}
</workbook>
"""


if __name__ == "__main__":
    data = build_rows()
    out = ROOT / "tableau" / f"{NAME}.twbx"
    with tempfile.TemporaryDirectory() as tmp:
        hyper = Path(tmp) / f"{NAME}.hyper"
        write_hyper(hyper, data)
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"{NAME}.twb", workbook())
            z.write(hyper, f"Data/{NAME}.hyper")
            for icon in sorted((ROOT / "tableau/images").glob("*.png")):
                z.write(icon, f"Image/{icon.name}")
    print(f"{out.relative_to(ROOT)} written, {len(data):,} rows")
