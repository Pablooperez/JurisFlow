"""Modelos de previsión de ingresados y resueltos a +1…+4 trimestres desde el último dato.

Diseño (guía de corrección, puntos 07, 08, 11, 16 y 18):
- Objetivos directos por horizonte h ∈ {1, 2, 3, 4}; solo información disponible en la
  fecha de emisión simulada de cada origen (`emision` = fecha del informe del origen).
- Candidatos: Persistencia, Seasonal Naive, Ridge y HGB (con y sin EPA), SARIMA y la
  media Ridge + SARIMA. Ridge y HGB predicen una corrección logarítmica sobre la
  Seasonal Naive: ŷ = (SN + 1) · exp(corrección) − 1.
- Selección POR OBJETIVO (variable × horizonte) con la validación 2023–2024 y un
  criterio fijado de antemano: menor WAPE; empate (< 0,1 pp) → menor MAE medio por serie.
- El test 2025–2026 ya se inspeccionó en la versión 1: se informa como diagnóstico,
  no como prueba ciega.
"""
from __future__ import annotations

import time
import warnings
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

TARGETS = ["ingresados", "resueltos"]
HORIZONS = [1, 2, 3, 4]
TRAIN_END = pd.Period("2022Q4", "Q")
VAL_END = pd.Period("2024Q4", "Q")
EPS = 1.0
REFORMA_PUBLICADA = pd.Timestamp("2025-01-03")  # LO 1/2025, BOE 3-ene-2025
REFORMA_VIGOR = pd.Period("2025Q2", "Q")  # requisito de MASC desde el 3-abr-2025
COVID_Q = pd.Period("2020Q2", "Q")
KEY = ["provincia", "area", "origen", "objetivo_q", "h", "var"]


def _log(x):
    if isinstance(x, pd.Series):
        return np.log(x.astype(float) + EPS)
    return np.log(np.asarray(x, dtype=float) + EPS)


def _unlog(x):
    return np.exp(x) - EPS


# ── Variables ─────────────────────────────────────────────────────────────────
def make_supervised(panel: pd.DataFrame, var: str, h: int) -> pd.DataFrame:
    """Una fila por (serie, origen t): variables conocidas en t y objetivo y_{t+h}."""
    out = []
    for (p, a), s in panel.groupby(["provincia", "area"], sort=False):
        s = s.sort_values("q").reset_index(drop=True)
        y = s[var]
        other = s["resueltos" if var == "ingresados" else "ingresados"]
        lag = lambda x, k: x.shift(k)  # noqa: E731
        paro = s["tasa_paro"]
        f = pd.DataFrame(
            {
                "provincia": p, "area": a, "origen": s["q"], "objetivo_q": s["q"] + h,
                "y_t": y, "y_true": y.shift(-h),
                "sn": y.shift(4 - h),  # mismo trimestre del año anterior al objetivo
                "persist": y,
                "pend_fin_t": s["pend_fin"],
                "emision": s["disponible_desde"],  # cuándo se conoció el dato del origen
                "disp_obj": s["disponible_desde"].shift(-h),  # cuándo se conoció la etiqueta
            }
        )
        f["yoy_0"] = _log(y) - _log(lag(y, 4))
        f["yoy_1"] = _log(lag(y, 1)) - _log(lag(y, 5))
        f["yoy_mean4"] = (_log(y) - _log(lag(y, 4))).rolling(4, min_periods=2).mean()
        f["lvl_vs_ma4"] = _log(y) - _log(y.rolling(4, min_periods=3).mean())
        f["other_yoy_0"] = _log(other) - _log(lag(other, 4))
        f["backlog_ratio"] = _log(s["pend_fin"]) - _log(s["resueltos"].rolling(4, min_periods=3).mean())
        f["organos_yoy"] = _log(s["organos"]) - _log(lag(s["organos"], 4))
        f["paro_t"] = paro
        f["paro_yoy"] = paro - lag(paro, 4)
        f["paro_d1"] = paro - lag(paro, 1)
        f["paro_d2"] = paro - lag(paro, 2)
        f["empleo_yoy"] = s["tasa_empleo"] - lag(s["tasa_empleo"], 4)
        out.append(f)
    df = pd.concat(out, ignore_index=True)
    tq = df["objetivo_q"].dt.quarter
    for k in (1, 2, 3, 4):
        df[f"q{k}"] = (tq == k).astype(float)
    for a in sorted(panel["area"].unique()):
        df[f"area_{a}"] = (df["area"] == a).astype(float)
    for p in sorted(panel["provincia"].unique()):
        df[f"prov_{p}"] = (df["provincia"] == p).astype(float)
    df["covid_obj"] = (df["objetivo_q"] == COVID_Q).astype(float)
    df["covid_sn"] = ((df["objetivo_q"] - 4) == COVID_Q).astype(float)
    # Intervención de la reforma: solo si ya era conocida en la fecha de emisión.
    conocida = df["emision"].fillna(pd.Timestamp.max) >= REFORMA_PUBLICADA
    df["reforma_obj"] = ((df["objetivo_q"] >= REFORMA_VIGOR) & conocida).astype(float)
    df["h"] = h
    df["var"] = var
    return df


