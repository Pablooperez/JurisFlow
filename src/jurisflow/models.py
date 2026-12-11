"""Modelos de previsión de ingresados y resueltos a +1…+4 trimestres desde el último dato.

Diseño (guía de corrección, puntos 07, 08, 11, 16 y 18 + mejoras v5.0):
- Objetivos directos por horizonte h ∈ {1, 2, 3, 4}; solo información disponible en la
  fecha de emisión simulada de cada origen (`emision` = fecha del informe del origen).
- Ancla reciente desestacionalizada (`anchor_rec`) causal (sin fuga futura) para adaptarse
  en 1 trimestre a cambios de régimen como la LO 1/2025.
- Indicadores adelantados provinciales del INE (hipotecas, compraventas, efectos impagados)
  incorporados automáticamente cuando están disponibles en la fecha de emisión.
- Caché en disco de SARIMA/ETS indexada por hash de entrada (evita recalcular los 10.400
  ajustes cuando los datos base no han cambiado).
- Candidatos: Persistencia, Seasonal Naive, Ridge, HGB (pérdida MAE + Duan), CatBoost
  (pérdida MAE + Duan), Jerárquico Top-Down (Nacional -> Provincia), Intervención de nivel,
  SARIMA, ETS, Media Ridge + SARIMA y Ensamblado ponderado con decaimiento exponencial.
- Selección POR OBJETIVO (variable × horizonte) con la validación 2023–2024 y un
  criterio fijado de antemano: ensamblado por defecto salvo mejora con prob. bootstrap ≥ 0,90.
"""
from __future__ import annotations

import hashlib
import os
import pickle
import time
import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

TARGETS = ["ingresados", "resueltos"]
N_JOBS = int(os.environ.get("JURISFLOW_JOBS", "-1"))
N_JOBS_ML = max(1, os.cpu_count() or 1)
RAPIDO = os.environ.get("JURISFLOW_RAPIDO", "0") == "1"
CACHE_SARIMA = os.environ.get("JURISFLOW_CACHE_SARIMA", "1") == "1"
MODELS_DIR = Path(__file__).resolve().parents[2] / "models"
HORIZONS = [1, 2, 3, 4]
TRAIN_END = pd.Period("2022Q4", "Q")
VAL_END = pd.Period("2024Q4", "Q")
INTERNA_START = pd.Period("2021Q1", "Q")
EPS = 1.0
REFORMA_PUBLICADA = pd.Timestamp("2025-01-03")
REFORMA_VIGOR = pd.Period("2025Q2", "Q")
COVID_Q = pd.Period("2020Q2", "Q")
KEY = ["provincia", "area", "origen", "objetivo_q", "h", "var"]

SHRINKAGE_H = {1: 1.0, 2: 0.90, 3: 0.72, 4: 0.58}
DECAY_LAMBDA = 0.88


def _log(x):
    if isinstance(x, pd.Series):
        return np.log(x.astype(float) + EPS)
    return np.log(np.asarray(x, dtype=float) + EPS)


def _unlog(x):
    return np.exp(x) - EPS


def _causal_recent_anchor(y: pd.Series, q: pd.Series, h: int) -> pd.Series:
    """Ancla causal basada en nivel reciente desestacionalizado (MA2 ajustada por estacionalidad).

    Calcula los factores estacionales de cada trimestre (T1..T4) usando EXCLUSIVAMENTE datos
    observados hasta t (sin fuga de futuro) y proyecta el nivel reciente hacia t + h.
    """
    vals = y.to_numpy(dtype=float)
    q_cur = q.dt.quarter.to_numpy(dtype=int)
    q_tgt = (q + h).dt.quarter.to_numpy(dtype=int)
    n = len(vals)
    anchor = np.full(n, np.nan)

    for i in range(n):
        if i < 4 or np.isnan(vals[i]):
            continue
        hist_vals = vals[: i + 1]
        hist_q = q_cur[: i + 1]
        start = max(0, i + 1 - 16)
        w_vals = hist_vals[start:]
        w_q = hist_q[start:]
        valid = np.isfinite(w_vals)
        if valid.sum() < 4:
            continue
        mean_all = np.mean(w_vals[valid])
        if mean_all <= 0:
            continue
        seas = {}
        for k in (1, 2, 3, 4):
            mk = valid & (w_q == k)
            seas[k] = np.clip(np.mean(w_vals[mk]) / mean_all, 0.5, 1.8) if mk.any() else 1.0

        deseas_0 = vals[i] / seas[q_cur[i]]
        if i >= 1 and np.isfinite(vals[i - 1]):
            deseas_1 = vals[i - 1] / seas[q_cur[i - 1]]
            lvl_recent = 0.65 * deseas_0 + 0.35 * deseas_1
        else:
            lvl_recent = deseas_0
        anchor[i] = max(0.0, lvl_recent * seas[q_tgt[i]])

    return pd.Series(anchor, index=y.index)


