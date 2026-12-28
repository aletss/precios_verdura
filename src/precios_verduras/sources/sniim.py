from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Iterable

import requests
from bs4 import BeautifulSoup

from precios_verduras.models import Observation
from precios_verduras.pipeline.normalize import compute_price_per_kg, norm_text, parse_price, slug

DEFAULT_HEADERS = {
    "User-Agent": "precios-verduras/0.1 (+contacto:local)",
    "Accept-Language": "es-MX,es;q=0.9",
}


@dataclass
class SniimConfig:
    base_url: str = "https://www.economia-sniim.gob.mx/nuevo"
    endpoint: str = "/Consultas/MercadosNacionales/PreciosDeMercado/Agricolas/ConsultaFrutasYHortalizas.aspx?SubOpcion=4"
    rate_limit_seconds: float = 1.0
    timeout_seconds: int = 30
    retries: int = 3
    user_agent: str = DEFAULT_HEADERS["User-Agent"]


class SniimClient:
    source = "sniim"

    def __init__(self, config: SniimConfig | None = None) -> None:
        self.cfg = config or SniimConfig()
        self.session = requests.Session()
        self.session.headers.update({**DEFAULT_HEADERS, "User-Agent": self.cfg.user_agent})
        self._form_state: dict[str, Any] | None = None

    def _build_form_state(self, refresh: bool = False) -> dict[str, Any]:
        if self._form_state is not None and not refresh:
            return self._form_state
        soup = self.fetch_form()
        form = soup.find("form")
        if not form:
            raise RuntimeError("SNIIM: no form found on consulta page")
        action = form.get("action") or self.url
        post_url = requests.compat.urljoin(self.url, action)
        hidden = self._hidden_fields(soup)
        select_names = [t.get("name") for t in soup.find_all(["select", "input"]) if t.get("name")]

        def find_name(fragment: str) -> str | None:
            for name in select_names:
                if name and fragment.lower() in name.lower():
                    return name
            return None

        prod_name = find_name("Producto") or find_name("prod")
        mkt_name = find_name("Mercado") or find_name("Destino")
        if not prod_name or not mkt_name:
            raise RuntimeError(f"SNIIM: could not locate product/market selects (found product={prod_name} market={mkt_name})")

        date_names = [n for n in select_names if n and any(frag.lower() in n.lower() for frag in ("FechaIni", "FechaFin", "FechaInicio", "FechaFinal"))]
        btn = soup.find(
            "input",
            attrs={"type": re.compile("submit|image", re.I), "name": re.compile("Consultar|Buscar|btnBuscar", re.I)},
        )
        btn_data: dict[str, str] = {}
        if btn and btn.get("name"):
            name = btn["name"]
            btn_data[name] = btn.get("value", "Consultar")
            if (btn.get("type") or "").lower() == "image":
                btn_data[f"{name}.x"] = "1"
                btn_data[f"{name}.y"] = "1"

        all_option = None
        sel = soup.find("select", attrs={"name": re.compile(re.escape(prod_name))})
        if sel:
            for opt in sel.find_all("option"):
                txt = (opt.get_text() or "").strip().lower()
                val = (opt.get("value") or "").strip()
                if val and ("todos" in txt or "todas" in txt or val == "-1"):
                    all_option = val
                    break

        self._form_state = {
            "soup": soup,
            "post_url": post_url,
            "hidden": hidden,
            "prod_name": prod_name,
            "mkt_name": mkt_name,
            "date_names": date_names,
            "btn_data": btn_data,
            "all_product_option": all_option,
        }
        return self._form_state

    def prime_form(self) -> None:
        self._build_form_state(refresh=True)

    def _build_post_data(
        self,
        state: dict[str, Any],
        *,
        product_value: str,
        market_value: str,
        start: date,
        end: date,
    ) -> dict[str, str]:
        soup: BeautifulSoup = state["soup"]
        data = dict(state["hidden"])
        data[state["prod_name"]] = product_value
        data[state["mkt_name"]] = market_value
        start_str = start.strftime("%d/%m/%Y")
        end_str = end.strftime("%d/%m/%Y")
        for name in state["date_names"]:
            data[name] = end_str if ("fin" in name.lower() or "final" in name.lower()) else start_str
        data.update(state["btn_data"])
        if not state["btn_data"]:
            data.setdefault("__EVENTTARGET", "")
            data.setdefault("__EVENTARGUMENT", "")
        return data

    @property
    def url(self) -> str:
        return self.cfg.base_url.rstrip("/") + "/" + self.cfg.endpoint.lstrip("/")

    def _get(self, url: str, params: dict[str, Any] | None = None) -> requests.Response:
        last_exc: Exception | None = None
        for i in range(self.cfg.retries):
            try:
                resp = self.session.get(url, params=params, timeout=self.cfg.timeout_seconds)
                resp.raise_for_status()
                return resp
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                time.sleep(1.5 * (i + 1))
        raise RuntimeError(f"SNIIM GET failed: {url}: {last_exc}")

    def _post(self, url: str, data: dict[str, Any]) -> requests.Response:
        last_exc: Exception | None = None
        for i in range(self.cfg.retries):
            try:
                resp = self.session.post(url, data=data, timeout=self.cfg.timeout_seconds)
                resp.raise_for_status()
                return resp
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                time.sleep(1.5 * (i + 1))
        raise RuntimeError(f"SNIIM POST failed: {url}: {last_exc}")

    def fetch_form(self) -> BeautifulSoup:
        resp = self._get(self.url)
        return BeautifulSoup(resp.text, "lxml")

    @staticmethod
    def _hidden_fields(soup: BeautifulSoup) -> dict[str, str]:
        data: dict[str, str] = {}
        for inp in soup.select("input[type=hidden][name]"):
            data[inp["name"]] = inp.get("value", "")
        return data

    @staticmethod
    def _select_value(soup: BeautifulSoup, select_name: str, match: str) -> str | None:
        sel = soup.find("select", attrs={"name": re.compile(re.escape(select_name))})
        if not sel:
            # try by id fragment
            sel = soup.find("select", attrs={"id": re.compile(re.escape(select_name))})
        if not sel:
            return None
        match_norm = match.strip().lower()
        # exact/contains match on option text
        best = None
        for opt in sel.find_all("option"):
            text = (opt.get_text() or "").strip()
            val = opt.get("value")
            if not val:
                continue
            tn = text.lower()
            if tn == match_norm:
                return val
            if match_norm in tn or tn in match_norm:
                best = val
        return best

    def discover_options(self) -> dict[str, list[dict[str, str]]]:
        soup = self.fetch_form()
        out: dict[str, list[dict[str, str]]] = {}
        for sel in soup.find_all("select"):
            name = sel.get("name") or sel.get("id") or "unknown"
            opts = []
            for opt in sel.find_all("option"):
                val = (opt.get("value") or "").strip()
                txt = (opt.get_text() or "").strip()
                if val:
                    opts.append({"value": val, "text": txt})
            out[name] = opts
        return out

    def fetch_market_prices(
        self,
        *,
        product_term: str,
        market_name: str,
        start: date,
        end: date,
        product_canon: str | None = None,
    ) -> list[Observation]:
        """
        Fetch prices for one product term and one destination market over a date range.
        NOTE: SNIIM is an ASP.NET form; field names can change. This implementation
        discovers controls heuristically and raises a clear error if not found.
        """
        state = self._build_form_state()
        soup = state["soup"]
        post_url = state["post_url"]
        prod_val = self._select_value(soup, state["prod_name"], product_term)
        mkt_val = self._select_value(soup, state["mkt_name"], market_name)
        if not prod_val:
            raise RuntimeError(f"SNIIM: product not found in form options: {product_term}")
        if not mkt_val:
            raise RuntimeError(f"SNIIM: market not found in form options: {market_name}")

        def parse_resp(resp: requests.Response) -> list[Observation]:
            return parse_results_html(
                resp.text,
                source_url=post_url,
                default_market=market_name,
                product_canon=product_canon or slug(product_term),
                product_label=product_term,
                default_date=start if start == end else None,
            )

        for attempt in (0, 1):
            data = self._build_post_data(
                state,
                product_value=prod_val,
                market_value=mkt_val,
                start=start,
                end=end,
            )
            time.sleep(self.cfg.rate_limit_seconds)
            resp = self._post(post_url, data)
            rows = parse_resp(resp)
            if rows or attempt == 1:
                return rows
            state = self._build_form_state(refresh=True)
            soup = state["soup"]
            post_url = state["post_url"]
            prod_val = self._select_value(soup, state["prod_name"], product_term)
            mkt_val = self._select_value(soup, state["mkt_name"], market_name)
        return []

    def fetch_basket(
        self,
        *,
        basket: list[dict[str, Any]],
        markets: list[dict[str, Any]],
        start: date,
        end: date,
    ) -> Iterable[Observation]:
        for item in basket:
            canon = str(item.get("canonical") or item.get("name") or "producto")
            terms = item.get("terms") or [canon]
            for term in terms:
                for m in markets:
                    market_name = str(m.get("name") or m.get("market") or "")
                    if not market_name:
                        continue
                    try:
                        rows = self.fetch_market_prices(
                            product_term=str(term),
                            market_name=market_name,
                            start=start,
                            end=end,
                            product_canon=canon,
                        )
                        for r in rows:
                            yield r
                    except Exception:
                        # fail-soft per product/market; caller logs
                        continue

    def fetch_all_market_prices(
        self,
        *,
        market_name: str,
        start: date,
        end: date,
    ) -> list[Observation]:
        state = self._build_form_state()
        mkt_val = self._select_value(state["soup"], state["mkt_name"], market_name)
        if not mkt_val:
            raise RuntimeError(f"SNIIM: market not found in form options: {market_name}")
        all_val = state["all_product_option"]
        if not all_val:
            raise RuntimeError("SNIIM: 'Todos' product option not available")

        for attempt in (0, 1):
            data = self._build_post_data(
                state,
                product_value=all_val,
                market_value=mkt_val,
                start=start,
                end=end,
            )
            time.sleep(self.cfg.rate_limit_seconds)
            resp = self._post(state["post_url"], data)
            rows = parse_results_html(
                resp.text,
                source_url=state["post_url"],
                default_market=market_name,
                default_date=start if start == end else None,
            )
            if rows or attempt == 1:
                return rows
            state = self._build_form_state(refresh=True)
            mkt_val = self._select_value(state["soup"], state["mkt_name"], market_name)
            all_val = state["all_product_option"]
        return []

    def fetch_basket_fast(
        self,
        *,
        basket: list[dict[str, Any]],
        markets: list[dict[str, Any]],
        start: date,
        end: date,
    ) -> Iterable[Observation]:
        lookup: dict[str, tuple[str, str]] = {}
        for item in basket:
            canon = str(item.get("canonical") or item.get("name") or "producto")
            for term in item.get("terms") or [canon]:
                lookup[norm_text(str(term))] = (canon, str(term))
        for m in markets:
            market_name = str(m.get("name") or m.get("market") or "")
            if not market_name:
                continue
            try:
                rows = self.fetch_all_market_prices(market_name=market_name, start=start, end=end)
            except Exception:
                continue
            for r in rows:
                if not any((r.price_min_mxn, r.price_max_mxn, r.price_freq_mxn)):
                    continue
                calidad = r.variety_quality or "Primera"
                product_raw = r.product_raw or ""
                label = f"{product_raw} - {calidad}" if calidad and not product_raw.endswith(calidad) else product_raw
                match = lookup.get(norm_text(label))
                if not match:
                    continue
                canon, term = match
                r.product_raw = term
                r.variety_quality = term
                r.product_canon = canon
                yield r


