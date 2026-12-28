"""Versión autocontenida (copy/paste) para AWS Lambda + DynamoDB.

Requisitos en Lambda: Python 3.11+ (boto3 viene incluido en el runtime).
Tabla DynamoDB: partition key `pk` (String), capacidad bajo demanda.
Variables de entorno opcionales: DYNAMODB_TABLE (default: precios_verduras).

Prueba local sin AWS: python lambda_function.py --start 2026-12-24 --end 2026-12-24 --dry-run
"""

from __future__ import annotations

import argparse
import hashlib
import html as html_lib
import json
import os
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from html.parser import HTMLParser
from typing import Any

SNIIM_URL = os.environ.get(
    "SNIIM_URL",
    "https://www.economia-sniim.gob.mx/nuevo/Consultas/MercadosNacionales/"
    "PreciosDeMercado/Agricolas/ConsultaFrutasYHortalizas.aspx?SubOpcion=4",
)
USER_AGENT = os.environ.get(
    "SNIIM_USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
)
RATE_LIMIT_SECONDS = float(os.environ.get("RATE_LIMIT_SECONDS", "1.0"))
TIMEOUT_SECONDS = int(os.environ.get("TIMEOUT_SECONDS", "30"))
RETRIES = int(os.environ.get("RETRIES", "3"))
TABLE_NAME = os.environ.get("DYNAMODB_TABLE", "precios_verduras")
PUBLIC_PRICE_MARKUP = 1.5
PROXY_URL = os.environ.get("PROXY_URL")  # ej. http://user:pass@host:port (residencial)
# Alternativa si SNIIM bloquea la IP de Lambda: envía el HTML desde otro origen (PC/GitHub Actions/proxy propio).
# Contrato: POST {"url":..., "form":{...}|null} -> {"html":"..."}  (si form es null = GET)
FETCH_PROXY_URL = os.environ.get("FETCH_PROXY_URL")
FETCH_PROXY_TOKEN = os.environ.get("FETCH_PROXY_TOKEN")

MARKETS = [
    "DF: Central de Abasto de Iztapalapa DF",
    "Jalisco: Mercado Felipe Ángeles de Guadalajara",
    'Nuevo León: Mercado de Abasto "Estrella" de San Nicolás de los Garza',
    "Puebla: Central de Abasto de Puebla",
    "Baja California : Central de Abasto INDIA, Tijuana",
]

BASKET: dict[str, list[str]] = {
    "jitomate": ["Tomate Saladette - Primera", "Tomate Bola - Primera"],
    "cebolla": ["Cebolla Bola - Primera"],
    "papa": ["Papa Alpha - Primera", "Papa Blanca - Primera"],
    "chile_serrano": ["Chile Serrano - Primera"],
    "chile_jalapeno": ["Chile Jalapeño - Primera"],
    "limon": ["Limón s/semilla - Primera", "Limón c/semilla # 5 - Primera", "Limón c/semilla # 4 - Primera"],
    "aguacate": ["Aguacate Hass - Primera"],
    "platano": ["Plátano Tabasco - Primera"],
    "manzana": ["Manzana Golden Delicious - Primera"],
    "naranja": ["Naranja Valencia mediana - Primera", "Naranja Valencia grande - Primera", "Naranja Valencia chica - Primera"],
    "zanahoria": ["Zanahoria Mediana - Primera", "Zanahoria leña - Primera"],
    "lechuga": ["Lechuga Romanita grande - Primera", "Lechuga Orejona grande - Primera"],
    "calabacita": ["Calabacita Italiana - Primera"],
    "pepino": ["Pepino - Primera"],
    "nopal": ["Nopal - Primera"],
}

KG_RE = re.compile(r"(?P<num>\d+(?:[\.,]\d+)?)\s*kg", re.IGNORECASE)
G_RE = re.compile(r"(?P<num>\d+(?:[\.,]\d+)?)\s*g\b", re.IGNORECASE)


def _norm(value: str | None) -> str | None:
    if value is None:
        return None
    v = unicodedata.normalize("NFKC", value).strip()
    v = re.sub(r"\s+", " ", v)
    return v or None


TERM_LOOKUP: dict[str, tuple[str, str]] = {
    _norm(term) or term: (canon, term)
    for canon, terms in BASKET.items()
    for term in terms
}


def _parse_price(value: str | None) -> float | None:
    if not value:
        return None
    s = value.strip().replace("$", "").replace(",", "").replace(" ", "")
    if not s or s in {"-", "NA", "N/D", "S/D"}:
        return None
    try:
        n = float(s)
    except ValueError:
        return None
    return n if n > 0 else None


