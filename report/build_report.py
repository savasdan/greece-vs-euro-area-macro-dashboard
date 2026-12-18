#!/usr/bin/env python3
"""Builds the PBIR definition of the report "ECB Macro" into report/ECB_Macro.Report/.
Run from anywhere: python3 report/build_report.py   (local files only, nothing is uploaded)
Greece is always blue, the comparison country always amber; other series use neutral colours."""
import json, os, sys

DEFAULT_COMPARE = sys.argv[1] if len(sys.argv) > 1 else "Euro area"   # preselected comparison country
MODEL_ID = os.environ.get("ECB_MODEL_ID", "{{MODEL_ID}}")   # item id of sm_ecb_macro in your workspace
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ECB_Macro.Report")
S = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
GR, CMP, DARK, GREY, LIGHT, RED = "#0D5EAF", "#F2A900", "#3F4650", "#8A939E", "#B8BEC6", "#D9534F"
TEXT, MUTED, BORDER, GRID = "#252B33", "#5F6874", "#DDE1E6", "#ECEEF1"
M, Q, A, D, I, C, DT, CC = ("fact_macro_monthly", "fact_macro_quarterly", "fact_macro_annual", "fact_rates_daily",
                            "dim_indicator", "dim_country", "dim_date", "dim_compare_country")
# Semibold is not installed on Macs: name the Power BI web font and fallbacks too, or browsers fall back to a serif font
SEMIBOLD = "'Segoe UI Semibold', wf_segoe-ui_semibold, helvetica, arial, sans-serif"
files = {}

# ---------- small expression helpers ----------
lit = lambda v: {"expr": {"Literal": {"Value": v}}}
def v(x):
    if isinstance(x, bool): return lit("true" if x else "false")
    if isinstance(x, int): return lit(f"{x}L")
    if isinstance(x, float): return lit(f"{x}D")
    if isinstance(x, str) and x.startswith("#"): return {"solid": {"color": lit(f"'{x}'")}}
    if isinstance(x, str): return lit("'" + x.replace("'", "''") + "'")
    return x
def obj(selector=None, **p):
    o = {"properties": {k: v(x) for k, x in p.items()}}
    if selector: o["selector"] = selector
    return o
def col(t, c, alias=False): return {"Column": {"Expression": {"SourceRef": {"Source" if alias else "Entity": t}}, "Property": c}}
def mea(t, m): return {"Measure": {"Expression": {"SourceRef": {"Entity": t}}, "Property": m}}
def mtext(t, m): return {"expr": mea(t, m)}
def proj(t, name, label=None, kind="m"):
    p = {"field": (mea if kind == "m" else col)(t, name), "queryRef": f"{t}.{name}", "nativeQueryRef": name}
    if label: p["displayName"] = label
    if kind == "c": p["active"] = True
    return p
def flt(t, c, vals, n=[0]):
    n[0] += 1
    # Hidden and locked: these filters define what each visual shows, so readers must not be able to clear them.
    return {"name": f"fx{n[0]:03d}", "field": col(t, c), "type": "Categorical",
            "isHiddenInViewMode": True, "isLockedInViewMode": True,
            "filter": {"Version": 2, "From": [{"Name": "t", "Entity": t, "Type": 0}],
                       "Where": [{"Condition": {"In": {"Expressions": [col("t", c, True)],
                                  "Values": [[{"Literal": {"Value": x if x in ("true", "false") else f"'{x}'"}}] for x in vals]}}}]}}
ind = lambda *k: flt(I, "indicator_key", k)