JUDICIAL = ["yoy_0", "yoy_1", "yoy_mean4", "lvl_vs_ma4", "other_yoy_0", "backlog_ratio", "organos_yoy"]
ECONOMIC = ["paro_t", "paro_yoy", "empleo_yoy"]
ECONOMIC_LAGS = ["paro_d1", "paro_d2", "paro_yoy"]
CALENDAR = ["q1", "q2", "q3", "q4", "covid_obj", "covid_sn"]


def feature_cols(df: pd.DataFrame, bloques: tuple[str, ...] = ()) -> list[str]:
    cols = JUDICIAL + CALENDAR + [c for c in df.columns if c.startswith(("area_", "prov_"))]
    if "epa" in bloques:
        cols += ECONOMIC
    if "epa_retardos" in bloques:
        cols += ECONOMIC_LAGS
    if "reforma" in bloques:
        cols += ["reforma_obj"]
    return cols


# ── Especificaciones ──────────────────────────────────────────────────────────
@dataclass
class ModelSpec:
    nombre: str
    kind: str  # "persist" | "sn" | "ridge" | "hgb" | "sarima" | "media"
    bloques: tuple[str, ...] = ()
    params: dict = field(default_factory=dict)


SPECS = [
    ModelSpec("Persistencia", "persist"),
    ModelSpec("Seasonal Naive", "sn"),
    ModelSpec("Ridge (judicial)", "ridge", params={"alpha": 3.0}),
    ModelSpec("Ridge (judicial + EPA)", "ridge", ("epa",), {"alpha": 3.0}),
    ModelSpec("HGB (judicial)", "hgb", params={"max_depth": 3, "learning_rate": 0.05, "max_iter": 200}),
    ModelSpec("HGB (judicial + EPA)", "hgb", ("epa",), {"max_depth": 3, "learning_rate": 0.05, "max_iter": 200}),
    ModelSpec("SARIMA", "sarima"),
    ModelSpec("Media Ridge + SARIMA", "media"),
]
# Experimentos de ablación (no compiten en la selección principal).
ABLATION = [
    ModelSpec("Ridge (judicial + EPA retardos 1,2,4)", "ridge", ("epa_retardos",), {"alpha": 3.0}),
    ModelSpec("Ridge (judicial + reforma)", "ridge", ("reforma",), {"alpha": 3.0}),
    ModelSpec("HGB (judicial + EPA retardos 1,2,4)", "hgb", ("epa_retardos",), {"max_depth": 3, "learning_rate": 0.05, "max_iter": 200}),
]
SPEC = {s.nombre: s for s in SPECS + ABLATION}
CANDIDATOS = [s.nombre for s in SPECS]


def _make_model(spec: ModelSpec):
    if spec.kind == "ridge":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=spec.params["alpha"]))
    if spec.kind == "hgb":
        return HistGradientBoostingRegressor(min_samples_leaf=15, l2_regularization=1.0, random_state=0, **spec.params)
    raise ValueError(spec.kind)


def _train_rows(sup: pd.DataFrame, t: pd.Period) -> pd.DataFrame:
    """Filas de entrenamiento disponibles en el origen t (etiqueta ya publicada en su emisión)."""
    tr = sup[(sup["objetivo_q"] <= t) & sup["y_true"].notna() & sup["sn"].notna()]
    em = sup.loc[sup["origen"] == t, "emision"].max()
    if pd.notna(em):
        tr = tr[tr["disp_obj"].isna() | (tr["disp_obj"] <= em)]
    return tr


def fit_ml(train: pd.DataFrame, spec: ModelSpec):
    cols = feature_cols(train, spec.bloques)
    m = _make_model(spec).fit(train[cols], _log(train["y_true"]) - _log(train["sn"]))
    return m, cols


def predict_ml(model, cols, test: pd.DataFrame) -> np.ndarray:
    return _unlog(_log(test["sn"]) + model.predict(test[cols]))


