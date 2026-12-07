"""Señales del Radar (punto 12 de la guía).

Dos ejes separados:
- Demanda: ingresos ACUMULADOS previstos de t+1…t+h frente a los mismos trimestres del año
  anterior. Episodio real = variación real fuera de ±5 % (definición fija). El umbral de
  decisión sobre la previsión se ajusta en validación (macro-F1).
- Pendencia: variación acumulada del stock previsto frente al último cierre (±2 %).
«Incierto» si el rango predictivo abarca a la vez un aumento y un descenso; «Sin datos» si no se puede calcular.
Los umbrales son supuestos del prototipo, no categorías oficiales.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

UMBRAL_EPISODIO = 0.05
UMBRAL_PRESION = 0.02
UMBRALES_CANDIDATOS = [0.02, 0.03, 0.04, 0.05, 0.06, 0.075, 0.10]
CLASES = ["Aumento", "Estable", "Descenso"]


def _ratio(a, b) -> np.ndarray:
    a, b = np.asarray(a, float), np.asarray(b, float)
    with np.errstate(divide="ignore", invalid="ignore"):
        # Redondeo para que un cambio de exactamente ±5 % no se clasifique por error de coma flotante
        return np.round(np.where(np.isfinite(a) & np.isfinite(b) & (b > 0), a / b - 1, np.nan), 9)


def clasificar(r, umbral: float, lo=None, hi=None) -> np.ndarray:
    """Variación relativa → Aumento / Estable / Descenso / Incierto / Sin datos."""
    r = np.asarray(r, float)
    out = np.where(r > umbral, "Aumento", np.where(r < -umbral, "Descenso", "Estable")).astype(object)
    if lo is not None and hi is not None:
        lo, hi = np.asarray(lo, float), np.asarray(hi, float)
        # Incierto solo si el rango admite tanto un aumento como un descenso (la dirección no es fiable)
        cruza = (lo < -umbral) & (hi > umbral)
        out = np.where(np.isfinite(lo) & np.isfinite(hi) & cruza, "Incierto", out)
    return np.where(np.isfinite(r), out, "Sin datos")


def senal_demanda(ing_pred_acum, ing_ref_acum, umbral=UMBRAL_EPISODIO, lo=None, hi=None) -> np.ndarray:
    r = _ratio(ing_pred_acum, ing_ref_acum)
    rl = _ratio(lo, ing_ref_acum) if lo is not None else None
    rh = _ratio(hi, ing_ref_acum) if hi is not None else None
    return clasificar(r, umbral, rl, rh)


def senal_pendencia(pend_actual, pend_pred, umbral=UMBRAL_PRESION, lo=None, hi=None) -> np.ndarray:
    r = _ratio(pend_pred, pend_actual)
    rl = _ratio(lo, pend_actual) if lo is not None else None
    rh = _ratio(hi, pend_actual) if hi is not None else None
    out = clasificar(r, umbral, rl, rh)
    return np.select([out == "Aumento", out == "Descenso", out == "Estable"],
                     ["Aumento de presión", "Margen para recuperación", "Estabilidad"], out)


COMBINACIONES = {
    ("Aumento", "Aumento de presión"): "Más entradas y más stock: riesgo de saturación",
    ("Aumento", "Estabilidad"): "Más entradas absorbidas por ahora: vigilar",
    ("Aumento", "Margen para recuperación"): "Más entradas pero el stock baja: capacidad suficiente por ahora",
    ("Estable", "Aumento de presión"): "Demanda estable pero el stock crece: falta capacidad",
    ("Estable", "Estabilidad"): "Situación estable",
    ("Estable", "Margen para recuperación"): "Demanda estable y el stock baja",
    ("Descenso", "Aumento de presión"): "Menos entradas pero el stock sigue creciendo: menos entradas no es menos trabajo",
    ("Descenso", "Estabilidad"): "Menos entradas, stock estable: posible ventana para atrasos",
    ("Descenso", "Margen para recuperación"): "Ventana para reducir atrasos (no implica retirar recursos)",
}


def lectura_conjunta(demanda: str, pendencia: str) -> str:
    if "Incierto" in (demanda, pendencia):
        return "Incierto: el rango de previsión cruza los umbrales"
    if "Sin datos" in (demanda, pendencia):
        return "Sin datos suficientes"
    return COMBINACIONES.get((demanda, pendencia), "—")


def direction_scores(real, pred, clases=("Aumento", "Descenso")) -> pd.DataFrame:
    """Precisión, recall y F1 por clase. F1 = 0 si hay soporte o avisos pero ningún acierto; NA sin ambos."""
    real, pred = np.asarray(real, dtype=object), np.asarray(pred, dtype=object)
    valid = ~np.isin(real, ["Sin datos"])
    rows = []
    for c in clases:
        tp = int(((pred == c) & (real == c) & valid).sum())
        avisos = int(((pred == c) & valid).sum())
        soporte = int(((real == c) & valid).sum())
        prec = tp / avisos if avisos else np.nan
        rec = tp / soporte if soporte else np.nan
        if soporte == 0 and avisos == 0:
            f1 = np.nan
        elif tp == 0:
            f1 = 0.0
        else:
            f1 = 2 * prec * rec / (prec + rec)
        rows.append({"senal": c, "episodios_reales": soporte, "avisos": avisos, "aciertos": tp, "precision": prec, "recall": rec, "F1": f1})
    abst = int(np.isin(pred, ["Incierto", "Sin datos"]).sum())
    df = pd.DataFrame(rows)
    df["abstenciones"] = abst
    df["n"] = int(valid.sum())
    return df


def macro_f1(real, pred) -> float:
    s = direction_scores(real, pred, clases=tuple(CLASES))
    return float(s["F1"].fillna(0).mean())


def confusion(real, pred) -> pd.DataFrame:
    cols = CLASES + ["Incierto", "Sin datos"]
    return pd.crosstab(pd.Categorical(real, categories=CLASES + ["Sin datos"]),
                       pd.Categorical(pred, categories=cols), rownames=["real"], colnames=["previsto"], dropna=False)
