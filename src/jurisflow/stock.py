"""Previsión de la pendencia (stock de asuntos pendientes). Puntos 06, 09 y 10 de la guía.

Balance desde el último cierre conocido P(t):
    P(t+h) = P(t+h−1) + I(t+h) − R(t+h) + U(t+h)
donde U = A + J es el cambio no explicado por los flujos (ajustes contables A y salto de
apertura J), que se estima con tres variantes elegidas en validación:
    cero · mediana histórica de la serie · mediana del mismo trimestre (estacional).
Las salidas nunca superan los asuntos disponibles y el stock nunca es negativo.

Además se compara con:
    Persistencia (P(t+h) = P(t)) · Estacionalidad del cambio neto (el cambio de hace un año)
    Modelo directo (Ridge sobre log P(t+h) − log P(t)) · Combinación balance/directo.
La evaluación recorre los horizontes consecutivos de cada origen y evalúa h aunque
no exista h+1 (corrige el error de la versión 1, que exigía h = 2 para evaluar h = 1).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .models import EPS, HORIZONS, TRAIN_END, _log, _unlog, split_label

AJUSTES = ["cero", "mediana", "estacional"]
PESOS = [0.0, 0.25, 0.5, 0.75, 1.0]


def balance_path(p0: float, ing, res, ajustes=None) -> tuple[list[float], list[float]]:
    """Encadena el balance. Devuelve (stock por periodo, ajuste efectivo aplicado)."""
    ajustes = np.zeros(len(ing)) if ajustes is None else np.asarray(ajustes, float)
    out, eff, stock = [], [], float(p0)
    for i, r, a in zip(ing, res, ajustes):
        i, r, a = float(i), float(r), float(a) if np.isfinite(a) else 0.0
        r = min(r, stock + i)
        nuevo = stock + i - r + a
        if nuevo < 0:  # un ajuste negativo no puede vaciar más de lo que hay
            a = -(stock + i - r)
            nuevo = 0.0
        out.append(nuevo)
        eff.append(a)
        stock = nuevo
    return out, eff


def ajuste_estimado(s: pd.DataFrame, t: pd.Period, objetivo: pd.Period, variante: str) -> float:
    """Estimación de U para el trimestre objetivo con datos hasta el origen t."""
    if variante == "cero":
        return 0.0
    hist = s.loc[s["q"] <= t, ["q", "cambio_no_explicado"]].dropna()
    if hist.empty:
        return 0.0
    if variante == "estacional":
        hist = hist[hist["q"].dt.quarter == objetivo.quarter]
    return float(hist["cambio_no_explicado"].median()) if len(hist) else 0.0


def _flows_wide(flow_preds: pd.DataFrame) -> pd.DataFrame:
    return flow_preds.pivot_table(index=["provincia", "area", "origen", "h"], columns="var", values="y_pred").reset_index()


def balance_backtest(flow_preds: pd.DataFrame, panel: pd.DataFrame) -> pd.DataFrame:
    """flow_preds: predicciones del modelo elegido por (var, h). Una fila por variante de ajuste."""
    wide = _flows_wide(flow_preds)
    series = {k: s.sort_values("q") for k, s in panel.groupby(["provincia", "area"])}
    stock = panel.set_index(["provincia", "area", "q"])["pend_fin"]
    rows = []
    for (p, a, o), g in wide.groupby(["provincia", "area", "origen"]):
        g = g.set_index("h").sort_index()
        p0 = stock.get((p, a, o), np.nan)
        if not np.isfinite(p0):
            continue
        hs = []
        for h in HORIZONS:  # horizontes consecutivos disponibles
            if h not in g.index or g.loc[h, ["ingresados", "resueltos"]].isna().any():
                break
            hs.append(h)
        if not hs:
            continue
        s = series[(p, a)]
        for var in AJUSTES:
            adj = [ajuste_estimado(s, o, o + h, var) for h in hs]
            path, eff = balance_path(p0, g.loc[hs, "ingresados"], g.loc[hs, "resueltos"], adj)
            for h, val, e in zip(hs, path, eff):
                real = stock.get((p, a, o + h), np.nan)
                if np.isfinite(real):
                    rows.append({"provincia": p, "area": a, "origen": o, "h": h, "objetivo_q": o + h, "P_t": p0,
                                 "P_true": real, "metodo": f"Balance (ajuste {var})", "P_pred": val, "ajuste_efectivo": e})
    return pd.DataFrame(rows)


def make_stock_supervised(panel: pd.DataFrame, h: int) -> pd.DataFrame:
    out = []
    for (p, a), s in panel.groupby(["provincia", "area"], sort=False):
        s = s.sort_values("q").reset_index(drop=True)
        P, I, R = s["pend_fin"], s["ingresados"], s["resueltos"]
        f = pd.DataFrame({
            "provincia": p, "area": a, "origen": s["q"], "objetivo_q": s["q"] + h, "h": h,
            "P_t": P, "P_true": P.shift(-h), "emision": s["disponible_desde"], "disp_obj": s["disponible_desde"].shift(-h),
        })
        f["y"] = _log(P.shift(-h)) - _log(P)
        f["d1"] = _log(P) - _log(P.shift(1))
        f["d4"] = _log(P) - _log(P.shift(4))
        f["cambio_estacional"] = _log(P.shift(4 - h)) - _log(P.shift(4))  # cambio de hace un año, mismo tramo
        f["saldo_t"] = _log(I) - _log(R)
        f["saldo_ma4"] = _log(I.rolling(4, min_periods=3).sum()) - _log(R.rolling(4, min_periods=3).sum())
        f["backlog_ratio"] = _log(P) - _log(R.rolling(4, min_periods=3).mean())
        f["ing_yoy"] = _log(I) - _log(I.shift(4))
        f["res_yoy"] = _log(R) - _log(R.shift(4))
        out.append(f)
    df = pd.concat(out, ignore_index=True)
    tq = df["objetivo_q"].dt.quarter
    for k in (1, 2, 3, 4):
        df[f"q{k}"] = (tq == k).astype(float)
    for a in sorted(panel["area"].unique()):
        df[f"area_{a}"] = (df["area"] == a).astype(float)
    return df


STOCK_FEATS = ["d1", "d4", "cambio_estacional", "saldo_t", "saldo_ma4", "backlog_ratio", "ing_yoy", "res_yoy", "q1", "q2", "q3", "q4"]


def _stock_model():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=3.0))


def _stock_train(sup: pd.DataFrame, t: pd.Period) -> pd.DataFrame:
    tr = sup[(sup["objetivo_q"] <= t) & sup["y"].notna()]
    em = sup.loc[sup["origen"] == t, "emision"].max()
    if pd.notna(em):
        tr = tr[tr["disp_obj"].isna() | (tr["disp_obj"] <= em)]
    return tr


def direct_backtest(panel: pd.DataFrame) -> pd.DataFrame:
    last = panel.loc[panel["publicado"], "q"].max()
    rows = []
    for h in HORIZONS:
        sup = make_stock_supervised(panel, h)
        cols = STOCK_FEATS + [c for c in sup.columns if c.startswith("area_")]
        for t in pd.period_range(TRAIN_END - max(HORIZONS) + 1, last - 1, freq="Q"):
            test = sup[(sup["origen"] == t) & sup["P_true"].notna() & sup["P_t"].notna()]
            if test.empty:
                continue
            tr = _stock_train(sup, t)
            m = _stock_model().fit(tr[cols], tr["y"])
            pred = np.maximum(_unlog(_log(test["P_t"]) + m.predict(test[cols])), 0)
            base = test[["provincia", "area", "origen", "h", "objetivo_q", "P_t", "P_true"]]
            rows.append(base.assign(metodo="Directo (Ridge sobre el cambio)", P_pred=pred))
            rows.append(base.assign(metodo="Persistencia del stock", P_pred=test["P_t"].to_numpy(float)))
            est = _unlog(_log(test["P_t"]) + test["cambio_estacional"])
            rows.append(base.assign(metodo="Estacionalidad del cambio neto", P_pred=np.where(np.isfinite(est), est, test["P_t"])))
    return pd.concat(rows, ignore_index=True)


def stock_metrics(d: pd.DataFrame, by=("split", "h", "metodo")) -> pd.DataFrame:
    def agg(g):
        e = g["P_pred"] - g["P_true"]
        dir_real = np.sign(g["P_true"] - g["P_t"])
        dir_pred = np.sign(g["P_pred"] - g["P_t"])
        return pd.Series({"n": len(g), "MAE": e.abs().mean(), "WAPE_%": 100 * e.abs().sum() / g["P_true"].sum(),
                          "sesgo_%": 100 * e.sum() / g["P_true"].sum(),
                          "error_cambio_neto_MAE": (g["P_pred"] - g["P_t"] - (g["P_true"] - g["P_t"])).abs().mean(),
                          # Un método que nunca predice cambio (persistencia) no tiene acierto de dirección
                          "acierto_direccion_%": 100 * (dir_real == dir_pred).mean() if (dir_pred != 0).any() else np.nan})

    return d.groupby(list(by)).apply(agg, include_groups=False).reset_index()


def stock_backtest(flow_preds_sel: pd.DataFrame, panel: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Todas las alternativas de pendencia sobre la MISMA intersección de claves + combinación."""
    bal = balance_backtest(flow_preds_sel, panel)
    dire = direct_backtest(panel)
    allp = pd.concat([bal, dire], ignore_index=True)
    allp["split"] = allp["objetivo_q"].map(split_label)
    allp = allp[allp["split"] != "train"]
    k = ["provincia", "area", "origen", "h"]
    n_met = allp["metodo"].nunique()
    allp = allp[allp.groupby(k)["metodo"].transform("nunique") == n_met].copy()
    # Variante de ajuste elegida en validación (por WAPE medio de todos los h)
    m = stock_metrics(allp[allp["metodo"].str.startswith("Balance") & (allp["split"] == "validacion")], by=("metodo",))
    bal_best = m.sort_values("WAPE_%").iloc[0]["metodo"]
    # Combinación balance (ajuste elegido) / directo, peso por h elegido en validación
    wide = allp[allp["metodo"].isin([bal_best, "Directo (Ridge sobre el cambio)"])].pivot_table(
        index=k + ["objetivo_q", "P_t", "P_true", "split"], columns="metodo", values="P_pred").reset_index()
    pesos = {}
    for h, g in wide[wide["split"] == "validacion"].groupby("h"):
        err = {w: (w * g[bal_best] + (1 - w) * g["Directo (Ridge sobre el cambio)"] - g["P_true"]).abs().sum() for w in PESOS}
        pesos[h] = min(err, key=err.get)
    wide["P_pred"] = [pesos.get(h, 0.5) * b + (1 - pesos.get(h, 0.5)) * d
                      for h, b, d in zip(wide["h"], wide[bal_best], wide["Directo (Ridge sobre el cambio)"])]
    comb = wide[k + ["objetivo_q", "P_t", "P_true", "split", "P_pred"]].assign(metodo="Combinación balance + directo")
    allp = pd.concat([allp, comb], ignore_index=True)
    info = pd.DataFrame([{"ajuste_elegido": bal_best, **{f"peso_balance_h{h}": w for h, w in pesos.items()}}])
    return allp, info


