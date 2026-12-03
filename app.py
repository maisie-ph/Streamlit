"""./run.sh   (or: python -m streamlit run app.py)"""
import os

import duckdb
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

from useful_functions import colors, graph_style, timeline

MAX_NODES = 500     # the graph stops growing beyond this, so the browser never gets overloaded
MAX_HOPS = 2        # routes from the pair to the PSP, when the time window is a single month
EXPLORE_MAX = 20000 # safety limit on the accounts explored to find the routes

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

# 2. account linked to this PSP (sender or receiver of one of its transactions), by account number or party key
text = st.sidebar.text_input("Search account", placeholder="Number or party key (or part)")
like = f"%{text}%"
found = sql("SELECT account, party, name FROM accounts WHERE psp = ? AND (account ILIKE ? OR party ILIKE ?) ORDER BY account LIMIT 100",
            (psp, like, like))
if not found:
    st.info("No account found for this PSP.")
    st.stop()
party_of = {a: p for a, p, _ in found}
account = st.sidebar.selectbox("Account (number - party key)", list(party_of), format_func=lambda a: f"{a} - {party_of[a]}")

# 3. pair: only the pairs of this PSP's transactions that involve this account (shown with the two names)
pair_rows = sql("SELECT p.id_pair, n.src_name, n.dst_name FROM (SELECT DISTINCT id_pair FROM pair_accounts WHERE psp = ? AND account = ?) p "
                "JOIN pairs n USING (id_pair) ORDER BY 1", (psp, account))
if not pair_rows:
    st.info("This account does not appear in any pair of this PSP.")
    st.stop()
pair_names = {p: f"{sn} → {dn}" for p, sn, dn in pair_rows}
pair = st.sidebar.selectbox(f"Pair ({len(pair_rows):,})", list(pair_names), format_func=lambda p: f"{pair_names[p]}  ({p})")

# 4. time: Sample = last month's sample only; All transactions = a time window (two handles) over the months
all_months = [r[0] for r in sql("SELECT DISTINCT month FROM edges ORDER BY 1")]
last = all_months[-1]
with st.sidebar:
    sample_only = timeline.sample_buttons(last)
    start, end = (last, last) if sample_only else timeline.window_slider(all_months)
view = f"{last:%b %Y}, sample" if sample_only else \
       (f"{start:%b} to {end:%b %Y}" if start < end else f"{end:%b %Y}") + ", all transactions"
max_hops = MAX_HOPS if start == end else None    # one month: routes of at most MAX_HOPS; wider window: no limit

# sample only filters the last month (earlier months were not sampled); `has_sample` = the connection has sample transactions (drawn green)
EDGE_SQL = ("SELECT src_account, ANY_VALUE(src_name), dst_account, ANY_VALUE(dst_name), SUM(n_tx), SUM(amount), "
            "BOOL_OR(month = ? AND sample) "
            "FROM edges WHERE month BETWEEN ? AND ? AND (sample OR NOT ? OR month < ?) AND {where} GROUP BY src_account, dst_account")
STEP = (last, start, end, sample_only, last)

# 5. graph: the pair, and the shortest routes from the pair to the other accounts of the PSP
seeds = dict(sql("SELECT p.account, ANY_VALUE(a.name) FROM pair_accounts p LEFT JOIN accounts a ON a.account = p.account AND a.psp = p.psp "
                 "WHERE p.psp = ? AND p.id_pair = ? GROUP BY 1", (psp, pair)))
psp_accounts = {r[0] for r in sql("SELECT account FROM accounts WHERE psp = ?", (psp,))}
dist, parents, names = {a: 0 for a in seeds}, {}, dict(seeds)
frontier, depth = set(seeds), 0
while frontier and (max_hops is None or depth < max_hops) and len(dist) < EXPLORE_MAX:
    marks = ",".join("?" * len(frontier))
    rows = sql(EDGE_SQL.format(where=f"(src_account IN ({marks}) OR dst_account IN ({marks}))"),
               (*STEP, *sorted(frontier), *sorted(frontier)))
    depth, nxt = depth + 1, set()
    for s, sn, d, dn, *_ in rows:
        names.setdefault(s, sn); names.setdefault(d, dn)
        for x, y in ((s, d), (d, s)):              # walk the connection in both directions
            if x in frontier:
                if y not in dist:
                    dist[y], parents[y] = depth, {x}
                    nxt.add(y)
                elif dist[y] == depth:
                    parents[y].add(x)
    frontier = nxt
targets = sorted((a for a in dist if a in psp_accounts and a not in seeds), key=lambda a: (dist[a], a))
nodes, capped = set(seeds), False
for t in targets:                                  # nearest PSP accounts first, each with every shortest route to it
    route, todo = set(), [t]
    while todo:
        x = todo.pop()
        if x not in route and x not in nodes:
            route.add(x)
            todo.extend(parents.get(x, ()))
    if len(nodes) + len(route) > MAX_NODES:
        capped = True
        break
    nodes |= route
