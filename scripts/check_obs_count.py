import sys
sys.stdout.reconfigure(encoding="utf-8")
import sqlite3
import pandas as pd

conn = sqlite3.connect("data/precios.sqlite")
df = pd.read_sql_query(
    "SELECT product_canon, count(DISTINCT date) as dates_count, count(*) as total_obs FROM observations GROUP BY product_canon ORDER BY total_obs DESC",
    conn
)
print(df.to_string())