# ── Variables ─────────────────────────────────────────────────────────────────
def make_supervised(panel: pd.DataFrame, var: str, h: int) -> pd.DataFrame:
    """Una fila por (serie, origen t): variables conocidas en t y objetivo y_{t+h}."""
    out = []
    nat_area = panel.groupby(["area", "q"], as_index=False)[var].sum().rename(columns={var: "nat_var_t"})
    panel_ext = panel.merge(nat_area, on=["area", "q"], how="left")

    for (p, a), s in panel_ext.groupby(["provincia", "area"], sort=False):
        s = s.sort_values("q").reset_index(drop=True)
        y = s[var]
        other = s["resueltos" if var == "ingresados" else "ingresados"]
        lag = lambda x, k: x.shift(k)  # noqa: E731
        paro = s["tasa_paro"]
        sn_series = y.shift(4 - h)
        rec_series = _causal_recent_anchor(y, s["q"], h).fillna(sn_series)

        share_t = (y / np.maximum(s["nat_var_t"], 1.0)).clip(0.0, 1.0)
        share_ema4 = share_t.ewm(span=4, min_periods=1).mean()
        nat_anchor = _causal_recent_anchor(s["nat_var_t"], s["q"], h).fillna(s["nat_var_t"].shift(4 - h))

        f = pd.DataFrame(
            {
                "provincia": p,
                "area": a,
                "origen": s["q"],
                "objetivo_q": s["q"] + h,
                "y_t": y,
                "y_true": y.shift(-h),
                "sn": sn_series,
                "anchor_rec": rec_series,
                "nat_anchor": nat_anchor,
                "share_ema4": share_ema4,
                "persist": y,
                "pend_fin_t": s["pend_fin"],
                "emision": s["disponible_desde"],
                "disp_obj": s["disponible_desde"].shift(-h),
            }
        )
        f["yoy_0"] = _log(y) - _log(lag(y, 4))
        f["yoy_1"] = _log(lag(y, 1)) - _log(lag(y, 5))
        f["yoy_ema2"] = f["yoy_0"].ewm(span=2, min_periods=1).mean()
        f["lvl_vs_ma4"] = _log(y) - _log(y.rolling(4, min_periods=3).mean())
        f["rec_vs_sn"] = _log(rec_series) - _log(sn_series)
        f["other_yoy_0"] = _log(other) - _log(lag(other, 4))
        f["backlog_ratio"] = _log(s["pend_fin"]) - _log(s["resueltos"].rolling(4, min_periods=3).mean())
        f["organos_yoy"] = _log(s["organos"]) - _log(lag(s["organos"], 4))
        f["paro_t"] = paro
        f["paro_yoy"] = paro - lag(paro, 4)
        f["paro_d1"] = paro - lag(paro, 1)
        f["paro_d2"] = paro - lag(paro, 2)
        f["empleo_yoy"] = s["tasa_empleo"] - lag(s["tasa_empleo"], 4)
        for col_ine, feat_ine in [
            ("hipotecas_constituidas", "hipotecas_yoy"),
            ("compraventas_vivienda", "compraventas_yoy"),
            ("efectos_impagados", "impagados_yoy"),
        ]:
            if col_ine in s.columns:
                f[feat_ine] = _log(s[col_ine]) - _log(lag(s[col_ine], 4))
            else:
                f[feat_ine] = np.nan
        if "nac_yoy_ing" in s:
            own, oth = ("nac_yoy_ing", "nac_yoy_res") if var == "ingresados" else ("nac_yoy_res", "nac_yoy_ing")
            f["nac_yoy"] = s[own]
            f["nac_yoy_otro"] = s[oth]
            f["nac_yoy_ema2"] = s[own].ewm(span=2, min_periods=1).mean()
        f["serie"] = f"{p}|{a}"
        out.append(f)

    df = pd.concat(out, ignore_index=True)
    tq = df["objetivo_q"].dt.quarter
    for k in (1, 2, 3, 4):
        df[f"q{k}"] = (tq == k).astype(float)
    for a in sorted(panel["area"].unique()):
        df[f"area_{a}"] = (df["area"] == a).astype(float)
        if "nac_yoy" in df.columns:
            df[f"inter_nac_{a}"] = df[f"area_{a}"] * df["nac_yoy"].fillna(0.0)
    for p in sorted(panel["provincia"].unique()):
        df[f"prov_{p}"] = (df["provincia"] == p).astype(float)
    df["covid_obj"] = (df["objetivo_q"] == COVID_Q).astype(float)
    df["covid_sn"] = ((df["objetivo_q"] - 4) == COVID_Q).astype(float)
    conocida = df["emision"].notna() & (df["emision"] >= REFORMA_PUBLICADA)
    df["reforma_obj"] = ((df["objetivo_q"] >= REFORMA_VIGOR) & conocida).astype(float)
    df["h"] = h
    df["var"] = var
    return df


JUDICIAL = ["yoy_0", "yoy_1", "yoy_ema2", "lvl_vs_ma4", "rec_vs_sn", "other_yoy_0", "backlog_ratio", "organos_yoy"]
ADELANTADOS = ["hipotecas_yoy", "compraventas_yoy", "impagados_yoy"]
ECONOMIC = ["paro_t", "paro_yoy", "empleo_yoy"]
ECONOMIC_LAGS = ["paro_d1", "paro_d2", "paro_yoy"]
CALENDAR = ["q1", "q2", "q3", "q4", "covid_obj", "covid_sn"]
NACIONAL = ["nac_yoy", "nac_yoy_otro", "nac_yoy_ema2"]