# ---------- visual builders ----------
class Page:
    def __init__(s, name, title, subtitle, note, compare=True):
        s.name, s.n, s.group = name, 0, None
        s.dir = f"definition/pages/{name}"
        files[f"{s.dir}/page.json"] = {"$schema": S + "page/2.1.0/schema.json", "name": name, "displayName": title,
            "displayOption": "FitToPage", "height": 720, "width": 1280,
            "objects": {"background": [obj(color="#FFFFFF", transparency=0.0)]}}
        s.text([(title, 20, True, TEXT), (subtitle, 11, False, MUTED)], 18, 12, 780 if compare else 1030, 66, "header")
        s.slicers(compare)
        s.text([(note, 8.5, False, MUTED)], 18, 684, 880, 26, "note")
        s.card(M, "Data Loaded Label", 1050, 684, 210, 26, size=8.5, color=MUTED, bold=False, name="loaded")
    def add(s, vis, x, y, w, h, name=None, filters=None):
        s.n += 1
        name = f"{s.name}_{name or 'v%02d' % s.n}"
        j = {"$schema": S + "visualContainer/2.7.0/schema.json", "name": name,
             "position": {"x": x, "y": y, "z": s.n * 1000, "width": w, "height": h, "tabOrder": s.n * 1000}}
        j.update(vis)
        if s.group: j["parentGroupName"] = s.group
        if filters: j["filterConfig"] = {"filters": filters}
        files[f"{s.dir}/visuals/{name}/visual.json"] = j
        return name
    def text(s, lines, x, y, w, h, name=None, frame=False):
        par = [{"textRuns": [{"value": t, "textStyle": {"fontFamily": "Segoe UI", "fontSize": f"{z}pt", "color": c,
                **({"fontWeight": "bold"} if b else {})}}]} for t, z, b, c in lines]
        return s.add({"visual": {"visualType": "textbox", "objects": {"general": [{"properties": {"paragraphs": par}}]},
                "visualContainerObjects": box(frame), "drillFilterOtherVisuals": True}}, x, y, w, h, name)
    def slicers(s, compare):
        base = lambda t, c, o: {"visual": {"visualType": "slicer",
            "query": {"queryState": {"Values": {"projections": [proj(t, c, None, "c")]}}}, "objects": o,
            "visualContainerObjects": box(False), "syncGroup": {"groupName": c, "fieldChanges": True, "filterChanges": True},
            "drillFilterOtherVisuals": True}}
        head = lambda t: [obj(show=True, text=t, textSize=9.0, fontColor=MUTED, fontFamily="Segoe UI")]
        s.add(base(DT, "date", {"data": [obj(mode="Between")], "header": head("Period"), "slider": [obj(show=False)],
              "date": [obj(textSize=9.0, fontColor=TEXT)]}), 862 if compare else 1064, 10, 190, 70, "date")
        if not compare: return
        o = {"data": [obj(mode="Dropdown")], "header": head("Compare Greece with"),
             "selection": [obj(singleSelect=True, strictSingleSelect=True)], "items": [obj(textSize=9.0, fontColor=TEXT)],
             "general": [{"properties": {"filter": {"filter": flt(CC, "country_name", [DEFAULT_COMPARE])["filter"]}}}]}
        f = flt(CC, "country_code", ["GR", "B0"])   # hidden options: Greece itself, and B0 = EU (changing composition), which has inflation only
        f["filter"]["Where"][0]["Condition"] = {"Not": {"Expression": f["filter"]["Where"][0]["Condition"]}}
        s.add(base(CC, "country_name", o), 1062, 10, 194, 70, "compare", [f])
    def card(s, t, m, x, y, w, h, size=20.0, color=TEXT, dec=None, filters=None, title=None, bold=True, name=None, tsize=9.0, frame=False):
        lab = dict(color=color, fontSize=float(size), fontFamily=SEMIBOLD if bold else "Segoe UI", labelDisplayUnits=1.0)
        if dec is not None: lab["labelPrecision"] = dec
        return s.add({"visual": {"visualType": "card", "query": {"queryState": {"Values": {"projections": [proj(t, m)]}}},
            "objects": {"labels": [obj(**lab)], "categoryLabels": [obj(show=False)]},
            "visualContainerObjects": box(frame, title, size=tsize, align="center", color=MUTED, bold=False), "drillFilterOtherVisuals": True}},
            x, y, w, h, name, filters)
    def chart(s, kind, title, axis, series, x, y, w, h, filters, dec=1, sub=None, legend=None, legendcol=None, colors=None,
              extra=None, spark=False, sort=None, widths=None, labels=False):
        """series: (table, measure, label, colour). legendcol: (table, column) with colors {value: colour}."""
        at, ac = axis
        bar = kind == "clusteredBarChart"; line = kind == "lineChart"
        qs = {"Category": {"projections": [proj(at, ac, None, "c")]}, "Y": {"projections": [proj(t, m, l) for t, m, l, _ in series]}}
        dp, ls = [], []
        if legendcol:
            lt, lc = legendcol; qs["Series"] = {"projections": [proj(lt, lc, None, "c")]}
            for val, c in colors.items():
                sel = {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": col(lt, lc), "Right": {"Literal": {"Value": f"'{val}'"}}}}}]}
                dp.append(obj(sel, fill=c))
                if line: ls.append(obj(sel, strokeWidth=(widths or {}).get(val, 2)))
        else:
            for t, m, l, c in series:
                if isinstance(c, dict): dp.append(c); continue
                dp.append(obj({"metadata": f"{t}.{m}"}, fill=c))
        o = {"dataPoint": dp}
        if line: o["lineStyles"] = [obj(strokeWidth=2, showMarker=False)] + ls
        show = legend if legend is not None else (len(series) > 1 or bool(legendcol))
        o["legend"] = [obj(show=bool(show and not spark), position="Top", showTitle=False, fontSize=9.0, labelColor=MUTED, fontFamily="Segoe UI")]
        if spark:
            o["categoryAxis"] = [obj(show=False)]; o["valueAxis"] = [obj(show=False, gridlineShow=False)]
        else:
            ca = dict(show=True, showAxisTitle=False, fontSize=9.0, labelColor=MUTED, gridlineShow=False)
            if ac in ("date", "month_date"): ca["axisType"] = "Scalar"
            if ac in ("year",): ca["axisType"] = "Categorical"
            if bar: ca.update(preferredCategoryWidth=12.0, maxMarginFactor=40)
            o["categoryAxis"] = [obj(**ca)]
            o["valueAxis"] = [obj(show=not labels, showAxisTitle=False, fontSize=9.0, labelColor=MUTED, gridlineShow=not labels,
                                  gridlineColor=GRID, labelDisplayUnits=1.0, labelPrecision=dec)]
        if labels: o["labels"] = [obj(show=True, fontSize=9.0, color=TEXT, labelDisplayUnits=1.0, labelPrecision=dec)]
        o.update(extra or {})
        qy = {"queryState": qs}
        if sort: qy["sortDefinition"] = {"sort": [{"field": sort[0], "direction": sort[1]}], "isDefaultSort": False}
        else: qy["sortDefinition"] = {"sort": [{"field": col(at, ac), "direction": "Ascending"}], "isDefaultSort": True}
        return s.add({"visual": {"visualType": kind, "query": qy, "objects": o,
            "visualContainerObjects": box(not spark, title, sub), "drillFilterOtherVisuals": True}}, x, y, w, h, None, filters)

    def table(s, title, sub, cols, x, y, w, h, filters):
        """cols: (table, name, label, kind, colour measure or None)."""
        o = {"total": [obj(totals=False)],
             "grid": [obj(gridVertical=False, gridHorizontal=True, gridHorizontalColor=GRID, rowPadding=7, outlineColor=GRID)],
             "columnHeaders": [obj(fontSize=9.0, fontColor=MUTED, backColor="#FFFFFF", fontFamily="Segoe UI")],
             "values": [obj(fontSize=10.0, fontColorPrimary=TEXT, fontColorSecondary=TEXT, backColorPrimary="#FFFFFF", backColorSecondary="#FFFFFF")]}
        for t, n, _, _, c in cols:
            if c: o["values"].append(obj({"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": f"{t}.{n}"}, fontColor={"solid": {"color": mtext(t, c)}}))
        return s.add({"visual": {"visualType": "tableEx", "query": {"queryState": {"Values": {"projections": [{k2: x for k2, x in proj(t, n, l, k).items() if k2 != "active"} for t, n, l, k, _ in cols]}}},
            "objects": o, "visualContainerObjects": box(True, title, sub), "drillFilterOtherVisuals": True}}, x, y, w, h, None, filters)

def box(frame, title=None, sub=None, size=11.0, align="left", color=TEXT, bold=True):
    o = {"background": [obj(show=frame, color="#FFFFFF", transparency=0.0)],
         "border": [obj(show=frame, color=BORDER, radius=6)], "dropShadow": [obj(show=False)],
         "visualHeader": [obj(show=frame)],
         "title": [obj(show=bool(title), **({"text": title, "fontSize": size, "fontColor": color, "bold": bold, "alignment": align,
                                              "fontFamily": "Segoe UI", "titleWrap": True} if title else {}))]}
    if sub: o["subTitle"] = [obj(show=True, text=sub, fontSize=9.0, fontColor=MUTED, fontFamily="Segoe UI", titleWrap=True)]
    if not frame: o["padding"] = [obj(top=0.0, bottom=0.0, left=4.0, right=4.0)]
    return o

# Two-country charts: one measure with the country name in the legend, so the legend shows the country picked in the slicer.
# Colours are fixed per name: Greece blue, every other country amber. Add a name here if a new country is loaded.
NAMES = ["Euro area", "Austria", "Belgium", "Bulgaria", "Croatia", "Cyprus", "Czechia", "Denmark", "Estonia", "Finland", "France",
         "Germany", "Hungary", "Ireland", "Italy", "Latvia", "Lithuania", "Luxembourg", "Malta", "Netherlands", "Poland", "Portugal",
         "Romania", "Slovakia", "Slovenia", "Spain", "Sweden", "EU (changing composition)", "European Union (27 countries, from 2020)",
         "Iceland", "Norway", "Switzerland", "United Kingdom", "Türkiye"]
VS = dict(legendcol=(C, "country_name"), colors={"Greece": GR, **{n: CMP for n in NAMES}})
pair = lambda t, n: [(t, f"{n} Value GR + Compare", "Value", GR)]
CMPSUB = mtext(CC, "Compare Label")
X0, FULL, GAP, TOP = 24, 1232, 12, 92
DATE = (DT, "date")
EAONLY = "Comparison data: all 27 EU countries, the euro area and the EU (27 countries)."

# ---------- 1 Overview ----------
p = Page("overview", "Overview", "Where does Greece stand today versus the comparison country?", EAONLY)
tw = (FULL - 4 * GAP) / 5; th = 236
def tile(i, title, key, gr, cm, period, spark, dec, single=None, cperiod=None):
    x = X0 + i * (tw + GAP); f = lambda: [ind(key)]; g = f"overview_tile{i+1}"
    files[f"{p.dir}/visuals/{g}/visual.json"] = {"$schema": S + "visualContainer/2.7.0/schema.json", "name": g,
        "position": {"x": x, "y": TOP, "z": 500 + i, "width": tw, "height": th, "tabOrder": 500 + i},
        "visualGroup": {"displayName": title, "groupMode": "ScaleMode"}}
    p.group = g
    p.text([(title, 11, True, TEXT)], 0, 0, tw, th, frame=True)
    if cm:
        p.card(*gr, 6, 40, tw / 2 - 8, 66, 22, GR, dec, f(), "Greece")
        p.card(*cm, tw / 2 + 2, 40, tw / 2 - 8, 66, 22, CMP, dec, f(), mtext(CC, "Compare Country Name"))
    else:
        p.card(*gr, 6, 40, tw - 12, 66, 22, single[1], dec, f(), single[0])
    if cm:   # each country has its own latest month: some publish later than Greece
        p.card(*period, 6, 108, tw / 2 - 8, 20, 9, MUTED, None, f(), bold=False)
        p.card(*cperiod, tw / 2 + 2, 108, tw / 2 - 8, 20, 9, MUTED, None, f(), bold=False)
    else:
        p.card(*period, 6, 108, tw - 12, 20, 9, MUTED, None, f(), bold=False)
    p.chart("lineChart", None, DATE, spark, 6, 132, tw - 12, 96, f(), spark=True, **(VS if cm else {}))
    p.group = None
sp = lambda t, n: [(t, f"{n} Value GR + Compare 24M", "Value", GR)]
tile(0, "Inflation (%)", "HICP_YOY", (M, "Latest Monthly Value GR"), (M, "Latest Monthly Compare Text"), (M, "Latest Month GR"), sp(M, "Monthly"), 1, cperiod=(M, "Latest Month Compare"))
tile(1, "Unemployment (%)", "UNEMP_RATE", (M, "Latest Monthly Value GR"), (M, "Latest Monthly Compare Text"), (M, "Latest Month GR"), sp(M, "Monthly"), 1, cperiod=(M, "Latest Month Compare"))
tile(2, "Real GDP growth, y/y (%)", "GDP_YOY", (Q, "Latest Quarterly Value GR"), (Q, "Latest Quarterly Compare Text"), (Q, "Latest Quarterly Period GR"), sp(Q, "Quarterly"), 1, cperiod=(Q, "Latest Quarterly Period Compare"))
tile(3, "10y spread vs Germany (bps)", "BOND_SPREAD_DE", (M, "Latest Monthly Value GR"), None, (M, "Latest Month GR"), [(M, "Monthly Value GR 24M", "Greece", GR)], 0, ("Greece", GR))
tile(4, "ECB deposit rate (%)", "ECB_DFR", (D, "Latest Daily Value EA"), None, (D, "Latest Daily Period"), [(M, "Monthly Value EA 24M", "ECB", DARK)], 2, ("Euro area", DARK))
y = TOP + th + GAP
p.chart("lineChart", mtext(CC, "Inflation Gap Title"), DATE, [(M, "Monthly GR vs Compare", "Gap (pp)", GR)], X0, y, FULL, 672 - y, [ind("HICP_YOY")], sub=CMPSUB)

# ---------- 2 Inflation ----------
p = Page("inflation", "Inflation", "Is Greek inflation converging to the euro area?", "CORE excludes energy, food, alcohol and tobacco. NEIG = non-energy industrial goods. Each component shows its own latest month.")
lw = 816; hw = (lw - GAP) / 2; h = (580 - GAP) / 2; rx = X0 + lw + GAP; rw = FULL - lw - GAP
p.chart("lineChart", "HICP inflation, annual rate (%)", DATE, pair(M, "Monthly"), X0, TOP, lw, h, [ind("HICP_YOY")], sub=CMPSUB, **VS)
p.chart("clusteredColumnChart", mtext(CC, "Inflation Gap Title"), DATE, [(M, "Monthly GR vs Compare", "Gap (pp)", GR)], X0, TOP + h + GAP, hw, h, [ind("HICP_YOY")], sub=CMPSUB)
p.chart("clusteredBarChart", "Components, latest month (%)", (I, "sub_item"), [(M, "Latest Monthly Value GR + Compare", "Value", GR)],
        X0 + hw + GAP, TOP + h + GAP, hw, h, [flt(I, "indicator_code", ["HICP_COMP_YOY"])], sub=CMPSUB, labels=True, sort=(mea(M, "Latest Monthly Value GR + Compare"), "Descending"), **VS)
p.card(M, "Latest Month GR", rx, TOP, rw, 64, 16, TEXT, None, [ind("HICP_YOY")], "Latest month", frame=True)
rule = obj({"data": [{"dataViewWildcard": {"matchingOption": 1}}]}, fill={"solid": {"color": {"expr": mea(M, "Highlight Color GR")}}})
p.chart("clusteredBarChart", "Euro area countries, latest month (%)", (C, "country_name"), [(M, "Latest Monthly Value", "Inflation (%)", rule)],
        rx, TOP + 64 + GAP, rw, 580 - 64 - GAP, [ind("HICP_YOY"), flt(C, "is_aggregate", ["false"]), flt(C, "is_euro_area", ["true"])],
        labels=True, sort=(mea(M, "Latest Monthly Value"), "Descending"))

# ---------- 3 Monetary policy & banks ----------
p = Page("policy", "Monetary policy & banks", "How fast did ECB decisions reach Greek borrowers?",
         "Bank rates: euro area countries only. Bulgaria starts in 2026 and Croatia in 2023, when they joined the euro.")
q4 = (FULL - 3 * GAP) / 4; t3 = (FULL - 2 * GAP) / 3
NM = {"ECB deposit facility rate": DARK, "ECB main refinancing operations rate": GREY, "Euro short-term rate (€STR)": RED}
p.chart("lineChart", "ECB rates and €STR, daily (%)", DATE, [(D, "Daily Value", "Rate", DARK)], X0, TOP, 2 * q4 + GAP, h, [ind("ECB_DFR", "ECB_MRO", "ESTR")], legendcol=(I, "indicator_name"), colors=NM)
p.chart("lineChart", "Euribor 3-month (%)", DATE, [(M, "Monthly Value EA", "Euribor 3M", DARK)], X0 + 2 * (q4 + GAP), TOP, q4, h, [ind("EURIBOR_3M")])
p.chart("lineChart", "Real deposit rate (%)", DATE, [(M, "Monthly Value EA", "Real deposit rate", DARK)], X0 + 3 * (q4 + GAP), TOP, q4, h, [ind("REAL_DFR")], sub="ECB deposit rate minus euro area inflation")
for k, (t, key) in enumerate([("Mortgage rate (%)", "MIR_MORTGAGE_NB"), ("Business loan rate (%)", "MIR_NFC_NB"), ("Mortgage spread over DFR (pp)", "MORTGAGE_SPREAD_DFR")]):
    p.chart("lineChart", t, DATE, pair(M, "Monthly"), X0 + k * (t3 + GAP), TOP + h + GAP, t3, h, [ind(key)], sub=CMPSUB, **VS)

# ---------- 4 Bonds & public finances ----------
p = Page("bonds", "Bonds & public finances", "Do markets trust Greece again?",
         "Bond yields: euro area countries only. Debt and balance: all 27 EU countries, the euro area and the EU (27 countries).")
w2 = (FULL - GAP) / 2; x2 = X0 + w2 + GAP; y2 = TOP + h + GAP
# Greece and its four fixed peers, plus the country picked in the slicer (amber). Line charts ignore colour measures per
# series, so a fixed peer keeps its own grey when it is picked; the subtitle (Bond Chart Label) says it is already shown.
BC = {**{n: CMP for n in NAMES}, "Greece": GR, "Germany": DARK, "Italy": GREY, "Spain": LIGHT, "Portugal": "#A89F91"}
p.chart("lineChart", "10-year government bond yields (%)", DATE, [(M, "Monthly Value Bond Peers + Compare", "Yield", GR)], X0, TOP, w2, h,
        [ind("BOND_10Y")], sub=mtext(M, "Bond Chart Label"), legendcol=(C, "country_name"), colors=BC, widths={"Greece": 3})
ig = {"xAxisReferenceLine": [obj({"id": "1"}, show=True, displayName="Investment grade (2023)", value=lit("datetime'2023-10-20T00:00:00'"),
      lineColor=GREY, transparency=0.0, style="dashed", position="back", dataLabelShow=True, dataLabelText="Name", dataLabelColor=MUTED,
      dataLabelHorizontalPosition="left", dataLabelVerticalPosition="above")]}
p.chart("lineChart", "Spread vs Germany (bps)", DATE, [(M, "Monthly Value GR", "Greece", GR)], x2, TOP, w2, h, [ind("BOND_SPREAD_DE")], dec=0, extra=ig, sub="Greek minus German 10-year yield")
p.chart("clusteredColumnChart", "Government debt (% of GDP)", (DT, "year"), pair(A, "Annual"), X0, y2, w2, h, [ind("GOV_DEBT")], dec=0, sub=CMPSUB, **VS)
p.chart("clusteredColumnChart", "Budget balance (% of GDP)", (DT, "year"), pair(A, "Annual"), x2, y2, w2, h, [ind("GOV_BALANCE")], sub=CMPSUB, **VS)

# ---------- 5 Growth & jobs ----------
p = Page("growth", "Growth & jobs", "Is Greece catching up?", EAONLY)
p.chart("clusteredColumnChart", "Real GDP growth, y/y (%)", (DT, "year_quarter"), pair(Q, "Quarterly"), X0, TOP, FULL, h, [ind("GDP_YOY")], sub=CMPSUB, **VS)
p.chart("lineChart", "Unemployment rate (%)", DATE, pair(M, "Monthly"), X0, y2, t3, h, [ind("UNEMP_RATE")], sub=CMPSUB, **VS)
p.chart("lineChart", mtext(CC, "Unemployment Gap Title"), DATE, [(M, "Monthly GR vs Compare", "Gap (pp)", GR)], X0 + t3 + GAP, y2, t3, h, [ind("UNEMP_RATE")], sub=CMPSUB)
p.chart("lineChart", "Youth unemployment, under 25 (%)", DATE, pair(M, "Monthly"), X0 + 2 * (t3 + GAP), y2, t3, h, [ind("UNEMP_YOUTH")], sub=CMPSUB, **VS)

# ---------- 6 Exchange rates ----------
p = Page("fx", "Exchange rates", "A stronger euro makes imports like energy (priced in dollars) cheaper, but Greece more expensive for visitors from the US and UK.", "ECB reference rates: units of foreign currency per 1 euro. A rising line means a stronger euro.", compare=False)
p.chart("lineChart", "EUR/USD (daily)", DATE, [(D, "Daily Value", "EUR/USD", DARK)], X0, TOP, FULL - 220 - GAP, h, [ind("FX_SPOT_USD")], dec=2)
cx = X0 + FULL - 220
p.card(D, "Latest Daily Value", cx, TOP, 220, (h - GAP) / 2, 26, DARK, 4, [ind("FX_SPOT_USD")], "Latest EUR/USD", tsize=11.0, frame=True)
p.card(D, "Latest Daily Period", cx, TOP + (h + GAP) / 2, 220, (h - GAP) / 2, 16, DARK, None, [ind("FX_SPOT_USD")], "Reference date", tsize=11.0, frame=True)
p.table("The euro vs 4 currencies", "Latest rates, not affected by Period", [(I, "sub_item", "1 euro in", "c", None), (D, "FX Latest", "Latest", "m", None),
        (D, "FX Change 1M", "1 month", "m", "FX Change 1M Color"), (D, "FX Change 12M", "12 months", "m", "FX Change 12M Color")],
        X0, y2, q4, h, [ind("FX_SPOT_USD", "FX_SPOT_GBP", "FX_SPOT_CHF", "FX_SPOT_JPY")])
for k, (cur, dec) in enumerate([("GBP", 2), ("CHF", 2), ("JPY", 0)], 1):
    p.chart("lineChart", f"EUR/{cur} (monthly average)", (M, "month_date"), [(M, "Monthly Value EA", f"EUR/{cur}", DARK)], X0 + k * (q4 + GAP), y2, q4, h, [ind(f"FX_SPOT_AVG_{cur}")], dec=dec)

# ---------- report-level files ----------
TH = "ECB_Macro_Theme.json"
files[f"StaticResources/RegisteredResources/{TH}"] = {"name": "ECB Macro", "dataColors": [GR, CMP, GREY, LIGHT, "#5B8DCB", RED],
    "background": "#FFFFFF", "foreground": TEXT, "tableAccent": GR,
    "textClasses": {k: {"fontFace": "Segoe UI", "color": TEXT} for k in ("label", "title", "callout", "header")}}
ver = {"visual": "2.7.0", "page": "2.1.0", "report": "3.2.0"}
files["definition/report.json"] = {"$schema": S + "report/3.2.0/schema.json",
    "themeCollection": {"customTheme": {"name": TH, "reportVersionAtImport": ver, "type": "RegisteredResources"}},
    "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources", "items": [{"name": TH, "path": TH, "type": "CustomTheme"}]}],
    "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True}}
files["definition/version.json"] = {"$schema": S + "versionMetadata/1.0.0/schema.json", "version": "2.0.0"}
order = ["overview", "inflation", "policy", "bonds", "growth", "fx"]
files["definition/pages/pages.json"] = {"$schema": S + "pagesMetadata/1.0.0/schema.json", "pageOrder": order, "activePageName": "overview"}
files["definition.pbir"] = {"$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json",
    "version": "4.0", "datasetReference": {"byConnection": {"connectionString": f"semanticmodelid={MODEL_ID}"}}}
for path, j in files.items():
    f = os.path.join(OUT, path); os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, "w", encoding="utf-8") as fh: json.dump(j, fh, indent=2, ensure_ascii=False)
print(len(files), "files ->", OUT)
# Files left from an earlier build would still be uploaded (e.g. a removed visual on top of a new one): move them away first.
for d, _, fs in os.walk(os.path.join(OUT, "definition")):
    for n in fs:
        r = os.path.relpath(os.path.join(d, n), OUT)
        if n.endswith(".json") and r not in files: print("STALE, remove before uploading:", r)
