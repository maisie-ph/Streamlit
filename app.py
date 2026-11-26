"""streamlit run app.py   -   PSP -> account (name or number) -> graph of its connections."""
import duckdb
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

# ---- EDIT THIS BLOCK ---------------------------------------------------------------------------
DATA = "data/transactions/*.parquet"   # one row per transaction (Parquet, or a glob of Parquet files)
PSP = "psp"                            # PSP of the transaction
SRC_ACC, SRC_NAME = "src_account", "src_name"
DST_ACC, DST_NAME = "dst_account", "dst_name"
AMOUNT = "amount"
MAX_EDGES = 500                        # never draw more than this
# -------------------------------------------------------------------------------------------------

con = duckdb.connect()  # DuckDB reads the Parquet files in place: nothing is loaded in memory
con.execute(f"CREATE VIEW tx AS SELECT * FROM read_parquet('{DATA}', hive_partitioning=true)")


@st.cache_data(show_spinner=False)
def sql(query, params=()):
    return con.execute(query, list(params)).fetchall()


st.set_page_config(page_title="Network", layout="wide")
st.title("Network")

psp = st.selectbox("PSP", [r[0] for r in sql(f"SELECT DISTINCT {PSP} FROM tx ORDER BY 1")])
text = st.text_input("Account name or number (part of it)")
accounts = sql(
    f"SELECT {SRC_ACC}, ANY_VALUE({SRC_NAME}), COUNT(*) n FROM tx "
    f"WHERE {PSP} = ? AND ({SRC_ACC} ILIKE ? OR {SRC_NAME} ILIKE ?) GROUP BY 1 ORDER BY n DESC LIMIT 50",
    (psp, f"%{text}%", f"%{text}%"),
)
if not accounts:
    st.info("No account found.")
    st.stop()
account = st.selectbox("Account", [a[0] for a in accounts], format_func=lambda a: f"{dict((x[0], x[1]) for x in accounts)[a]} - {a}")
hops = st.slider("Hops", 1, 3, 1)

# one row per connection (src, dst), expanded hop by hop
seen, frontier, edges = {account}, {account}, {}
for _ in range(hops):
    if not frontier or len(edges) >= MAX_EDGES:
        break
    ph = ",".join("?" * len(frontier))
    rows = sql(
        f"SELECT {SRC_ACC}, ANY_VALUE({SRC_NAME}), {DST_ACC}, ANY_VALUE({DST_NAME}), COUNT(*), SUM({AMOUNT}) FROM tx "
        f"WHERE {SRC_ACC} IN ({ph}) OR {DST_ACC} IN ({ph}) GROUP BY {SRC_ACC}, {DST_ACC} ORDER BY 6 DESC LIMIT {MAX_EDGES}",
        tuple(frontier) * 2,
    )
    new = set()
    for s, sn, d, dn, n, amt in rows:
        edges[(s, d)] = (sn, dn, n, amt)
        new |= {s, d} - seen
    seen |= new
    frontier = new
edges = dict(list(edges.items())[:MAX_EDGES])
if len(edges) >= MAX_EDGES:
    st.warning(f"Graph limited to the {MAX_EDGES} biggest connections (by amount).")

net = Network(height="700px", width="100%", directed=True, cdn_resources="in_line")
for (s, d), (sn, dn, n, amt) in edges.items():
    for acc, name in ((s, sn), (d, dn)):
        net.add_node(acc, label=str(name), title=f"{name}<br>{acc}", color="#e4572e" if acc == account else "#4c78a8")
    net.add_edge(s, d, title=f"{n:,} transactions, {amt:,.0f}", value=float(amt))
components.html(net.generate_html(), height=720)