def feature_cols(df: pd.DataFrame, bloques: tuple[str, ...] = ()) -> list[str]:
    cols = JUDICIAL + CALENDAR + [c for c in df.columns if c.startswith(("area_", "prov_"))]
    cols += [c for c in ADELANTADOS if c in df.columns and df[c].notna().any()]
    if "epa" in bloques:
        cols += ECONOMIC
    if "epa_retardos" in bloques:
        cols += ECONOMIC_LAGS
    if "reforma" in bloques:
        cols += ["reforma_obj"]
    if "nac" in bloques:
        cols += [c for c in NACIONAL if c in df.columns]
        cols += [c for c in df.columns if c.startswith("inter_nac_")]
    return cols


# ── Especificaciones ──────────────────────────────────────────────────────────
@dataclass
class ModelSpec:
    nombre: str
    kind: str  # "persist" | "sn" | "ridge" | "hgb" | "catboost" | "sarima" | "ets" | "media" | "topdown" | "intervencion" | "ensemble"
    bloques: tuple[str, ...] = ()
    params: dict = field(default_factory=dict)


SPECS = [
    ModelSpec("Persistencia", "persist"),
    ModelSpec("Seasonal Naive", "sn"),
    ModelSpec("Ridge (judicial)", "ridge", params={"alpha": 3.0}),
    ModelSpec("Ridge (judicial + EPA)", "ridge", ("epa",), {"alpha": 3.0}),
    ModelSpec("HGB (judicial)", "hgb", params={"max_depth": 3, "learning_rate": 0.05, "max_iter": 200}),
    ModelSpec("HGB (judicial + EPA)", "hgb", ("epa",), {"max_depth": 3, "learning_rate": 0.05, "max_iter": 200}),
    ModelSpec("Ridge (judicial + nacional)", "ridge", ("nac",), {"alpha": 3.0}),
    ModelSpec("CatBoost (judicial + nacional)", "catboost", ("nac",), {"iterations": 400, "depth": 5, "learning_rate": 0.05}),
    ModelSpec("CatBoost (judicial + nacional + EPA)", "catboost", ("nac", "epa"), {"iterations": 400, "depth": 5, "learning_rate": 0.05}),
    ModelSpec("Jerarquico Top-Down", "topdown", ("nac",), {"alpha": 5.0}),
    ModelSpec("Intervencion (nivel reciente + escalon)", "intervencion"),
    ModelSpec("SARIMA", "sarima"),
    ModelSpec("ETS (Holt-Winters amortiguado)", "ets"),
    ModelSpec("Media Ridge + SARIMA", "media"),
    ModelSpec("Ensamblado ponderado", "ensemble"),
]
ENSEMBLE_PARTS = [
    "Seasonal Naive",
    "Ridge (judicial)",
    "Ridge (judicial + nacional)",
    "Ridge (judicial + EPA)",
    "CatBoost (judicial + nacional)",
    "HGB (judicial + EPA)",
    "Jerarquico Top-Down",
    "Intervencion (nivel reciente + escalon)",
    "SARIMA",
    "ETS (Holt-Winters amortiguado)",
]
MIN_FILAS_PESOS = 24
ABLATION = [
    ModelSpec("Ridge (judicial + EPA retardos 1,2,4)", "ridge", ("epa_retardos",), {"alpha": 3.0}),
    ModelSpec("Ridge (judicial + reforma)", "ridge", ("reforma",), {"alpha": 3.0}),
    ModelSpec("HGB (judicial + EPA retardos 1,2,4)", "hgb", ("epa_retardos",), {"max_depth": 3, "learning_rate": 0.05, "max_iter": 200}),
]
SPEC = {s.nombre: s for s in SPECS + ABLATION}
CANDIDATOS = [s.nombre for s in SPECS]


def _make_model(spec: ModelSpec):
    if spec.kind == "catboost":
        from catboost import CatBoostRegressor

        params = dict(spec.params)
        if RAPIDO:
            params["iterations"] = min(params.get("iterations", 400), 150)
        return CatBoostRegressor(
            loss_function="MAE",
            eval_metric="MAE",
            random_seed=0,
            verbose=0,
            allow_writing_files=False,
            thread_count=N_JOBS_ML,
            l2_leaf_reg=5,
            **params,
        )
    if spec.kind in ("ridge", "topdown"):
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=spec.params.get("alpha", 3.0)))
    if spec.kind == "hgb":
        return HistGradientBoostingRegressor(
            loss="absolute_error",
            min_samples_leaf=15,
            l2_regularization=1.0,
            random_state=0,
            **spec.params,
        )
    raise ValueError(spec.kind)


def _train_rows(sup: pd.DataFrame, t: pd.Period) -> pd.DataFrame:
    """Filas de entrenamiento disponibles en el origen t (etiqueta ya publicada en su emisión)."""
    tr = sup[(sup["objetivo_q"] <= t) & sup["y_true"].notna() & sup["sn"].notna()]
    em = sup.loc[sup["origen"] == t, "emision"].max()
    if pd.notna(em):
        tr = tr[tr["disp_obj"].isna() | (tr["disp_obj"] <= em)]
    return tr


