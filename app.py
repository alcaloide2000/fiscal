import streamlit as st
import pandas as pd
import plotly.graph_objects as go

st.set_page_config(
    page_title="Optimización Fiscal España",
    page_icon="💼",
    layout="wide",
)

# ─── Tax brackets ─────────────────────────────────────────────────────────────

IRPF_GENERAL = [
    (0,        12_450,       0.19),
    (12_450,   20_200,       0.24),
    (20_200,   35_200,       0.30),
    (35_200,   60_000,       0.37),
    (60_000,  300_000,       0.45),
    (300_000, float("inf"), 0.47),
]

IRPF_AHORRO = [
    (0,        6_000,        0.19),
    (6_000,   50_000,        0.21),
    (50_000,  200_000,       0.23),
    (200_000, 300_000,       0.27),
    (300_000, float("inf"), 0.28),
]

# ─── Helpers ──────────────────────────────────────────────────────────────────

def apply_brackets(base: float, brackets: list) -> tuple[float, list[dict]]:
    rows, total = [], 0.0
    for low, high, rate in brackets:
        if base <= low:
            break
        chunk = min(base, high) - low
        cuota = chunk * rate
        total += cuota
        label = f"{low:,.0f} – {'∞' if high == float('inf') else f'{high:,.0f}'} €"
        rows.append(dict(tramo=label, base_tramo=chunk, tipo=rate, cuota=cuota))
    return total, rows


def calc_irpf_general(base: float, minimo: float) -> tuple[float, list[dict]]:
    gross, rows = apply_brackets(base, IRPF_GENERAL)
    ded, _ = apply_brackets(minimo, IRPF_GENERAL)
    rows.append(dict(
        tramo=f"Mínimo personal ({minimo:,.0f} €)",
        base_tramo=minimo,
        tipo=IRPF_GENERAL[0][2],
        cuota=-ded,
    ))
    return max(0.0, gross - ded), rows


def calc_irpf_ahorro(base: float) -> tuple[float, list[dict]]:
    return apply_brackets(base, IRPF_AHORRO)


def fmt(n: float) -> str:
    return f"{n:,.2f} €"


def pct(num: float, den: float) -> str:
    return f"{num / den * 100:.1f}%" if den else "—"


# ─── Sidebar ──────────────────────────────────────────────────────────────────

with st.sidebar:
    st.title("⚙️ Parámetros")

    st.subheader("Empresa")
    beneficio = st.number_input(
        "Beneficio empresa (€)",
        min_value=0, max_value=10_000_000, value=420_000, step=1_000,
        help="Resultado antes de distribuir a socios",
    )
    n_socios = st.number_input("Número de socios", min_value=1, max_value=20, value=3, step=1)

    IS_OPTIONS = [
        (0.25, "25 % — General"),
        (0.23, "23 % — PyME (Ley 27/2014)"),
        (0.15, "15 % — Empresa nueva creación"),
    ]
    is_tipo = st.selectbox(
        "Tipo Impuesto de Sociedades",
        IS_OPTIONS,
        format_func=lambda x: x[1],
    )[0]

    st.subheader("Seguridad Social")
    incluir_ss = st.toggle("Incluir cotizaciones SS", value=True)

    if incluir_ss:
        ss_base_max = st.number_input(
            "Base máxima SS (€/año)",
            value=56_646, step=100,
            help="Base máxima de cotización 2024: 56.646 €/año",
        )
        c1, c2 = st.columns(2)
        ss_emp_pct  = c1.number_input("SS empresa (%)",    value=30.48, step=0.01, format="%.2f")
        ss_trab_pct = c2.number_input("SS trabajador (%)", value=6.47,  step=0.01, format="%.2f")
    else:
        ss_base_max, ss_emp_pct, ss_trab_pct = 56_646, 30.48, 6.47

    ss_emp_rate  = ss_emp_pct  / 100
    ss_trab_rate = ss_trab_pct / 100

    st.subheader("IRPF")
    minimo_personal = st.number_input(
        "Mínimo personal (€)",
        value=5_550, step=50,
        help="5.550 € general · 6.700 € si >65 años · 8.100 € si >75 años",
    )
    st.caption("Tramos = media estatal + CCAA. Varían por comunidad.")

