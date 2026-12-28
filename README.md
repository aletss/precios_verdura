# Precios Verduras y Frutas (MX)

**Ver app:** https://aletss.github.io/precios_verdura/

Proyecto para recopilar, normalizar y analizar precios diarios (y agregados semanales/mensuales) de verduras y frutas en México, usando **fuentes públicas y reales** del gobierno y mercados.

## Objetivo
- Obtener el **precio real** de cada producto (no estimaciones) desde fuentes oficiales.
- Guardar histórico para comparar por **día / semana / mes** y ver qué pasa en cada mercado y a nivel nacional.
- Medir dispersión (mín/máx/frecuente) y precio normalizado por kg para comparar productos y presentaciones.

## Fuentes (públicas)
| Fuente | Tipo | Cobertura | Campos clave |
|---|---|---|---|
| SNIIM (SE, Secretaría de Economía) — `economia-sniim.gob.mx` | Mayoreo (centrales de abasto) | Diario, nacional (origen/destino/mercado) | fecha, producto/variedad/calidad, presentación, origen, destino/mercado, precio_min, precio_max, precio_frec, obs |
| PROFECO QQP (Quién es Quién en los Precios) — `datos.profeco.gob.mx` / `datos.gob.mx` | Menudeo (tiendas/cadenas) | Diario (dump mensual CSV), nacional, CC BY 4.0 | producto, presentación, marca, categoría, cadena, tienda, ciudad/estado, precio, fecha |

> **v1 (por defecto): SNIIM Frutas y Hortalizas** (mayoreo). Fase 2: integrar PROFECO para comparar mayoreo vs menudeo.

## Modelo de datos (unificado)
Registro crudo `observations` (una fila = una cotización observada):
- `source` (sniim/profeco), `date` (YYYY-MM-DD)
- `product_raw`, `product_canon` (nombre normalizado), `variety_quality`
- `presentation_raw`, `unit_norm`, `kg_per_unit`
- `origin_state`, `market`/`destination`, `store`/`chain` (según fuente)
- `price_min_mxn`, `price_max_mxn`, `price_freq_mxn` (por presentación)
- **`price_freq_per_kg_mxn`** (referencia principal, MXN por kilogramo), `price_min_per_kg_mxn`, `price_max_per_kg_mxn`, `price_per_kg_mxn`
  - Se calcula al descargar dividiendo el precio entre el peso en kg de la presentación. Si la presentación no declara peso (pieza, docena, manojo), queda `NULL` y se conserva la presentación original.
- `currency` = MXN, `notes`, `collected_at`, `source_url`, `raw_json`

Agregados para análisis (`data/processed/{day,week,month}_prices.csv`):
- Por `period` × `product_canon` × `market`: `n_obs`, `avg_freq_presentacion_mxn`, `min/max_presentacion_mxn`, `avg_price_per_kg_mxn`, `min/max_price_per_kg_mxn`, `n_sin_precio_kg`.

Inspeccionar lo descargado: `python scripts/inspect_data.py --limit 10`

## Gráficas
`python scripts/plot_prices.py --products jitomate aguacate` genera `data/processed/graficas/precio_kg_<producto>.png`:
- Línea = mediana del precio de mayoreo (MXN/kg) + bandas sombreadas p05–p95 y p25–p75.
- **Precio sugerido al mercado** (línea naranja): estimación de lo que pagaría un consumidor en mercado/recaudería, calculada como `mediana mayoreo × factor` (`analysis.public_price_markup` en `config/settings.yml`, por defecto 1.35, o `--markup`). Es una estimación a partir de mayoreo; el precio de menudeo observado (PROFECO QQP) se integrará en Fase 2.

## App móvil y publicación
- `app.py`: app Streamlit para celular (3 columnas por producto: nombre/ref, input, resultado vs mercado) y gráficas Plotly. `pip install -e ".[app]"` y `streamlit run app.py` (o `--server.address 0.0.0.0` para abrir desde el celular en la misma Wi-Fi).
- `docs/index.html`: página estática sin dependencias para GitHub Pages, con la misma comparación y gráfica SVG táctil; lee `docs/data/resumen.json`.
- `python -m precios_verduras.cli publish` genera `docs/data/resumen.json` (~90 KB: 14 productos × 249 fechas de medianas y percentiles, más el factor). Ese único archivo se commitea diariamente; la DB de 40 MB permanece local y gitignored.
- `scripts/run_daily_since_last.ps1` (tarea `PreciosVerdurasDaily`, 09:30) corre la ingesta, agregados, `publish` y, si hay repo con remote, `git commit && git push` de `docs/data/resumen.json`. GitHub Pages sirve desde la carpeta `docs/` en `main` (el workflow de GitHub Actions no se usa para scrapear porque SNIIM bloquea IPs de cloud).