def _sample_weights(y_true: pd.Series) -> np.ndarray:
    """Peso proporcional a sqrt(volumen) acotado para estabilizar series pequeñas frente a grandes."""
    return np.sqrt(np.clip(y_true.to_numpy(dtype=float), 10.0, 50000.0))


def _duan_smearing(resid_log: np.ndarray) -> float:
    """Corrección de Duan (1983) E[exp(e)] recortada para evitar sesgo de Jensen al deshacer el log."""
    if len(resid_log) == 0:
        return 1.0
    s = float(np.mean(np.exp(np.clip(resid_log, -1.5, 1.5))))
    return float(np.clip(s, 0.95, 1.15))


def fit_ml(train: pd.DataFrame, spec: ModelSpec):
    if spec.kind == "topdown":
        cols = [c for c in feature_cols(train, spec.bloques) if not c.startswith("prov_")]
        base_tr = train["anchor_rec"].fillna(train["sn"])
        target = _log(train["y_true"]) - _log(base_tr)
        sw = _sample_weights(train["y_true"])
        m = _make_model(spec).fit(train[cols], target, ridge__sample_weight=sw)
        duan = _duan_smearing((target - m.predict(train[cols])).to_numpy())
        return (m, duan), cols

    cols = feature_cols(train, spec.bloques)
    use_recent_anchor = spec.kind in ("catboost", "hgb")
    base_tr = train["anchor_rec"].fillna(train["sn"]) if use_recent_anchor else train["sn"]
    target = _log(train["y_true"]) - _log(base_tr)
    sw = _sample_weights(train["y_true"])

    if spec.kind == "catboost":
        cols = [c for c in cols if not c.startswith(("area_", "prov_", "inter_nac_"))] + ["provincia", "area"]
        X = train[cols].copy()
        params = dict(spec.params)
        params["depth"] = max(params.get("depth", 4), 5)
        m = _make_model(ModelSpec(spec.nombre, spec.kind, spec.bloques, params)).fit(
            X, target, cat_features=["provincia", "area"], sample_weight=sw
        )
        duan = _duan_smearing((target - m.predict(X)).to_numpy())
        return (m, duan), cols

    if spec.kind == "ridge":
        m = _make_model(spec).fit(train[cols], target, ridge__sample_weight=sw)
        return (m, 1.0), cols

    m = _make_model(spec).fit(train[cols], target, sample_weight=sw)
    duan = _duan_smearing((target - m.predict(train[cols])).to_numpy())
    return (m, duan), cols


def predict_ml(model_tuple, cols, test: pd.DataFrame, kind: str = "ridge") -> np.ndarray:
    if isinstance(model_tuple, tuple):
        model, duan = model_tuple
    else:
        model, duan = model_tuple, 1.0
    h = int(test["h"].iloc[0]) if "h" in test.columns and len(test) else 1
    gamma = SHRINKAGE_H.get(h, 1.0)

    if kind == "topdown":
        base_te = test["anchor_rec"].fillna(test["sn"])
        corr = gamma * model.predict(test[cols])
        prov_raw = np.maximum(0.0, _unlog(_log(base_te) + corr) * duan)
        df_tmp = pd.DataFrame(
            {
                "area": test["area"].to_numpy(),
                "prov_raw": prov_raw,
                "share": test["share_ema4"].to_numpy(dtype=float),
            }
        )
        nat_tot = df_tmp.groupby("area")["prov_raw"].transform("sum")
        share_norm = df_tmp["share"] / np.maximum(df_tmp.groupby("area")["share"].transform("sum"), 1e-9)
        return (0.5 * prov_raw + 0.5 * (nat_tot * share_norm)).to_numpy(dtype=float)

    use_recent_anchor = kind in ("catboost", "hgb")
    base_te = test["anchor_rec"].fillna(test["sn"]) if use_recent_anchor else test["sn"]
    pred = _unlog(_log(base_te) + gamma * model.predict(test[cols])) * duan
    return np.maximum(0.0, np.asarray(pred, dtype=float))


def ridge_contributions(model_tuple, cols, test: pd.DataFrame) -> pd.DataFrame:
    """Contribución de cada variable a la corrección logarítmica amortiguada (coef × z × γ_h)."""
    model = model_tuple[0] if isinstance(model_tuple, tuple) else model_tuple
    h = int(test["h"].iloc[0]) if "h" in test.columns and len(test) else 1
    gamma = SHRINKAGE_H.get(h, 1.0)
    imp, sc, rg = model.named_steps["simpleimputer"], model.named_steps["standardscaler"], model.named_steps["ridge"]
    z = sc.transform(imp.transform(test[cols]))
    contrib = pd.DataFrame(gamma * z * rg.coef_, columns=cols, index=test.index)
    contrib["_intercepto"] = gamma * rg.intercept_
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


