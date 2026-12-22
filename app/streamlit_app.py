"""JurisFlow · Cuadro de mando operativo de planificación judicial.

    streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import hashlib
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from jurisflow import data as D  # noqa: E402
from jurisflow.provincias import COMUNIDAD  # noqa: E402,F401
from jurisflow import radar as R  # noqa: E402
from jurisflow import trayectorias as T  # noqa: E402
from jurisflow.indicators import add_indicators, eta_suavizado_futuro  # noqa: E402
from jurisflow.simulator import Escenario, aplicar_escenario, capacidad_para_objetivo  # noqa: E402

st.set_page_config(page_title="JurisFlow · Planificación Judicial", page_icon="⚖️", layout="wide")
C_HIST, C_PRED, C_SN, C_BAND, C_ALT = "#1f4e79", "#d9822b", "#7f8c8d", "rgba(217,130,43,0.18)", "#2e7d5b"
MODELS = ROOT / "models"
GEO_PATH = ROOT / "data" / "geo" / "provincias_es.geojson"
GEO_URL = "https://raw.githubusercontent.com/codeforgermany/click_that_hood/main/public/data/spain-provinces.geojson"
lab = lambda q: str(q).replace("Q", "T")  # noqa: E731


def fmt(x, dec=0):
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return "no disponible"
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def tiempo_absorcion_meses(stock_inicial: float, res_trimestrales: np.ndarray) -> tuple[float, bool]:
    """Estima en meses cuánto tardará la capacidad futura en absorber `stock_inicial` (cola FIFO agregada).

    Incorpora la estacionalidad trimestral (p. ej. caída de agosto en T3) y devuelve
    `(meses, extrapolado)` donde `extrapolado=True` indica que supera el horizonte de 12 meses.
    """
    if not np.isfinite(stock_inicial):
        return np.nan, False
    if stock_inicial <= 0:
        return 0.0, False
    res = np.asarray(res_trimestrales, dtype=float)
    valid = res[np.isfinite(res) & (res > 0)]
    if len(valid) == 0:
        return np.nan, False

    rem = float(stock_inicial)
    meses = 0.0
    for r_q in res:
        if not np.isfinite(r_q) or r_q <= 0:
            meses += 3.0
            continue
        if rem <= r_q:
            return meses + 3.0 * (rem / r_q), False
        rem -= r_q
        meses += 3.0

    ritmo_medio = float(np.mean(valid))
    return meses + 3.0 * (rem / ritmo_medio), True


def ventana_resolucion_prob(stock_inicial: float, res_pred: np.ndarray, vecs: list[dict], area_cod: str) -> dict:
    """Calcula mediana y rango del 80 % de la ventana de resolución para una causa ingresada en ese momento."""
    med_puntual, ext_puntual = tiempo_absorcion_meses(stock_inicial, res_pred)
    err_res = np.array([v["e_res"] for v in vecs if v.get("area") == area_cod], dtype=float)
    if len(err_res) > 0 and err_res.shape[1] >= len(res_pred):
        sim_res = np.maximum(1.0, (res_pred[None, :] + 1.0) * np.exp(err_res[:, :len(res_pred)]) - 1.0)
        tiempos = np.array([tiempo_absorcion_meses(stock_inicial, row)[0] for row in sim_res])
        tiempos = tiempos[np.isfinite(tiempos)]
        if len(tiempos) >= 5:
            lo, med, hi = np.quantile(tiempos, [0.10, 0.50, 0.90])
            return {"med": float(med), "lo": float(lo), "hi": float(hi), "extrapolado": ext_puntual}
    return {"med": med_puntual, "lo": np.nan, "hi": np.nan, "extrapolado": ext_puntual}


@st.cache_data
def load_geojson_espana() -> dict | None:
    """Carga el GeoJSON oficial de las 52 provincias (01–52), descargándolo una vez si falta."""
    data = None
    if GEO_PATH.exists():
        try:
            data = json.loads(GEO_PATH.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            data = None
    if data is None:
        try:
            GEO_PATH.parent.mkdir(parents=True, exist_ok=True)
            req = urllib.request.Request(GEO_URL, headers={"User-Agent": "JurisFlow/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:  # noqa: BLE001
            return None

    for feat in data.get("features", []):
        props = feat.setdefault("properties", {})
        props["cod_prov"] = str(props.get("cod_prov", "")).strip().zfill(2)
    if not GEO_PATH.exists():
        GEO_PATH.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def verificar_version() -> dict:
    man_path = MODELS / "run_manifest.json"
    if not man_path.exists():
        st.error("Falta models/run_manifest.json: ejecuta `python -m jurisflow.pipeline`.")
        st.stop()
    man = json.loads(man_path.read_text(encoding="utf-8"))
    malos = [f for f, h in man["ficheros"].items()
             if not (MODELS / f).exists() or hashlib.sha256((MODELS / f).read_bytes()).hexdigest() != h]
    if malos:
        st.error(f"Los resultados no pertenecen a la misma ejecución ({man['run_id']}). Ficheros alterados o ausentes: {malos}.")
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
hlabel = lambda h: f"{HZ[f'h{h}']['trimestre']} ({ESTADO_CORTO[HZ[f'h{h}']['estado']]})"  # noqa: E731
H_FUTUROS = [h for h in range(1, 5) if HZ[f"h{h}"]["estado"] == "futuro"]
FIAB = {(f["var"], f["h"]): f for f in meta.get("fiabilidad_flujos", [])}


def aviso_fiabilidad_sutil(h: int) -> None:
    malos = [f for v in ("ingresados", "resueltos") if not (f := FIAB.get((v, h), {"supera_referencia": True}))["supera_referencia"]]
    if malos:
        st.caption("⚠️ *Nota de incertidumbre: a este horizonte el margen de error histórico es elevado; utilice el rango del 80 % como referencia.*")


def senales(h: int, p: str, a: str):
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


def fila_comparativa(p: str, a: str, h_ref: int):
    s_ = panel[(panel.provincia == p) & (panel.area == a) & (panel.q == LAST)].iloc[0]
    sg = senales(h_ref, p, a)
    pp = pend[(pend.provincia == p) & (pend.area == a) & (pend.h == h_ref)].iloc[0]
    fr_sub = fc[(fc.provincia == p) & (fc.area == a) & (fc["var"] == "resueltos")].sort_values("h")
    t_abs, _ = tiempo_absorcion_meses(float(s_["pend_fin"]), fr_sub["y_pred"].to_numpy())
    return {
        "cod_prov": p,
        "Provincia": D.CATALOGO_PROVINCIAS[p],
        "Órganos": int(s_["organos"]) if np.isfinite(s_["organos"]) else None,
        "Bolsa actual": round(s_["pend_fin"]) if np.isfinite(s_["pend_fin"]) else None,
        "Pendientes / órgano": round(s_["pendientes_por_organo"]) if np.isfinite(s_["pendientes_por_organo"]) else None,
        "Ventana resolución (meses)": round(t_abs, 1) if np.isfinite(t_abs) else None,
        "Variación bolsa %": round(100 * (pp["P_pred"] / pp["P_t"] - 1), 1) if np.isfinite(pp["P_t"]) and pp["P_t"] > 0 and np.isfinite(pp["P_pred"]) else None,
        "Tasa resolución": round(s_["tasa_resolucion"], 2) if np.isfinite(s_["tasa_resolucion"]) else None,
        "Diagnóstico": R.lectura_conjunta(sg["dem"], sg["pres"]),
    }


def ir_a_provincia(cod_prov: str) -> None:
    st.session_state["_nav_destino"] = cod_prov
    st.rerun()


def ir_a_area(cod_area: str) -> None:
    st.session_state["_area_destino"] = cod_area
    st.rerun()


# ── Barra lateral: navegación limpia ──────────────────────────────────────────
st.sidebar.title("⚖️ JurisFlow")
PROVS = sorted(panel["provincia"].unique())
COMS = sorted({D.COMUNIDAD[p] for p in PROVS})
st.sidebar.caption("Planificación y carga de trabajo judicial")

# Aplicar saltos de navegación ANTES de instanciar widgets con key
nav_cod = st.session_state.pop("_nav_destino", None)
if nav_cod and nav_cod in D.CATALOGO_PROVINCIAS:
    st.session_state["modo_vista"] = "📍 Ficha provincial"
    st.session_state["sel_com"] = D.COMUNIDAD[nav_cod]
    st.session_state["sel_prov"] = nav_cod

area_dest = st.session_state.pop("_area_destino", None)
if area_dest and area_dest in D.AREAS:
    st.session_state["sel_area"] = area_dest

if "modo_vista" not in st.session_state:
    st.session_state["modo_vista"] = "📍 Ficha provincial"
if "sel_area" not in st.session_state:
    st.session_state["sel_area"] = "social"

modo = st.sidebar.radio(
    "Ámbito de consulta",
    ["📍 Ficha provincial", "🗺️ Mapa nacional"],
    key="modo_vista",
)
area = st.sidebar.selectbox("Jurisdicción", list(D.AREAS), format_func=D.AREAS.get, key="sel_area")

if modo == "📍 Ficha provincial":
    default_com = "Comunitat Valenciana" if "Comunitat Valenciana" in COMS else COMS[0]
    if st.session_state.get("sel_com") not in COMS:
        st.session_state["sel_com"] = default_com
    com = st.sidebar.selectbox("Comunidad Autónoma", COMS, key="sel_com")
    provs_com = [p for p in PROVS if D.COMUNIDAD[p] == com]
    if st.session_state.get("sel_prov") not in provs_com:
        st.session_state["sel_prov"] = provs_com[0]
    prov = st.sidebar.selectbox("Provincia", provs_com, format_func=D.CATALOGO_PROVINCIAS.get, key="sel_prov")
    desde = st.sidebar.slider("Serie histórica desde", 2014, 2025, 2019)
else:
    com, provs_com, prov, desde = None, [], None, 2019

st.sidebar.divider()
modo_auditoria = st.sidebar.toggle("🔬 Modo auditoría técnica (ML)", value=False, help="Muestra validación, ablaciones y descomposición de modelos.")
st.sidebar.caption(
    f"Datos CGPJ: **{meta['ultimo_trimestre_publicado']}** · Emisión: {EMISION:%d/%m/%Y}  \n"
    "Herramienta de apoyo a la planificación agregada por órgano y territorio."
)


# ══════════════════════════════════════════════════════════════════════════════
# VISTA A: MAPA NACIONAL DE PRESIÓN JUDICIAL
# ══════════════════════════════════════════════════════════════════════════════
if modo == "🗺️ Mapa nacional":
    st.title(f"Mapa de carga judicial · {D.AREAS[area]}")
    st.caption("Pulsa sobre cualquier provincia en el mapa para abrir su cuadro de mando operativo.")

    con_prev = set(pend.loc[pend.area == area, "provincia"])
    c_h, c_m, c_z = st.columns([1.6, 1.3, 1.1])
    h_mapa = c_h.radio(
        "Horizonte",
        H_FUTUROS or [1, 2, 3, 4],
        format_func=hlabel,
        horizontal=True,
        key="h_mapa",
        )
    metrica_mapa = c_m.selectbox(
        "Indicador",
        ["Variación bolsa %", "Ventana resolución (meses)", "Pendientes / órgano", "Tasa resolución"],
        key="metrica_mapa",
    )
    zona_mapa = c_z.radio(
        "Territorio",
        ["Península y Baleares", "Canarias"],
        horizontal=True,
        key="zona_mapa",
    )
    aviso_fiabilidad_sutil(h_mapa)

    rk_mapa = pd.DataFrame([fila_comparativa(p, area, h_mapa) for p in sorted(con_prev)])
    geojson_es = load_geojson_espana()
    if geojson_es is not None and not rk_mapa.empty:
        escala = "Teal" if metrica_mapa == "Tasa resolución" else ("Tealrose" if metrica_mapa == "Variación bolsa %" else "Sunsetdark")
        centro = 0.0 if metrica_mapa == "Variación bolsa %" else None
        camara = (
            {"center": {"lat": 28.35, "lon": -15.8}, "zoom": 6.4}
            if zona_mapa == "Canarias"
            else {"center": {"lat": 40.15, "lon": -3.5}, "zoom": 5.05}
        )
        fig_map = px.choropleth_map(
            rk_mapa,
            geojson=geojson_es,
            locations="cod_prov",
            featureidkey="properties.cod_prov",
            color=metrica_mapa,
            hover_name="Provincia",
            hover_data={
                "cod_prov": False,
                "Órganos": True,
                "Variación bolsa %": ":.1f",
                "Ventana resolución (meses)": ":.1f",
                "Pendientes / órgano": True,
                "Diagnóstico": True,
            },
            color_continuous_scale=escala,
            color_continuous_midpoint=centro,
            map_style="carto-positron",
            zoom=camara["zoom"],
            center=camara["center"],
            opacity=0.82,
        )
        fig_map.update_traces(
            marker_line_width=1.0,
            marker_line_color="rgba(255,255,255,0.92)",
            selected=dict(marker=dict(opacity=1.0)),
            unselected=dict(marker=dict(opacity=0.82)),
        )
        fig_map.update_layout(
            height=540,
            margin=dict(l=0, r=0, t=0, b=0),
            clickmode="event+select",
            coloraxis_colorbar=dict(
                title=dict(text=metrica_mapa, side="top"),
                orientation="h",
                x=0.5,
                xanchor="center",
                y=0.03,
                yanchor="bottom",
                len=0.42,
                thickness=10,
                bgcolor="rgba(255,255,255,0.9)",
                borderwidth=0,
            ),
        )
        evento = st.plotly_chart(
            fig_map,
            width="stretch",
            on_select="rerun",
            selection_mode="points",
            key="mapa_espana",
            config={"scrollZoom": True, "displayModeBar": False},
        )
        puntos = (evento or {}).get("selection", {}).get("points", []) if isinstance(evento, dict) else getattr(getattr(evento, "selection", None), "points", [])
        if puntos:
            p0 = puntos[0]
            cod_clic = p0.get("location") if isinstance(p0, dict) else getattr(p0, "location", None)
            if cod_clic is None and isinstance(p0, dict) and "point_index" in p0:
                idx = p0["point_index"]
                if 0 <= idx < len(rk_mapa):
                    cod_clic = rk_mapa.iloc[idx]["cod_prov"]
            if cod_clic and str(cod_clic).zfill(2) in D.CATALOGO_PROVINCIAS:
                ir_a_provincia(str(cod_clic).zfill(2))
    else:
        st.info("No se pudo cargar la capa cartográfica provincial.", icon="🗺️")

    c_jump1, c_jump2 = st.columns([2.6, 1])
    prov_salto = c_jump1.selectbox(
        "Acceso directo a provincia",
        sorted(con_prev),
        format_func=lambda p: f"{D.CATALOGO_PROVINCIAS[p]} ({D.COMUNIDAD[p]})",
        key="prov_salto",
    )
    c_jump2.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
    if c_jump2.button("Abrir cuadro de mando →", width="stretch"):
        ir_a_provincia(prov_salto)

    with st.expander(f"📋 Ver tabla comparativa nacional ({len(rk_mapa)} provincias)", expanded=False):
        st.dataframe(
            rk_mapa.drop(columns=["cod_prov"]).sort_values(metrica_mapa, ascending=(metrica_mapa == "Tasa resolución")),
            hide_index=True,
            width="stretch",
            height=420,
        )
    st.stop()


# ══════════════════════════════════════════════════════════════════════════════
# VISTA B: FICHA PROVINCIAL OPERATIVA
# ══════════════════════════════════════════════════════════════════════════════
serie = panel[(panel.provincia == prov) & (panel.area == area)].sort_values("q")
NOMBRE = D.CATALOGO_PROVINCIAS[prov]
if fc[(fc.provincia == prov) & (fc.area == area)].empty:
    st.title(f"{NOMBRE} · {D.AREAS[area]}")
    st.warning("No hay órganos modelados para esta jurisdicción en la provincia seleccionada.")
    st.stop()

hist = serie[serie["q"].dt.year >= desde]
f = fc[(fc.provincia == prov) & (fc.area == area)]
fi = f[f["var"] == "ingresados"].set_index("h").sort_index()
fr = f[f["var"] == "resueltos"].set_index("h").sort_index()
pe = pend[(pend.provincia == prov) & (pend.area == area)].set_index("h").sort_index()
last_row = serie[serie.q == LAST].iloc[0]
P0 = float(last_row["pend_fin"])
if not np.isfinite(P0):
    st.title(f"{NOMBRE} · {D.AREAS[area]}")
    st.warning(
        f"No hay dato publicado de asuntos pendientes en {meta['ultimo_trimestre_publicado']} "
        "para esta jurisdicción en la provincia seleccionada."
    )
    st.stop()
n_org = int(last_row["organos"]) if np.isfinite(last_row["organos"]) else None
fut_q = [LAST + h for h in range(1, 5)]
traj = T.simulate(P0, fi["y_pred"].to_numpy(), fr["y_pred"].to_numpy(), vecs, area)
vent_base = ventana_resolucion_prob(P0, fr["y_pred"].to_numpy(), vecs, area)

# Cabecera ejecutiva + selector de horizonte único
c_tit, c_hor = st.columns([2.2, 1.8])
with c_tit:
    st.title(f"{NOMBRE} · {D.AREAS[area]}")
    org_txt = f"{n_org} órganos activos · " if n_org else ""
    st.caption(f"{com} · {org_txt}Último cierre oficial: **{meta['ultimo_trimestre_publicado']}**")
with c_hor:
    h = st.radio(
        "Horizonte de planificación",
        [1, 2, 3, 4],
        index=(H_FUTUROS[0] - 1) if H_FUTUROS else 1,
        format_func=hlabel,
        horizontal=True,
        key="h_prov",
    )

aviso_fiabilidad_sutil(h)

tab_nombres = [
    "📊 Situación y Previsión",
    "🎛️ Simulador de Refuerzos",
    "⚖️ Jurisdicciones e Histórico",
]
if modo_auditoria:
    tab_nombres.append("🔬 Auditoría ML y Datos")
tabs = st.tabs(tab_nombres)


def add_line(fig, x, y, name, color, dash=None, mode="lines+markers"):
    fig.add_trace(go.Scatter(x=[lab(q) for q in x], y=list(y), name=name, mode=mode, line=dict(color=color, dash=dash)))


def add_band(fig, x, lo, hi, name="Rango 80 %"):
    xs = [lab(q) for q in x]
    fig.add_trace(go.Scatter(x=xs + xs[::-1], y=list(hi) + list(lo)[::-1], fill="toself", fillcolor=C_BAND, mode="lines",
                             line=dict(width=0), name=name, hoverinfo="skip"))


def layout(fig, title=None, ytitle=None, h_px=310):
    fig.update_layout(
        title=title,
        height=h_px,
        margin=dict(l=10, r=10, t=38 if title else 10, b=10),
        yaxis_title=ytitle,
        legend=dict(orientation="h", y=-0.26),
    )
    fig.update_xaxes(tickangle=-35, tickfont=dict(size=10), automargin=True)
    return fig


# ── PESTAÑA 1: SITUACIÓN Y PREVISIÓN ──────────────────────────────────────────
with tabs[0]:
    sg = senales(h, prov, area)
    delta_bolsa = pe.at[h, "P_pred"] - P0
    rango_vent = (
        f"Rango 80 %: {fmt(vent_base['lo'], 1)}–{fmt(vent_base['hi'], 1)} m."
        if np.isfinite(vent_base["lo"]) and np.isfinite(vent_base["hi"])
        else f"ETA actual: {fmt(last_row['eta_meses_ma4'], 1)} m."
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        f"Bolsa pendiente ({lab(LAST)})",
        fmt(P0),
        f"{fmt(last_row['pendientes_por_organo'])} / órgano" if np.isfinite(last_row["pendientes_por_organo"]) else None,
        delta_color="off",
    )
    k2.metric(
        "Ventana estimada de resolución",
        f"{fmt(vent_base['med'], 1)} meses",
        rango_vent,
        delta_color="off",
        help="Tiempo estimado para absorber la bolsa actual al ritmo futuro previsto (incorporando la estacionalidad de agosto).",
    )
    k3.metric(
        f"Entradas previstas ({lab(LAST + h)})",
        fmt(fi.at[h, "y_pred"]),
        f"{100 * sg['r_dem']:+.1f} % acum. vs año ant.",
        delta_color="inverse",
    )
    k4.metric(
        f"Bolsa prevista ({lab(LAST + h)})",
        fmt(pe.at[h, "P_pred"]),
        f"{delta_bolsa:+,.0f} asuntos".replace(",", "."),
        delta_color="inverse",
    )

    # Semáforo operativo limpio
    ic_d = {"Aumento": "🔺", "Descenso": "🔻", "Estable": "▪️", "Sin datos": "❔"}.get(sg["dem"], "▪️")
    ic_p = {"Aumento de presión": "🔴", "Margen para recuperación": "🟢", "Estabilidad": "🟡"}.get(sg["pres"], "❔")
    b1, b2 = st.columns(2)
    b1.info(f"{ic_d} **Demanda esperada:** {sg['dem']}  \n{R.lectura_conjunta(sg['dem'], sg['pres'])}")
    b2.info(
        f"{ic_p} **Presión sobre la bolsa:** {sg['pres']}  \n"
        f"Una causa estándar ingresada hoy tardará previsiblemente **{fmt(vent_base['med'], 1)} meses** en resolverse."
    )

    # Gráfico principal: Evolución del atasco / bolsa pendiente
    fig_stock = go.Figure()
    add_line(fig_stock, hist["q"], hist["pend_fin"], "Bolsa histórica (CGPJ)", C_HIST)
    add_band(fig_stock, [LAST] + fut_q, [P0] + list(pe["P_lo"]), [P0] + list(pe["P_hi"]), "Rango probable (80 %)")
    add_line(fig_stock, [LAST] + fut_q, [P0] + list(pe["P_pred"]), "Bolsa prevista", C_PRED, "dash")
    st.plotly_chart(layout(fig_stock, "Evolución de la bolsa de asuntos pendientes", "asuntos", h_px=320), width="stretch")

    # Flujos lado a lado para evitar scroll vertical excesivo
    g1, g2 = st.columns(2)
    for col_g, var, titulo, frame in [
        (g1, "ingresados", "Entradas trimestrales", fi),
        (g2, "resueltos", "Resoluciones trimestrales", fr),
    ]:
        fig_f = go.Figure()
        add_line(fig_f, hist["q"], hist[var], "Histórico", C_HIST)
        add_band(fig_f, [LAST] + fut_q, [hist[var].iloc[-1]] + list(frame["y_lo"]), [hist[var].iloc[-1]] + list(frame["y_hi"]))
        add_line(fig_f, [LAST] + fut_q, [hist[var].iloc[-1]] + list(frame["y_pred"]), "Previsión", C_PRED, "dash")
        add_line(fig_f, fut_q, frame["sn"], "Año anterior", C_SN, "dot", "markers")
        col_g.plotly_chart(layout(fig_f, titulo, h_px=275), width="stretch")


# ── PESTAÑA 2: SIMULADOR DE REFUERZOS ─────────────────────────────────────────
with tabs[1]:
    st.markdown(
        f"Evalúa el impacto de aplicar medidas de refuerzo (jueces de apoyo, planes de choque o prolongaciones de jornada) "
        f"sobre los **{fmt(P0)} asuntos** pendientes actuales."
    )

    s_c1, s_c2, s_c3 = st.columns([1.2, 1.4, 1.4])
    def_ini = (H_FUTUROS[0] - 1) if H_FUTUROS else 0
    ini = s_c1.selectbox(
        "Trimestre de activación",
        list(range(4)),
        index=def_ini,
        key="ini",
        format_func=lambda i: f"{lab(fut_q[i])} ({ESTADO_CORTO[HZ[f'h{i + 1}']['estado']]})",
    )
    d_cap = s_c2.slider("Refuerzo de capacidad resolutiva (%)", -20, 50, 15, 5)
    d_in = s_c3.slider("Variación esperada de entradas (%)", -30, 40, 0, 5)

    base_in, base_out = fi["y_pred"].to_numpy(), fr["y_pred"].to_numpy()
    escs = [
        Escenario("Escenario base (sin medidas)"),
        Escenario(f"Solo refuerzo ({d_cap:+d} %)", 0, d_cap, ini),
        Escenario("Refuerzo + variación entradas", d_in, d_cap, ini),
    ]
    res = [aplicar_escenario(P0, base_in, base_out, e) for e in escs]
    tr_alt = T.simulate(P0, base_in, base_out, vecs, area, d_in, d_cap, ini)

    # Ventana de resolución resultante al cierre del horizonte simulado (incorporando tanto entradas como capacidad)
    out_regimen_sim = np.maximum(1.0, base_out * (1.0 + d_cap / 100.0))
    vent_fin_base = ventana_resolucion_prob(res[0].pendientes_final, base_out, vecs, area)
    vent_fin_sim = ventana_resolucion_prob(res[-1].pendientes_final, out_regimen_sim, vecs, area)
    dif_meses = (
        vent_fin_sim["med"] - vent_fin_base["med"]
        if np.isfinite(vent_fin_sim["med"]) and np.isfinite(vent_fin_base["med"])
        else np.nan
    )
    dif_stock = res[-1].pendientes_final - res[0].pendientes_final

    est = capacidad_para_objetivo(P0, base_in, base_out, P0, ini)

    m1, m2, m3 = st.columns(3)
    m1.metric(
        f"Bolsa al cierre de {lab(fut_q[-1])}",
        fmt(res[-1].pendientes_final),
        f"{dif_stock:+,.0f} vs sin medidas".replace(",", "."),
        delta_color="inverse",
    )
    m2.metric(
        "Nueva ventana de resolución",
        f"{fmt(vent_fin_sim['med'], 1)} meses",
        f"{dif_meses:+.1f} meses vs sin medidas" if np.isfinite(dif_meses) else None,
        delta_color="inverse",
        help=(
            f"Tiempo estimado para absorber la bolsa proyectada al cierre de {lab(fut_q[-1])} "
            f"con entradas {d_in:+d} % y capacidad {d_cap:+d} % desde {lab(fut_q[ini])}."
        ),
    )
    m3.metric(
        "Refuerzo mínimo para estabilizar bolsa",
        f"{est:+.1f} %" if np.isfinite(est) else "no disponible",
        f"Desde {lab(fut_q[ini])}",
        delta_color="off",
    )

    fig_sim = go.Figure()
    b0, b1 = T.bands(traj["stock"]), T.bands(tr_alt["stock"])
    add_band(fig_sim, [LAST] + fut_q, [P0] + list(b0[0]), [P0] + list(b0[2]), "Rango 80 % base")
    add_band(fig_sim, [LAST] + fut_q, [P0] + list(b1[0]), [P0] + list(b1[2]), "Rango 80 % con medidas")
    for r, col in zip(res, [C_SN, C_ALT, C_PRED]):
        add_line(fig_sim, [LAST] + fut_q, [P0] + list(r.tabla["pend_fin"]), r.nombre, col)
    st.plotly_chart(layout(fig_sim, "Impacto proyectado sobre la bolsa pendiente", "asuntos", h_px=340), width="stretch")

    c_obj1, c_obj2 = st.columns([1.2, 2.8])
    red_obj = c_obj1.slider("Objetivo de reducción de bolsa (%)", 5, 40, 10, 5)
    cap_obj = capacidad_para_objetivo(P0, base_in, base_out, P0 * (1 - red_obj / 100), ini)
    c_obj2.info(
        f"Para reducir la bolsa actual un **{red_obj} %** (hasta {fmt(P0 * (1 - red_obj / 100))} asuntos) al cierre de **{lab(fut_q[-1])}**, "
        f"se requeriría un incremento de capacidad resolutiva del **{cap_obj:+.1f} %** a partir de {lab(fut_q[ini])}."
        if np.isfinite(cap_obj)
        else "No es alcanzable reducir ese porcentaje dentro del horizonte de 4 trimestres."
    )


# ── PESTAÑA 3: JURISDICCIONES E HISTÓRICO ────────────────────────────────────
with tabs[2]:
    st.subheader(f"Comparativa entre jurisdicciones en {NOMBRE}")
    st.caption(f"Permite identificar qué orden jurisdiccional concentra mayor atasco en la provincia · Horizonte: {hlabel(h)}")

    filas_jur = []
    for cod_a, nom_a in D.AREAS.items():
        if fc[(fc.provincia == prov) & (fc.area == cod_a)].empty:
            continue
        fc_cmp = fila_comparativa(prov, cod_a, h)
        filas_jur.append({
            "cod_area": cod_a,
            "Jurisdicción": nom_a,
            "Órganos": fc_cmp["Órganos"],
            "Bolsa actual": fc_cmp["Bolsa actual"],
            "Pendientes / órgano": fc_cmp["Pendientes / órgano"],
            "Ventana resolución (meses)": fc_cmp["Ventana resolución (meses)"],
            "Variación bolsa %": fc_cmp["Variación bolsa %"],
            "Diagnóstico": fc_cmp["Diagnóstico"],
        })
    df_jur = pd.DataFrame(filas_jur)
    st.dataframe(df_jur.drop(columns=["cod_area"]), hide_index=True, width="stretch")

    if len(df_jur) > 1:
        cj1, cj2 = st.columns([2.4, 1])
        otra_area = cj1.selectbox(
            "Cambiar jurisdicción activa en esta provincia",
            df_jur["cod_area"].tolist(),
            index=df_jur["cod_area"].tolist().index(area) if area in df_jur["cod_area"].tolist() else 0,
            format_func=D.AREAS.get,
            key="sel_otra_area",
        )
        cj2.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if cj2.button("Analizar jurisdicción →", width="stretch"):
            ir_a_area(otra_area)

    st.divider()
    st.subheader(f"Histórico trimestral · {NOMBRE} ({D.AREAS[area]})")
    cols_op = ["periodo", "organos", "ingresados", "resueltos", "pend_fin", "pendientes_por_organo", "tasa_resolucion", "eta_meses_ma4"]
    df_hist_op = serie[serie.q <= LAST][cols_op].iloc[::-1].rename(columns={
        "periodo": "Trimestre",
        "organos": "Órganos",
        "ingresados": "Ingresados",
        "resueltos": "Resueltos",
        "pend_fin": "Bolsa cierre",
        "pendientes_por_organo": "Pend. / órgano",
        "tasa_resolucion": "Tasa resolución",
        "eta_meses_ma4": "ETA suavizado (m.)",
    }).round(2)
    st.dataframe(df_hist_op, hide_index=True, width="stretch", height=340)
    st.download_button(
        "⬇️ Descargar histórico en CSV",
        data=df_hist_op.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"jurisflow_{prov}_{area}.csv",
        mime="text/csv",
    )


# ── PESTAÑA 4 (OPCIONAL): AUDITORÍA ML Y DATOS CRUDOS ─────────────────────────
if modo_auditoria:
    with tabs[3]:
        st.subheader("Descomposición de previsión y validación estadística")
        st.caption(f"Ejecución `{meta['run_id']}` · Validación: {meta['validacion']} · Diagnóstico: {meta['diagnostico']}")

        c1, c2 = st.columns(2)
        var_aud = c1.radio("Variable", ["ingresados", "resueltos"], horizontal=True, key="var_aud")
        h_aud = c2.radio("Horizonte", [1, 2, 3, 4], format_func=hlabel, horizontal=True, key="h_aud")
        ex = X["explicacion_prevision"]
        e = ex[(ex.provincia == prov) & (ex.area == area) & (ex["var"] == var_aud) & (ex.h == h_aud)].iloc[0]

        st.markdown(f"**Modelo seleccionado en validación:** `{e['modelo']}`")
        comp = pd.DataFrame([
            {"Modelo / Referencia": "Mismo trimestre año anterior (Seasonal Naive)", "Previsión": e["sn"]},
            {"Modelo / Referencia": "Ridge (referencia corregida)", "Previsión": e["ridge_pred"]},
            {"Modelo / Referencia": f"SARIMA {e['sarima_order']}×{e['sarima_seasonal']} (AIC {fmt(e['sarima_aic'], 1)})", "Previsión": e["sarima_pred"]},
            {"Modelo / Referencia": "ETS (Holt-Winters amortiguado)", "Previsión": e.get("ets_pred", np.nan)},
            {"Modelo / Referencia": "CatBoost (judicial + macro)", "Previsión": e.get("catboost_pred", np.nan)},
            {"Modelo / Referencia": "Ensamblado ponderado", "Previsión": e.get("ensamblado_pred", np.nan)},
            {"Modelo / Referencia": f"Previsión final ({e['modelo']})", "Previsión": e["final"]},
        ])
        st.dataframe(comp.assign(Previsión=comp["Previsión"].round(0)), hide_index=True, width="stretch")

        cc = {k[2:]: e[k] for k in ex.columns if k.startswith("c_") and np.isfinite(e[k])}
        top = sorted(cc.items(), key=lambda kv: abs(kv[1]), reverse=True)[:8]
        fig_cc = go.Figure(go.Bar(
            x=[v for _, v in top][::-1],
            y=[k for k, _ in top][::-1],
            orientation="h",
            marker_color=[C_ALT if v > 0 else C_PRED for _, v in top][::-1],
        ))
        st.plotly_chart(layout(fig_cc, "Contribuciones Ridge a la corrección logarítmica", h_px=280), width="stretch")

        st.markdown("**Métricas globales WAPE % por modelo**")
        st.dataframe(X["metricas_global"].pivot_table(index="modelo", columns=["split", "var", "h"], values="WAPE_%").round(1), width="stretch")
        st.markdown("**Ablación EPA (mejora en puntos de WAPE)**")
        ab = X["ablacion_epa_reforma"]
        st.dataframe(ab.groupby(["split", "alternativa", "area"])["mejora_pp"].mean().unstack().round(2), width="stretch")