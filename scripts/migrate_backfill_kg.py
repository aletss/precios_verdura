import sqlite3
from precios_verduras.config import load_settings
from precios_verduras.pipeline.storage import ensure_columns, connect
from precios_verduras.pipeline.aggregate import export_csv
s=load_settings()
with connect(s.sqlite_path) as conn:
    ensure_columns(conn)
    # backfill per-kg columns from presentation price / kg_per_unit
    conn.execute("""
    UPDATE observations
    SET price_min_per_kg_mxn = CASE WHEN kg_per_unit IS NOT NULL AND kg_per_unit>0 AND price_min_mxn IS NOT NULL THEN price_min_mxn/kg_per_unit ELSE price_min_per_kg_mxn END,
        price_max_per_kg_mxn = CASE WHEN kg_per_unit IS NOT NULL AND kg_per_unit>0 AND price_max_mxn IS NOT NULL THEN price_max_mxn/kg_per_unit ELSE price_max_per_kg_mxn END,
        price_freq_per_kg_mxn = CASE WHEN kg_per_unit IS NOT NULL AND kg_per_unit>0 AND price_freq_mxn IS NOT NULL THEN price_freq_mxn/kg_per_unit ELSE price_freq_per_kg_mxn END,
        price_per_kg_mxn = CASE WHEN kg_per_unit IS NOT NULL AND kg_per_unit>0 AND price_freq_mxn IS NOT NULL THEN price_freq_mxn/kg_per_unit ELSE price_per_kg_mxn END,
        unit_norm = CASE WHEN kg_per_unit IS NOT NULL AND kg_per_unit>0 THEN 'kg' ELSE unit_norm END
    WHERE kg_per_unit IS NOT NULL AND kg_per_unit>0
    """)
    for p in ('day','week','month'):
        print('exported', export_csv(conn,p,s.processed_dir))