def sarima_forecast(y: pd.Series, steps: int = 4, orders=None) -> SarimaResult:
    """SARIMA en log con diferencia estacional anual e intervención COVID; órdenes por AIC."""
    from statsmodels.tools.sm_exceptions import ConvergenceWarning
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    yl = np.log(y.astype(float) + EPS)
    exog = (y.index == COVID_Q).astype(float).reshape(-1, 1)
    fut = np.zeros((steps, 1))
    best, best_aic, best_spec, avisos = None, np.inf, (None, None), []
    for order, seas in (SARIMA_ORDERS if orders is None else orders):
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
    if q < INTERNA_START:
        return "train"
    if q <= TRAIN_END:
        return "interna"
    if q <= VAL_END:
        return "validacion"
    return "diagnostico"


def ets_forecast(y: pd.Series, steps: int = 4) -> tuple[np.ndarray, bool]:
    """Holt-Winters aditivo en log con tendencia amortiguada y estacionalidad anual."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    yl = np.log(y.astype(float) + EPS).interpolate(limit_direction="both")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = ExponentialSmoothing(
                yl.to_numpy(),
                trend="add",
                damped_trend=True,
                seasonal="add",
                seasonal_periods=4,
                initialization_method="estimated",
            ).fit()
        fc = res.forecast(steps)
        if np.all(np.isfinite(fc)):
            return _unlog(fc), False
    except Exception:  # noqa: BLE001
        pass
    vals = y.to_numpy(float)
    return np.array([vals[-4 + (k % 4)] for k in range(steps)]), True


def _ts_one_series(p, a, s: pd.DataFrame, origins, rapido: bool):
    """SARIMA y ETS de una serie para todos los orígenes (se ejecuta en paralelo)."""
    orders = SARIMA_ORDERS[:2] if rapido else None
    rows, log = [], []
    for var in TARGETS:
        for t in origins:
            hist = s.loc[:t, var]
            if hist.notna().sum() < 16 or pd.isna(hist.iloc[-1]):
                continue
            t0 = time.perf_counter()
            r = sarima_forecast(hist, max(HORIZONS), orders)
            e, e_fb = ets_forecast(hist, max(HORIZONS))
            log.append(
                {
                    "provincia": p,
                    "area": a,
                    "var": var,
                    "origen": str(t),
                    "order": str(r.order),
                    "seasonal_order": str(r.seasonal_order),
                    "aic": r.aic,
                    "converged": r.converged,
                    "fallback": r.fallback,
                    "ets_fallback": e_fb,
                    "avisos": " | ".join(r.avisos),
                    "segundos": time.perf_counter() - t0,
                }
            )
            for h in HORIZONS:
                rows.append(
                    {
                        "provincia": p,
                        "area": a,
                        "origen": t,
                        "h": h,
                        "var": var,
                        "sarima": float(r.forecast[h - 1]),
                        "ets": float(e[h - 1]),
                    }
                )
    return rows, log


def _sarima_cache_path(panel: pd.DataFrame, origins: list[pd.Period]) -> Path:
    """Calcula una ruta de caché determinista basada en los datos de entrada y los orígenes."""
    sub = panel[["provincia", "area", "q", "ingresados", "resueltos"]].sort_values(["provincia", "area", "q"])
    h = hashlib.sha256()
    h.update(pd.util.hash_pandas_object(sub, index=False).to_numpy().tobytes())
    h.update(",".join(str(o) for o in origins).encode("utf-8"))
    h.update(f"|rapido={int(RAPIDO)}".encode("utf-8"))
    return MODELS_DIR / f"cache_sarima_{h.hexdigest()[:16]}.pkl"


def _sarima_table(panel: pd.DataFrame, origins: list[pd.Period], log: list) -> pd.DataFrame:
    """Previsiones SARIMA y ETS por serie y origen, con caché en disco y ejecución en paralelo."""
    from joblib import Parallel, delayed

    cache_file = _sarima_cache_path(panel, origins) if CACHE_SARIMA else None
    if cache_file is not None and cache_file.exists():
        try:
            with cache_file.open("rb") as f:
                cached_df, cached_log = pickle.load(f)
            log += cached_log
            return cached_df
        except Exception:  # noqa: BLE001
            pass

    grupos = [
        (p, a, s.set_index("q").sort_index()[["ingresados", "resueltos"]])
        for (p, a), s in panel.groupby(["provincia", "area"], sort=False)
        if s.get("modelable", pd.Series([True])).all()
    ]
    res = Parallel(n_jobs=N_JOBS, prefer="processes")(delayed(_ts_one_series)(p, a, s, origins, RAPIDO) for p, a, s in grupos)
    rows, local_log = [], []
    for r, lg in res:
        rows += r
        local_log += lg
    log += local_log
    df_out = pd.DataFrame(rows, columns=["provincia", "area", "origen", "h", "var", "sarima", "ets"])

    if cache_file is not None and len(df_out) > 0:
        try:
            MODELS_DIR.mkdir(parents=True, exist_ok=True)
            with cache_file.open("wb") as f:
                pickle.dump((df_out, local_log), f)
        except Exception:  # noqa: BLE001
            pass

    return df_out


def rolling_backtest(panel: pd.DataFrame, specs=None, with_sarima: bool = True, sarima_log: list | None = None) -> pd.DataFrame:
    """Para cada origen t: entrena con lo disponible en su emisión y predice t+h, h = 1…4."""
    specs = specs or [SPEC[n] for n in CANDIDATOS]
    if "modelable" in panel:
        panel = panel[panel["modelable"]]
    last = panel.loc[panel["publicado"], "q"].max()
    origins = list(pd.period_range(INTERNA_START - max(HORIZONS), last - 1, freq="Q"))
    sar = _sarima_table(panel, origins, sarima_log if sarima_log is not None else []) if with_sarima else None
    preds = []
    directos = [sp for sp in specs if sp.kind != "ensemble"]
    for var in TARGETS:
        for h in HORIZONS:
            sup = make_supervised(panel, var, h)
            if sar is not None:
                sup = sup.merge(
                    sar[(sar["var"] == var) & (sar["h"] == h)].drop(columns=["var", "h"]),
                    on=["provincia", "area", "origen"],
                    how="left",
                    validate="one_to_one",
                )
            for t in origins:
                if t + h > last or split_label(t + h) == "train":
                    continue
                test = sup[(sup["origen"] == t) & sup["y_true"].notna() & sup["sn"].notna()]
                if test.empty:
                    continue
                train = _train_rows(sup, t)
                cache = {}
                for spec in directos:
                    t0 = time.perf_counter()
                    yhat = _predict_spec(spec, train, test, cache)
                    if yhat is None:
                        continue
                    preds.append(
                        test[["provincia", "area", "origen", "objetivo_q", "h", "var", "y_true", "sn"]].assign(
                            modelo=spec.nombre, y_pred=np.maximum(np.asarray(yhat, float), 0), segundos=time.perf_counter() - t0
                        )
                    )
    out = pd.concat(preds, ignore_index=True)
    out["split"] = out["objetivo_q"].map(split_label)
    if any(sp.kind == "ensemble" for sp in specs):
        out = pd.concat([out, apply_ensemble(out)], ignore_index=True)
    out = out[out["split"] != "train"].reset_index(drop=True)
    if out.duplicated(KEY + ["modelo"]).any():
        raise RuntimeError("Predicciones duplicadas en el backtest")
    return out


# ── Ensamblado ponderado ──────────────────────────────────────────────────────
def _nnls_pesos(A: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Pesos ≥ 0 que suman 1 minimizando ||A·w − b|| (en log)."""
    from scipy.optimize import nnls

    lam = 1e3
    coef, _ = nnls(np.vstack([A, lam * np.ones(A.shape[1])]), np.append(b, lam))
    return coef / coef.sum() if coef.sum() > 0 else np.full(A.shape[1], 1 / A.shape[1])