def ridge_contributions(model, cols, test: pd.DataFrame) -> pd.DataFrame:
    """Contribución de cada variable a la corrección logarítmica (coef × valor estandarizado tras imputar)."""
    imp, sc, rg = model.named_steps["simpleimputer"], model.named_steps["standardscaler"], model.named_steps["ridge"]
    z = sc.transform(imp.transform(test[cols]))
    contrib = pd.DataFrame(z * rg.coef_, columns=cols, index=test.index)
    contrib["_intercepto"] = rg.intercept_
    return contrib


# ── SARIMA ────────────────────────────────────────────────────────────────────
SARIMA_ORDERS = [
    ((1, 0, 0), (0, 1, 1, 4)),
    ((0, 0, 1), (0, 1, 1, 4)),
    ((1, 0, 1), (0, 1, 1, 4)),
    ((1, 0, 0), (0, 1, 0, 4)),
]


@dataclass
class SarimaResult:
    forecast: np.ndarray
    order: tuple | None
    seasonal_order: tuple | None
    aic: float
    converged: bool
    fallback: bool
    avisos: list[str]


def sarima_forecast(y: pd.Series, steps: int = 4) -> SarimaResult:
    """SARIMA en log con diferencia estacional anual e intervención COVID; órdenes por AIC.

    Solo se aceptan ajustes que convergen con AIC y previsión finitos. Si ninguno vale,
    se recurre explícitamente a la Seasonal Naive y se marca `fallback=True`.
    """
    from statsmodels.tools.sm_exceptions import ConvergenceWarning
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    yl = np.log(y.astype(float) + EPS)
    exog = (y.index == COVID_Q).astype(float).reshape(-1, 1)
    fut = np.zeros((steps, 1))
    best, best_aic, best_spec, avisos = None, np.inf, (None, None), []
    for order, seas in SARIMA_ORDERS:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            try:
                res = SARIMAX(yl.to_numpy(), exog=exog, order=order, seasonal_order=seas, trend="n").fit(disp=False)
            except Exception as e:  # noqa: BLE001
                avisos.append(f"{order}{seas}: error {type(e).__name__}")
                continue
        conv = bool(res.mle_retvals.get("converged", False)) if res.mle_retvals else False
        n_conv = sum(issubclass(w.category, ConvergenceWarning) for w in caught)
        if n_conv:
            avisos.append(f"{order}{seas}: {n_conv} avisos de convergencia")
        if not conv or not np.isfinite(res.aic):
            continue
        fc = res.forecast(steps, exog=fut)
        if not np.all(np.isfinite(fc)):
            continue
        if res.aic < best_aic:
            best, best_aic, best_spec = fc, res.aic, (order, seas)
    if best is None:
        vals = y.to_numpy(float)
        sn = np.array([vals[-4 + (k % 4)] if len(vals) >= 4 else np.nan for k in range(steps)])
        return SarimaResult(sn, None, None, np.nan, False, True, avisos + ["sin ajuste válido: Seasonal Naive"])
    return SarimaResult(_unlog(best), best_spec[0], best_spec[1], float(best_aic), True, False, avisos)


# ── Backtest ──────────────────────────────────────────────────────────────────
def split_label(q: pd.Period) -> str:
    if q <= TRAIN_END:
        return "train"
    if q <= VAL_END:
        return "validacion"
    return "diagnostico"


def _sarima_table(panel: pd.DataFrame, origins: list[pd.Period], log: list) -> pd.DataFrame:
    rows = []
    for (p, a), s in panel.groupby(["provincia", "area"], sort=False):
        s = s.set_index("q").sort_index()
        for var in TARGETS:
            for t in origins:
                hist = s.loc[:t, var]
                if hist.notna().sum() < 16 or pd.isna(hist.iloc[-1]):
                    continue
                t0 = time.perf_counter()
                r = sarima_forecast(hist, max(HORIZONS))
                log.append({"provincia": p, "area": a, "var": var, "origen": str(t), "order": str(r.order),
                            "seasonal_order": str(r.seasonal_order), "aic": r.aic, "converged": r.converged,
                            "fallback": r.fallback, "avisos": " | ".join(r.avisos), "segundos": time.perf_counter() - t0})
                for h in HORIZONS:
                    rows.append({"provincia": p, "area": a, "origen": t, "h": h, "var": var, "sarima": float(r.forecast[h - 1])})
    return pd.DataFrame(rows)