def _kg_per_unit(presentation: str | None) -> float | None:
    if not presentation:
        return None
    p = presentation.lower()
    if "kilogramo" in p or p.strip() == "kg":
        return 1.0
    m = KG_RE.search(p)
    if m:
        return float(m.group("num").replace(",", "."))
    m = G_RE.search(p)
    if m:
        return float(m.group("num").replace(",", ".")) / 1000.0
    return None


def _parse_date(value: str) -> date | None:
    v = value.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    m = re.search(r"(\d{2}/\d{2}/\d{4})", v)
    if m:
        try:
            return datetime.strptime(m.group(1), "%d/%m/%Y").date()
        except ValueError:
            return None
    return None


class TableParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self._table: list[list[str]] | None = None
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self._table = []
        elif tag == "tr" and self._table is not None:
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cell is not None and self._row is not None:
            text = "".join(self._cell).replace("\xad", "").replace("\u200b", "")
            self._row.append(_norm(text) or "")
            self._cell = None
        elif tag == "tr" and self._row is not None and self._table is not None:
            self._table.append(self._row)
            self._row = None
        elif tag == "table" and self._table is not None:
            self.tables.append(self._table)
            self._table = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def _decode(raw: bytes) -> str:
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        m = re.search(rb'charset=["\']?\s*([\w-]+)', raw[:2048], re.IGNORECASE)
        enc = m.group(1).decode("ascii", "ignore") if m else "windows-1252"
        try:
            return raw.decode(enc, errors="replace")
        except LookupError:
            return raw.decode("windows-1252", errors="replace")


