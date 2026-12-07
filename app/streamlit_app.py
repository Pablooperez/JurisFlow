"""JurisFlow Justice-ML · demo interactiva.

    streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import hashlib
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
from jurisflow.provincias import COMUNIDAD  # noqa: E402,F401
from jurisflow import radar as R  # noqa: E402
from jurisflow import trayectorias as T  # noqa: E402
from jurisflow.indicators import add_indicators, eta_suavizado_futuro  # noqa: E402
from jurisflow.simulator import Escenario, aplicar_escenario, capacidad_para_estabilizar, capacidad_para_objetivo  # noqa: E402

st.set_page_config(page_title="JurisFlow Justice-ML", page_icon="⚖️", layout="wide")
C_HIST, C_PRED, C_SN, C_BAND, C_ALT = "#1f4e79", "#d9822b", "#7f8c8d", "rgba(217,130,43,0.18)", "#5b8c5a"
MODELS = ROOT / "models"
lab = lambda q: str(q).replace("Q", "T")  # noqa: E731


def fmt(x, dec=0):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "no disponible"
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


# ── Coherencia de versión (run_id + hashes) ───────────────────────────────────
def verificar_version() -> dict:
    man_path = MODELS / "run_manifest.json"
    if not man_path.exists():
        st.error("Falta models/run_manifest.json: ejecuta `python -m jurisflow.pipeline`.")
        st.stop()
    man = json.loads(man_path.read_text(encoding="utf-8"))
    malos = [f for f, h in man["ficheros"].items()
             if not (MODELS / f).exists() or hashlib.sha256((MODELS / f).read_bytes()).hexdigest() != h]
    if malos:
        st.error(f"Los resultados no pertenecen a la misma ejecución ({man['run_id']}). Ficheros alterados o ausentes: {malos}. "
                 "Vuelve a ejecutar el pipeline.")
        st.stop()
    return man


@st.cache_data
def load(run_id: str):
    r = lambda n: pd.read_csv(MODELS / n, dtype={"provincia": str})  # noqa: E731
    meta = json.loads((MODELS / "meta.json").read_text(encoding="utf-8"))
    if meta["run_id"] != run_id:
        raise RuntimeError("meta.json no corresponde al manifiesto")
    panel = add_indicators(D.build_panel(fecha_emision=meta["fecha_emision"]))
    fc, pend = r("prevision_flujos.csv"), r("prevision_pendencia.csv")
    for df in (fc, pend):
        for c in ("origen", "objetivo_q"):
            df[c] = pd.PeriodIndex(df[c], freq="Q")
    tray = r("trayectorias_errores.csv")
    H = [c for c in tray.columns if c.startswith("e_ing_h")]
    vecs = [{"area": row.area, "e_ing": np.array([row[f"e_ing_h{h + 1}"] for h in range(len(H))]),
             "e_res": np.array([row[f"e_res_h{h + 1}"] for h in range(len(H))]), "e_u": np.zeros(len(H))} for _, row in tray.iterrows()]
    out = {n: r(f"{n}.csv") for n in ["metricas_global", "metricas_por_area", "seleccion_modelos", "metricas_pendencia", "seleccion_pendencia",
                                       "senales_demanda", "senales_pendencia", "metricas_eta", "cobertura_intervalos", "cobertura_pendencia",
                                       "ablacion_epa_reforma", "explicacion_prevision", "radar_confusion", "pesos_ensamblado"]}
    return panel, fc, pend, vecs, meta, out


man = verificar_version()
panel, fc, pend, vecs, meta, X = load(man["run_id"])
LAST = pd.Period(meta["ultimo_trimestre_publicado"].replace("T", "Q"), "Q")
EMISION = pd.Timestamp(meta["fecha_emision"])
HZ = meta["horizontes"]
ESTADO_CORTO = {"terminado sin publicar (nowcast)": "nowcast", "en curso": "en curso", "futuro": "futuro"}
hlabel = lambda h: f"{HZ[f'h{h}']['trimestre']} · {ESTADO_CORTO[HZ[f'h{h}']['estado']]}"  # noqa: E731
H_FUTUROS = [h for h in range(1, 5) if HZ[f"h{h}"]["estado"] == "futuro"]
FIAB = {(f["var"], f["h"]): f for f in meta.get("fiabilidad_flujos", [])}


def aviso_fiabilidad(h: int) -> None:
    malos = [f for v in ("ingresados", "resueltos") if not (f := FIAB.get((v, h), {"supera_referencia": True}))["supera_referencia"]]
    if malos:
        st.warning("**Baja fiabilidad a este horizonte.** " + " ".join(
            f"Para {f['var']}, el modelo elegido en validación ({f['modelo']}) tuvo un error del {fmt(f['WAPE_diag'], 1)} % en 2025–2026, "
            f"peor que repetir el año anterior ({fmt(f['WAPE_diag_referencia'], 1)} %)." for f in malos)
            + " Compara con la línea gris (mismo trimestre del año anterior).", icon="⚠️")

# ── Barra lateral ─────────────────────────────────────────────────────────────
st.sidebar.title("⚖️ JurisFlow")
PROVS = sorted(panel["provincia"].unique())
COMS = sorted({D.COMUNIDAD[p] for p in PROVS})
st.sidebar.caption("Apoyo a la planificación judicial · " + (COMS[0] if len(COMS) == 1 else f"España ({len(PROVS)} provincias)"))
com = st.sidebar.selectbox("Comunidad", COMS, index=COMS.index("Comunitat Valenciana") if "Comunitat Valenciana" in COMS else 0)
provs_com = [p for p in PROVS if D.COMUNIDAD[p] == com]
prov = st.sidebar.selectbox("Provincia", provs_com, format_func=D.CATALOGO_PROVINCIAS.get)
area = st.sidebar.selectbox("Área", list(D.AREAS), format_func=D.AREAS.get, index=list(D.AREAS).index("social"))
desde = st.sidebar.slider("Histórico desde", 2013, 2025, 2018)
st.sidebar.divider()
st.sidebar.markdown(
    f"**Fecha de emisión:** {EMISION:%d/%m/%Y}  \n**Último dato publicado:** {meta['ultimo_trimestre_publicado']} "
    f"(informe del {pd.Timestamp(meta['fecha_publicacion_ultimo']):%d/%m/%Y})  \n**Ejecución:** `{meta['run_id']}`"
)
st.sidebar.warning("Apoyo a la planificación **agregada**. No predice expedientes, sentencias ni plazos individuales, ni evalúa a "
                   "personas. Una señal de menor demanda no implica que sobre personal. Las decisiones corresponden a los responsables.", icon="⚠️")

serie = panel[(panel.provincia == prov) & (panel.area == area)].sort_values("q")
NOMBRE = D.CATALOGO_PROVINCIAS[prov]
if fc[(fc.provincia == prov) & (fc.area == area)].empty:
    st.title(f"{NOMBRE} · {D.AREAS[area]}")
    st.warning("Esta serie no se modela: no hay órganos de esta área en la provincia o hay menos de 16 trimestres con actividad.")
    st.stop()
hist = serie[serie["q"].dt.year >= desde]
f = fc[(fc.provincia == prov) & (fc.area == area)]
fi = f[f["var"] == "ingresados"].set_index("h").sort_index()
fr = f[f["var"] == "resueltos"].set_index("h").sort_index()
pe = pend[(pend.provincia == prov) & (pend.area == area)].set_index("h").sort_index()
last_row = serie[serie.q == LAST].iloc[0]
P0 = float(last_row["pend_fin"])
fut_q = [LAST + h for h in range(1, 5)]
traj = T.simulate(P0, fi["y_pred"].to_numpy(), fr["y_pred"].to_numpy(), vecs, area)

st.title(f"{NOMBRE} · {D.AREAS[area]}")
tabs = st.tabs(["🏠 Portada", "📡 Radar", "⏱️ ETA", "🧪 Simulator", "🔍 Explicación", "📊 Modelo y datos"])


def add_line(fig, x, y, name, color, dash=None, mode="lines+markers"):
    fig.add_trace(go.Scatter(x=[lab(q) for q in x], y=list(y), name=name, mode=mode, line=dict(color=color, dash=dash)))


def add_band(fig, x, lo, hi, name="Rango 80 %"):
    xs = [lab(q) for q in x]
    fig.add_trace(go.Scatter(x=xs + xs[::-1], y=list(hi) + list(lo)[::-1], fill="toself", fillcolor=C_BAND, mode="lines",
                             line=dict(width=0), name=name, hoverinfo="skip"))


def layout(fig, title=None, ytitle=None, h=340):
    fig.update_layout(title=title, height=h, margin=dict(l=10, r=10, t=40 if title else 10, b=10), yaxis_title=ytitle,
                      legend=dict(orientation="h", y=-0.3))
    fig.update_xaxes(tickangle=-45, tickfont=dict(size=10), automargin=True)
    return fig


def senales(h: int, p: str = prov, a: str = area):
    """Señales del Radar para (provincia, área, h) con su nivel de confianza."""
    g = fc[(fc.provincia == p) & (fc.area == a)]
    gi = g[g["var"] == "ingresados"].set_index("h").sort_index()
    pp = pend[(pend.provincia == p) & (pend.area == a)].set_index("h").sort_index()
    acc, ref = gi.loc[1:h, "y_pred"].sum(), gi.loc[1:h, "sn"].sum()
    q = meta["radar"]["cuantiles_error_acumulado"][str(h)]
    lo, hi = (acc + 1) * np.exp(q[0]) - 1, (acc + 1) * np.exp(q[1]) - 1
    u = meta["radar"]["umbral_por_h"][str(h)]
    dem = R.senal_demanda([acc], [ref], u)[0]
    dem_conf = R.senal_demanda([acc], [ref], u, [lo], [hi])[0]
    p0 = pp.at[h, "P_t"]
    pres = R.senal_pendencia([p0], [pp.at[h, "P_pred"]])[0]
    pres_conf = R.senal_pendencia([p0], [pp.at[h, "P_pred"]], lo=[pp.at[h, "P_lo"]], hi=[pp.at[h, "P_hi"]])[0]
    return dict(dem=dem, dem_incierta=dem_conf == "Incierto", r_dem=acc / ref - 1 if ref > 0 else np.nan,
                pres=pres, pres_incierta=pres_conf == "Incierto", r_pres=pp.at[h, "P_pred"] / p0 - 1 if p0 > 0 else np.nan)


# ── PORTADA ───────────────────────────────────────────────────────────────────
with tabs[0]:
    st.subheader("Qué se puede prever hoy")
    hz = pd.DataFrame([{"Horizonte": f"+{h} trim.", "Trimestre": HZ[f"h{h}"]["trimestre"], "Estado": HZ[f"h{h}"]["estado"],
                        "Días hasta el cierre": HZ[f"h{h}"]["dias_hasta_cierre"]} for h in range(1, 5)])
    st.dataframe(hz, hide_index=True, width="stretch")
    st.info(f"El último dato publicado es **{meta['ultimo_trimestre_publicado']}**. {HZ['h1']['trimestre']} ya terminó pero no se ha publicado "
            f"(se estima: *nowcast*) y {HZ['h2']['trimestre']} está en curso. Los dos próximos trimestres completos, que son anticipación "
            f"real, son **{HZ['h3']['trimestre']} y {HZ['h4']['trimestre']}**.", icon="🗓️")
    huecos = serie.loc[~serie["publicado"] & (serie.q <= LAST), "periodo"].tolist()
    c1, c2, c3 = st.columns(3)
    c1.metric("Trimestres con dato", f"{int(serie['publicado'].sum())} de {int((serie.q <= LAST).sum())}")
    c2.metric("Huecos", ", ".join(huecos) or "ninguno", help="Un hueco es un dato desconocido, nunca un cero.")
    c3.metric("Fecha de publicación", "aproximada", help="Se usa la fecha del informe del CGPJ; la de la EPA, cierre + 30 días.")
    hsel = st.radio("Horizonte de lectura", H_FUTUROS or [1, 2, 3, 4], format_func=hlabel, horizontal=True, key="hp")
    aviso_fiabilidad(hsel)
    def fila_comparativa(p):
        s_ = panel[(panel.provincia == p) & (panel.area == area) & (panel.q == LAST)].iloc[0]
        sg = senales(hsel, p, area)
        pp = pend[(pend.provincia == p) & (pend.area == area) & (pend.h == hsel)].iloc[0]
        return {"Provincia": D.CATALOGO_PROVINCIAS[p], "Pendientes por órgano": round(s_["pendientes_por_organo"]) if np.isfinite(s_["pendientes_por_organo"]) else None,
                "ETA actual (meses)": round(s_["eta_meses_ma4"], 1), "Tasa de resolución": round(s_["tasa_resolucion"], 2),
                f"Pendientes previstos {hlabel(hsel)}": round(pp["P_pred"]),
                "Variación del stock %": round(100 * (pp["P_pred"] / pp["P_t"] - 1), 1) if pp["P_t"] > 0 else None,
                "Demanda": sg["dem"] + (" (incierta)" if sg["dem_incierta"] else ""),
                "Pendencia": sg["pres"] + (" (incierta)" if sg["pres_incierta"] else ""),
                "Lectura": R.lectura_conjunta(sg["dem"], sg["pres"])}

    con_prev = set(pend.loc[pend.area == area, "provincia"])
    st.subheader(f"Comparativa en {com} · {D.AREAS[area]}")
    st.dataframe(pd.DataFrame([fila_comparativa(p) for p in provs_com if p in con_prev]), hide_index=True, width="stretch")
    if len(con_prev) > len(provs_com):
        st.subheader(f"Ranking nacional · {D.AREAS[area]} · {hlabel(hsel)}")
        rk = pd.DataFrame([fila_comparativa(p) for p in sorted(con_prev)])
        orden = st.selectbox("Ordenar por", ["Variación del stock %", "ETA actual (meses)", "Pendientes por órgano"], key="rk")
        st.dataframe(rk.sort_values(orden, ascending=False), hide_index=True, width="stretch", height=420)
    st.caption("Se comparan indicadores de escala (por órgano, meses equivalentes, tasas), no volúmenes absolutos. "
               "Los órganos de Civil corresponden a toda la jurisdicción civil (no son aditivos). No se suman áreas.")

# ── RADAR ─────────────────────────────────────────────────────────────────────
with tabs[1]:
    h = st.radio("Horizonte", [1, 2, 3, 4], index=(H_FUTUROS[0] - 1) if H_FUTUROS else 1, format_func=hlabel, horizontal=True, key="hr")
    sg = senales(h)
    aviso_fiabilidad(h)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric(f"Pendientes al cierre de {lab(LAST)}", fmt(P0))
    c2.metric(f"Ingresos acumulados hasta {lab(LAST + h)}", fmt(fi.loc[1:h, "y_pred"].sum()), f"{100 * sg['r_dem']:+.1f} % vs año anterior")
    c3.metric(f"Resoluciones previstas {lab(LAST + h)}", fmt(fr.at[h, "y_pred"]))
    c4.metric(f"Pendientes previstos {lab(LAST + h)}", fmt(pe.at[h, "P_pred"]), f"{pe.at[h, 'P_pred'] - P0:+,.0f}".replace(",", "."), delta_color="inverse")
    s1, s2 = st.columns(2)
    ic_d = {"Aumento": "🔺", "Descenso": "🔻", "Estable": "▪️", "Sin datos": "❔"}.get(sg["dem"], "▪️")
    ic_p = {"Aumento de presión": "🔴", "Margen para recuperación": "🟢", "Estabilidad": "🟡"}.get(sg["pres"], "❔")
    s1.markdown(f"#### {ic_d} Demanda: **{sg['dem']}**")
    s1.caption(f"Confianza: {'baja: el rango de previsión admite tanto subida como bajada' if sg['dem_incierta'] else 'la dirección se mantiene en todo el rango del 80 %'}. "
               f"Umbral de decisión {100 * meta['radar']['umbral_por_h'][str(h)]:.0f} % (ajustado en validación).")
    s2.markdown(f"#### {ic_p} Pendencia: **{sg['pres']}**")
    s2.caption(f"Confianza: {'baja: el rango del stock admite subida y bajada' if sg['pres_incierta'] else 'la dirección se mantiene en todo el rango del 80 %'}. "
               f"Método: {pe.at[h, 'metodo']} (umbral ±2 %).")
    st.markdown(f"**Lectura conjunta:** {R.lectura_conjunta(sg['dem'], sg['pres'])}")
    for var, title, frame in [("ingresados", "Asuntos ingresados", fi), ("resueltos", "Asuntos resueltos", fr)]:
        fig = go.Figure()
        add_line(fig, hist["q"], hist[var], "Histórico (CGPJ)", C_HIST)
        add_band(fig, [LAST] + fut_q, [hist[var].iloc[-1]] + list(frame["y_lo"]), [hist[var].iloc[-1]] + list(frame["y_hi"]))
        add_line(fig, [LAST] + fut_q, [hist[var].iloc[-1]] + list(frame["y_pred"]), "Previsión (modelo elegido por horizonte)", C_PRED, "dash")
        add_line(fig, fut_q, frame["sn"], "Mismo trimestre del año anterior", C_SN, "dot", "markers")
        st.plotly_chart(layout(fig, title), width="stretch")
    fig = go.Figure()
    add_line(fig, hist["q"], hist["pend_fin"], "Pendientes al cierre (CGPJ)", C_HIST)
    add_band(fig, [LAST] + fut_q, [P0] + list(pe["P_lo"]), [P0] + list(pe["P_hi"]))
    add_line(fig, [LAST] + fut_q, [P0] + list(pe["P_pred"]), "Previsión (método elegido por horizonte)", C_PRED, "dash")
    add_line(fig, [LAST] + fut_q, [P0] + list(pe["P_balance"]), "Balance de flujos (base del simulador)", C_ALT, "dot")
    st.plotly_chart(layout(fig, "Asuntos pendientes (stock)"), width="stretch")
    dif = (pe["P_pred"] - pe["P_balance"]).abs().max()
    if dif > 0.01 * P0:
        st.info(f"Hay dos estimaciones del stock: la del método elegido en validación para cada horizonte y la del balance de flujos, "
                f"que usa el simulador. Difieren hasta {fmt(dif)} asuntos; se muestran ambas en lugar de mezclarlas.")
    st.caption("Balance: pendientes anteriores + ingresos − resoluciones + ajustes (el ajuste elegido en validación es "
               f"«{meta['ajuste_pendencia'].get('ajuste_elegido')}»). Las salidas se limitan al stock disponible.")

# ── ETA ───────────────────────────────────────────────────────────────────────
with tabs[2]:
    st.markdown("**Meses equivalentes de pendencia** = 3 × pendientes al cierre / resueltos del trimestre: el tiempo que llevaría "
                "liquidar la bolsa al ritmo observado si no entraran asuntos nuevos. Es una equivalencia de carga, **no** la espera de un expediente.")
    eta_now, eta_ma = float(last_row["eta_meses"]), float(last_row["eta_meses_ma4"])
    obs_res = serie.loc[serie.q <= LAST, "resueltos"].tolist()
    eta_suav = eta_suavizado_futuro(obs_res, list(fr["y_pred"]), list(pe["P_pred"]))
    h = st.radio("Horizonte", [1, 2, 3, 4], index=(H_FUTUROS[0] - 1) if H_FUTUROS else 1, format_func=hlabel, horizontal=True, key="he")
    c1, c2, c3 = st.columns(3)
    c1.metric(f"ETA {lab(LAST)}", f"{fmt(eta_now, 1)} meses")
    c2.metric("ETA suavizado (resueltos media 4 trim.)", f"{fmt(eta_ma, 1)} meses")
    c3.metric(f"ETA suavizado previsto {lab(LAST + h)}", f"{fmt(eta_suav[h - 1], 1)} meses", f"{eta_suav[h - 1] - eta_ma:+.1f}", delta_color="inverse")
    eb = T.bands(traj["eta"])
    fig = go.Figure()
    add_line(fig, hist["q"], hist["eta_meses"], "ETA trimestral", "#9db4cc")
    add_line(fig, hist["q"], hist["eta_meses_ma4"], "ETA suavizado", C_HIST)
    add_band(fig, [LAST] + fut_q, [eta_now] + list(eb[0]), [eta_now] + list(eb[2]), "Rango 80 % (ETA trimestral)")
    add_line(fig, [LAST] + fut_q, [eta_now] + list(pe["eta_pred"]), "ETA trimestral previsto", C_PRED, "dash")
    add_line(fig, [LAST] + fut_q, [eta_ma] + eta_suav, "ETA suavizado previsto", C_ALT, "dot")
    st.plotly_chart(layout(fig, ytitle="meses", h=380), width="stretch")
    st.caption("El tercer trimestre incluye agosto: caen las resoluciones y el ETA trimestral se dispara. El suavizado combina "
               "resoluciones conocidas y previstas en orden temporal. Sin resoluciones el valor es «no disponible».")
    t = hist[["periodo", "ingresados", "resueltos", "pend_fin", "tasa_resolucion", "tasa_congestion", "eta_meses", "eta_meses_ma4"]].tail(8)
    st.dataframe(t.rename(columns={"periodo": "Trimestre", "pend_fin": "Pendientes", "tasa_resolucion": "Tasa resolución",
                                   "tasa_congestion": "Tasa congestión", "eta_meses": "ETA", "eta_meses_ma4": "ETA suavizado"}).round(2),
                 hide_index=True, width="stretch")

# ── SIMULATOR ─────────────────────────────────────────────────────────────────
with tabs[3]:
    st.markdown(f"Parte del stock real de **{lab(LAST)}** ({fmt(P0)} asuntos) y de las previsiones de flujos para "
                f"{', '.join(lab(q) for q in fut_q)}. Compara el efecto **matemático** de supuestos; no impone decisiones.")
    opciones = list(range(4))
    def_ini = (H_FUTUROS[0] - 1) if H_FUTUROS else 0
    ini = st.selectbox("La medida empieza a actuar en", opciones, index=def_ini, key="ini",
                       format_func=lambda i: f"{lab(fut_q[i])} ({ESTADO_CORTO[HZ[f'h{i + 1}']['estado']]})")
    if HZ[f"h{ini + 1}"]["estado"] != "futuro":
        st.warning("Ese trimestre ya terminó o está en curso: una medida no puede cambiarlo por completo. Lo prudente es empezar en el primer trimestre futuro completo.")
    c1, c2 = st.columns(2)
    d_in = c1.slider("Cambio en entradas (%)", -40, 40, -10, 5)
    d_cap = c2.slider("Cambio en capacidad de resolución (%)", -30, 50, 15, 5)
    base_in, base_out = fi["y_pred"].to_numpy(), fr["y_pred"].to_numpy()
    escs = [Escenario("Sin cambios"), Escenario(f"Capacidad {d_cap:+d} %", 0, d_cap, ini),
            Escenario(f"Entradas {d_in:+d} %", d_in, 0, ini), Escenario("Ambas medidas", d_in, d_cap, ini)]
    res = [aplicar_escenario(P0, base_in, base_out, e) for e in escs]
    tr_alt = T.simulate(P0, base_in, base_out, vecs, area, d_in, d_cap, ini)
    fig = go.Figure()
    b0, b1 = T.bands(traj["stock"]), T.bands(tr_alt["stock"])
    add_band(fig, [LAST] + fut_q, [P0] + list(b0[0]), [P0] + list(b0[2]), "Rango 80 % sin cambios")
    add_band(fig, [LAST] + fut_q, [P0] + list(b1[0]), [P0] + list(b1[2]), "Rango 80 % ambas medidas")
    for r, col in zip(res, [C_SN, C_HIST, C_ALT, C_PRED]):
        add_line(fig, [LAST] + fut_q, [P0] + list(r.tabla["pend_fin"]), r.nombre, col)
    st.plotly_chart(layout(fig, ytitle="asuntos pendientes", h=400), width="stretch")
    st.dataframe(pd.DataFrame([{"Escenario": r.nombre, "Entradas (total)": round(r.tabla["entradas"].sum()),
                                "Salidas (total)": round(r.tabla["salidas"].sum()), f"Pendientes {lab(fut_q[-1])}": round(r.pendientes_final),
                                "Diferencia vs sin cambios": round(r.pendientes_final - res[0].pendientes_final)} for r in res]),
                 hide_index=True, width="stretch")
    dif = tr_alt["stock"][:, -1] - traj["stock"][:, -1]
    q10, q50, q90 = np.nanquantile(dif, [0.1, 0.5, 0.9])
    st.markdown(f"Aplicando los errores históricos a ambos escenarios, la diferencia de pendientes en {lab(fut_q[-1])} de «Ambas medidas» "
                f"frente a «Sin cambios» tiene una mediana de **{fmt(q50)}** asuntos (rango del 80 %: {fmt(q10)} a {fmt(q90)}). "
                "Es el efecto mecánico del supuesto, no una predicción de su eficacia real.")
    st.subheader("Objetivos")
    c1, c2 = st.columns(2)
    est = capacidad_para_objetivo(P0, base_in, base_out, P0, ini)
    c1.metric(f"Capacidad para terminar {lab(fut_q[-1])} con el stock actual", f"{est:+.1f} %" if np.isfinite(est) else "no disponible")
    red = c2.slider("Reducir atrasos un (%)", 5, 50, 10, 5)
    obj = capacidad_para_objetivo(P0, base_in, base_out, P0 * (1 - red / 100), ini)
    c2.metric(f"Capacidad para reducir el stock un {red} %", f"{obj:+.1f} %" if np.isfinite(obj) else "no disponible")
    if any(r.tabla["salidas_limitadas"].any() for r in res):
        st.info("En algún escenario las salidas se han limitado a los asuntos disponibles (el stock no puede ser negativo).")
    st.caption("Los porcentajes son supuestos, no un número de jueces ni una productividad causal. La capacidad no es intercambiable "
               "sin más entre provincias, áreas y equipos. Una bajada de demanda puede permitir recuperar atrasos; no implica liberar personal.")

# ── EXPLICACIÓN ───────────────────────────────────────────────────────────────
with tabs[4]:
    c1, c2 = st.columns(2)
    var = c1.radio("Variable", ["ingresados", "resueltos"], horizontal=True)
    h = c2.radio("Horizonte", [1, 2, 3, 4], format_func=hlabel, horizontal=True, key="hx")
    ex = X["explicacion_prevision"]
    e = ex[(ex.provincia == prov) & (ex.area == area) & (ex["var"] == var) & (ex.h == h)].iloc[0]
    st.markdown(f"**Modelo usado para esta cifra:** {e['modelo']} (elegido en validación para {var} a +{h} trimestres).")
    comp = pd.DataFrame([
        {"Componente": "Mismo trimestre del año anterior (referencia)", "Valor": e["sn"]},
        {"Componente": "Ridge: referencia corregida", "Valor": e["ridge_pred"]},
        {"Componente": f"SARIMA {e['sarima_order']}×{e['sarima_seasonal']} (AIC {fmt(e['sarima_aic'], 1)})", "Valor": e["sarima_pred"]},
        {"Componente": "ETS (Holt-Winters amortiguado)", "Valor": e.get("ets_pred", np.nan)},
        {"Componente": "CatBoost (judicial + nacional)", "Valor": e.get("catboost_pred", np.nan)},
        {"Componente": "Media Ridge + SARIMA", "Valor": e["media_pred"]},
        {"Componente": "Ensamblado ponderado (pesos móviles)", "Valor": e.get("ensamblado_pred", np.nan)},
        {"Componente": f"Previsión final ({e['modelo']})", "Valor": e["final"]},
    ])
    st.dataframe(comp.assign(Valor=comp["Valor"].round(0)), hide_index=True, width="stretch")
    recon = (e["sn"] + 1) * np.exp(e["ridge_correccion"]) - 1
    if "pesos_ensamblado" in X:
        pw = X["pesos_ensamblado"]
        pw = pw[(pw["var"] == var) & (pw["h"] == h) & (pw["peso"] > 0.005)].sort_values("peso", ascending=False)
        st.markdown("**Pesos del ensamblado** (aprendidos con los errores de todas las previsiones ya comprobadas): "
                    + ", ".join(f"{m} {100 * w:.0f} %" for m, w in zip(pw["modelo"], pw["peso"])))
    st.markdown(f"**Cómo se reconstruye Ridge:** ({fmt(e['sn'])} + 1) × exp({e['ridge_correccion']:+.3f}) − 1 = **{fmt(recon)}** "
                f"(valor guardado: {fmt(e['ridge_pred'])}). La corrección es la suma del intercepto ({e['ridge_intercepto']:+.3f}) "
                "y de las contribuciones de cada variable, en escala logarítmica (no en asuntos).")
    cc = {k[2:]: e[k] for k in ex.columns if k.startswith("c_") and np.isfinite(e[k])}
    top = sorted(cc.items(), key=lambda kv: abs(kv[1]), reverse=True)[:8]
    fig = go.Figure(go.Bar(x=[v for _, v in top][::-1], y=[k for k, _ in top][::-1], orientation="h",
                           marker_color=[C_ALT if v > 0 else C_PRED for _, v in top][::-1]))
    st.plotly_chart(layout(fig, "Contribuciones Ridge a la corrección (log)", h=320), width="stretch")
    st.caption("Las contribuciones describen asociaciones que usa el modelo, no causas. yoy = variación interanual; "
               "backlog_ratio = pendientes frente a resoluciones medias; q1…q4 = trimestre objetivo.")

# ── MODELO Y DATOS ────────────────────────────────────────────────────────────
with tabs[5]:
    st.markdown(f"Validación {meta['validacion']} (para elegir) · diagnóstico {meta['diagnostico']}. El diagnóstico ya se inspeccionó: "
                "no es una prueba ciega. La primera evaluación ciega será el próximo trimestre publicado.")
    m = X["metricas_global"]
    st.markdown("**WAPE % de flujos por modelo** (menor es mejor)")
    st.dataframe(m.pivot_table(index="modelo", columns=["split", "var", "h"], values="WAPE_%").round(1), width="stretch")
    st.markdown("**Modelo elegido por objetivo**")
    st.dataframe(X["seleccion_modelos"].round(2), hide_index=True, width="stretch")
    st.markdown(f"**Diagnóstico en {D.AREAS[area]}: modelo elegido frente a la referencia**")
    ma = X["metricas_por_area"]
    sel = X["seleccion_modelos"]
    ma = ma[(ma.split == "diagnostico") & (ma.area == area)].merge(sel[["var", "h", "modelo"]].rename(columns={"modelo": "elegido"}), on=["var", "h"])
    st.dataframe(ma[ma.modelo.isin(["Seasonal Naive"]) | (ma.modelo == ma.elegido)].pivot_table(index=["var", "h"], columns="modelo", values="WAPE_%").round(1), width="stretch")
    st.markdown("**Pendencia · WAPE %**")
    st.dataframe(X["metricas_pendencia"].pivot_table(index="metodo", columns=["split", "h"], values="WAPE_%").round(2), width="stretch")
    st.markdown("**Ablación: ¿aporta la EPA? (mejora media en puntos de WAPE; positivo = ayuda)**")
    ab = X["ablacion_epa_reforma"]
    st.dataframe(ab.groupby(["split", "alternativa", "area"])["mejora_pp"].mean().unstack().round(2), width="stretch")
    st.markdown("**Radar · macro-F1 por enfoque**")
    st.dataframe(X["senales_demanda"].groupby(["split", "enfoque"])["macro_F1"].mean().unstack().round(3), width="stretch")
    st.markdown("**Cobertura del rango del 80 % en el diagnóstico**")
    cv = X["cobertura_intervalos"]
    st.dataframe(cv[cv.area == area].round(2), hide_index=True, width="stretch")
    st.markdown("**ETA · MAE en meses**")
    st.dataframe(X["metricas_eta"].pivot_table(index="metodo", columns=["split", "h"], values="MAE_meses").round(2), width="stretch")
    st.subheader("Datos de la serie")
    cols = ["periodo", "organos", "pend_ini", "ingresados", "resueltos", "pend_fin", "ajustes", "salto_stock", "tasa_paro", "fecha_informe"]
    st.dataframe(serie[serie.q <= LAST][cols].iloc[::-1], hide_index=True, width="stretch")
    st.caption("Huecos en blanco (nunca cero). ajustes = pend_fin − (pend_ini + ingresados − resueltos); salto_stock = pend_ini − pend_fin anterior. "
               "Civil = TOTAL civil − Mercantil (verificado); sus órganos son los de toda la jurisdicción civil.")