def rolling_backtest(panel: pd.DataFrame, specs=None, with_sarima: bool = True, sarima_log: list | None = None) -> pd.DataFrame:
    """Para cada origen t: entrena con lo disponible en su emisión y predice t+h, h = 1…4."""
    specs = specs or [SPEC[n] for n in CANDIDATOS]
    last = panel.loc[panel["publicado"], "q"].max()
    origins = list(pd.period_range(TRAIN_END - max(HORIZONS) + 1, last - 1, freq="Q"))
    sar = _sarima_table(panel, origins, sarima_log if sarima_log is not None else []) if with_sarima else None
    preds = []
    for var in TARGETS:
        for h in HORIZONS:
            sup = make_supervised(panel, var, h)
            if sar is not None:
                sup = sup.merge(sar[(sar["var"] == var) & (sar["h"] == h)].drop(columns=["var", "h"]),
                                on=["provincia", "area", "origen"], how="left", validate="one_to_one")
            for t in origins:
                if t + h > last:
                    continue
                test = sup[(sup["origen"] == t) & sup["y_true"].notna() & sup["sn"].notna()]
                if test.empty:
                    continue
                train = _train_rows(sup, t)
                cache = {}
                for spec in specs:
                    t0 = time.perf_counter()
                    yhat = _predict_spec(spec, train, test, cache)
                    if yhat is None:
                        continue
                    preds.append(test[["provincia", "area", "origen", "objetivo_q", "h", "var", "y_true", "sn"]].assign(
                        modelo=spec.nombre, y_pred=np.maximum(np.asarray(yhat, float), 0), segundos=time.perf_counter() - t0))
    out = pd.concat(preds, ignore_index=True)
    out["split"] = out["objetivo_q"].map(split_label)
    out = out[out["split"] != "train"].reset_index(drop=True)
    if out.duplicated(KEY + ["modelo"]).any():
        raise RuntimeError("Predicciones duplicadas en el backtest")
    return out


def _predict_spec(spec: ModelSpec, train, test, cache):
    if spec.kind == "persist":
        return test["persist"].to_numpy(float)
    if spec.kind == "sn":
        return test["sn"].to_numpy(float)
    if spec.kind == "sarima":
        return test["sarima"].to_numpy(float) if "sarima" in test else None
    if spec.kind == "media":
        if "sarima" not in test:
            return None
        r = cache.get("Ridge (judicial)")
        if r is None:
            r = _predict_spec(SPEC["Ridge (judicial)"], train, test, cache)
        return (r + test["sarima"].to_numpy(float)) / 2
    m, cols = fit_ml(train, spec)
    y = np.asarray(predict_ml(m, cols, test), float)
    cache[spec.nombre] = y
    return y


def metrics(preds: pd.DataFrame, by=("var", "h", "modelo")) -> pd.DataFrame:
    def agg(g):
        e = g["y_pred"] - g["y_true"]
        den = g["y_true"].abs().sum()
        claves = [c for c in ("provincia", "area") if c in g.columns]
        mae_serie = g.assign(ae=e.abs()).groupby(claves)["ae"].mean().mean() if claves else e.abs().mean()
        return pd.Series({
            "n": len(g), "MAE": e.abs().mean(), "RMSE": np.sqrt((e ** 2).mean()),
            "WAPE_%": 100 * e.abs().sum() / den if den > 0 else np.nan,
            "sesgo_%": 100 * e.sum() / den if den > 0 else np.nan,
            "MAE_medio_serie": mae_serie,
        })

    return preds.groupby(list(by)).apply(agg, include_groups=False).reset_index()


def select_per_target(preds: pd.DataFrame, candidatos=CANDIDATOS) -> pd.DataFrame:
    """Criterio fijado de antemano: menor WAPE en validación; empate (< 0,1 pp) → menor MAE medio por serie."""
    val = preds[(preds["split"] == "validacion") & preds["modelo"].isin(candidatos)]
    # Comparación justa: solo claves en las que todos los candidatos tienen predicción.
    n_mod = val.groupby(KEY)["modelo"].transform("nunique")
    val = val[n_mod == val["modelo"].nunique()]
    m = metrics(val)
    rows = []
    for (var, h), g in m.groupby(["var", "h"]):
        g = g.sort_values("WAPE_%")
        best = g.iloc[0]
        empatados = g[g["WAPE_%"] - best["WAPE_%"] < 0.1]
        elegido = empatados.sort_values("MAE_medio_serie").iloc[0]
        rows.append({"var": var, "h": h, "modelo": elegido["modelo"], "WAPE_val_%": elegido["WAPE_%"],
                     "n_val": int(elegido["n"]), "segundo": g.iloc[1]["modelo"], "WAPE_segundo_%": g.iloc[1]["WAPE_%"]})
    return pd.DataFrame(rows)