def select_stock(allp: pd.DataFrame) -> pd.DataFrame:
    """Método de pendencia por h: menor WAPE en validación (persistencia incluida)."""
    m = stock_metrics(allp[allp["split"] == "validacion"])
    return m.loc[m.groupby("h")["WAPE_%"].idxmin(), ["h", "metodo", "WAPE_%"]].rename(columns={"WAPE_%": "WAPE_val_%"}).reset_index(drop=True)


def direct_forecast(panel: pd.DataFrame) -> pd.DataFrame:
    last = panel.loc[panel["publicado"], "q"].max()
    rows = []
    for h in HORIZONS:
        sup = make_stock_supervised(panel, h)
        cols = STOCK_FEATS + [c for c in sup.columns if c.startswith("area_")]
        tr = _stock_train(sup, last)
        m = _stock_model().fit(tr[cols], tr["y"])
        test = sup[sup["origen"] == last]
        est = _unlog(_log(test["P_t"]) + test["cambio_estacional"])
        rows.append(test[["provincia", "area", "origen", "h", "objetivo_q", "P_t"]].assign(
            directo=np.maximum(_unlog(_log(test["P_t"]) + m.predict(test[cols])), 0),
            estacional=np.where(np.isfinite(est), est, test["P_t"])))
    return pd.concat(rows, ignore_index=True)