# ─── Reusable scenario function ──────────────────────────────────────────────

def calc_netos(b: float) -> tuple[float, float]:
    """Return (neto_total_nomina, neto_total_dividendos) for a given beneficio b."""
    if b <= 0:
        return 0.0, 0.0

    # Nómina
    if incluir_ss:
        s_a = b / n_socios - ss_base_max * ss_emp_rate
        if s_a >= ss_base_max:
            sal = s_a
        else:
            sal = b / (n_socios * (1 + ss_emp_rate))
        ss_t = min(sal, ss_base_max) * ss_trab_rate
    else:
        sal = b / n_socios
        ss_t = 0.0
    base_n = max(0.0, sal - ss_t)
    irpf_n, _ = calc_irpf_general(base_n, minimo_personal)
    neto_n = (sal - ss_t - irpf_n) * n_socios

    # Dividendos
    div = (b - b * is_tipo) / n_socios
    irpf_d, _ = calc_irpf_ahorro(div)
    neto_d = (div - irpf_d) * n_socios

    return neto_n, neto_d

# ─── Calculations ─────────────────────────────────────────────────────────────

# ── Opción 1: Nómina ──────────────────────────────────────────────────────────
if incluir_ss:
    # Find gross salary so that: n*(salary + SS_emp) = beneficio
    # Case A: salary >= ss_base_max → SS_emp = ss_base_max * rate (fixed)
    s_a = beneficio / n_socios - ss_base_max * ss_emp_rate
    if s_a >= ss_base_max:
        salario_bruto = s_a
        ss_emp_socio  = ss_base_max * ss_emp_rate
    else:
        # Case B: salary < ss_base_max → SS_emp = salary * rate
        salario_bruto = beneficio / (n_socios * (1 + ss_emp_rate))
        ss_emp_socio  = salario_bruto * ss_emp_rate

    ss_trab_socio = min(salario_bruto, ss_base_max) * ss_trab_rate
else:
    salario_bruto = beneficio / n_socios
    ss_emp_socio  = 0.0
    ss_trab_socio = 0.0

base_irpf_nom = max(0.0, salario_bruto - ss_trab_socio)
irpf_nom, irpf_nom_rows = calc_irpf_general(base_irpf_nom, minimo_personal)
neto_nom = salario_bruto - ss_trab_socio - irpf_nom

total_ss_emp   = ss_emp_socio  * n_socios
total_ss_trab  = ss_trab_socio * n_socios
total_irpf_nom = irpf_nom      * n_socios
total_carga_nom = total_ss_emp + total_ss_trab + total_irpf_nom
total_neto_nom  = neto_nom * n_socios

# ── Opción 2: Dividendos ──────────────────────────────────────────────────────
is_importe    = beneficio * is_tipo
benef_neto_is = beneficio - is_importe
div_socio     = benef_neto_is / n_socios
irpf_div, irpf_div_rows = calc_irpf_ahorro(div_socio)
neto_div = div_socio - irpf_div

total_irpf_div  = irpf_div * n_socios
total_carga_div = is_importe + total_irpf_div
total_neto_div  = neto_div * n_socios

mejor  = "Nómina ✅"      if total_neto_nom >= total_neto_div else "Dividendos ✅"
ahorro = abs(total_neto_nom - total_neto_div)

# ─── Header KPIs ──────────────────────────────────────────────────────────────

st.title("💼 Calculadora de Optimización Fiscal")
st.caption("Comparativa Nómina vs Dividendos · Empresa española · Datos 2024")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Beneficio empresa",    fmt(beneficio))
c2.metric("Nº socios",            str(n_socios))
c3.metric("Tipo IS",              f"{is_tipo*100:.0f}%")
c4.metric("Mejor opción",         mejor)
c5.metric("Ahorro vs alternativa", fmt(ahorro))

st.divider()

tab_cmp, tab_nom, tab_div = st.tabs(
    ["📊 Comparativa", "💼 Opción 1 — Nómina", "📈 Opción 2 — Dividendos"]
)

