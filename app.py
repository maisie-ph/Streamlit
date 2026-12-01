"""streamlit run app.py"""
import duckdb
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

from useful_functions import timeline
from useful_functions.colors import MODES

MAX_NODES = 500   # the graph stops growing beyond this, so the browser never gets overloaded
NEW_EDGE = "#2ca02c"   # connections that appear in the last month shown (evolution mode)

st.set_page_config(page_title="Network", layout="wide")
st.title("Network")


@st.cache_resource
def con():
    return duckdb.connect("network.duckdb", read_only=True)


@st.cache_data(show_spinner=False)
def sql(query, params=()):
    return con().execute(query, list(params)).fetchall()


# 1. PSP
psp = st.selectbox("PSP", [r[0] for r in sql("SELECT DISTINCT psp FROM accounts ORDER BY 1")])

# 2. account (name or number)
text = st.text_input("Account name or number (part of it)")
found = sql("SELECT account, name FROM accounts WHERE psp = ? AND (account ILIKE ? OR name ILIKE ?) ORDER BY name LIMIT 100",
            (psp, f"%{text}%", f"%{text}%"))
if not found:
    st.info("No account found for this PSP.")
    st.stop()
account = st.selectbox("Account", [a for a, _ in found], format_func=lambda a: f"{dict(found)[a]} - {a}")

# 3. time
all_months = [r[0] for r in sql("SELECT DISTINCT month FROM edges ORDER BY 1")]
start, end = timeline.period_slider(all_months)
months = [m for m in all_months if start <= m <= end]
last = timeline.evolution_slider(months)

# 4. graph: every direct and indirect connection inside the period (walk outwards until nothing new, or MAX_NODES)
nodes, frontier, edges, capped = {account}, {account}, {}, False
hops, level = {account: 0}, 0
while frontier and not capped:
    marks = ",".join("?" * len(frontier))
    rows = sql(f"SELECT src_account, ANY_VALUE(src_name), dst_account, ANY_VALUE(dst_name), SUM(n_tx), SUM(amount), MIN(month) "
               f"FROM edges WHERE month BETWEEN ? AND ? AND (src_account IN ({marks}) OR dst_account IN ({marks})) "
               f"GROUP BY src_account, dst_account", (start, last, *sorted(frontier), *sorted(frontier)))
    frontier, level = set(), level + 1
    for s, sn, d, dn, n, amt, first in rows:
        edges[(s, d)] = (sn, dn, n, amt, first)
        for x in (s, d):
            if x not in nodes:
                if len(nodes) >= MAX_NODES:
                    capped = True
                else:
                    nodes.add(x)
                    hops[x] = level
                    frontier.add(x)
edges = {k: v for k, v in edges.items() if k[0] in nodes and k[1] in nodes}
if not edges:
    st.info("This account has no transaction in the selected period.")
    st.stop()
if capped:
    st.warning(f"This account is connected to more than {MAX_NODES} accounts: the graph is cut at {MAX_NODES}.")

# what the colour rules need to know about each account
marks = ",".join("?" * len(nodes))
psps = {}
for acc, p in sql(f"SELECT account, psp FROM accounts WHERE account IN ({marks})", tuple(sorted(nodes))):
    psps.setdefault(acc, set()).add(p)
amount = {}
for (s_, d_), (_, _, _, amt, _) in edges.items():
    amount[s_] = amount.get(s_, 0) + amt
    amount[d_] = amount.get(d_, 0) + amt
info = {a: {"psp": psps.get(a, set()), "hops": hops[a], "amount": amount.get(a, 0), "is_chosen": a == account} for a in nodes}
ctx = {"psp": psp, "max_amount": max(amount.values(), default=0)}

mode = st.radio("Colour nodes by", list(MODES), horizontal=True)
colour_of, legend = MODES[mode]
st.caption(f"{len(nodes):,} accounts, {len(edges):,} connections, {start:%Y-%m} to {last:%Y-%m} | {legend} | black border = searched account"
           + (f" | green edge = new in {last:%Y-%m}" if last > start else ""))

net = Network(height="720px", width="100%", directed=True, cdn_resources="in_line")
for (s, d), (sn, dn, n, amt, first) in edges.items():
    for acc, name in ((s, sn), (d, dn)):
        net.add_node(acc, label=str(name), title=f"{name}<br>{acc}<br>PSP: {', '.join(sorted(psps.get(acc, [])))}",
                     color={"background": colour_of(info[acc], ctx), "border": "#000000" if acc == account else colour_of(info[acc], ctx)},
                     borderWidth=5 if acc == account else 1)
    is_new = last > start and first == last
    net.add_edge(s, d, title=f"{n:,} transactions, {amt:,.0f}", value=float(amt), color=NEW_EDGE if is_new else None)
components.html(net.generate_html(), height=740)
