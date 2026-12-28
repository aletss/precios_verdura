from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator

from precios_verduras.models import Observation

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS observations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,
  date TEXT NOT NULL,
  product_raw TEXT NOT NULL,
  product_canon TEXT NOT NULL,
  variety_quality TEXT,
  presentation_raw TEXT,
  unit_norm TEXT,
  kg_per_unit REAL,
  origin_state TEXT,
  market TEXT,
  price_min_mxn REAL,
  price_max_mxn REAL,
  price_freq_mxn REAL,
  price_min_per_kg_mxn REAL,
  price_max_per_kg_mxn REAL,
  price_freq_per_kg_mxn REAL,
  price_per_kg_mxn REAL,
  currency TEXT NOT NULL DEFAULT 'MXN',
  notes TEXT,
  source_url TEXT,
  collected_at TEXT NOT NULL,
  raw_json TEXT,
  UNIQUE(source, date, product_canon, variety_quality, presentation_raw, origin_state, market)
);
CREATE INDEX IF NOT EXISTS idx_obs_date ON observations(date);
CREATE INDEX IF NOT EXISTS idx_obs_product ON observations(product_canon);
CREATE INDEX IF NOT EXISTS idx_obs_market ON observations(market);
CREATE INDEX IF NOT EXISTS idx_obs_source_date ON observations(source, date);

CREATE TABLE IF NOT EXISTS ingestions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source TEXT NOT NULL,
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL,
  rows_inserted INTEGER DEFAULT 0,
  params_json TEXT,
  error TEXT
);
"""


@contextmanager
def connect(db_path: Path) -> Iterator[sqlite3.Connection]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.row_factory = sqlite3.Row
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def ensure_columns(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(observations)").fetchall()}
    for name, ddl in [
        ("price_min_per_kg_mxn", "ALTER TABLE observations ADD COLUMN price_min_per_kg_mxn REAL"),
        ("price_max_per_kg_mxn", "ALTER TABLE observations ADD COLUMN price_max_per_kg_mxn REAL"),
        ("price_freq_per_kg_mxn", "ALTER TABLE observations ADD COLUMN price_freq_per_kg_mxn REAL"),
    ]:
        if name not in cols:
            conn.execute(ddl)


def upsert_observations(conn: sqlite3.Connection, rows: Iterable[Observation]) -> int:
    ensure_columns(conn)
    sql = """
    INSERT INTO observations (
      source, date, product_raw, product_canon, variety_quality, presentation_raw, unit_norm,
      kg_per_unit, origin_state, market, price_min_mxn, price_max_mxn, price_freq_mxn,
      price_min_per_kg_mxn, price_max_per_kg_mxn, price_freq_per_kg_mxn, price_per_kg_mxn,
      currency, notes, source_url, collected_at, raw_json
    ) VALUES (
      :source, :date, :product_raw, :product_canon, :variety_quality, :presentation_raw, :unit_norm,
      :kg_per_unit, :origin_state, :market, :price_min_mxn, :price_max_mxn, :price_freq_mxn,
      :price_min_per_kg_mxn, :price_max_per_kg_mxn, :price_freq_per_kg_mxn, :price_per_kg_mxn,
      :currency, :notes, :source_url, :collected_at, :raw_json
    )
    ON CONFLICT(source, date, product_canon, variety_quality, presentation_raw, origin_state, market)
    DO UPDATE SET
      product_raw=excluded.product_raw,
      unit_norm=excluded.unit_norm,
      kg_per_unit=excluded.kg_per_unit,
      price_min_mxn=excluded.price_min_mxn,
      price_max_mxn=excluded.price_max_mxn,
      price_freq_mxn=excluded.price_freq_mxn,
      price_min_per_kg_mxn=excluded.price_min_per_kg_mxn,
      price_max_per_kg_mxn=excluded.price_max_per_kg_mxn,
      price_freq_per_kg_mxn=excluded.price_freq_per_kg_mxn,
      price_per_kg_mxn=excluded.price_per_kg_mxn,
      notes=excluded.notes,
      source_url=excluded.source_url,
      collected_at=excluded.collected_at,
      raw_json=excluded.raw_json
    """
    before = conn.total_changes
    payload = []
    for o in rows:
        d = o.model_dump()
        d["date"] = o.date.isoformat()
        d["collected_at"] = o.collected_at.isoformat()
        d["raw_json"] = json.dumps(d.pop("raw"), ensure_ascii=False) if d.get("raw") is not None else None
        # normalize empty strings to None for key stability
        for k in ["variety_quality", "presentation_raw", "origin_state", "market", "notes", "source_url", "unit_norm"]:
            if d.get(k) == "":
                d[k] = None
        payload.append(d)
    if payload:
        conn.executemany(sql, payload)
    return conn.total_changes - before


def max_observation_date(conn: sqlite3.Connection, source: str = "sniim") -> str | None:
    row = conn.execute("SELECT max(date) FROM observations WHERE source=?", (source,)).fetchone()
    if not row:
        return None
    return row[0]
