# AGENTS.md (guía para agentes)

Guía corta para trabajar con precisión en este repo.

## Propósito
Pipeline Python que extrae precios públicos de frutas/verduras en México (SNIIM/SE, luego PROFECO), normaliza y guarda en SQLite + CSV para análisis día/semana/mes.

## Comandos clave
- Instalar: `pip install -e ".[dev]"`
- Correr diario: `python -m precios_verduras.cli daily --source sniim`
- Backfill: `python -m precios_verduras.cli backfill --source sniim --days 365`
- Agregar: `python -m precios_verduras.cli aggregate --period week`
- Tests: `pytest -q`
- Lint (si instalado): `ruff check src tests`

## Convenciones
- Python >=3.11, tipado, funciones pequeñas y puras en `pipeline/`.
- No romper idempotencia: toda ingesta hace upsert por llave natural (source+fecha+producto+presentación+origen+mercado).
- Nunca commitear `data/` (DB/crudos) ni secretos. `data/` está gitignored.
- Mantener trazabilidad: cada observación guarda `source`, `source_url`, `collected_at`, `raw` opcional.
- Normalizar precios a MXN y calcular `price_per_kg_mxn` cuando haya peso conocido; si no, dejar null y conservar presentación.
- Scrapers: rate-limit, reintentos, User-Agent explícito, parsing tolerante; no hardcodear rutas absolutas.

## Layout
- `src/precios_verduras/sources/` conectores por fuente (solo extracción/parse).
- `src/precios_verduras/pipeline/` normalize/load/aggregate (lógica de negocio).
- `config/` canasta y mercados (YAML). `tests/` fixtures HTML/CSV.

## Fuentes (referencia)
- SNIIM Frutas y Hortalizas (SE): `https://www.economia-sniim.gob.mx/` (consulta mayoreo; campos min/max/frec por kg/presentación).
- PROFECO QQP datos abiertos: `https://datos.profeco.gob.mx/` / `https://www.datos.gob.mx/` (CC BY 4.0).

## Al editar
- Preferir cambiar config/YAML sobre código para ajustar canasta/mercados.
- Actualizar `TASKS.md` (estado) y `README.md` si cambia comportamiento o comandos.
- Agregar/ajustar tests cuando se toque parsing o normalización.