# ─── TAB: Comparativa ─────────────────────────────────────────────────────────
with tab_cmp:
    st.subheader("Resumen comparativo")

    rows = [
        ("Salario bruto / dividendo por socio",     fmt(salario_bruto),                           fmt(div_socio)),
        ("SS empresa (por socio)",                  fmt(ss_emp_socio) if incluir_ss else "—",     "—"),
        ("SS trabajador (por socio)",               fmt(ss_trab_socio) if incluir_ss else "—",    "—"),
        ("Base IRPF (por socio)",                   fmt(base_irpf_nom),                           fmt(div_socio)),
        ("IRPF (por socio)",                        fmt(irpf_nom),                                fmt(irpf_div)),
        ("Neto en mano (por socio)",                fmt(neto_nom),                                fmt(neto_div)),
        ("───────────────────────────────────",     "────────────",                               "────────────"),
        ("SS empresa total",                        fmt(total_ss_emp) if incluir_ss else "—",     "—"),
        ("Impuesto de Sociedades",                  "0,00 €",                                     fmt(is_importe)),
        ("IRPF total socios",                       fmt(total_irpf_nom),                          fmt(total_irpf_div)),
        ("TOTAL CARGA FISCAL",                      fmt(total_carga_nom),                         fmt(total_carga_div)),
        ("NETO TOTAL SOCIOS",                       fmt(total_neto_nom),                          fmt(total_neto_div)),
    ]
    df_cmp = pd.DataFrame(rows, columns=["Concepto", "Opción 1 — Nómina", "Opción 2 — Dividendos"])
    st.dataframe(df_cmp, use_container_width=True, hide_index=True)

    # Ratios
    st.subheader("📐 Ratios fiscales")
    r_rows = [
        ("Tipo efectivo IRPF (por socio)",
         pct(irpf_nom, salario_bruto),       pct(irpf_div, div_socio)),
        ("Carga fiscal total / beneficio empresa",
         pct(total_carga_nom, beneficio),    pct(total_carga_div, beneficio)),
        ("Neto socios / beneficio empresa",
         pct(total_neto_nom, beneficio),     pct(total_neto_div, beneficio)),
        ("Presión fiscal combinada por socio",
         pct(total_carga_nom / n_socios, beneficio / n_socios),
         pct((is_importe / n_socios + irpf_div), beneficio / n_socios)),
        ("Ahorro total vs alternativa",
         fmt(ahorro) if total_neto_nom > total_neto_div else "—",
         fmt(ahorro) if total_neto_div > total_neto_nom else "—"),
        ("Ahorro por socio vs alternativa",
         fmt(ahorro / n_socios) if total_neto_nom > total_neto_div else "—",
         fmt(ahorro / n_socios) if total_neto_div > total_neto_nom else "—"),
    ]
    df_rat = pd.DataFrame(r_rows, columns=["Ratio", "Opción 1 — Nómina", "Opción 2 — Dividendos"])
    st.dataframe(df_rat, use_container_width=True, hide_index=True)

    # Charts
    st.subheader("Distribución de la carga fiscal")
    c1, c2 = st.columns(2)

    def donut(labels, values, title):
        fig = go.Figure(go.Pie(
            labels=labels,
            values=[max(0.0, v) for v in values],
            hole=0.45,
            textinfo="percent+label",
            hovertemplate="%{label}<br>%{value:,.0f} €<extra></extra>",
        ))
        fig.update_layout(title=title, showlegend=False, margin=dict(t=50, b=0))
        return fig

    with c1:
        st.plotly_chart(
            donut(
                ["SS empresa", "SS trabajadores", "IRPF socios", "Neto socios"],
                [total_ss_emp, total_ss_trab, total_irpf_nom, total_neto_nom],
                "Opción 1 — Nómina",
            ),
            use_container_width=True,
        )
    with c2:
        st.plotly_chart(
            donut(
                ["IS empresa", "IRPF socios", "Neto socios"],
                [is_importe, total_irpf_div, total_neto_div],
                "Opción 2 — Dividendos",
            ),
            use_container_width=True,
        )

    fig_bar = go.Figure()
    fig_bar.add_trace(go.Bar(
        name="Nómina",
        x=["SS empresa", "SS trabajadores", "IRPF socios", "Neto socios"],
        y=[total_ss_emp, total_ss_trab, total_irpf_nom, total_neto_nom],
        marker_color=["#f97316", "#fbbf24", "#ef4444", "#22c55e"],
    ))
    fig_bar.add_trace(go.Bar(
        name="Dividendos",
        x=["IS empresa", "—", "IRPF socios", "Neto socios"],
        y=[is_importe, 0, total_irpf_div, total_neto_div],
        marker_color=["#3b82f6", "#6b7280", "#8b5cf6", "#10b981"],
    ))
    fig_bar.update_layout(
        barmode="group",
        title="Comparativa por componente (€)",
        yaxis_tickformat=",.0f",
        legend=dict(orientation="h", y=-0.15),
    )
    st.plotly_chart(fig_bar, use_container_width=True)

    # ── Sensitivity: Neto total socios vs Beneficio empresa ───────────────────
    st.subheader("📈 Neto total socios según beneficio empresa")
    st.caption("Evolución del neto para ambas opciones al variar el beneficio. La estrella marca el punto de cruce.")

    # Build range: from ~0 to 3× current beneficio (min 600k, max 3M)
    b_max_range = max(600_000, beneficio * 3)
    steps = 600
    b_range = [b_max_range * i / steps for i in range(1, steps + 1)]

    neto_nom_line, neto_div_line = [], []
    for b in b_range:
        nn, nd = calc_netos(b)
        neto_nom_line.append(nn)
        neto_div_line.append(nd)

    # Find crossover point (sign change of difference)
    crossover_b = crossover_y = None
    for i in range(len(b_range) - 1):
        d0 = neto_nom_line[i] - neto_div_line[i]
        d1 = neto_nom_line[i + 1] - neto_div_line[i + 1]
        if d0 * d1 < 0:
            t = d0 / (d0 - d1)
            crossover_b = b_range[i] + t * (b_range[i + 1] - b_range[i])
            crossover_y = neto_nom_line[i] + t * (neto_nom_line[i + 1] - neto_nom_line[i])
            break

    fig_sens = go.Figure()

    fig_sens.add_trace(go.Scatter(
        x=b_range, y=neto_nom_line,
        name="Nómina",
        line=dict(color="#f97316", width=2.5),
        hovertemplate="Beneficio: %{x:,.0f} €<br>Neto nómina: %{y:,.0f} €<extra></extra>",
    ))
    fig_sens.add_trace(go.Scatter(
        x=b_range, y=neto_div_line,
        name="Dividendos",
        line=dict(color="#3b82f6", width=2.5),
        hovertemplate="Beneficio: %{x:,.0f} €<br>Neto dividendos: %{y:,.0f} €<extra></extra>",
    ))

    # Current beneficio vertical line
    cur_nn, cur_nd = calc_netos(beneficio)
    fig_sens.add_vline(
        x=beneficio,
        line_dash="dot", line_color="#6b7280", line_width=1.5,
        annotation_text=f"Actual: {beneficio:,.0f} €",
        annotation_position="top right",
        annotation_font_color="#6b7280",
    )

    # Crossover marker
    if crossover_b is not None:
        fig_sens.add_trace(go.Scatter(
            x=[crossover_b], y=[crossover_y],
            name=f"Punto de cruce ({crossover_b:,.0f} €)",
            mode="markers",
            marker=dict(size=14, color="#dc2626", symbol="star",
                        line=dict(width=1.5, color="white")),
            hovertemplate=f"Punto de cruce<br>Beneficio: {crossover_b:,.0f} €<br>Neto: {crossover_y:,.0f} €<extra></extra>",
        ))
        fig_sens.add_vline(
            x=crossover_b,
            line_dash="dash", line_color="#dc2626", line_width=1.5,
        )
        fig_sens.add_annotation(
            x=crossover_b, y=crossover_y * 0.6,
            text=f"<b>Cruce<br>{crossover_b:,.0f} €</b>",
            showarrow=False,
            font=dict(size=12, color="#dc2626"),
            bgcolor="white",
            bordercolor="#dc2626",
            borderwidth=1,
            borderpad=4,
        )

    fig_sens.update_layout(
        xaxis=dict(title="Beneficio empresa (€)", tickformat=",.0f"),
        yaxis=dict(title="Neto total socios (€)", tickformat=",.0f"),
        legend=dict(orientation="h", y=-0.18),
        height=480,
        hovermode="x unified",
    )
    st.plotly_chart(fig_sens, use_container_width=True)

    if crossover_b is not None:
        c1, c2 = st.columns(2)
        c1.info(
            f"**Por debajo de {crossover_b:,.0f} €** de beneficio → "
            f"**{'Nómina' if neto_nom_line[0] > neto_div_line[0] else 'Dividendos'}** es mejor"
        )
        c2.info(
            f"**Por encima de {crossover_b:,.0f} €** de beneficio → "
            f"**{'Dividendos' if neto_nom_line[0] > neto_div_line[0] else 'Nómina'}** es mejor"
        )
    else:
        st.info("No existe punto de cruce en el rango analizado: una opción domina a la otra en todo el rango.")


