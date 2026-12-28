from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DB_PATH = Path("data/precios.sqlite")
# Estimación basada en referencias públicas:
# - CEDA suele 10-45% más barata que menudeo (comparativos Profeco/CEDA).
# - Verdulerías: margen bruto típico ~35-50% y merma 8-20%.
# 1.35 es punto medio práctico. NO es precio observado; varía por ciudad/producto/formato.
DEFAULT_MARKUP = 1.35

NAMES = {
    "aguacate": "🥑 Aguacate",
    "calabacita": "🥒 Calabacita",
    "cebolla": "🧅 Cebolla",
    "champinon": "🍄 Champiñón",
    "chile_jalapeno": "🌶️ Chile jalapeño",
    "chile_morron": "🫑 Chile morrón",
    "chile_serrano": "🌶️ Chile serrano",
    "cilantro": "🌿 Cilantro",
    "col": "🥬 Col",
    "coliflor": "🥦 Coliflor",
    "durazno": "🍑 Durazno",
    "espinaca": "🥬 Espinaca",
    "jitomate": "🍅 Jitomate",
    "lechuga": "🥬 Lechuga",
    "limon": "🍋 Limón",
    "mandarina": "🍊 Mandarina",
    "mango": "🥭 Mango",
    "manzana": "🍎 Manzana",
    "melon": "🍈 Melón",
    "naranja": "🍊 Naranja",
    "nopal": "🌵 Nopal",
    "papa": "🥔 Papa",
    "papaya": "🍈 Papaya",
    "pepino": "🥒 Pepino",
    "pera": "🍐 Pera",
    "platano": "🍌 Plátano",
    "zanahoria": "🥕 Zanahoria",
    "chayote": "🥔 Chayote",
    "ajo": "🧄 Ajo",
    "guayaba": "🍈 Guayaba",
    "camote": "🍠 Camote",
    "tomate_verde": "🟢 Tomate verde",
    "pina": "🍍 Piña",
    "sandia": "🍉 Sandía",
    "fresa": "🍓 Fresa",
    "jicama": "🥔 Jícama",
    "brocoli": "🥦 Brócoli",
    "toronja": "🍊 Toronja",
}

st.set_page_config(page_title="Precios verduras MX", page_icon="🥬", layout="wide")

