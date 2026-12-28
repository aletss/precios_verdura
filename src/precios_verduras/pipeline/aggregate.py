from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd


PERIOD_SQL = {
    "day": "date",
    "week": "strftime('%Y-W%W', date)",
    "month": "strftime('%Y-%m', date)",
}


def aggregate(conn: sqlite3.Connection, period: str) -> pd.DataFrame:
    if period not in PERIOD_SQL:
        raise ValueError(f"period must be one of {sorted(PERIOD_SQL)}")
    bucket = PERIOD_SQL[period]
    query = f"""
    SELECT
      {bucket} AS period,
      product_canon,
      market,
      COUNT(*) AS n_obs,
      AVG(price_freq_mxn) AS avg_freq_presentacion_mxn,
      MIN(price_min_mxn) AS min_presentacion_mxn,
      MAX(price_max_mxn) AS max_presentacion_mxn,
      AVG(price_freq_per_kg_mxn) AS avg_price_per_kg_mxn,
      MIN(price_min_per_kg_mxn) AS min_price_per_kg_mxn,
      MAX(price_max_per_kg_mxn) AS max_price_per_kg_mxn,
      SUM(CASE WHEN price_freq_per_kg_mxn IS NULL THEN 1 ELSE 0 END) AS n_sin_precio_kg
    FROM observations
    WHERE price_freq_mxn IS NOT NULL OR price_freq_per_kg_mxn IS NOT NULL
    GROUP BY period, product_canon, market
    ORDER BY period DESC, product_canon, market
    """
    return pd.read_sql_query(query, conn)


def export_csv(conn: sqlite3.Connection, period: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    df = aggregate(conn, period)
    out = out_dir / f"{period}_prices.csv"
    df.to_csv(out, index=False)
    return out