marks = ",".join("?" * len(nodes))
edges = {(s, d): (sn, dn, n, amt, has_sample) for s, sn, d, dn, n, amt, has_sample in sql(
    EDGE_SQL.format(where=f"src_account IN ({marks}) AND dst_account IN ({marks})"), (*STEP, *sorted(nodes), *sorted(nodes)))}
hops_text = f"up to {max_hops} hops" if max_hops else "no hop limit"
if not edges:
    hints = ["choose \"All transactions\""] if sample_only else (["widen the time window"] if (start, end) != (all_months[0], last) else [])
    st.info(f"This pair has no transaction in: {view}." + (f" To see more, {' or '.join(hints)}." if hints else ""))
    st.stop()
if not targets:
    st.info(f"No other account of {psp} is connected to this pair ({hops_text}, {view}). Only the pair is shown.")
if capped:
    st.warning(f"More than {MAX_NODES} accounts on the routes to {psp}: the nearest ones are shown.")

# what the colour rules need to know about each account
marks = ",".join("?" * len(nodes))
psps = {}
for acc, p in sql(f"SELECT account, psp FROM accounts WHERE account IN ({marks})", tuple(sorted(nodes))):
    psps.setdefault(acc, set()).add(p)
samples = {r[0] for r in sql(f"SELECT account FROM samples WHERE account IN ({marks})", tuple(sorted(nodes)))}
parties = dict(sql(f"SELECT account, party FROM parties WHERE account IN ({marks})", tuple(sorted(nodes))))
info = {a: {"psp": psps.get(a, set()), "sample": a in samples, "is_chosen": a in seeds} for a in nodes}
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
accounts.append(item.format(dot("border:3px solid #000;width:9px;height:9px"), "selected pair"))
links = ([item.format(line(colors.SAMPLE_EDGE), f"sample transactions ({n_sample:,})")] if n_sample else []) + \
        ([item.format(line(graph_style.OPTIONS["edges"]["color"]["color"]), f"other transactions ({n_other:,})")] if n_other else [])
row = '<div style="margin-top:6px"><span style="display:inline-block;width:105px;font-weight:600">{}</span>{}</div>'
st.markdown(f"""<div style="border:1px solid {colors.LEGEND_BORDER};border-radius:10px;padding:12px 18px 14px;margin-bottom:10px">
<div style="font-weight:700;font-size:17px;color:{colors.LEGEND_TITLE}">Colour code</div>
{row.format("Accounts", "".join(accounts))}{row.format("Connections", "".join(links))}</div>""", unsafe_allow_html=True)
st.caption(f"{view}, routes to {psp} {hops_text}: {len(nodes):,} accounts ({len(targets) if not capped else 'nearest'} of {psp}), "
           f"{len(edges):,} connections" + (f" ({n_sample:,} with sample transactions)" if n_sample else ""))

degree = {}
for s_, d_ in edges:
    degree[s_] = degree.get(s_, 0) + 1
    degree[d_] = degree.get(d_, 0) + 1
shown = graph_style.labelled(degree, account) | set(seeds)

net = Network(height="780px", width="100%", directed=True, cdn_resources="in_line", bgcolor="#ffffff")
net.set_options(graph_style.options_json())
for acc in nodes:
    name = names.get(acc, acc)
    net.add_node(acc, label=str(name) if acc in shown else " ", title=f"{name}\n{acc}\nparty key: {parties.get(acc, '-')}\nPSP: {', '.join(sorted(psps.get(acc, []))) or 'none'}"
                 f"\nsample: {'yes' if info[acc]['sample'] else 'no'}\nconnections: {degree.get(acc, 0)}"
                 + ("\nin the selected pair" if acc in seeds else f"\nhops from the pair: {dist[acc]}"),
                 color={"background": colour[acc], "border": "#000000" if acc in seeds else "#ffffff",
                        "highlight": {"background": colour[acc], "border": "#000000"},
                        "hover": {"background": colour[acc], "border": "#000000"}},
                 borderWidth=graph_style.PAIR_BORDER if acc in seeds else 1.5, value=degree.get(acc, 1),
                 **({"font": graph_style.PAIR_FONT} if acc in seeds else {}))
for (s, d), (sn, dn, n, amt, has_sample) in edges.items():
    net.add_edge(s, d, title=f"{n:,} transactions, {amt:,.0f}", value=graph_style.edge_value(amt),
                 color={"color": colors.SAMPLE_EDGE, "opacity": graph_style.EDGE_OPACITY} if has_sample else None, width=None)
TOOLTIP_CSS = ("<style>div.vis-tooltip{white-space:pre-line;font-family:Helvetica,Arial,sans-serif;font-size:13px;line-height:1.45;"
               "background:#fff;border:1px solid #ddd;border-radius:6px;padding:8px 10px;box-shadow:0 4px 14px rgba(0,0,0,.15)}</style>")
components.html(graph_style.add_freeze(net.generate_html().replace("</head>", TOOLTIP_CSS + "</head>", 1)), height=800)