class Sniim:
    def __init__(self) -> None:
        self.requests = 0
        self.bytes = 0
        self.state: dict[str, Any] | None = None
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": PROXY_URL, "https": PROXY_URL}) if PROXY_URL else urllib.request.ProxyHandler({})
        )

    def _request_direct(self, url: str, data: dict[str, str] | None = None) -> str:
        body = urllib.parse.urlencode(data).encode("ascii") if data is not None else None
        req = urllib.request.Request(
            url,
            data=body,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "es-MX,es;q=0.9,en;q=0.5",
                "Origin": "https://www.economia-sniim.gob.mx",
                "Referer": SNIIM_URL,
                "Connection": "keep-alive",
            },
        )
        last: Exception | None = None
        for i in range(RETRIES):
            try:
                with self.opener.open(req, timeout=TIMEOUT_SECONDS) as resp:
                    raw = resp.read()
                    self.requests += 1
                    self.bytes += len(raw)
                    return _decode(raw)
            except Exception as exc:  # noqa: BLE001
                last = exc
                time.sleep(1.5 * (i + 1))
        raise RuntimeError(f"SNIIM request failed: {last}")

    def _request_via_proxy(self, url: str, data: dict[str, str] | None = None) -> str:
        payload = json.dumps({"url": url, "form": data}).encode("utf-8")
        headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
        if FETCH_PROXY_TOKEN:
            headers["Authorization"] = f"Bearer {FETCH_PROXY_TOKEN}"
        req = urllib.request.Request(FETCH_PROXY_URL, data=payload, headers=headers)
        last: Exception | None = None
        for i in range(RETRIES):
            try:
                with self.opener.open(req, timeout=TIMEOUT_SECONDS) as resp:
                    raw = resp.read()
                    self.requests += 1
                    self.bytes += len(raw)
                    obj = json.loads(_decode(raw))
                    if isinstance(obj, str):
                        return obj
                    if "html" in obj:
                        return str(obj["html"])
                    raise RuntimeError(f"fetch proxy: respuesta sin 'html': {list(obj)[:5]}")
            except Exception as exc:  # noqa: BLE001
                last = exc
                time.sleep(1.5 * (i + 1))
        raise RuntimeError(f"SNIIM request via fetch-proxy failed: {last}")

    def _request(self, url: str, data: dict[str, str] | None = None) -> str:
        if FETCH_PROXY_URL:
            return self._request_via_proxy(url, data)
        return self._request_direct(url, data)

    def prime(self) -> None:
        html = self._request(SNIIM_URL)
        hidden = {
            m.group(1): html_lib.unescape(m.group(2))
            for m in re.finditer(r'<input[^>]*type=["\']hidden["\'][^>]*name=["\']([^"\']+)["\'][^>]*value=["\']([^"\']*)["\']', html, re.I)
        }
        hidden.update({
            m.group(1): html_lib.unescape(m.group(2))
            for m in re.finditer(r'<input[^>]*name=["\']([^"\']+)["\'][^>]*type=["\']hidden["\'][^>]*value=["\']([^"\']*)["\']', html, re.I)
        })
        date_names = [
            m.group(1)
            for m in re.finditer(r'<input[^>]*name=["\']([^"\']*(?:FechaIni|FechaFin|FechaInicio|FechaFinal)[^"\']*)["\']', html, re.I)
        ]
        btn = re.search(
            r'<input[^>]*type=["\'](?:submit|image)["\'][^>]*name=["\']([^"\']*(?:Consultar|Buscar|btnBuscar)[^"\']*)["\']',
            html,
            re.I,
        )
        btn_data: dict[str, str] = {}
        if btn:
            name = btn.group(1)
            btn_data[name] = "Consultar"
            btn_data[f"{name}.x"] = "1"
            btn_data[f"{name}.y"] = "1"
        self.state = {
            "hidden": hidden,
            "date_names": date_names,
            "btn_data": btn_data,
            "mkt_options": self._select_options(html, "ddlDestino"),
        }
        if not self.state["mkt_options"]:
            raise RuntimeError("SNIIM: no se encontraron opciones de mercado")

    @staticmethod
    def _select_options(html: str, select_name: str) -> dict[str, str]:
        block = re.search(rf'<select[^>]*name=["\']{re.escape(select_name)}["\'][^>]*>(.*?)</select>', html, re.I | re.S)
        if not block:
            return {}
        return {
            html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip(): m.group(1)
            for m in re.finditer(r'<option[^>]*value=["\']([^"\']+)["\'][^>]*>(.*?)</option>', block.group(1), re.I | re.S)
            if m.group(1)
        }

    @staticmethod
    def _select_value(options: dict[str, str], match: str) -> str | None:
        mn = _norm(match) or ""
        if mn in options:
            return options[mn]
        for text, val in options.items():
            tn = _norm(text) or ""
            if mn in tn or tn in mn:
                return val
        return None

    def fetch_market(self, market: str, start: date, end: date) -> list[dict[str, Any]]:
        if self.state is None:
            self.prime()
        state = self.state
        mkt_val = self._select_value(state["mkt_options"], market)
        if not mkt_val:
            return []
        data = dict(state["hidden"])
        data["ddlProducto"] = "-1"
        data["ddlDestino"] = mkt_val
        for name in state["date_names"]:
            data[name] = end.strftime("%d/%m/%Y") if ("fin" in name.lower() or "final" in name.lower()) else start.strftime("%d/%m/%Y")
        data.update(state["btn_data"])
        time.sleep(RATE_LIMIT_SECONDS)
        html = self._request(SNIIM_URL, data)
        return self._parse_results(html, default_market=market, default_date=start if start == end else None)

    def _parse_results(self, html: str, *, default_market: str, default_date: date | None) -> list[dict[str, Any]]:
        parser = TableParser()
        parser.feed(html)
        best: tuple[int, list[list[str]], list[str]] = (-1, [], [])
        for table in parser.tables:
            if not table:
                continue
            headers = [h.lower() for h in table[0]]
            blob = " ".join(headers)
            score = sum(k in blob for k in ("fecha", "origen", "destino", "min", "max", "frec", "present"))
            if score > best[0]:
                best = (score, table, headers)
        score, table, headers = best
        if score < 2:
            return []
        idx = {h: i for i, h in enumerate(headers)}

        def col(*names: str) -> int | None:
            for name in names:
                for k, v in idx.items():
                    if name.lower() in k:
                        return v
            return None

        c_fecha, c_prod, c_var = col("fecha"), col("producto"), col("variedad", "calidad")
        c_pres, c_origen, c_dest = col("present"), col("origen"), col("destino", "mercado")
        c_pmin, c_pmax, c_pfrec, c_obs = col("mín", "min"), col("máx", "max"), col("frec"), col("obs")

        out: list[dict[str, Any]] = []
        for cells in table[1:]:
            if not cells:
                continue
            if c_prod is not None and c_prod < len(cells) and cells[c_prod].lower() == "producto":
                continue
            pmin = _parse_price(cells[c_pmin]) if c_pmin is not None and c_pmin < len(cells) else None
            pmax = _parse_price(cells[c_pmax]) if c_pmax is not None and c_pmax < len(cells) else None
            pfrec = _parse_price(cells[c_pfrec]) if c_pfrec is not None and c_pfrec < len(cells) else None
            if not any((pmin, pmax, pfrec)):
                continue
            if c_fecha is not None and c_fecha < len(cells):
                d = _parse_date(cells[c_fecha] or "")
                if d is None:
                    continue
            elif default_date is not None:
                d = default_date
            else:
                continue
            product_raw = cells[c_prod] if c_prod is not None and c_prod < len(cells) else ""
            calidad = cells[c_var] if c_var is not None and c_var < len(cells) else ""
            term = f"{product_raw} - {calidad}" if calidad and calidad != "Calidad" else product_raw
            match = TERM_LOOKUP.get(_norm(term) or "")
            if not match:
                continue
            canon, label = match
            presentation = cells[c_pres] if c_pres is not None and c_pres < len(cells) else None
            origin = cells[c_origen] if c_origen is not None and c_origen < len(cells) else None
            market = cells[c_dest] if c_dest is not None and c_dest < len(cells) else default_market
            kgu = _kg_per_unit(presentation)
            pmin_kg = pmin / kgu if pmin is not None and kgu else None
            pmax_kg = pmax / kgu if pmax is not None and kgu else None
            pfrec_kg = pfrec / kgu if pfrec is not None and kgu else None
            out.append({
                "source": "sniim",
                "date": d.isoformat(),
                "product_canon": canon,
                "variety_quality": label,
                "product_raw": label,
                "presentation_raw": presentation,
                "origin_state": origin,
                "market": market,
                "unit_norm": "kg" if any((pmin_kg, pmax_kg, pfrec_kg)) else "unit",
                "kg_per_unit": kgu,
                "price_min_mxn": pmin,
                "price_max_mxn": pmax,
                "price_freq_mxn": pfrec,
                "price_min_per_kg_mxn": pmin_kg,
                "price_max_per_kg_mxn": pmax_kg,
                "price_freq_per_kg_mxn": pfrec_kg,
                "price_per_kg_mxn": pfrec_kg or pmin_kg or pmax_kg,
                "public_price_per_kg_mxn": (pfrec_kg or pmin_kg or pmax_kg) * PUBLIC_PRICE_MARKUP
                if any((pmin_kg, pmax_kg, pfrec_kg)) else None,
                "notes": cells[c_obs] if c_obs is not None and c_obs < len(cells) else None,
                "source_url": SNIIM_URL,
                "collected_at": datetime.now(timezone.utc).isoformat(),
            })
        return out


