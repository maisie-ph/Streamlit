"""Run once (and again whenever the data changes):  python build_db.py
Reads the 2M transactions with Polars, writes Parquet, then builds the DuckDB database used by the app."""
import duckdb
import polars as pl

# ---- EDIT THIS BLOCK ---------------------------------------------------------------------------
SOURCE = "data/transactions.csv"      # your file (.csv or .parquet)
COLUMNS = {                           # your column name  ->  standard name (left side = YOUR names)
    "psp": "psp",
    "src_account": "src_account",
    "src_name": "src_name",
    "dst_account": "dst_account",
    "dst_name": "dst_name",
    "amount": "amount",
    "date": "date",                    # transaction date
}
# -------------------------------------------------------------------------------------------------

lf = pl.scan_csv(SOURCE, infer_schema_length=10000) if SOURCE.endswith(".csv") else pl.scan_parquet(SOURCE)
lf = lf.select(list(COLUMNS)).rename(COLUMNS)
date = pl.col("date").str.to_date(strict=False) if lf.collect_schema()["date"] == pl.String else pl.col("date").cast(pl.Date)
lf = lf.with_columns(pl.col("amount").cast(pl.Float64), date)
lf.sink_parquet("transactions.parquet")                      # Polars: streaming, never loads everything

con = duckdb.connect("network.duckdb")
con.execute("""
CREATE OR REPLACE TABLE edges AS                              -- one row per pair of accounts and month
SELECT src_account, dst_account, date_trunc('month', date)::DATE AS month, ANY_VALUE(src_name) AS src_name, ANY_VALUE(dst_name) AS dst_name,
       COUNT(*) AS n_tx, SUM(amount) AS amount
FROM 'transactions.parquet' GROUP BY src_account, dst_account, month;

CREATE OR REPLACE TABLE accounts AS                           -- one row per (PSP, account)
SELECT psp, src_account AS account, ANY_VALUE(src_name) AS name FROM 'transactions.parquet' GROUP BY 1, 2
UNION
SELECT psp, dst_account, ANY_VALUE(dst_name) FROM 'transactions.parquet' GROUP BY 1, 2;

CREATE INDEX idx_src ON edges(src_account);
CREATE INDEX idx_dst ON edges(dst_account);
""")
print(con.execute("SELECT (SELECT COUNT(*) FROM 'transactions.parquet'), (SELECT COUNT(*) FROM edges), (SELECT COUNT(*) FROM accounts)").fetchone(),
      "= transactions, pairs, accounts")