# ─── TAB: Nómina ──────────────────────────────────────────────────────────────
with tab_nom:
    st.subheader("Opción 1 — Nómina")
    st.info(
        "Los socios cobran el beneficio como **salario**. "
        "La empresa lo deduce como gasto → beneficio cero → IS = 0 €. "
        "Cada socio declara el salario en la **base general** del IRPF (tipos progresivos hasta 47 %). "
        + ("La empresa también abona la **SS patronal** sobre el salario." if incluir_ss else "")
    )

    if incluir_ss:
        st.markdown("#### 1 · Seguridad Social")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Base cotización (capped)", fmt(min(salario_bruto, ss_base_max)))
        c2.metric(f"SS empresa ({ss_emp_pct:.2f} %)", fmt(ss_emp_socio))
        c3.metric(f"SS trabajador ({ss_trab_pct:.2f} %)", fmt(ss_trab_socio))
        c4.metric("Salario bruto por socio", fmt(salario_bruto),
                  help="Beneficio − SS patronal total, dividido entre socios")

        with st.expander("¿Por qué el salario bruto no es exactamente beneficio / socios?"):
            st.markdown(f"""
            El presupuesto disponible es **{fmt(beneficio)}**.
            De ese total, la empresa también debe abonar la **SS patronal** ({ss_emp_pct:.2f} %)
            sobre la base cotización de cada socio.

            | Concepto | Por socio | Total ({n_socios} socios) |
            |---|---|---|
            | SS empresa | {fmt(ss_emp_socio)} | {fmt(total_ss_emp)} |
            | Disponible para salario bruto | {fmt(salario_bruto)} | {fmt(salario_bruto * n_socios)} |
            | **Total coste empresa** | **{fmt(salario_bruto + ss_emp_socio)}** | **{fmt(beneficio)}** |
            """)

    st.markdown("#### 2 · IRPF — Rendimientos del Trabajo")
    st.markdown(
        f"Base imponible = Salario bruto **{fmt(salario_bruto)}** "
        f"− SS trabajador **{fmt(ss_trab_socio)}** = **{fmt(base_irpf_nom)}**"
    )

    df_irpf_n = pd.DataFrame([{
        "Tramo": r["tramo"],
        "Base tramo (€)": f"{r['base_tramo']:,.2f}",
        "Tipo": f"{r['tipo']*100:.0f}%",
        "Cuota (€)": f"{r['cuota']:,.2f}",
    } for r in irpf_nom_rows])
    st.dataframe(df_irpf_n, use_container_width=True, hide_index=True)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Salario bruto",     fmt(salario_bruto))
    c2.metric("− SS trabajador",   fmt(ss_trab_socio))
    c3.metric("− IRPF",            fmt(irpf_nom))
    c4.metric("Neto en mano",      fmt(neto_nom))

    st.markdown("#### 3 · Tipos efectivos (por socio)")
    c1, c2, c3 = st.columns(3)
    c1.metric("Tipo efectivo IRPF",               pct(irpf_nom, salario_bruto))
    c2.metric("Tipo efectivo total (SS + IRPF)",  pct(ss_trab_socio + irpf_nom, salario_bruto))
    c3.metric("Retención total / salario bruto",  pct(ss_trab_socio + irpf_nom, salario_bruto))

    with st.expander("Explicación tramos IRPF base general"):
        st.markdown("""
        | Tramo | Tipo marginal | Nota |
        |---|---|---|
        | 0 – 12.450 € | 19 % | Tipo mínimo |
        | 12.450 – 20.200 € | 24 % | |
        | 20.200 – 35.200 € | 30 % | |
        | 35.200 – 60.000 € | 37 % | |
        | 60.000 – 300.000 € | 45 % | |
        | > 300.000 € | 47 % | Tipo máximo |

        El **mínimo personal** (5.550 € general) se resta de la cuota íntegra,
        aplicando el tipo del primer tramo (19 %) → deducción de **1.054,50 €**.

        Tipos = media estatal + CCAA. Pueden variar significativamente por comunidad autónoma.
        """)

