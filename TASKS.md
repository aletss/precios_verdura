# Tareas del proyecto

Estado: `[ ]` pendiente · `[~]` en progreso · `[x]` hecho · `[!]` bloqueado

Actualizado: 2026-12-27

## Resumen
Construir un pipeline reproducible que extrae precios públicos (MX) de frutas/verduras, los normaliza a un esquema común, los guarda en SQLite y genera agregados diario/semana/mes para analizar el “precio real” por producto y mercado.

## Requisitos (confirmados)
- [x] Fuentes públicas y reales (gobierno/mercados MX).
- [x] Objetivo: conocer precio real por producto; análisis por día/semana/mes.
- [x] v1 por defecto: SNIIM (SE) frutas y hortalizas (mayoreo). Fase 2: PROFECO QQP (menudeo).
- [x] Cobertura v1: canasta básica + principales centrales de abasto (configurable a todo).
- [x] Histórico: backfill 365 días + incremental diario hacia adelante.
- [x] Stack: Python. Salida: SQLite + exportes CSV. Ejecución: manual + GitHub Actions diario.

## Plan de trabajo (con estado)
1. [x] Descubrimiento de fuentes públicas (SNIIM/SE, PROFECO QQP) y definición de esquema.
2. [x] Crear README con resumen, fuentes, modelo y uso.
3. [x] Crear TASKS.md (este archivo) con seguimiento.
4. [x] Agregar guía para agentes (`AGENTS.md`) y notas de tooling opencode (`.opencode/opencode.json`).
5. [x] Inicializar proyecto Python (`pyproject.toml`, paquete, `.gitignore`).
6. [x] Definir configuración (`config/basket.yml`, `config/markets.yml`, `config/settings.yml`).
7. [x] Implementar modelo/almacenamiento SQLite (schema + upsert idempotente).
8. [x] Implementar fuente SNIIM (fetch + parse + normalización a observaciones).
9. [x] Implementar pipeline (normalize, load, aggregate día/semana/mes).
10. [x] Implementar CLI (`backfill`, `daily`, `aggregate`, `export`, `discover-sniim`).
11. [x] Agregar pruebas (parsing SNIIM con fixture + normalización) — `5 passed`.
12. [x] Agregar workflow diario GitHub Actions (`.github/workflows/daily.yml`).
13. [x] Smoke test completo real SNIIM: backfill 365 días, 5 mercados, 15 productos -> 22,604 observaciones (2025-12-29 a 2026-12-24), 0 duplicados en llave natural, 0 precios inválidos.
13b. [x] Columna extra `price_per_kg_mxn` (+ `price_min/max/freq_per_kg_mxn`) calculada al descargar y en agregados (día/semana/mes). Nota: `lechuga` se cotiza por pieza/docena (sin peso) -> precio/kg null intencional.
13c. [x] Optimización modo diario: caché del formulario SNIIM + consulta `ddlProducto=-1` (Todos) y filtrado por canasta -> 7 requests / 0.39 MB / ~12-16 s por día (antes 229 requests / 9.2 MB / ~214 s). `--legacy` conserva la ruta anterior; upsert idempotente verificado (0 duplicados).
13d. [x] `lambda_function.py`: versión única/copy-paste para AWS Lambda + DynamoDB (stdlib + boto3), con `lambda_handler`, `DYNAMODB_TABLE`, ejecución local `--dry-run`. Verificado: 87 filas/día, 6 requests, 0.39 MB, ~12 s, `pk` idempotente SHA-256.
14. [ ] Documentar operación (backfill, cron, troubleshooting) y ejemplos de consulta SQL.
14b. [x] Gráficas diarias MXN/kg (`scripts/plot_prices.py`): mediana + sombra p05–p95/p25–p75 + línea de precio sugerido al mercado (factor configurable `analysis.public_price_markup`, default 1.35 tras investigación Profeco/CEDA).
15. [ ] (Fase 2) Integrar PROFECO QQP (descarga CSV mensual + normalización).
16. [ ] (Fase 2) Comparativo mayoreo vs menudeo y alertas de outliers.
17. [x] App `app.py` (Streamlit móvil, tarjetas 3 columnas y gráficas Plotly) + factor público ajustable 1.10–1.80. Semáforo calculado contra precio al mercado estimado (Barato <0%, Normal 0–20%, Caro 20–35%, Muy caro ≥35%), con detalle pequeño vs mayoreo.
18. [x] Publicación móvil vía GitHub Pages: `publish` genera `docs/data/resumen.json` (~90 KB) y `docs/index.html` (estática, sin dependencias, scroll vertical, gráfica SVG táctil). `run_daily_since_last.ps1` añade export + commit/push diario. Lambda/GitHub Actions descartados para ingesta por bloqueo IP SNIIM; cron local `PreciosVerdurasDaily` (09:30) es la fuente. Pruebas: 8 passed.

## Decisiones / notas
- “Precio real” = conservar min/max/frecuente reportado + `price_per_kg_mxn` normalizado + agregados por periodo.
- SNIIM no expone API oficial estable; el scraper es tolerante a HTML y registra `source_url`/`collected_at`.
- PROFECO: atribución CC BY 4.0; datos pueden cambiar retroactivamente (reingesta segura por upsert).
- Endpoint SNIIM verificado (200): `.../MercadosNacionales/PreciosDeMercado/Agricolas/ConsultaFrutasYHortalizas.aspx?SubOpcion=4` (selects como `ddlProducto`).

## Registro de avances
- 2026-12-27: Verificadas fuentes públicas (SNIIM/SE, PROFECO QQP). Creada base del proyecto (README, TASKS, AGENTS, .opencode/opencode.json, pyproject, config, paquete `src/precios_verduras`, CLI, storage/aggregate, scraper SNIIM). Pruebas de parsing/normalización pasan (5). Workflow diario agregado. `discover-sniim` confirma acceso al formulario real; queda smoke test POST real y ajuste de mapeo de campos.
