from __future__ import annotations

import json
import sqlite3
from datetime import datetime

from precios_verduras.pipeline.publish import build_public_payload, export_public_json
from precios_verduras.pipeline.storage import SCHEMA


def _seed(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    rows = [
        ("2026-12-20", "aguacate", 30.0),
        ("2026-12-20", "aguacate", 34.0),
        ("2026-12-21", "aguacate", 35.0),
        ("2026-12-21", "jitomate", 40.0),
        ("2026-12-20", "lechuga", None),
    ]
    for date, canon, price in rows:
        conn.execute(
            """
            INSERT INTO observations (source, date, product_canon, product_raw, price_freq_per_kg_mxn, collected_at)
            VALUES ('sniim', ?, ?, ?, ?, '2026-12-21T10:00:00')
            """,
            (date, canon, canon, price),
        )
    conn.commit()


def test_build_public_payload_uses_markup_and_quantiles() -> None:
    with sqlite3.connect(":memory:") as conn:
        _seed(conn)
        payload = build_public_payload(conn, markup=1.35, now=datetime(2026, 12, 21, 12, 0, 0))

    assert payload["last_date"] == "2026-12-21"
    assert payload["min_date"] == "2026-12-20"
    assert payload["dates"] == ["2026-12-20", "2026-12-21"]
    assert payload["markup"] == 1.35
    aguacate = next(p for p in payload["products"] if p["id"] == "aguacate")
    assert aguacate["name"] == "🥑 Aguacate"
    assert aguacate["med"] == [32.0, 35.0]
    assert aguacate["p05"][0] is not None and aguacate["p05"][0] <= 32.0
    assert aguacate["p95"][0] is not None and aguacate["p95"][0] >= 33.0
    jitomate = next(p for p in payload["products"] if p["id"] == "jitomate")
    assert jitomate["med"] == [None, 40.0]
    assert all(p["id"] != "lechuga" for p in payload["products"])


def test_export_public_json(tmp_path) -> None:
    out = tmp_path / "docs" / "data" / "resumen.json"
    with sqlite3.connect(":memory:") as conn:
        _seed(conn)
        written = export_public_json(conn, out, markup=1.4)
    assert written == out
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["markup"] == 1.4
    assert len(data["products"]) == 2