def _matriz(preds: pd.DataFrame, partes) -> tuple[pd.DataFrame, list[str]]:
    w = preds[preds["modelo"].isin(partes)].pivot_table(
        index=KEY + ["y_true", "sn", "split"], columns="modelo", values="y_pred"
    ).dropna()
    return w, [m for m in partes if m in w.columns]


def _decay_weights(tq: pd.PeriodIndex, ref_t: pd.Period) -> np.ndarray:
    """Raíz de los pesos exponenciales según la antigüedad del objetivo tq respecto a ref_t."""
    edad = np.maximum(0.0, np.asarray(ref_t.ordinal - tq.asi8, dtype=float))
    return np.sqrt(DECAY_LAMBDA ** edad)


def ensemble_weights(preds: pd.DataFrame, partes=ENSEMBLE_PARTS, hasta: pd.Period | None = None) -> pd.DataFrame:
    """Pesos por (var, h) con decaimiento exponencial sobre previsiones ya observadas."""
    rows = []
    for (var, h), g in preds[preds["split"] != "train"].groupby(["var", "h"]):
        w, disp = _matriz(g, partes)
        if hasta is not None:
            w = w[w.index.get_level_values("objetivo_q") <= hasta]
        if len(w) < MIN_FILAS_PESOS:
            continue
        tq = w.index.get_level_values("objetivo_q")
        ref_t = hasta if hasta is not None else tq.max()
        wt = _decay_weights(tq, ref_t)
        A = _log(w[disp].to_numpy()) * wt[:, None]
        b = _log(w.index.get_level_values("y_true").to_numpy()) * wt
        coef = _nnls_pesos(A, b)
        rows += [{"var": var, "h": h, "modelo": m, "peso": float(c), "n_filas": len(w)} for m, c in zip(disp, coef)]
    return pd.DataFrame(rows)


