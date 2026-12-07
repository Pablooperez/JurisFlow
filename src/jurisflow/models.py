"""Modelos de previsión de ingresados y resueltos a +1 y +2 trimestres.

Diseño (guía, pág. 8):
- Objetivos directos por horizonte h ∈ {1, 2} desde el último trimestre observado t.
- Solo se usan variables conocidas en t (sin mirar el futuro).
- Referencias: Seasonal Naive (mismo trimestre del año anterior) y persistencia.
- Modelos de ML: Ridge y HistGradientBoosting, entrenados sobre el panel conjunto
  (3 provincias × 4 áreas) y que predicen una corrección logarítmica sobre la
  Seasonal Naive. Si no superan a la referencia, se documenta y se usa la referencia.
- Validación temporal con origen expansivo: para cada origen t, el modelo se
  reentrena solo con filas cuyo trimestre objetivo es ≤ t.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

TARGETS = ["ingresados", "resueltos"]
HORIZONS = [1, 2]
TRAIN_END = pd.Period("2022Q4", "Q")
VAL_END = pd.Period("2024Q4", "Q")

EPS = 1.0


def _log(x):
    if isinstance(x, pd.Series):
        return np.log(x.astype(float) + EPS)
    return np.log(np.asarray(x, dtype=float) + EPS)


def make_supervised(panel: pd.DataFrame, var: str, h: int) -> pd.DataFrame:
    """Una fila por (serie, origen t): variables conocidas en t y objetivo y_{t+h}."""
    out = []
    for (p, a), s in panel.groupby(["provincia", "area"], sort=False):
        s = s.sort_values("q").reset_index(drop=True)
        y = s[var]
        other = s["resueltos" if var == "ingresados" else "ingresados"]
        lag = lambda x, k: x.shift(k)  # noqa: E731
        f = pd.DataFrame(
            {
                "provincia": p,
                "area": a,
                "origen": s["q"],
                "objetivo_q": s["q"] + h,
                "y_t": y,
                "y_true": y.shift(-h),
                # Seasonal Naive: mismo trimestre del año anterior al objetivo.
                "sn": y.shift(4 - h),
                "persist": y,
                "pend_fin_t": s["pend_fin"],
                "fecha_informe_t": s["fecha_informe"],
            }
        )
        f["yoy_0"] = _log(y) - _log(lag(y, 4))
        f["yoy_1"] = _log(lag(y, 1)) - _log(lag(y, 5))
        f["yoy_mean4"] = (_log(y) - _log(lag(y, 4))).rolling(4, min_periods=2).mean()
        f["lvl_vs_ma4"] = _log(y) - _log(y.rolling(4, min_periods=3).mean())
        f["other_yoy_0"] = _log(other) - _log(lag(other, 4))
        f["backlog_ratio"] = _log(s["pend_fin"]) - _log(s["resueltos"].rolling(4, min_periods=3).mean())
        f["organos_yoy"] = _log(s["organos"]) - _log(lag(s["organos"], 4))
        f["paro_t"] = s["tasa_paro"]
        f["paro_yoy"] = s["tasa_paro"] - lag(s["tasa_paro"], 4)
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
    # Choque del primer estado de alarma (suspensión de plazos, 2020T2).
    df["covid_obj"] = (df["objetivo_q"] == pd.Period("2020Q2", "Q")).astype(float)
    df["covid_sn"] = ((df["objetivo_q"] - 4) == pd.Period("2020Q2", "Q")).astype(float)
    df["h"] = h
    df["var"] = var
    return df


JUDICIAL = ["yoy_0", "yoy_1", "yoy_mean4", "lvl_vs_ma4", "other_yoy_0", "backlog_ratio", "organos_yoy"]
ECONOMIC = ["paro_t", "paro_yoy", "empleo_yoy"]
CALENDAR = ["q1", "q2", "q3", "q4", "covid_obj", "covid_sn"]


def feature_cols(df: pd.DataFrame, with_economy: bool = True) -> list[str]:
    cols = JUDICIAL + CALENDAR + [c for c in df.columns if c.startswith(("area_", "prov_"))]
    return cols + (ECONOMIC if with_economy else [])


def _make_model(kind: str):
    if kind == "ridge":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=3.0))
    if kind == "hgb":
        return HistGradientBoostingRegressor(
            max_depth=3, learning_rate=0.05, max_iter=200, min_samples_leaf=15, l2_regularization=1.0, random_state=0
        )
    raise ValueError(kind)


@dataclass
class ModelSpec:
    nombre: str
    kind: str | None  # None => referencia
    with_economy: bool = True


SPECS = [
    ModelSpec("Seasonal Naive", None),
    ModelSpec("Persistencia", None),
    ModelSpec("Ridge (judicial)", "ridge", with_economy=False),
    ModelSpec("Ridge (judicial + EPA)", "ridge"),
    ModelSpec("HGB (judicial + EPA)", "hgb"),
]


def _fit_predict(train: pd.DataFrame, test: pd.DataFrame, spec: ModelSpec) -> np.ndarray:
    if spec.kind is None:
        col = "sn" if spec.nombre == "Seasonal Naive" else "persist"
        return test[col].to_numpy(float)
    cols = feature_cols(train, spec.with_economy)
    tr = train.dropna(subset=["y_true", "sn"])
    target = _log(tr["y_true"]) - _log(tr["sn"])
    m = _make_model(spec.kind).fit(tr[cols], target)
    corr = m.predict(test[cols])
    return np.exp(_log(test["sn"]) + corr) - EPS


def rolling_backtest(sup: pd.DataFrame, origins: list[pd.Period], specs=SPECS) -> pd.DataFrame:
    """Para cada origen t: entrena con objetivo_q ≤ t y predice las filas con origen == t."""
    preds = []
    for t in origins:
        train = sup[(sup["objetivo_q"] <= t) & sup["y_true"].notna()]
        test = sup[(sup["origen"] == t) & sup["y_true"].notna() & sup["sn"].notna()]
        if test.empty:
            continue
        for spec in specs:
            yhat = _fit_predict(train, test, spec)
            preds.append(
                test[["provincia", "area", "origen", "objetivo_q", "h", "var", "y_true", "sn"]].assign(
                    modelo=spec.nombre, y_pred=np.maximum(yhat, 0)
                )
            )
    return pd.concat(preds, ignore_index=True)


def metrics(preds: pd.DataFrame, by=("var", "h", "modelo")) -> pd.DataFrame:
    def agg(g):
        e = g["y_pred"] - g["y_true"]
        return pd.Series(
            {
                "n": len(g),
                "MAE": e.abs().mean(),
                "RMSE": np.sqrt((e**2).mean()),
                "WAPE_%": 100 * e.abs().sum() / g["y_true"].abs().sum(),
            }
        )

    return preds.groupby(list(by)).apply(agg, include_groups=False).reset_index()


def split_label(q: pd.Period) -> str:
    if q <= TRAIN_END:
        return "train"
    if q <= VAL_END:
        return "validacion"
    return "test"


# ── SARIMA (series temporales clásicas) ───────────────────────────────────────
# Un modelo por serie (provincia × área × variable), sobre log(y + 1), con
# diferencia estacional anual (D = 1, periodo 4) y una intervención para el
# choque de 2020T2. Los órdenes se eligen por AIC en cada origen, solo con el
# pasado. Los huecos (2019T2) se tratan como observaciones ausentes.
SARIMA_ORDERS = [
    ((1, 0, 0), (0, 1, 1, 4)),
    ((0, 0, 1), (0, 1, 1, 4)),
    ((1, 0, 1), (0, 1, 1, 4)),
    ((1, 0, 0), (0, 1, 0, 4)),
]
COVID_Q = pd.Period("2020Q2", "Q")


def sarima_forecast(y: pd.Series, steps: int = 2) -> np.ndarray:
    """y: serie con PeriodIndex trimestral hasta el origen (NaN permitidos). Devuelve y_{t+1..t+steps}."""
    import warnings

    from statsmodels.tsa.statespace.sarimax import SARIMAX

    yl = np.log(y.astype(float) + EPS)
    exog = (y.index == COVID_Q).astype(float).reshape(-1, 1)
    fut = np.zeros((steps, 1))
    best, best_aic = None, np.inf
    for order, seas in SARIMA_ORDERS:
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                res = SARIMAX(yl.to_numpy(), exog=exog, order=order, seasonal_order=seas, trend="n").fit(disp=False)
            if np.isfinite(res.aic) and res.aic < best_aic:
                best, best_aic = res, res.aic
        except Exception:  # noqa: BLE001 - un orden que no converge se descarta
            continue
    if best is None:
        return np.full(steps, np.nan)
    return np.exp(best.forecast(steps, exog=fut)) - EPS


def sarima_backtest(panel: pd.DataFrame, origins: list[pd.Period]) -> pd.DataFrame:
    rows = []
    for (p, a), s in panel.groupby(["provincia", "area"], sort=False):
        s = s.set_index("q").sort_index()
        for var in TARGETS:
            for t in origins:
                hist = s.loc[:t, var]
                if hist.notna().sum() < 16:
                    continue
                f = sarima_forecast(hist, 2)
                for h in HORIZONS:
                    tq = t + h
                    if tq not in s.index or pd.isna(s.at[tq, var]):
                        continue
                    sn = s[var].get(tq - 4, np.nan)
                    rows.append({"provincia": p, "area": a, "origen": t, "objetivo_q": tq, "h": h, "var": var,
                                 "y_true": s.at[tq, var], "sn": sn, "modelo": "SARIMA", "y_pred": max(float(f[h - 1]), 0.0)})
    return pd.DataFrame(rows).dropna(subset=["sn", "y_pred"])


ENSEMBLE = "Media Ridge + SARIMA"
ENSEMBLE_PARTS = ("Ridge (judicial)", "SARIMA")
KEY = ["provincia", "area", "origen", "objetivo_q", "h", "var"]


def ensemble_rows(preds: pd.DataFrame) -> pd.DataFrame:
    """Media simple de Ridge (judicial) y SARIMA, solo donde existen ambas."""
    a = preds[preds["modelo"] == ENSEMBLE_PARTS[0]].set_index(KEY)
    b = preds[preds["modelo"] == ENSEMBLE_PARTS[1]].set_index(KEY)
    idx = a.index.intersection(b.index)
    out = a.loc[idx, ["y_true", "sn"]].copy()
    out["y_pred"] = (a.loc[idx, "y_pred"] + b.loc[idx, "y_pred"]) / 2
    out["modelo"] = ENSEMBLE
    return out.reset_index()


def run_backtests(panel: pd.DataFrame, with_sarima: bool = True) -> pd.DataFrame:
    all_preds = []
    last = panel.loc[panel["publicado"], "q"].max()
    for var in TARGETS:
        for h in HORIZONS:
            sup = make_supervised(panel, var, h)
            origins = list(pd.period_range(TRAIN_END - h + 1, last - h, freq="Q"))
            p = rolling_backtest(sup, origins)
            all_preds.append(p)
    if with_sarima:
        origins = list(pd.period_range(TRAIN_END - 1, last - 1, freq="Q"))
        sar = sarima_backtest(panel, origins)
        all_preds.append(sar)
        all_preds.append(ensemble_rows(pd.concat(all_preds, ignore_index=True)))
    preds = pd.concat(all_preds, ignore_index=True)
    preds["split"] = preds["objetivo_q"].map(split_label)
    return preds[preds["split"] != "train"].reset_index(drop=True)


def residual_quantiles(preds: pd.DataFrame, modelo: str, split="validacion", q=(0.1, 0.9)) -> pd.DataFrame:
    """Cuantiles empíricos del error relativo log(y/ŷ) por variable y horizonte (para intervalos)."""
    d = preds[(preds["modelo"] == modelo) & (preds["split"] == split)].copy()
    d["lr"] = _log(d["y_true"]) - _log(d["y_pred"])
    return d.groupby(["var", "h"])["lr"].quantile(list(q)).unstack().rename(columns={q[0]: "lo", q[1]: "hi"}).reset_index()


def _sarima_now(panel: pd.DataFrame, last: pd.Period) -> dict:
    out = {}
    for (p, a), s in panel.groupby(["provincia", "area"], sort=False):
        s = s.set_index("q").sort_index()
        for var in TARGETS:
            out[(p, a, var)] = sarima_forecast(s.loc[:last, var], 2)
    return out


def forecast(panel: pd.DataFrame, modelo: ModelSpec | str, qtab: pd.DataFrame | None = None) -> pd.DataFrame:
    """Previsión real desde el último trimestre publicado, reentrenando con todo el histórico.

    `modelo` = un ModelSpec, "SARIMA" o la media "Media Ridge + SARIMA".
    """
    name = modelo if isinstance(modelo, str) else modelo.nombre
    last = panel.loc[panel["publicado"], "q"].max()
    sar = _sarima_now(panel, last) if name in ("SARIMA", ENSEMBLE) else None
    ridge = next(s for s in SPECS if s.nombre == ENSEMBLE_PARTS[0])
    rows = []
    for var in TARGETS:
        for h in HORIZONS:
            sup = make_supervised(panel, var, h)
            train = sup[(sup["objetivo_q"] <= last) & sup["y_true"].notna()]
            test = sup[sup["origen"] == last]
            if sar is not None:
                ys = np.array([sar[(p, a, var)][h - 1] for p, a in zip(test["provincia"], test["area"])])
            if name == "SARIMA":
                yhat = ys
            elif name == ENSEMBLE:
                yhat = (_fit_predict(train, test, ridge) + ys) / 2
            else:
                yhat = _fit_predict(train, test, modelo)
            yhat = np.maximum(yhat, 0)
            r = test[["provincia", "area", "origen", "objetivo_q", "sn"]].assign(var=var, h=h, y_pred=yhat)
            if qtab is not None:
                qq = qtab[(qtab["var"] == var) & (qtab["h"] == h)]
                lo, hi = (float(qq["lo"].iloc[0]), float(qq["hi"].iloc[0])) if len(qq) else (np.nan, np.nan)
                r["y_lo"] = np.exp(_log(yhat) + lo) - EPS
                r["y_hi"] = np.exp(_log(yhat) + hi) - EPS
            rows.append(r)
    return pd.concat(rows, ignore_index=True)