# ─── TAB: Dividendos ──────────────────────────────────────────────────────────
with tab_div:
    st.subheader("Opción 2 — Dividendos")
    st.info(
        "La empresa tributa por el beneficio en el **Impuesto de Sociedades**. "
        "El beneficio neto se distribuye como **dividendos**. "
        "Los socios tributan los dividendos en la **base del ahorro** del IRPF "
        "(tipos del 19 % al 28 %, inferiores a la base general). "
        "No hay cotizaciones a la Seguridad Social."
    )

    st.markdown("#### 1 · Impuesto de Sociedades")
    c1, c2, c3 = st.columns(3)
    c1.metric("Beneficio empresa",      fmt(beneficio))
    c2.metric(f"IS ({is_tipo*100:.0f} %)", fmt(is_importe))
    c3.metric("Beneficio neto tras IS", fmt(benef_neto_is))

    st.markdown(f"#### 2 · IRPF — Base del Ahorro (dividendo por socio: {fmt(div_socio)})")
    st.markdown("Rendimientos del capital mobiliario — tipos más reducidos que la base general.")

    df_irpf_d = pd.DataFrame([{
        "Tramo": r["tramo"],
        "Base tramo (€)": f"{r['base_tramo']:,.2f}",
        "Tipo": f"{r['tipo']*100:.0f}%",
        "Cuota (€)": f"{r['cuota']:,.2f}",
    } for r in irpf_div_rows])
    st.dataframe(df_irpf_d, use_container_width=True, hide_index=True)

    c1, c2, c3 = st.columns(3)
    c1.metric("Dividendo bruto", fmt(div_socio))
    c2.metric("− IRPF",         fmt(irpf_div))
    c3.metric("Neto en mano",   fmt(neto_div))

    st.markdown("#### 3 · Tipos efectivos")
    c1, c2, c3 = st.columns(3)
    c1.metric("Tipo efectivo IS",                      f"{is_tipo*100:.0f}%")
    c2.metric("Tipo efectivo IRPF dividendos",         pct(irpf_div, div_socio))
    c3.metric("Presión fiscal combinada (IS + IRPF)",  pct(is_importe / n_socios + irpf_div, beneficio / n_socios))

    with st.expander("Explicación tramos IRPF base del ahorro"):
        st.markdown("""
        | Tramo | Tipo marginal | Nota |
        |---|---|---|
        | 0 – 6.000 € | 19 % | |
        | 6.000 – 50.000 € | 21 % | |
        | 50.000 – 200.000 € | 23 % | |
        | 200.000 – 300.000 € | 27 % | |
        | > 300.000 € | 28 % | Tipo máximo |

        La base del ahorro tiene tipos **significativamente inferiores** a la base general,
        pero la empresa ya ha pagado IS antes de repartir dividendos.
        No se aplica mínimo personal a la base del ahorro.
        """)

st.divider()
st.caption(
    "⚠️ Cálculo orientativo. Tipos IRPF = media estatal + CCAA (varían por comunidad). "
    "No incluye otras deducciones personales. Consulte a un asesor fiscal para su caso concreto."
)