st.markdown(
    """
    <style>
    .block-container {padding-top: 1rem; padding-bottom: 1.5rem; max-width: 860px;}
    [data-testid="stMetric"] {background:#fcfcfb; border:1px solid #ececeb; border-radius:14px; padding:10px 12px;}
    [data-testid="stMetricLabel"] {font-size:0.8rem;}
    .muted {color:#6b7280; font-size:0.9rem; line-height:1.35;}
    .card {background:#ffffff; border:1px solid #ececeb; border-radius:14px; padding:10px 12px; margin-bottom:8px;}
    .name {font-size:1rem; font-weight:650; color:#1f2937; margin-bottom:2px;}
    .ref {color:#8b929e; font-size:0.78rem; font-style:italic; line-height:1.35;}
    .badge {display:inline-block; padding:0.22rem 0.65rem; border-radius:999px; font-weight:700; font-size:0.82rem;}
    .g {background:#ecfdf3; color:#166534; border:1px solid #bbf7d0;}
    .y {background:#fffbeb; color:#92400e; border:1px solid #fde68a;}
    .o {background:#fff7ed; color:#c2410c; border:1px solid #fed7aa;}
    .r {background:#fef2f2; color:#b91c1c; border:1px solid #fecaca;}
    .n {background:#f3f4f6; color:#374151; border:1px solid #e5e7eb;}
    .diff {font-size:0.9rem; font-weight:650; margin-top:4px;}
    .sub {color:#9ca3af; font-size:0.75rem; margin-top:2px; line-height:1.3;}
    .err {color:#b91c1c; font-size:0.75rem; margin-top:2px; line-height:1.3;}
    .c1 {font-size:0.82rem; color:#6b7280; margin-top:4px;}
    [data-testid="stNumberInput"] label {font-size:0.78rem !important; color:#6b7280 !important;}
    [data-testid="stNumberInput"] input {padding:6px 8px !important; font-size:0.92rem !important;}
    @media (max-width: 640px) {
      .block-container {padding-left: 0.6rem; padding-right: 0.6rem; padding-top: 0.5rem;}
      .card {padding:8px 8px; margin-bottom:6px;}
      .name {font-size:0.92rem;}
      .ref {font-size:0.72rem;}
      .diff {font-size:0.82rem;}
      .badge {font-size:0.75rem; padding:0.18rem 0.5rem;}
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(show_spinner=False)
def load_data(db_path: str) -> pd.DataFrame:
    conn = sqlite3.connect(db_path)
    try:
        df = pd.read_sql_query(
            """
            SELECT date, product_canon, price_freq_per_kg_mxn
            FROM observations
            WHERE price_freq_per_kg_mxn IS NOT NULL
            """,
            conn,
        )
    finally:
        conn.close()
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    df["product"] = df["product_canon"].map(lambda x: NAMES.get(x, x.replace("_", " ").title()))
    return df


def classify(price: float, ref_mercado: float) -> tuple[str, str]:
    # Clasifica contra el precio al mercado estimado (mayoreo * markup), no contra mayoreo.
    if ref_mercado <= 0 or price <= 0:
        return "Sin dato", "n"
    diff_pct = (price - ref_mercado) / ref_mercado * 100
    if diff_pct < 0:
        return "Barato", "g"
    if diff_pct < 20:
        return "Normal", "y"
    if diff_pct < 35:
        return "Caro", "o"
    return "Muy caro", "r"


def daily_series(df: pd.DataFrame, product_canon: str, markup: float) -> pd.DataFrame:
    d = df[df["product_canon"] == product_canon]
    g = (
        d.groupby("date")["price_freq_per_kg_mxn"]
        .agg(
            mediana="median",
            p05=lambda s: s.quantile(0.05),
            p25=lambda s: s.quantile(0.25),
            p75=lambda s: s.quantile(0.75),
            p95=lambda s: s.quantile(0.95),
        )
        .sort_index()
        .reset_index()
    )
    for col in ["mediana", "p05", "p25", "p75", "p95"]:
        g[f"{col}_publico"] = g[col] * markup
    return g


def latest_medians(df: pd.DataFrame, markup: float) -> pd.DataFrame:
    last_date = df["date"].max()
    last = df[df["date"] == last_date]
    out = (
        last.groupby(["product_canon", "product"])["price_freq_per_kg_mxn"]
        .median()
        .reset_index(name="mediana_hoy")
        .sort_values("product")
    )
    out["mercado_hoy"] = out["mediana_hoy"] * markup
    out["fecha"] = last_date
    return out


def signed_num(v: float) -> str:
    return f"+{v:.1f}" if v >= 0 else f"{v:.1f}"


df = load_data(str(DB_PATH))

st.markdown("### Precios de frutas y verduras")
st.markdown(
    "<div class='muted'>Compara el precio que viste en el súper o tianguis contra el mercado (estimado) y el mayoreo de las centrales de abasto.</div>",
    unsafe_allow_html=True,
)

if df.empty:
    st.warning("No hay datos en data/precios.sqlite. Corre: python -m precios_verduras.cli daily --source sniim --since-last")
    st.stop()

last_date = df["date"].max().date().isoformat()
min_date = df["date"].min().date().isoformat()

with st.expander("Ajustes", expanded=False):
    markup = st.slider("Factor mayoreo → mercado", min_value=1.10, max_value=1.80, value=float(DEFAULT_MARKUP), step=0.05)
    st.caption("Referencia: comparativos Profeco/CEDA muestran menudeo ~10-45% arriba de central; verdulerías usan margen bruto ~35-50% con merma. Ajusta según tu zona.")
    st.caption("Semáforo vs precio al mercado estimado: Barato < 0%, Normal 0-20%, Caro 20-35%, Muy caro > 35%.")

def days_ago_label(last_date_str: str) -> str:
    d = pd.to_datetime(last_date_str).date()
    n = (pd.Timestamp.today().date() - d).days
    if n <= 0:
        return "hoy"
    if n == 1:
        return "hace 1 día"
    return f"hace {n} días"

c1, c2, c3 = st.columns(3)
c1.metric(f"Última fecha ({days_ago_label(last_date)})", last_date)
c2.metric("Productos", f"{df['product_canon'].nunique()}")
c3.metric("Factor mercado", f"x{markup:.2f}")

tab1, tab2 = st.tabs(["Comparar mi precio", "Gráficas"])

with tab1:
    latest = latest_medians(df, markup)
    fcol, scol, dcol = st.columns([1.2, 1, 1])
    with fcol:
        filtro = st.text_input("Filtrar producto", placeholder="Ej. lim, chile...")
    with scol:
        sort_by = st.selectbox("Ordenar por", ["Nombre", "Más barato (vs mercado)", "Más caro (vs mercado)", "Mayor % diferencia"])
    with dcol:
        st.markdown("<div class='c1' style='padding-top:2rem'>Escribe tu precio por kg</div>", unsafe_allow_html=True)

    if filtro:
        f = filtro.lower()
        latest = latest[latest["product"].str.lower().str.contains(f, na=False) | latest["product_canon"].str.lower().str.contains(f, na=False)]
    # compute diff for sorting
    latest = latest.copy()
    latest["_diff_pct"] = ((latest["mercado_hoy"] - latest["mercado_hoy"]) ) # placeholder
    # we need current comparison; use reference market price as baseline for sort by "cheapness" only makes sense with input,
    # but we can sort by reference market price or by name. Better: sort by name or by market price per kg.
    # Actually "más baratas por kilo" means lowest market/ref price.
    latest["_ref"] = latest["mercado_hoy"]
    if sort_by == "Nombre":
        latest = latest.sort_values("product")
    elif sort_by == "Más barato (vs mercado)":
        latest = latest.sort_values(["mercado_hoy", "product"], ascending=[True, True])
    elif sort_by == "Más caro (vs mercado)":
        latest = latest.sort_values(["mercado_hoy", "product"], ascending=[False, True])
    elif sort_by == "Mayor % diferencia":
        # without per-row input state, sort by market/wholesale spread as proxy
        latest["_spread"] = ((latest["mercado_hoy"] - latest["mediana_hoy"]) / latest["mediana_hoy"]).fillna(0)
        latest = latest.sort_values(["_spread", "product"], ascending=[False, True])

    st.markdown("<div class='c1'>Producto · Tu precio ($/kg) · Resultado vs mercado</div>", unsafe_allow_html=True)
    for _, row in latest.iterrows():
        canon = row["product_canon"]
        name = row["product"]
        ref_mercado = float(row["mercado_hoy"])
        ref_mayoreo = float(row["mediana_hoy"])
        series_mercado = df.loc[df["product_canon"] == canon, "price_freq_per_kg_mxn"] * markup
        default = round(ref_mercado, 1)

        st.markdown("<div class='card'>", unsafe_allow_html=True)
        a, b, c = st.columns([1.25, 1.0, 1.25], vertical_alignment="center")
        with a:
            st.markdown(f"<div class='name'>{name}</div>", unsafe_allow_html=True)
            st.markdown(
                f"<div class='ref'>Ref. hoy estimado: ${ref_mercado:.1f}/kg · mayoreo ${ref_mayoreo:.1f}/kg</div>",
                unsafe_allow_html=True,
            )
        with b:
            price = st.number_input(
                "Tu precio $/kg",
                min_value=0.0,
                value=default,
                step=1.0,
                key=f"price_{canon}",
                label_visibility="visible",
            )
            if price <= 0:
                st.markdown("<div class='err'>Ingresa un precio mayor a 0.</div>", unsafe_allow_html=True)
            elif price > ref_mercado * 3 or price < ref_mercado * 0.2:
                st.markdown("<div class='err'>¿Seguro? Revisa el precio, está muy fuera de rango.</div>", unsafe_allow_html=True)
        with c:
            label, cls = classify(price, ref_mercado)
            pct_est = float((series_mercado <= price).mean() * 100) if not series_mercado.empty else 0.0
            diff = price - ref_mercado
            diff_pct = (diff / ref_mercado * 100) if ref_mercado else 0.0
            diff_mayo = price - ref_mayoreo
            diff_mayo_pct = (diff_mayo / ref_mayoreo * 100) if ref_mayoreo else 0.0
            st.markdown(f"<span class='badge {cls}'>{label}</span>", unsafe_allow_html=True)
            st.markdown(
                f"<div class='diff'>{signed_num(diff_pct)}% · {signed_num(diff)} $/kg vs mercado</div>",
                unsafe_allow_html=True,
            )
            st.markdown(
                f"<div class='sub'>vs mayoreo: {signed_num(diff_mayo_pct)}% · {signed_num(diff_mayo)} $/kg<br>p{int(round(pct_est))} del histórico estimado</div>",
                unsafe_allow_html=True,
            )
        st.markdown("</div>", unsafe_allow_html=True)

with tab2:
    st.markdown("<div class='muted'>Toca un punto para ver valores. La etiqueta muestra el último precio.</div>", unsafe_allow_html=True)
    products = sorted(df["product"].unique())
    product_name = st.selectbox("Producto", products, index=products.index("Jitomate") if "Jitomate" in products else 0)
    show_public = st.toggle("Mostrar estimación al mercado", value=True)
    canon = df.loc[df["product"] == product_name, "product_canon"].iloc[0]
    g = daily_series(df, canon, markup)
    if g.empty:
        st.info("Sin datos para este producto.")
    else:
        last = g.iloc[-1]
        m1, m2, m3 = st.columns(3)
        m1.metric("Mediana mayoreo", f"${last['mediana']:.2f}/kg")
        m2.metric("Mercado estimado", f"${last['mediana_publico']:.2f}/kg")
        m3.metric("IQR hoy", f"${last['p25']:.1f}-${last['p75']:.1f}")

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=g["date"], y=g["p95"], line=dict(width=0), showlegend=False, hoverinfo="skip", name="p95_band"))
        fig.add_trace(go.Scatter(x=g["date"], y=g["p05"], fill="tonexty", fillcolor="rgba(39,174,96,0.10)", line=dict(width=0), name="p05-p95", hoverinfo="skip"))
        fig.add_trace(go.Scatter(x=g["date"], y=g["p75"], line=dict(width=0), showlegend=False, hoverinfo="skip", name="p75_band"))
        fig.add_trace(go.Scatter(x=g["date"], y=g["p25"], fill="tonexty", fillcolor="rgba(39,174,96,0.22)", line=dict(width=0), name="p25-p75 (IQR)", hoverinfo="skip"))

        fig.add_trace(
            go.Scatter(
                x=g["date"],
                y=g["mediana"],
                mode="lines",
                name="Mediana mayoreo",
                line=dict(color="#1f7a4a", width=3),
                customdata=g[["p05", "p25", "p75", "p95", "mediana_publico"]],
                hovertemplate=(
                    "Mediana: $%{y:.2f}<br>p25: $%{customdata[1]:.2f}<br>p75: $%{customdata[2]:.2f}"
                    "<br>p05: $%{customdata[0]:.2f}<br>p95: $%{customdata[3]:.2f}"
                    "<br>Mercado est.: $%{customdata[4]:.2f}<extra></extra>"
                ),
            )
        )
        if show_public:
            fig.add_trace(
                go.Scatter(
                    x=g["date"],
                    y=g["mediana_publico"],
                    mode="lines",
                    name=f"Mercado est. (x{markup:.2f})",
                    line=dict(color="#e67e22", width=2.2),
                    hovertemplate="Mercado est.: $%{y:.2f}<extra></extra>",
                )
            )

        fig.add_annotation(x=last["date"], y=last["mediana"], text=f" ${last['mediana']:.1f}", showarrow=False, xanchor="left", yanchor="middle", font=dict(color="#1f7a4a", size=12))
        if show_public:
            fig.add_annotation(x=last["date"], y=last["mediana_publico"], text=f" ${last['mediana_publico']:.1f}", showarrow=False, xanchor="left", yanchor="middle", font=dict(color="#e67e22", size=12))

        fig.update_layout(
            hovermode="x unified",
            margin=dict(l=8, r=44, t=16, b=8),
            height=420,
            paper_bgcolor="white",
            plot_bgcolor="white",
            legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(size=11)),
            yaxis=dict(title="MXN/kg", rangemode="tozero", gridcolor="#f0f0ef", zerolinecolor="#e6e6e5"),
            xaxis=dict(title="", gridcolor="#f7f7f6"),
        )
        st.plotly_chart(fig, use_container_width=True)

    st.caption(f"Fuente: SNIIM/SE (mayoreo). Rango: {min_date} a {last_date}. 'Mercado estimado' = mayoreo x {markup:.2f} (heurística; no es precio observado).")
