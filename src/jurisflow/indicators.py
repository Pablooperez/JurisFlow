"""Indicadores agregados: «Meses equivalentes de pendencia» (ETA) y tasas del CGPJ (punto 14).

ETA = 3 × pendientes al cierre / resueltos del trimestre: meses de trabajo para liquidar la
bolsa al ritmo observado sin nuevas entradas. Es una equivalencia de carga, no el plazo de
un expediente. Denominador cero, negativo o ausente → NaN («no disponible»).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MIN_OBS_SUAVIZADO = 3  # mínimo de trimestres con resoluciones para la media de 4


def _safe_div(num, den):
    num = np.asarray(num, dtype=float)
    den = np.asarray(den, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where((den > 0) & np.isfinite(den) & np.isfinite(num), num / den, np.nan)
    return out if out.shape else float(out)


def meses_equivalentes(pendientes_cierre, resueltos_trimestre):
    return 3 * _safe_div(pendientes_cierre, resueltos_trimestre)


def tasa_resolucion(resueltos, ingresados):
    return _safe_div(resueltos, ingresados)


def tasa_congestion(pend_ini, ingresados, resueltos):
    return _safe_div(np.asarray(pend_ini, float) + np.asarray(ingresados, float), resueltos)


def tasa_pendencia(pend_fin, resueltos):
    return _safe_div(pend_fin, resueltos)


def resueltos_suavizados(serie_resueltos: pd.Series) -> pd.Series:
    """Media móvil de 4 trimestres (mínimo declarado de observaciones), en orden temporal."""
    return serie_resueltos.rolling(4, min_periods=MIN_OBS_SUAVIZADO).mean()


def eta_suavizado_futuro(resueltos_observados: list[float], resueltos_previstos: list[float], stock_previsto: list[float]) -> list[float]:
    """ETA suavizado para periodos futuros combinando resoluciones conocidas y previstas en orden."""
    serie = list(resueltos_observados[-3:]) + list(resueltos_previstos)
    out = []
    for i, p in enumerate(stock_previsto):
        ventana = [x for x in serie[i: i + 4] if x is not None and np.isfinite(x)]
        media = np.mean(ventana) if len(ventana) >= MIN_OBS_SUAVIZADO else np.nan
        out.append(float(meses_equivalentes(p, media)))
    return out


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["eta_meses"] = meses_equivalentes(out["pend_fin"], out["resueltos"])
    out["tasa_resolucion"] = tasa_resolucion(out["resueltos"], out["ingresados"])
    out["tasa_congestion"] = tasa_congestion(out["pend_ini"], out["ingresados"], out["resueltos"])
    out["tasa_pendencia"] = tasa_pendencia(out["pend_fin"], out["resueltos"])
    out["pendientes_por_organo"] = _safe_div(out["pend_fin"], out["organos"])
    out["ingresados_por_organo"] = _safe_div(out["ingresados"], out["organos"])
    g = out.groupby(["provincia", "area"], sort=False)
    out["resueltos_ma4"] = g["resueltos"].transform(resueltos_suavizados)
    out["eta_meses_ma4"] = meses_equivalentes(out["pend_fin"], out["resueltos_ma4"])
    return out