def to_dynamodb_item(row: dict[str, Any]) -> dict[str, Any]:
    natural = "|".join(str(row.get(k) or "") for k in (
        "source", "date", "product_canon", "variety_quality",
        "presentation_raw", "origin_state", "market",
    ))
    item: dict[str, Any] = {"pk": hashlib.sha256(natural.encode("utf-8")).hexdigest()}
    for k, v in row.items():
        if v is None:
            continue
        if isinstance(v, float):
            item[k] = Decimal(str(v))
        else:
            item[k] = str(v)
    return item


def run(days: int = 7, start: date | None = None, end: date | None = None, dry_run: bool = False) -> dict[str, Any]:
    t0 = time.time()
    end = end or (date.today() - timedelta(days=1))
    start = start or (end - timedelta(days=days))
    client = Sniim()
    client.prime()
    rows: list[dict[str, Any]] = []
    for market in MARKETS:
        try:
            rows.extend(client.fetch_market(market, start, end))
        except Exception as exc:  # noqa: BLE001
            print(f"warn {market}: {exc}")
    written = 0
    if not dry_run and rows:
        import boto3
        table = boto3.resource("dynamodb").Table(TABLE_NAME)
        with table.batch_writer() as batch:
            for row in rows:
                batch.put_item(Item=to_dynamodb_item(row))
                written += 1
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "markets": len(MARKETS),
        "rows": len(rows),
        "written": written,
        "requests": client.requests,
        "bytes": client.bytes,
        "elapsed_s": round(time.time() - t0, 1),
    }


def lambda_handler(event: dict[str, Any] | None = None, context: Any = None) -> dict[str, Any]:
    event = event or {}
    start = date.fromisoformat(event["start"]) if event.get("start") else None
    end = date.fromisoformat(event["end"]) if event.get("end") else None
    days = int(event.get("days", 7))
    return run(days=days, start=start, end=end, dry_run=bool(event.get("dry_run", False)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--start", type=str, default=None)
    ap.add_argument("--end", type=str, default=None)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    result = run(
        days=a.days,
        start=date.fromisoformat(a.start) if a.start else None,
        end=date.fromisoformat(a.end) if a.end else None,
        dry_run=a.dry_run,
    )
    print(json.dumps(result, ensure_ascii=True))
