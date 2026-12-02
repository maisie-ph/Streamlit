"""./run.sh   (or: python -m streamlit run app.py)"""
import os

import duckdb
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

from useful_functions import colors, graph_style, timeline

MAX_NODES = 500   # the graph stops growing beyond this, so the browser never gets overloaded

st.set_page_config(page_title="Network", layout="wide", initial_sidebar_state="expanded")
st.title("Network")

# sidebar look: colours come from useful_functions/colors.py (input boxes stay white with dark text)
SB = '[data-testid="stSidebar"]'
st.markdown(f"""<style>
{SB}, {SB} [data-testid="stSidebarContent"] {{ background-color: {colors.SIDEBAR_BG}; }}
{SB} h1, {SB} h2, {SB} h3, {SB} label, {SB} label p, {SB} [data-testid="stWidgetLabel"] p,
{SB} [data-testid="stSliderThumbValue"], {SB} [data-testid="stSliderTickBar"] div {{ color: {colors.SIDEBAR_TEXT}; }}
{SB} [data-testid="stSidebarCollapseButton"] * {{ color: {colors.SIDEBAR_TEXT}; fill: {colors.SIDEBAR_TEXT}; }}
{SB} h1 {{ font-size: {colors.SIDEBAR_TITLE_SIZE}; }}
{SB} [data-testid="stWidgetLabel"] p {{ font-size: {colors.SIDEBAR_LABEL_SIZE}; font-weight: 600; }}
{SB} [data-testid="stCaptionContainer"], {SB} [data-testid="stCaptionContainer"] p {{ color: {colors.SIDEBAR_TEXT}; opacity: .75; }}
{SB} [data-testid="stBaseButton-segmented_control"] {{ background: transparent; color: {colors.SIDEBAR_TEXT}; border-color: {colors.SIDEBAR_TEXT}; }}
{SB} [data-testid="stBaseButton-segmented_controlActive"] {{ background: {colors.SIDEBAR_TEXT}; color: {colors.SIDEBAR_BG};
    border-color: {colors.SIDEBAR_TEXT}; font-weight: 600; }}
{SB} [data-testid^="stBaseButton-segmented_control"] p {{ color: inherit; }}
</style>""", unsafe_allow_html=True)
st.sidebar.title("Filters")


DB = "network.duckdb"


@st.cache_resource
def _db():
    return {"version": None, "con": None}


def con(version):
    """One open connection. When build_db.py replaces the file (new `version` = file date), close the old one
    first: DuckDB would otherwise hand back the database that is already open."""
    db = _db()
    if db["version"] != version:
        if db["con"] is not None:
            db["con"].close()
        db.update(version=version, con=duckdb.connect(DB, read_only=True))
    return db["con"]


@st.cache_data(show_spinner=False, max_entries=5000)
def _sql(version, query, params):
    return con(version).execute(query, list(params)).fetchall()


def sql(query, params=()):
    return _sql(os.path.getmtime(DB), query, tuple(params))


# 1. PSP
psp = st.sidebar.selectbox("PSP", [r[0] for r in sql("SELECT DISTINCT psp FROM accounts ORDER BY 1")])

# 2. account (name or number)
text = st.sidebar.text_input("Search account", placeholder="Name or number, or part of it")
found = sql("SELECT account, name FROM accounts WHERE psp = ? AND (account ILIKE ? OR name ILIKE ?) ORDER BY name LIMIT 100",
            (psp, f"%{text}%", f"%{text}%"))
if not found:
    st.info("No account found for this PSP.")
    st.stop()
account = st.sidebar.selectbox("Account", [a for a, _ in found], format_func=lambda a: f"{dict(found)[a]} - {a}")

# 3. time: Sample = last month's sample only; All transactions = a time window (two handles) over the months
all_months = [r[0] for r in sql("SELECT DISTINCT month FROM edges ORDER BY 1")]
last = all_months[-1]
with st.sidebar:
    sample_only = timeline.sample_buttons(last)
    start, end = (last, last) if sample_only else timeline.window_slider(all_months)
view = f"{last:%b %Y}, sample" if sample_only else \
       (f"{start:%b} to {end:%b %Y}" if start < end else f"{end:%b %Y}") + ", all transactions"

# sample only filters the last month (earlier months were not sampled); `has_sample` = the connection has sample transactions (drawn green)
EDGE_SQL = ("SELECT src_account, ANY_VALUE(src_name), dst_account, ANY_VALUE(dst_name), SUM(n_tx), SUM(amount), "
            "BOOL_OR(month = ? AND sample) "
            "FROM edges WHERE month BETWEEN ? AND ? AND (sample OR NOT ? OR month < ?) AND {where} GROUP BY src_account, dst_account")
STEP = (last, start, end, sample_only, last)

# 4. graph: every direct and indirect connection inside the step chosen (walk outwards until nothing new, or MAX_NODES)
nodes, frontier, edges, capped = {account}, {account}, {}, False
while frontier and not capped:
    marks = ",".join("?" * len(frontier))
    rows = sql(EDGE_SQL.format(where=f"(src_account IN ({marks}) OR dst_account IN ({marks}))"),
               (*STEP, *sorted(frontier), *sorted(frontier)))
    frontier = set()
    for s, sn, d, dn, n, amt, has_sample in rows:
        edges[(s, d)] = (sn, dn, n, amt, has_sample)
        for x in (s, d):
            if x not in nodes:
                if len(nodes) >= MAX_NODES:
                    capped = True
                else:
                    nodes.add(x)
                    frontier.add(x)