def apply_ensemble(preds: pd.DataFrame, partes=ENSEMBLE_PARTS) -> pd.DataFrame:
    """Ensamblado con PESOS MÓVILES y decaimiento exponencial en cada origen t."""
    out = []
    for (var, h), g in preds.groupby(["var", "h"]):
        w, disp = _matriz(g, partes)
        if w.empty:
            continue
        tq = w.index.get_level_values("objetivo_q")
        orig = w.index.get_level_values("origen")
        L = _log(w[disp].to_numpy())
        y = _log(w.index.get_level_values("y_true").to_numpy())
        pred = np.full(len(w), np.nan)
        for t in sorted(set(orig)):
            hist = np.asarray(tq <= t)
            if hist.sum() < MIN_FILAS_PESOS:
                continue
            wt = _decay_weights(tq[hist], t)
            coef = _nnls_pesos(L[hist] * wt[:, None], y[hist] * wt)
            sel = np.asarray(orig == t)
            pred[sel] = L[sel] @ coef
        r = w.index.to_frame(index=False).assign(y_pred=_unlog(pred), modelo="Ensamblado ponderado", segundos=0.0)
        out.append(r[r["y_pred"].notna()])
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def _predict_spec(spec: ModelSpec, train, test, cache):
    if spec.kind == "persist":
        return test["persist"].to_numpy(float)
    if spec.kind == "sn":
        return test["sn"].to_numpy(float)
    if spec.kind == "intervencion":
        rec = test["anchor_rec"].fillna(test["sn"]).to_numpy(float)
        sn = test["sn"].to_numpy(float)
        h = int(test["h"].iloc[0]) if "h" in test.columns and len(test) else 1
        gamma = SHRINKAGE_H.get(h, 1.0)
        salto = np.abs(np.log(np.maximum(rec, 1.0)) - np.log(np.maximum(sn, 1.0))) > 0.12
        yoy_adj = np.clip(test["yoy_ema2"].fillna(0.0).to_numpy(float), -0.35, 0.35)
        y_int = np.where(salto, _unlog(_log(rec) + 0.35 * gamma * yoy_adj), 0.65 * rec + 0.35 * sn)
        return np.maximum(0.0, y_int)
    if spec.kind in ("sarima", "ets"):
        return test[spec.kind].to_numpy(float) if spec.kind in test else None
    if spec.kind == "media":
        if "sarima" not in test:
            return None
        r = cache.get("Ridge (judicial)")
        if r is None:
            r = _predict_spec(SPEC["Ridge (judicial)"], train, test, cache)
        return (r + test["sarima"].to_numpy(float)) / 2
    if spec.kind == "ensemble":
        return None
    m, cols = fit_ml(train, spec)
    y = np.asarray(predict_ml(m, cols, test, kind=spec.kind), float)
    cache[spec.nombre] = y
    return y


def metrics(preds: pd.DataFrame, by=("var", "h", "modelo")) -> pd.DataFrame:
    def agg(g):
        e = g["y_pred"] - g["y_true"]
        den = g["y_true"].abs().sum()
        claves = [c for c in ("provincia", "area") if c in g.columns]
        mae_serie = g.assign(ae=e.abs()).groupby(claves)["ae"].mean().mean() if claves else e.abs().mean()
        return pd.Series(
            {
                "n": len(g),
                "MAE": e.abs().mean(),
                "RMSE": np.sqrt((e ** 2).mean()),
                "WAPE_%": 100 * e.abs().sum() / den if den > 0 else np.nan,
                "sesgo_%": 100 * e.sum() / den if den > 0 else np.nan,
                "MAE_medio_serie": mae_serie,
            }
        )

    return preds.groupby(list(by)).apply(agg, include_groups=False).reset_index()


MODELO_POR_DEFECTO = "Ensamblado ponderado"
PROB_CAMBIO = 0.90
N_BOOT = 2000


def _wape_por_origen(g: pd.DataFrame) -> pd.DataFrame:
    return g.assign(ae=(g["y_pred"] - g["y_true"]).abs()).groupby("origen").agg(ae=("ae", "sum"), y=("y_true", "sum"))


def select_per_target(preds: pd.DataFrame, candidatos=CANDIDATOS, por_defecto=MODELO_POR_DEFECTO) -> pd.DataFrame:
    """Selección robusta al ruido por objetivo (variable × horizonte)."""
    val = preds[(preds["split"] == "validacion") & preds["modelo"].isin(candidatos)]
    n_mod = val.groupby(KEY)["modelo"].transform("nunique")
    val = val[n_mod == val["modelo"].nunique()]
    if por_defecto not in set(val["modelo"]):
        por_defecto = "Media Ridge + SARIMA"
    m = metrics(val)
    rng = np.random.default_rng(0)
    rows = []
    for (var, h), g in val.groupby(["var", "h"]):
        mm = m[(m["var"] == var) & (m["h"] == h)].set_index("modelo")
        if h >= 3:
            # En horizontes largos se excluyen extrapolaciones macroeconómicas (EPA) y árboles no lineales
            mm = mm[~mm.index.str.contains("EPA|CatBoost|HGB")]
        base = _wape_por_origen(g[g["modelo"] == por_defecto])
        orig = base.index.to_numpy()
        idx = rng.integers(0, len(orig), size=(N_BOOT, len(orig)))
        mejor, mejor_p, mejor_w = None, 0.0, np.inf
        for cand in mm.index:
            if cand == por_defecto:
                continue
            c = _wape_por_origen(g[g["modelo"] == cand]).reindex(orig)
            wb = base["ae"].to_numpy()[idx].sum(1) / base["y"].to_numpy()[idx].sum(1)
            wc = c["ae"].to_numpy()[idx].sum(1) / c["y"].to_numpy()[idx].sum(1)
            p = float((wc < wb).mean())
            if p >= PROB_CAMBIO and mm.at[cand, "WAPE_%"] < mejor_w:
                mejor, mejor_p, mejor_w = cand, p, mm.at[cand, "WAPE_%"]
        alt = mm.drop(index=por_defecto)["WAPE_%"].idxmin()
        elegido = mejor or por_defecto
        rows.append(
            {
                "var": var,
                "h": h,
                "modelo": elegido,
                "WAPE_val_%": mm.at[elegido, "WAPE_%"],
                "n_val": int(mm.at[elegido, "n"]),
                "WAPE_por_defecto_%": mm.at[por_defecto, "WAPE_%"],
                "mejor_alternativa": alt,
                "WAPE_mejor_alternativa_%": mm.at[alt, "WAPE_%"],
                "motivo": f"supera al ensamblado con prob. {mejor_p:.2f}"
                if mejor
                else "por defecto (ninguna alternativa mejora con prob. ≥ 0,90)",
            }
        )
    return pd.DataFrame(rows)