## Estructura
```
config/                 # canasta de productos y mercados (YAML)
data/
  raw/                  # respuestas/descargas crudas (gitignored)
  processed/            # exportes CSV/Parquet
  precios.sqlite        # base SQLite (gitignored)
src/precios_verduras/
  sources/              # scrapers por fuente (sniim.py, profeco.py)
  pipeline/             # normalize, load, aggregate, publish
  cli.py                # comandos CLI
app.py                  # app Streamlit móvil
docs/                   # página estática GitHub Pages + data/resumen.json
scripts/                # entrypoints y tarea diaria
tests/                  # pruebas de parsing/normalización/publicación
.github/workflows/      # workflow antiguo (no usado para scrapear)
TASKS.md                # plan y estado de tareas
AGENTS.md               # guía para agentes (opencode)
```

## Requisitos
- Python 3.11+
- Dependencias: `requests`, `beautifulsoup4`, `pandas`, `pyyaml`, `pydantic`, `python-dateutil`, `lxml` (ver `pyproject.toml`).

## Uso (previsto)
```bash
# instalar
python -m venv .venv && .venv\Scripts\activate
pip install -e ".[dev]"

# backfill (ej. último año) y corrida diaria
python -m precios_verduras.cli backfill --source sniim --days 365
python -m precios_verduras.cli daily --source sniim        # modo rápido: 1 GET + 1 POST por mercado (~12-16 s)
python -m precios_verduras.cli daily --source sniim --legacy  # consulta por término/producto (~3.5 min)

# exportar agregados
python -m precios_verduras.cli aggregate --period week
python -m precios_verduras.cli export --format csv
python -m precios_verduras.cli publish              # docs/data/resumen.json para GitHub Pages
```

## Cron local (Windows)
- `powershell -ExecutionPolicy Bypass -File scripts\install_daily_task.ps1` registra `PreciosVerdurasDaily` a las 09:30.
- `Start-ScheduledTask -TaskName PreciosVerdurasDaily` ejecuta ahora; logs en `data/logs/daily_*.log`.
- SNIIM bloquea rangos de IP de AWS (`[Errno 16] Device or resource busy`), por lo que Lambda/GitHub Actions no pueden scrapear directamente; la captura la hace la PC local.

## AWS Lambda (script único)
- `lambda_function.py` es una versión autocontenida (solo stdlib + `boto3`, incluido en Lambda) para copiar/pegar directamente en AWS Lambda (Python 3.11+).
- Crear tabla DynamoDB con partition key `pk` (String), capacidad bajo demanda; variable opcional `DYNAMODB_TABLE` (default `precios_verduras`).
- Handler: `lambda_handler(event, context)`; `event` acepta `days` (default 7), `start`/`end` (ISO), `dry_run`.
- Prueba local sin AWS: `python lambda_function.py --start 2026-12-24 --end 2026-12-24 --dry-run`.
- Rendimiento medido: 6 requests, 0.39 MB, ~12 s por día; escrituras idempotentes por `pk` = SHA-256 de la llave natural.

## Calidad y trazabilidad
- Dedupe/idempotencia por llave fuente+fecha+producto+presentación+origen+mercado.
- Validación: precios > 0, fechas válidas, normalización a MXN/kg, bandera de outliers (IQR por serie).
- Se conservan crudos para auditoría; cada fila guarda `source_url` y `collected_at`.
- Respeto a fuentes: rate-limit, reintentos, User-Agent claro, atribución (PROFECO CC BY 4.0).

## Licencia / nota
- Datos: propiedad de sus fuentes (SNIIM/SE, PROFECO). Este repo solo automatiza su consulta pública y cita la fuente.
- Código: por definir.