def parse_results_html(
    html: str,
    *,
    source_url: str,
    default_market: str | None = None,
    product_canon: str | None = None,
    product_label: str | None = None,
    default_date: date | None = None,
) -> list[Observation]:
    soup = BeautifulSoup(html, "lxml")
    # find the largest table that looks like results
    best_table = None
    best_score = -1
    best_headers: list[str] = []
    for table in soup.find_all("table"):
        first = table.find("tr")
        headers = [norm_text(c.get_text(" ", strip=True)) or "" for c in first.find_all(["th", "td"])] if first else []
        header_blob = " ".join(h.lower() for h in headers)
        score = sum(k in header_blob for k in ["fecha", "origen", "destino", "min", "max", "frec", "present"])
        if score > best_score:
            best_score = score
            best_table = table
            best_headers = headers
    if best_table is None or best_score < 2:
        return []

    # map headers
    headers = best_headers
    idx = {h.lower(): i for i, h in enumerate(headers)}

    def col(*names: str) -> int | None:
        for name in names:
            for k, v in idx.items():
                if name.lower() in k:
                    return v
        return None

    c_fecha = col("fecha")
    c_pres = col("present")
    c_origen = col("origen")
    c_dest = col("destino", "mercado")
    c_pmin = col("mín", "min")
    c_pmax = col("máx", "max")
    c_pfrec = col("frec")
    c_obs = col("obs")
    c_prod = col("producto")
    c_var = col("variedad", "calidad")

    header_blob = " ".join(h.lower() for h in headers)
    per_kg_hint = "kg" in header_blob or "kilogramo" in header_blob

    out: list[Observation] = []
    rows = best_table.find_all("tr")
    current_product = product_canon
    for tr in rows:
        cells_raw = tr.find_all(["td", "th"])
        cells = [norm_text(td.get_text(" ", strip=True)) for td in cells_raw]
        if not cells:
            continue
        if c_prod is not None and c_prod < len(cells) and cells[c_prod].strip().lower() == "producto":
            continue
        if not any(
            parse_price(cells[c])
            for c in (c_pmin, c_pmax, c_pfrec)
            if c is not None and c < len(cells)
        ):
            continue
        # category/group row like "Frutas" spanning columns
        if len(cells) == 1:
            txt = cells[0] or ""
            if txt and _parse_date(txt) is None:
                current_product = slug(txt) if not product_canon else current_product
                continue
        if c_fecha is not None and c_fecha < len(cells):
            d = _parse_date(cells[c_fecha] or "")
            if d is None:
                continue
        elif default_date is not None:
            d = default_date
        else:
            continue
        product_raw = cells[c_prod] if c_prod is not None and c_prod < len(cells) else (product_label or product_canon or current_product or "producto")
        product_raw = product_raw or (product_label or product_canon or current_product or "producto")
        presentation = cells[c_pres] if c_pres is not None and c_pres < len(cells) else None
        origin = cells[c_origen] if c_origen is not None and c_origen < len(cells) else None
        market = cells[c_dest] if c_dest is not None and c_dest < len(cells) else default_market
        pmin = parse_price(cells[c_pmin]) if c_pmin is not None and c_pmin < len(cells) else None
        pmax = parse_price(cells[c_pmax]) if c_pmax is not None and c_pmax < len(cells) else None
        pfrec = parse_price(cells[c_pfrec]) if c_pfrec is not None and c_pfrec < len(cells) else None
        notes = cells[c_obs] if c_obs is not None and c_obs < len(cells) else None
        variety = cells[c_var] if c_var is not None and c_var < len(cells) else product_label
        canon = product_canon or slug(product_raw)
        from precios_verduras.pipeline.normalize import kg_per_unit as _kg_per_unit
        kgu = _kg_per_unit(presentation)
        # SNIIM "Frutas y Hortalizas" reports price per presentation (box/kg/etc.)
        pmin_kg = compute_price_per_kg(pmin, presentation, price_is_per_kg=False if kgu and kgu != 1.0 else None)
        pmax_kg = compute_price_per_kg(pmax, presentation, price_is_per_kg=False if kgu and kgu != 1.0 else None)
        pfrec_kg = compute_price_per_kg(pfrec, presentation, price_is_per_kg=False if kgu and kgu != 1.0 else None)
        per_kg = pfrec_kg or pmin_kg or pmax_kg
        raw = {"cells": cells, "headers": headers}
        out.append(
            Observation(
                source="sniim",
                date=d,
                product_raw=product_raw,
                product_canon=canon,
                variety_quality=variety,
                presentation_raw=presentation,
                unit_norm="kg" if per_kg is not None else "unit",
                kg_per_unit=kgu,
                origin_state=origin,
                market=market,
                price_min_mxn=pmin,
                price_max_mxn=pmax,
                price_freq_mxn=pfrec,
                price_min_per_kg_mxn=pmin_kg,
                price_max_per_kg_mxn=pmax_kg,
                price_freq_per_kg_mxn=pfrec_kg,
                price_per_kg_mxn=per_kg,
                notes=notes,
                source_url=source_url,
                collected_at=datetime.utcnow(),
                raw=raw,
            )
        )
    return out


def _parse_date(value: str) -> date | None:
    v = value.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            continue
    # sometimes includes weekday
    m = re.search(r"(\d{2}/\d{2}/\d{4})", v)
    if m:
        try:
            return datetime.strptime(m.group(1), "%d/%m/%Y").date()
        except ValueError:
            return None
    return None