if capped:   # the walk stopped before querying the last accounts it added: fetch every connection between the kept accounts
    marks = ",".join("?" * len(nodes))
    edges = {(s, d): (sn, dn, n, amt, has_sample) for s, sn, d, dn, n, amt, has_sample in sql(
        EDGE_SQL.format(where=f"src_account IN ({marks}) AND dst_account IN ({marks})"), (*STEP, *sorted(nodes), *sorted(nodes)))}
if not edges:
    hints = ["choose \"All transactions\""] if sample_only else (["widen the time window"] if (start, end) != (all_months[0], last) else [])
    st.info(f"This account has no transaction in: {view}." + (f" To see more, {' or '.join(hints)}." if hints else ""))
    st.stop()
if capped:
    st.warning(f"This account is connected to more than {MAX_NODES} accounts: the graph is cut at {MAX_NODES}.")

# what the colour rules need to know about each account
marks = ",".join("?" * len(nodes))
psps = {}
for acc, p in sql(f"SELECT account, psp FROM accounts WHERE account IN ({marks})", tuple(sorted(nodes))):
    psps.setdefault(acc, set()).add(p)
samples = {r[0] for r in sql(f"SELECT account FROM samples WHERE account IN ({marks})", tuple(sorted(nodes)))}
info = {a: {"psp": psps.get(a, set()), "sample": a in samples, "is_chosen": a == account} for a in nodes}
ctx = {"psp": psp}
colour = {a: colors.node_color(info[a], ctx) for a in nodes}

n_sample = sum(v[4] for v in edges.values())   # connections with sample transactions (drawn green)

# legend: a "Colour code" box with one row for the accounts (nodes) and one for the connections (edges)
count = {c: list(colour.values()).count(c) for c, _ in colors.LEGEND}
n_other = len(edges) - n_sample
item = '<span style="white-space:nowrap;margin-right:22px">{}{}</span>'
mark = '<span style="display:inline-block;{};margin-right:7px;vertical-align:middle"></span>'
dot = lambda style: mark.format("width:13px;height:13px;border-radius:50%;" + style)
line = lambda c: mark.format(f"width:22px;height:4px;border-radius:2px;background:{c}")
accounts = [item.format(dot(f"background:{c}"), f"{text} ({count[c]:,})") for c, text in colors.LEGEND]
accounts.append(item.format(dot("border:3px solid #000;width:9px;height:9px"), "searched account"))
links = ([item.format(line(colors.SAMPLE_EDGE), f"sample transactions ({n_sample:,})")] if n_sample else []) + \
        ([item.format(line(graph_style.OPTIONS["edges"]["color"]["color"]), f"other transactions ({n_other:,})")] if n_other else [])
row = '<div style="margin-top:6px"><span style="display:inline-block;width:105px;font-weight:600">{}</span>{}</div>'
st.markdown(f"""<div style="border:1px solid {colors.LEGEND_BORDER};border-radius:10px;padding:12px 18px 14px;margin-bottom:10px">
<div style="font-weight:700;font-size:17px;color:{colors.LEGEND_TITLE}">Colour code</div>
{row.format("Accounts", "".join(accounts))}{row.format("Connections", "".join(links))}</div>""", unsafe_allow_html=True)
st.caption(f"{view}: {len(nodes):,} accounts, {len(edges):,} connections" + (f" ({n_sample:,} with sample transactions)" if n_sample else ""))

degree = {}
for s_, d_ in edges:
    degree[s_] = degree.get(s_, 0) + 1
    degree[d_] = degree.get(d_, 0) + 1
shown = graph_style.labelled(degree, account)

net = Network(height="780px", width="100%", directed=True, cdn_resources="in_line", bgcolor="#ffffff")
net.set_options(graph_style.options_json())
for acc in nodes:
    name = next(v[0] if k[0] == acc else v[1] for k, v in edges.items() if acc in k)
    net.add_node(acc, label=str(name) if acc in shown else " ", title=f"{name}\n{acc}\nPSP: {', '.join(sorted(psps.get(acc, []))) or 'none'}"
                 f"\nsample: {'yes' if info[acc]['sample'] else 'no'}\nconnections: {degree.get(acc, 0)}",
                 color={"background": colour[acc], "border": "#000000" if acc == account else "#ffffff",
                        "highlight": {"background": colour[acc], "border": "#000000"},
                        "hover": {"background": colour[acc], "border": "#000000"}},
                 borderWidth=5 if acc == account else 1, value=max(degree.values()) if acc == account else degree.get(acc, 1))
for (s, d), (sn, dn, n, amt, has_sample) in edges.items():
    net.add_edge(s, d, title=f"{n:,} transactions, {amt:,.0f}", value=graph_style.edge_value(amt),
                 color=colors.SAMPLE_EDGE if has_sample else None, width=None)
TOOLTIP_CSS = ("<style>div.vis-tooltip{white-space:pre-line;font-family:Helvetica,Arial,sans-serif;font-size:13px;line-height:1.45;"
               "background:#fff;border:1px solid #ddd;border-radius:6px;padding:8px 10px;box-shadow:0 4px 14px rgba(0,0,0,.15)}</style>")
components.html(graph_style.add_freeze(net.generate_html().replace("</head>", TOOLTIP_CSS + "</head>", 1)), height=800)