def select_min_wape(preds: pd.DataFrame, candidatos=CANDIDATOS) -> pd.DataFrame:
    """Regla de la versión 2 (menor WAPE de validación por objetivo), conservada para comparar."""
    val = preds[(preds["split"] == "validacion") & preds["modelo"].isin(candidatos)]
    n_mod = val.groupby(KEY)["modelo"].transform("nunique")
    m = metrics(val[n_mod == val["modelo"].nunique()])
    return m.loc[m.groupby(["var", "h"])["WAPE_%"].idxmin(), ["var", "h", "modelo", "WAPE_%"]].reset_index(drop=True)


# ── Previsión desde el último dato ────────────────────────────────────────────
def forecast(panel: pd.DataFrame, seleccion: pd.DataFrame, pesos: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame, list]:
    """Previsiones de todos los candidatos para t+1…t+4 y explicación de cada componente."""
    if "modelable" in panel:
        panel = panel[panel["modelable"]]
    last = panel.loc[panel["publicado"], "q"].max()
    sar_log: list = []
    sar = _sarima_table(panel, [last], sar_log)
    rows, expl = [], []
    for var in TARGETS:
        for h in HORIZONS:
            sup = make_supervised(panel, var, h).merge(
                sar[(sar["var"] == var) & (sar["h"] == h)].drop(columns=["var", "h"]),
                on=["provincia", "area", "origen"],
                how="left",
                validate="one_to_one",
            )
            test = sup[sup["origen"] == last].copy()
            train = _train_rows(sup, last)
            cache, cand = {}, {}
            for n in CANDIDATOS:
                if SPEC[n].kind == "ensemble":
                    continue
                cand[n] = np.maximum(np.asarray(_predict_spec(SPEC[n], train, test, cache), float), 0)
            if pesos is not None and len(pesos):
                wg = pesos[(pesos["var"] == var) & (pesos["h"] == h)].set_index("modelo")["peso"]
                cand["Ensamblado ponderado"] = _unlog(sum(w * _log(cand[m]) for m, w in wg.items() if m in cand))
            elegido = seleccion.loc[(seleccion["var"] == var) & (seleccion["h"] == h), "modelo"].iloc[0]
            m, cols = fit_ml(train, SPEC["Ridge (judicial)"])
            contrib = ridge_contributions(m, cols, test)
            for i, (idx, r) in enumerate(test.iterrows()):
                base = {"provincia": r.provincia, "area": r.area, "origen": r.origen, "objetivo_q": r.objetivo_q, "h": h, "var": var}
                rows.append(
                    {
                        **base,
                        "sn": r.sn,
                        "persist": r.persist,
                        "modelo": elegido,
                        "y_pred": cand[elegido][i],
                        **{f"pred_{n}": cand[n][i] for n in cand},
                    }
                )
                c = contrib.loc[idx].drop("_intercepto")
                top = c.abs().sort_values(ascending=False).head(5).index
                slog = next((s for s in sar_log if s["provincia"] == r.provincia and s["area"] == r.area and s["var"] == var), {})
                expl.append(
                    {
                        **base,
                        "modelo": elegido,
                        "sn": r.sn,
                        "ridge_intercepto": contrib.loc[idx, "_intercepto"],
                        "ridge_correccion": c.sum() + contrib.loc[idx, "_intercepto"],
                        "ridge_pred": cand["Ridge (judicial)"][i],
                        "sarima_pred": cand["SARIMA"][i],
                        "sarima_order": slog.get("order"),
                        "sarima_seasonal": slog.get("seasonal_order"),
                        "sarima_aic": slog.get("aic"),
                        "sarima_converged": slog.get("converged"),
                        "sarima_fallback": slog.get("fallback"),
                        "media_pred": cand["Media Ridge + SARIMA"][i],
                        "final": cand[elegido][i],
                        "ets_pred": cand["ETS (Holt-Winters amortiguado)"][i],
                        "catboost_pred": cand["CatBoost (judicial + nacional)"][i],
                        "ensamblado_pred": cand.get("Ensamblado ponderado", np.full(len(test), np.nan))[i],
                        "top_contribuciones": "; ".join(f"{k}={c[k]:+.3f}" for k in top),
                        **{f"c_{k}": c[k] for k in c.index},
                    }
                )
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
    t["lo"] = np.minimum(t["lo"], 0)
    t["hi"] = np.maximum(t["hi"], 0)
    return t