# ── Previsión desde el último dato ────────────────────────────────────────────
def forecast(panel: pd.DataFrame, seleccion: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, list]:
    """Previsiones de todos los candidatos para t+1…t+4 y explicación de cada componente."""
    last = panel.loc[panel["publicado"], "q"].max()
    sar_log: list = []
    sar = _sarima_table(panel, [last], sar_log)
    rows, expl = [], []
    for var in TARGETS:
        for h in HORIZONS:
            sup = make_supervised(panel, var, h).merge(
                sar[(sar["var"] == var) & (sar["h"] == h)].drop(columns=["var", "h"]),
                on=["provincia", "area", "origen"], how="left", validate="one_to_one")
            test = sup[sup["origen"] == last].copy()
            train = _train_rows(sup, last)
            cache, cand = {}, {}
            for n in CANDIDATOS:
                cand[n] = np.maximum(np.asarray(_predict_spec(SPEC[n], train, test, cache), float), 0)
            elegido = seleccion.loc[(seleccion["var"] == var) & (seleccion["h"] == h), "modelo"].iloc[0]
            m, cols = fit_ml(train, SPEC["Ridge (judicial)"])
            contrib = ridge_contributions(m, cols, test)
            for i, (idx, r) in enumerate(test.iterrows()):
                base = {"provincia": r.provincia, "area": r.area, "origen": r.origen, "objetivo_q": r.objetivo_q, "h": h, "var": var}
                rows.append({**base, "sn": r.sn, "persist": r.persist, "modelo": elegido, "y_pred": cand[elegido][i],
                             **{f"pred_{n}": cand[n][i] for n in CANDIDATOS}})
                c = contrib.loc[idx].drop("_intercepto")
                top = c.abs().sort_values(ascending=False).head(5).index
                slog = next((s for s in sar_log if s["provincia"] == r.provincia and s["area"] == r.area and s["var"] == var), {})
                expl.append({**base, "modelo": elegido, "sn": r.sn,
                             "ridge_intercepto": contrib.loc[idx, "_intercepto"], "ridge_correccion": c.sum() + contrib.loc[idx, "_intercepto"],
                             "ridge_pred": cand["Ridge (judicial)"][i], "sarima_pred": cand["SARIMA"][i],
                             "sarima_order": slog.get("order"), "sarima_seasonal": slog.get("seasonal_order"),
                             "sarima_aic": slog.get("aic"), "sarima_converged": slog.get("converged"), "sarima_fallback": slog.get("fallback"),
                             "media_pred": cand["Media Ridge + SARIMA"][i], "final": cand[elegido][i],
                             "top_contribuciones": "; ".join(f"{k}={c[k]:+.3f}" for k in top),
                             **{f"c_{k}": c[k] for k in c.index}})
    return pd.DataFrame(rows), pd.DataFrame(expl), sar_log


# ── Intervalos ────────────────────────────────────────────────────────────────
def residual_table(preds: pd.DataFrame, seleccion: pd.DataFrame) -> pd.DataFrame:
    """Errores relativos log(y/ŷ) del modelo elegido para cada (var, h)."""
    sel = preds.merge(seleccion[["var", "h", "modelo"]], on=["var", "h", "modelo"])
    return sel.assign(lr=_log(sel["y_true"]) - _log(sel["y_pred"]))


def quantile_table(res: pd.DataFrame, split="validacion", q=(0.1, 0.9), k_shrink=20) -> pd.DataFrame:
    """Cuantiles por var × h × área, contraídos hacia el global de (var, h) cuando hay pocas muestras."""
    d = res[res["split"] == split]
    glob = d.groupby(["var", "h"])["lr"].quantile(list(q)).unstack()
    rows = []
    for (var, h, a), g in d.groupby(["var", "h", "area"]):
        n = len(g)
        lo_a, hi_a = g["lr"].quantile(q[0]), g["lr"].quantile(q[1])
        lo_g, hi_g = glob.loc[(var, h), q[0]], glob.loc[(var, h), q[1]]
        w = n / (n + k_shrink)
        rows.append({"var": var, "h": h, "area": a, "n": n, "lo": w * lo_a + (1 - w) * lo_g, "hi": w * hi_a + (1 - w) * hi_g})
    t = pd.DataFrame(rows)
    t["lo"] = np.minimum(t["lo"], 0)  # el intervalo siempre contiene la previsión central
    t["hi"] = np.maximum(t["hi"], 0)
    return t
