"""Run once (and again whenever the data changes):  python build_db.py
Reads the 2M transactions with Polars, writes Parquet, then builds the DuckDB database used by the app."""
import os

import duckdb
import polars as pl

# ---- EDIT THIS BLOCK ---------------------------------------------------------------------------
SOURCE = "data/transactions.csv"      # your file (.csv or .parquet)
COLUMNS = {                           # your column name  ->  standard name (left side = YOUR names)
    "psp": "psp",                      # PSP name of the transaction (empty if the transaction has no PSP)
    "orig_psp": "orig_psp",            # 1 = that PSP is the sender's, 0 = not
    "dst_psp": "dst_psp",              # 1 = that PSP is the receiver's, 0 = not (both can be 1)
    "is_sample": "sample",             # 1 = the transaction is in the sample (sender AND receiver), 0 = not
    "src_account": "src_account",
    "src_name": "src_name",
    "dst_account": "dst_account",
    "dst_name": "dst_name",
    "amount": "amount",
    "date": "date",                    # transaction date
}
# -------------------------------------------------------------------------------------------------

TEXT = ["psp", "orig_psp", "dst_psp", "sample"]               # read as text, whatever they look like, then interpreted below
your = {std: yours for yours, std in COLUMNS.items()}
lf = (pl.scan_csv(SOURCE, infer_schema_length=10000, schema_overrides={your[c]: pl.String for c in TEXT})
      if SOURCE.endswith(".csv") else pl.scan_parquet(SOURCE))
lf = lf.select(list(COLUMNS)).rename(COLUMNS)

# what the PSP and sample columns contain: printed so a wrong format is easy to spot
print("Values found in your file (most frequent first):")
for c in TEXT:
    top = (lf.select(pl.col(c).cast(pl.String).alias("v")).group_by("v").len().sort("len", descending=True).head(6).collect())
    print(f"  {your[c]:>12}: " + ", ".join(f"{'(empty)' if v is None else repr(v)} x{n:,}" for v, n in top.iter_rows()))
date = pl.col("date").str.to_date(strict=False) if lf.collect_schema()["date"] == pl.String else pl.col("date").cast(pl.Date)
YES = ["true", "t", "yes", "y", "oui", "o", "x"]               # text values that mean 1; any non-zero number also means 1


def flag(c):
    v = pl.col(c).cast(pl.String).str.strip_chars().str.to_lowercase()
    number = v.str.replace(",", ".").cast(pl.Float64, strict=False)
    return (v.is_in(YES) | (number.fill_null(0) != 0)).fill_null(False)



lf = lf.with_columns(pl.col("amount").cast(pl.Float64), date, flag("sample").alias("sample"),
                     flag("orig_psp").alias("orig_psp"), flag("dst_psp").alias("dst_psp"),
                     pl.col("psp").cast(pl.String).str.strip_chars().replace("", None))
lf.sink_parquet("transactions.parquet")                      # Polars: streaming, never loads everything

DB, TMP = "network.duckdb", "network.duckdb.tmp"   # built in a temporary file, swapped in at the end: works while the app runs
for f in (TMP, TMP + ".wal"):
    if os.path.exists(f):
        os.remove(f)
con = duckdb.connect(TMP)
con.execute("""
CREATE OR REPLACE TABLE edges AS                              -- one row per pair of accounts, month and sample flag
SELECT src_account, dst_account, date_trunc('month', date)::DATE AS month, sample, ANY_VALUE(src_name) AS src_name, ANY_VALUE(dst_name) AS dst_name,
       COUNT(*) AS n_tx, SUM(amount) AS amount
FROM 'transactions.parquet' GROUP BY src_account, dst_account, month, sample;

CREATE OR REPLACE TABLE accounts AS                           -- one row per (PSP, account): the sender when orig_psp = 1, the receiver when dst_psp = 1
SELECT psp, src_account AS account, ANY_VALUE(src_name) AS name FROM 'transactions.parquet' WHERE psp IS NOT NULL AND orig_psp GROUP BY 1, 2
UNION
SELECT psp, dst_account, ANY_VALUE(dst_name) FROM 'transactions.parquet' WHERE psp IS NOT NULL AND dst_psp GROUP BY 1, 2;

CREATE OR REPLACE TABLE samples AS                            -- accounts in at least one sample transaction (as sender or receiver)
SELECT src_account AS account FROM 'transactions.parquet' WHERE sample
UNION
SELECT dst_account FROM 'transactions.parquet' WHERE sample;

CREATE INDEX idx_src ON edges(src_account);
CREATE INDEX idx_dst ON edges(dst_account);
""")
print(con.execute("SELECT (SELECT COUNT(*) FROM 'transactions.parquet'), (SELECT COUNT(*) FROM edges), (SELECT COUNT(*) FROM accounts)").fetchone(),
      "= transactions, pairs, accounts")
print("Rows read as: PSP name present / sender's PSP / receiver's PSP / sample =",
      con.execute("SELECT COUNT(psp), COUNT(*) FILTER (orig_psp), COUNT(*) FILTER (dst_psp), COUNT(*) FILTER (sample) "
                  "FROM 'transactions.parquet'").fetchone())
if con.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 0:
    print("WARNING: no account has a PSP. Check the values printed above: a PSP name is needed, and orig_psp / dst_psp\n"
          f"         must be 1 (or one of {YES}) for the side the PSP belongs to.")
con.close()
os.replace(TMP, DB)   # the running app notices the new file and reloads it
