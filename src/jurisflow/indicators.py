"""Indicadores agregados (ETA y tasas del CGPJ).

Todas las funciones devuelven NaN cuando el denominador es 0 o falta: la app lo
muestra como "no disponible". Nunca se divide por cero en silencio.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _safe_div(num, den):
    num = np.asarray(num, dtype=float)
    den = np.asarray(den, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where((den > 0) & np.isfinite(den), num / den, np.nan)
    return out if out.shape else float(out)


def meses_equivalentes(pendientes_cierre, resueltos_trimestre):
    """ETA: meses de trabajo para liquidar la bolsa al ritmo observado, sin nuevas entradas.

    3 × pendientes al cierre / resueltos del trimestre. Es una equivalencia de carga,
    no el plazo de un expediente concreto.
    """
    return 3 * _safe_div(pendientes_cierre, resueltos_trimestre)


def tasa_resolucion(resueltos, ingresados):
    """Resueltos / ingresados. > 1: se resuelve más de lo que entra."""
    return _safe_div(resueltos, ingresados)


def tasa_congestion(pend_ini, ingresados, resueltos):
    """(Pendientes al inicio + ingresados) / resueltos (definición CGPJ)."""
    return _safe_div(np.asarray(pend_ini, float) + np.asarray(ingresados, float), resueltos)


def tasa_pendencia(pend_fin, resueltos):
    """Pendientes al final / resueltos (periodo trimestral, sin anualizar)."""
    return _safe_div(pend_fin, resueltos)


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["eta_meses"] = meses_equivalentes(out["pend_fin"], out["resueltos"])
    out["tasa_resolucion"] = tasa_resolucion(out["resueltos"], out["ingresados"])
    out["tasa_congestion"] = tasa_congestion(out["pend_ini"], out["ingresados"], out["resueltos"])
    out["tasa_pendencia"] = tasa_pendencia(out["pend_fin"], out["resueltos"])
    # Medias móviles de 4 trimestres para suavizar la estacionalidad (agosto, 3T).
    g = out.groupby(["provincia", "area"], sort=False)
    out["resueltos_ma4"] = g["resueltos"].transform(lambda s: s.rolling(4, min_periods=3).mean())
    out["eta_meses_ma4"] = meses_equivalentes(out["pend_fin"], out["resueltos_ma4"])
    return out
