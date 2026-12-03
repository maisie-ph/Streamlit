"""Run once (and again whenever the data changes):  python build_db.py
Reads the transactions with Polars, writes Parquet, then builds the DuckDB database used by the app."""
import os

import duckdb
import polars as pl

# ---- EDIT THIS BLOCK ---------------------------------------------------------------------------
SOURCE = "data/transactions.csv"      # your file (.csv or .parquet)
COLUMNS = {                           # your column name  ->  standard name (left side = YOUR names)
    "psp": "psp",                      # text: the PSP name of the transaction, one per row (empty if no PSP)
    "orig_psp": "orig_psp",            # 1 = that PSP is the sender's, 0 = not
    "dst_psp": "dst_psp",              # 1 = that PSP is the receiver's, 0 = not (both can be 1)
    "is_sample": "sample",             # 1 = the transaction is in the sample (sender AND receiver), 0 = not
    "src_account": "src_account",
    "src_name": "src_name",
    "dst_account": "dst_account",
    "dst_name": "dst_name",
    "orig_party_key": "src_party",     # text: party key of the sender (originator)
    "bene_party_key": "dst_party",     # text: party key of the receiver (beneficiary)
    "id_pair": "id_pair",              # text: orig_party_key + bene_party_key (the pair of the transaction)
    "amount": "amount",
    "date": "date",                    # transaction date
}
# -------------------------------------------------------------------------------------------------

lf = pl.scan_csv(SOURCE, infer_schema_length=10000) if SOURCE.endswith(".csv") else pl.scan_parquet(SOURCE)
lf = lf.select(list(COLUMNS)).rename(COLUMNS)

date = pl.col("date").str.to_date(strict=False) if lf.collect_schema()["date"] == pl.String else pl.col("date").cast(pl.Date)
is_one = lambda c: (pl.col(c).cast(pl.Int8) == 1).alias(c)   # 0/1 columns -> True/False
lf = lf.with_columns(
    pl.col("psp").cast(pl.String).str.strip_chars().replace("", None),   # empty PSP name = no PSP
    pl.col("src_party").cast(pl.String), pl.col("dst_party").cast(pl.String), pl.col("id_pair").cast(pl.String),
    is_one("orig_psp"), is_one("dst_psp"), is_one("sample"),
    pl.col("amount").cast(pl.Float64), date,
)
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

CREATE OR REPLACE TABLE accounts AS                           -- one row per (PSP, account): sender AND receiver of every transaction linked to the PSP
SELECT psp, account, ANY_VALUE(name) AS name, ANY_VALUE(party) AS party FROM (
    SELECT psp, src_account AS account, src_name AS name, src_party AS party FROM 'transactions.parquet' WHERE psp IS NOT NULL AND (orig_psp OR dst_psp)
    UNION ALL
    SELECT psp, dst_account, dst_name, dst_party FROM 'transactions.parquet' WHERE psp IS NOT NULL AND (orig_psp OR dst_psp))
GROUP BY 1, 2;

CREATE OR REPLACE TABLE pair_accounts AS                      -- one row per (PSP, pair, account): the accounts of each id_pair, in that PSP's transactions
SELECT psp, id_pair, src_account AS account FROM 'transactions.parquet' WHERE psp IS NOT NULL AND (orig_psp OR dst_psp) AND id_pair IS NOT NULL
UNION
SELECT psp, id_pair, dst_account FROM 'transactions.parquet' WHERE psp IS NOT NULL AND (orig_psp OR dst_psp) AND id_pair IS NOT NULL;
CREATE INDEX idx_pair_account ON pair_accounts(psp, account);
CREATE INDEX idx_pair ON pair_accounts(psp, id_pair);

CREATE OR REPLACE TABLE pairs AS                              -- names of each pair, to show it in plain words
SELECT id_pair, ANY_VALUE(src_name) AS src_name, ANY_VALUE(dst_name) AS dst_name FROM 'transactions.parquet' WHERE id_pair IS NOT NULL GROUP BY 1;

CREATE OR REPLACE TABLE parties AS                            -- party key of every account (also accounts outside any PSP)
SELECT account, ANY_VALUE(party) AS party FROM (
    SELECT src_account AS account, src_party AS party FROM 'transactions.parquet'
    UNION ALL SELECT dst_account, dst_party FROM 'transactions.parquet') GROUP BY 1;

CREATE OR REPLACE TABLE samples AS                            -- accounts in at least one sample transaction (as sender or receiver)
SELECT src_account AS account FROM 'transactions.parquet' WHERE sample
UNION
SELECT dst_account FROM 'transactions.parquet' WHERE sample;

CREATE INDEX idx_src ON edges(src_account);
CREATE INDEX idx_dst ON edges(dst_account);
""")
print(con.execute("SELECT (SELECT COUNT(*) FROM 'transactions.parquet'), (SELECT COUNT(*) FROM edges), (SELECT COUNT(*) FROM accounts)").fetchone(),
      "= transactions, pairs, accounts")
print(con.execute("SELECT COUNT(psp), COUNT(*) FILTER (orig_psp), COUNT(*) FILTER (dst_psp), COUNT(*) FILTER (sample) "
                  "FROM 'transactions.parquet'").fetchone(), "= rows with a PSP name, orig_psp = 1, dst_psp = 1, sample = 1")
con.close()
os.replace(TMP, DB)   # the running app notices the new file and reloads it
