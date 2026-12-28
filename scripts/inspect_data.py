from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import pandas as pd


def q(conn: sqlite3.Connection, sql: str) -> pd.DataFrame:
    return pd.read_sql_query(sql, conn)


def main() -> int:
    p = argparse.ArgumentParser(description="Inspecciona los datos descargados (SQLite/CSV).")
    p.add_argument("--db", default="data/precios.sqlite", help="Ruta a la base SQLite")
    p.add_argument("--processed", default="data/processed", help="Carpeta de CSVs procesados")
    p.add_argument("--limit", type=int, default=10, help="Filas de muestra")
    args = p.parse_args()

    db = Path(args.db)
    proc = Path(args.processed)
    if not db.exists():
        print(f"NO_DB {db}")
        return 1

    conn = sqlite3.connect(str(db))
    try:
        tables = q(conn, "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        print("== tablas ==")
        print(tables.to_string(index=False) if not tables.empty else "(sin tablas)")

        n = q(conn, "SELECT COUNT(*) AS n_obs FROM observations")
        print("\n== resumen ==")
        print(n.to_string(index=False))

        rng = q(
            conn,
            """
            SELECT MIN(date) AS min_date, MAX(date) AS max_date,
                   COUNT(DISTINCT date) AS dias,
                   COUNT(DISTINCT source) AS fuentes,
                   COUNT(DISTINCT product_canon) AS productos,
                   COUNT(DISTINCT market) AS mercados
            FROM observations
            """,
        )
        print(rng.to_string(index=False))

        by_source = q(
            conn,
            """
            SELECT source, COUNT(*) AS n, MIN(date) AS min_date, MAX(date) AS max_date
            FROM observations GROUP BY source ORDER BY n DESC
            """,
        )
        print("\n== por fuente ==")
        print(by_source.to_string(index=False) if not by_source.empty else "(sin datos)")

        by_product = q(
            conn,
            """
            SELECT product_canon, COUNT(*) AS n,
                   ROUND(AVG(price_freq_mxn),2) AS avg_freq_presentacion,
                   ROUND(AVG(price_per_kg_mxn),2) AS avg_mxn_kg_ref,
                   ROUND(MIN(price_min_per_kg_mxn),2) AS min_mxn_kg,
                   ROUND(MAX(price_max_per_kg_mxn),2) AS max_mxn_kg
            FROM observations
            GROUP BY product_canon
            ORDER BY n DESC, product_canon
            """,
        )
        print("\n== por producto ==")
        print(by_product.to_string(index=False) if not by_product.empty else "(sin datos)")

        by_market = q(
            conn,
            """
            SELECT market, COUNT(*) AS n, COUNT(DISTINCT product_canon) AS productos
            FROM observations GROUP BY market ORDER BY n DESC
            """,
        )
        print("\n== por mercado ==")
        print(by_market.to_string(index=False) if not by_market.empty else "(sin datos)")

        quality = q(
            conn,
            """
            SELECT
              SUM(CASE WHEN price_freq_mxn IS NULL THEN 1 ELSE 0 END) AS n_sin_precio_frec,
              SUM(CASE WHEN price_per_kg_mxn IS NULL THEN 1 ELSE 0 END) AS n_sin_precio_kg,
              SUM(CASE WHEN price_freq_mxn <= 0 THEN 1 ELSE 0 END) AS n_precio_invalido
            FROM observations
            """,
        )
        print("\n== calidad ==")
        print(quality.to_string(index=False))

    finally:
        conn.close()

    # re-open for param query cleanly
    conn = sqlite3.connect(str(db))
    try:
        sample = pd.read_sql_query(
            """
            SELECT date, product_canon, presentation_raw, kg_per_unit, origin_state, market,
                   price_freq_mxn AS precio_presentacion,
                   ROUND(price_freq_per_kg_mxn,2) AS precio_kg_ref,
                   ROUND(price_min_per_kg_mxn,2) AS min_kg,
                   ROUND(price_max_per_kg_mxn,2) AS max_kg
            FROM observations
            ORDER BY date DESC, product_canon, market
            LIMIT ?
            """,
            conn,
            params=(args.limit,),
        )
    finally:
        conn.close()

    print(f"\n== muestra (ultimas {args.limit}) ==")
    print(sample.to_string(index=False) if not sample.empty else "(sin datos)")

    print("\n== archivos procesados ==")
    if proc.exists():
        files = sorted(proc.glob("*.csv"))
        if not files:
            print("(sin csv)")
        for f in files:
            try:
                df = pd.read_csv(f)
                cols = ",".join(df.columns[:6])
                print(f"- {f.name}: rows={len(df)} cols={len(df.columns)} [{cols}]")
            except Exception as e:
                print(f"- {f.name}: ERROR {e}")
    else:
        print(f"(no existe {proc})")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
