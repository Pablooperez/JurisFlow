"""JurisFlow Justice-ML · demo interactiva (Radar, ETA, Simulator).

    streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from jurisflow import data as D  # noqa: E402
from jurisflow import radar as R  # noqa: E402
from jurisflow.indicators import add_indicators, meses_equivalentes  # noqa: E402
from jurisflow.simulator import Escenario, aplicar_escenario, capacidad_para_estabilizar  # noqa: E402

st.set_page_config(page_title="JurisFlow Justice-ML", page_icon="⚖️", layout="wide")

C_HIST, C_PRED, C_SN, C_BAND = "#1f4e79", "#d9822b", "#7f8c8d", "rgba(217,130,43,0.18)"


@st.cache_data
def load():
    panel = add_indicators(D.build_panel())
    fc = pd.read_csv(ROOT / "models" / "prevision.csv", dtype={"provincia": str})
    for c in ("origen", "objetivo_q"):
        fc[c] = pd.PeriodIndex(fc[c], freq="Q")
    meta = json.loads((ROOT / "models" / "meta.json").read_text(encoding="utf-8"))
    met_area = pd.read_csv(ROOT / "models" / "metricas_por_area.csv")
    met = pd.read_csv(ROOT / "models" / "metricas_global.csv")
    pend = pd.read_csv(ROOT / "models" / "metricas_pendencia.csv")
    sig = pd.read_csv(ROOT / "models" / "senales_demanda.csv")
    return panel, fc, meta, met_area, met, pend, sig


panel, fc, meta, met_area, met, pend_met, sig = load()
LAST = pd.Period(meta["ultimo_trimestre_publicado"].replace("T", "Q"), "Q")
lab = lambda q: str(q).replace("Q", "T")  # noqa: E731
fmt = lambda x: "no disponible" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:,.0f}".replace(",", ".")  # noqa: E731

# ── Barra lateral ──────────────────────────────────────────────────────────────
st.sidebar.title("⚖️ JurisFlow")
st.sidebar.caption("Inteligencia predictiva para la planificación de la Justicia · Comunidad Valenciana")
prov = st.sidebar.selectbox("Provincia", list(D.PROVINCIAS), format_func=D.PROVINCIAS.get, index=0)
area = st.sidebar.selectbox("Área", list(D.AREAS), format_func=D.AREAS.get, index=list(D.AREAS).index("social"))
horiz = st.sidebar.radio("Horizonte", [1, 2], format_func=lambda h: f"+{3*h} meses ({h} trim.)", index=1)
desde = st.sidebar.slider("Histórico desde", 2013, 2025, 2018)
st.sidebar.divider()
st.sidebar.markdown(
    f"**Último dato publicado:** {meta['ultimo_trimestre_publicado']} "
    f"(CGPJ, {pd.Timestamp(meta['fecha_publicacion_ultimo']):%d/%m/%Y})  \n"
    f"**Modelo:** {meta['modelo_elegido']}  \n"
    "**Fuentes:** CGPJ (fichas provinciales trimestrales) · INE EPA"
)
st.sidebar.warning(
    "Herramienta de apoyo a la planificación **agregada**. No predice expedientes, sentencias ni plazos individuales, "
    "ni evalúa a personas. Las decisiones corresponden a los responsables competentes.",
    icon="⚠️",
)

serie = panel[(panel["provincia"] == prov) & (panel["area"] == area)].sort_values("q")
hist = serie[serie["q"].dt.year >= desde]
f = fc[(fc["provincia"] == prov) & (fc["area"] == area)]
fi = f[f["var"] == "ingresados"].set_index("h")
fr = f[f["var"] == "resueltos"].set_index("h")
last_row = serie[serie["q"] == LAST].iloc[0]
pend_t = float(last_row["pend_fin"])
path = R.balance_pendencia(pend_t, fi.loc[[1, 2], "y_pred"], fr.loc[[1, 2], "y_pred"])
path_sn = R.balance_pendencia(pend_t, fi.loc[[1, 2], "sn_pred"], fr.loc[[1, 2], "sn_pred"])
fut_q = [LAST + 1, LAST + 2]

st.title(f"{D.PROVINCIAS[prov]} · {D.AREAS[area]}")
pub_lag = (pd.Timestamp(meta["fecha_publicacion_ultimo"]) - LAST.end_time).days
st.info(
    f"El último trimestre publicado es **{lab(LAST)}**; el CGPJ lo publicó {pub_lag} días después de cerrarse. "
    f"Por eso **{lab(LAST+1)} ya ha terminado pero aún no se conoce**: la previsión a +3 meses funciona como *nowcast* "
    f"y la de +6 meses ({lab(LAST+2)}) es la que realmente anticipa.",
    icon="🗓️",
)

tab_radar, tab_eta, tab_sim, tab_modelo = st.tabs(["📡 Radar", "⏱️ ETA", "🧪 Simulator", "📊 Modelo y datos"])


def add_series(fig, x, y, name, color, dash=None, mode="lines+markers"):
    fig.add_trace(go.Scatter(x=[lab(q) for q in x], y=y, name=name, mode=mode, line=dict(color=color, dash=dash)))


# ── RADAR ──────────────────────────────────────────────────────────────────────
with tab_radar:
    h = horiz
    ing_p, res_p = float(fi.loc[h, "y_pred"]), float(fr.loc[h, "y_pred"])
    ing_ref = float(fi.loc[h, "sn"])
    dem = R.senal_demanda([ing_p], [ing_ref])[0]
    pres = R.senal_pendencia([pend_t], [path[h - 1]], [ing_p], [res_p])[0]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"Pendientes al cierre de {lab(LAST)}", fmt(pend_t))
    c2.metric(f"Ingresos previstos {lab(LAST+h)}", fmt(ing_p), f"{100*(ing_p/ing_ref-1):+.1f} % vs {lab(LAST+h-4)}")
    c3.metric(f"Resoluciones previstas {lab(LAST+h)}", fmt(res_p))
    c4.metric(f"Pendientes previstos {lab(LAST+h)}", fmt(path[h - 1]), f"{path[h-1]-pend_t:+,.0f}".replace(",", "."), delta_color="inverse")

    s1, s2 = st.columns(2)
    icon_d = {"Aumento": "🔺", "Descenso": "🔻", "Estable": "▪️"}[dem]
    icon_p = {"Aumento de presión": "🔴", "Margen para recuperación": "🟢", "Estabilidad": "🟡"}[pres]
    s1.markdown(f"#### {icon_d} Demanda: **{dem}**")
    s1.caption("Ingresos previstos frente al mismo trimestre del año anterior (umbral ±5 %, supuesto del prototipo).")
    s2.markdown(f"#### {icon_p} Pendencia: **{pres}**")
    s2.caption("Variación prevista del stock (umbral ±2 %). Las señales de demanda y de pendencia se leen por separado.")
    if dem == "Descenso" and pres != "Margen para recuperación":
        st.warning("Llegan menos asuntos, pero la capacidad prevista no basta para reducir la bolsa: **menos entradas no significa menos trabajo total**.")
    if pres == "Margen para recuperación":
        st.success("Ventana favorable: se resolvería más de lo que entra. Podría aprovecharse para reducir atrasos. **No es una recomendación de retirar recursos.**")

    for var, title, frame in [("ingresados", "Asuntos ingresados", fi), ("resueltos", "Asuntos resueltos", fr)]:
        fig = go.Figure()
        add_series(fig, hist["q"], hist[var], "Histórico (CGPJ)", C_HIST)
        xq = [lab(LAST)] + [lab(q) for q in fut_q]
        lo = [hist[var].iloc[-1]] + list(frame.loc[[1, 2], "y_lo"])
        hi = [hist[var].iloc[-1]] + list(frame.loc[[1, 2], "y_hi"])
        fig.add_trace(go.Scatter(x=xq + xq[::-1], y=hi + lo[::-1], fill="toself", fillcolor=C_BAND, mode="lines", line=dict(width=0), name="Rango 80 %", hoverinfo="skip"))
        add_series(fig, [LAST] + fut_q, [hist[var].iloc[-1]] + list(frame.loc[[1, 2], "y_pred"]), meta["modelo_elegido"], C_PRED, "dash")
        add_series(fig, fut_q, list(frame.loc[[1, 2], "sn_pred"]), "Seasonal Naive", C_SN, "dot", "markers")
        fig.update_layout(title=title, height=330, margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=-0.25))
        st.plotly_chart(fig, width="stretch")

    fig = go.Figure()
    add_series(fig, hist["q"], hist["pend_fin"], "Pendientes al cierre (CGPJ)", C_HIST)
    add_series(fig, [LAST] + fut_q, [pend_t] + path, "Previsión (balance)", C_PRED, "dash")
    add_series(fig, [LAST] + fut_q, [pend_t] + path_sn, "Balance con Seasonal Naive", C_SN, "dot")
    fig.update_layout(title="Asuntos pendientes (stock)", height=330, margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=-0.25))
    st.plotly_chart(fig, width="stretch")
    st.caption("Pendencia futura = pendencia anterior + ingresos previstos − resoluciones previstas. Se supone ajustes = 0 "
               "(reinicios, acumulaciones, traslados), ya que no se pueden anticipar. Las salidas se limitan al stock disponible.")

    st.subheader("Comparativa provincial")
    rows = []
    for p in D.PROVINCIAS:
        s_ = panel[(panel["provincia"] == p) & (panel["area"] == area) & (panel["q"] == LAST)].iloc[0]
        g = fc[(fc["provincia"] == p) & (fc["area"] == area)]
        gi, gr = g[g["var"] == "ingresados"].set_index("h"), g[g["var"] == "resueltos"].set_index("h")
        pth = R.balance_pendencia(s_["pend_fin"], gi.loc[[1, 2], "y_pred"], gr.loc[[1, 2], "y_pred"])
        rows.append({
            "Provincia": D.PROVINCIAS[p],
            f"Pendientes {lab(LAST)}": s_["pend_fin"],
            f"Entradas {lab(LAST+h-4)} → prev. {lab(LAST+h)}": f"{fmt(gi.loc[h,'sn'])} → {fmt(gi.loc[h,'y_pred'])}",
            f"Resoluciones prev. {lab(LAST+h)}": round(gr.loc[h, "y_pred"]),
            f"Pendientes prev. {lab(LAST+h)}": round(pth[h - 1]),
            "Demanda": R.senal_demanda([gi.loc[h, "y_pred"]], [gi.loc[h, "sn"]])[0],
            "Pendencia": R.senal_pendencia([s_["pend_fin"]], [pth[h - 1]], [gi.loc[h, "y_pred"]], [gr.loc[h, "y_pred"]])[0],
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

# ── ETA ───────────────────────────────────────────────────────────────────────
with tab_eta:
    st.markdown("**Meses equivalentes de pendencia = 3 × pendientes al cierre / resueltos del trimestre.** "
                "Es el tiempo que llevaría liquidar la bolsa al ritmo observado si no entraran asuntos nuevos: "
                "una equivalencia de carga, **no** el plazo de un expediente concreto.")
    eta_now = float(last_row["eta_meses"])
    eta_ma = float(last_row["eta_meses_ma4"])
    eta_f = [meses_equivalentes(path[i], fr.loc[i + 1, "y_pred"]) for i in range(2)]
    c1, c2, c3 = st.columns(3)
    c1.metric(f"ETA {lab(LAST)}", f"{eta_now:.1f} meses" if np.isfinite(eta_now) else "no disponible")
    c2.metric("ETA con resueltos medios 4 trim.", f"{eta_ma:.1f} meses", help="Suaviza la estacionalidad (agosto inhábil en el 3T).")
    c3.metric(f"ETA previsto {lab(LAST+horiz)}", f"{eta_f[horiz-1]:.1f} meses", f"{eta_f[horiz-1]-eta_now:+.1f}", delta_color="inverse")

    fig = go.Figure()
    add_series(fig, hist["q"], hist["eta_meses"], "ETA trimestral", "#9db4cc")
    add_series(fig, hist["q"], hist["eta_meses_ma4"], "ETA (resueltos media 4 trim.)", C_HIST)
    add_series(fig, [LAST] + fut_q, [eta_now] + eta_f, "Previsión", C_PRED, "dash")
    fig.update_layout(height=380, yaxis_title="meses", margin=dict(l=10, r=10, t=20, b=10), legend=dict(orientation="h", y=-0.2))
    st.plotly_chart(fig, width="stretch")
    st.caption("El tercer trimestre incluye agosto (inhábil salvo urgencias): las resoluciones caen y el ETA trimestral se dispara. "
               "La versión con media de 4 trimestres es más estable para comparar.")

    st.subheader("Indicadores complementarios")
    t = hist[["periodo", "ingresados", "resueltos", "pend_fin", "tasa_resolucion", "tasa_congestion", "eta_meses"]].tail(8)
    st.dataframe(t.rename(columns={"periodo": "Trimestre", "pend_fin": "Pendientes cierre", "tasa_resolucion": "Tasa resolución",
                                   "tasa_congestion": "Tasa congestión", "eta_meses": "ETA (meses)"}).round(2),
                 hide_index=True, width="stretch")
    st.caption("Tasa de resolución = resueltos / ingresados (>1: se resuelve más de lo que entra). "
               "Tasa de congestión = (pendientes al inicio + ingresados) / resueltos (definición CGPJ).")

# ── SIMULATOR ─────────────────────────────────────────────────────────────────
with tab_sim:
    st.markdown(f"Parte del stock real de **{lab(LAST)}** ({fmt(pend_t)} asuntos) y de las previsiones para "
                f"{lab(LAST+1)} y {lab(LAST+2)}. Compara el efecto **matemático** de supuestos de cambio; no impone decisiones.")
    c1, c2 = st.columns(2)
    d_in = c1.slider("Cambio en entradas (%)", -40, 40, -10, 5)
    d_cap = c2.slider("Cambio en capacidad de resolución (%)", -30, 50, 15, 5)
    base_in = list(fi.loc[[1, 2], "y_pred"])
    base_out = list(fr.loc[[1, 2], "y_pred"])
    escs = [
        Escenario("Sin cambios"),
        Escenario(f"Capacidad {d_cap:+d} %", cambio_capacidad_pct=d_cap),
        Escenario(f"Entradas {d_in:+d} %", cambio_entradas_pct=d_in),
        Escenario("Ambas medidas", cambio_entradas_pct=d_in, cambio_capacidad_pct=d_cap),
    ]
    res = [aplicar_escenario(pend_t, base_in, base_out, e) for e in escs]
    fig = go.Figure()
    for r, col in zip(res, [C_SN, C_HIST, "#5b8c5a", C_PRED]):
        add_series(fig, [LAST] + fut_q, [pend_t] + list(r.tabla["pend_fin"]), r.nombre, col)
    fig.update_layout(height=380, yaxis_title="asuntos pendientes", margin=dict(l=10, r=10, t=20, b=10), legend=dict(orientation="h", y=-0.2))
    st.plotly_chart(fig, width="stretch")
    tabla = pd.DataFrame([{
        "Escenario": r.nombre,
        "Entradas / trim. (media)": round(r.tabla["entradas"].mean()),
        "Salidas / trim. (media)": round(r.tabla["salidas"].mean()),
        f"Pendientes {lab(LAST+2)}": round(r.pendientes_final),
        "Diferencia vs sin cambios": round(r.pendientes_final - res[0].pendientes_final),
    } for r in res])
    st.dataframe(tabla, hide_index=True, width="stretch")
    need = capacidad_para_estabilizar(base_in, base_out)
    st.markdown(f"Para **estabilizar** el stock con las entradas previstas haría falta variar las resoluciones un **{need:+.1f} %**.")
    if any(r.tabla["salidas_limitadas"].any() for r in res):
        st.info("En algún escenario las salidas se han limitado a los asuntos disponibles: el stock no puede ser negativo.")
    st.caption("Los porcentajes son supuestos, no un número de jueces ni una productividad causal estimada. La capacidad no es "
               "intercambiable sin más entre provincias, áreas y equipos: cualquier redistribución debe valorar competencias, "
               "especialización, urgencias, calidad del servicio y restricciones legales.")

# ── MODELO Y DATOS ────────────────────────────────────────────────────────────
with tab_modelo:
    st.subheader("¿Funciona? Evaluación con datos que el modelo no vio")
    st.markdown(f"Entrenamiento {meta['train']} · validación {meta['validacion']} · test {meta['test']}. "
                "Origen expansivo: en cada trimestre el modelo se reentrena solo con lo ya observado. "
                "El modelo se eligió **solo con validación**.")
    m = met[met["modelo"].isin(["Seasonal Naive", "Persistencia", "Ridge (judicial)", "Ridge (judicial + EPA)", "HGB (judicial + EPA)", "SARIMA", "Media Ridge + SARIMA"])]
    pv = m.pivot_table(index="modelo", columns=["split", "var", "h"], values="WAPE_%").round(1)
    st.markdown("**WAPE % (error absoluto total / volumen real). Menor es mejor.**")
    st.dataframe(pv, width="stretch")
    a = met_area[(met_area["split"] == "test") & (met_area["area"] == area) & met_area["modelo"].isin(["Seasonal Naive", meta["modelo_elegido"]])]
    a = a.pivot_table(index=["var", "h"], columns="modelo", values="WAPE_%").round(1)
    st.markdown(f"**Test en el área seleccionada ({D.AREAS[area]})**")
    st.dataframe(a, width="stretch")
    st.markdown("**Pendencia (balance encadenado) · WAPE %**")
    st.dataframe(pend_met.pivot_table(index="modelo", columns=["split", "h"], values="WAPE_%").round(2), width="stretch")
    st.markdown("**Señales de demanda (dirección vs. mismo trimestre del año anterior)**")
    st.dataframe(sig.round(2), hide_index=True, width="stretch")
    st.markdown(f"Cobertura empírica del rango del 80 % en test: **{meta['cobertura_intervalo_80_test']:.0%}**.")
    st.markdown(
        "- **Los datos de la EPA no mejoran** al modelo basado solo en historial judicial; se documenta y se conserva el más sencillo.\n"
        "- **2025 rompe la serie** (LO 1/2025: requisito de MASC previo y tribunales de instancia). En civil se ve un pico de entradas "
        "en 2025T1 y una caída en 2025T3; por eso el test es más duro que la validación.\n"
        "- SARIMA (series temporales clásicas, un modelo por serie) supera a Ridge en validación; la media de ambos es la mejor y es el modelo usado.\n"
        "- En pendencia a corto plazo, mantener el stock (persistencia) es una referencia difícil de batir en el test."
    )
    st.subheader("Datos de la serie seleccionada")
    cols = ["periodo", "organos", "pend_ini", "ingresados", "resueltos", "pend_fin", "ajustes", "tasa_paro", "fecha_informe"]
    st.dataframe(serie[cols].iloc[::-1], hide_index=True, width="stretch")
    st.caption("Huecos: el CGPJ no publicó la ficha provincial de 2019T2; se muestra vacío, nunca como cero. "
               "`ajustes` = pend_fin − (pend_ini + ingresados − resueltos): reinicios, acumulaciones y correcciones de inventario.")
