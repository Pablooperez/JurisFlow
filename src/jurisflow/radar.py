"""Señales del Radar a partir de las previsiones.

Los umbrales NO son categorías oficiales: son supuestos del prototipo, que se
revisan con los datos de validación (ver docs/resultados.md).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

UMBRAL_DEMANDA = 0.05  # ±5 % frente al mismo trimestre del año anterior
UMBRAL_PRESION = 0.02  # ±2 % de variación del stock pendiente


def senal_demanda(ing_pred, ing_ref) -> np.ndarray:
    r = np.asarray(ing_pred, float) / np.asarray(ing_ref, float) - 1
    return np.select([r > UMBRAL_DEMANDA, r < -UMBRAL_DEMANDA], ["Aumento", "Descenso"], "Estable")


def senal_pendencia(pend_actual, pend_pred, ing_pred, res_pred) -> np.ndarray:
    d = np.asarray(pend_pred, float) / np.asarray(pend_actual, float) - 1
    margen = np.asarray(res_pred, float) > np.asarray(ing_pred, float)
    return np.select(
        [d > UMBRAL_PRESION, (d < -UMBRAL_PRESION) & margen],
        ["Aumento de presión", "Margen para recuperación"],
        "Estabilidad",
    )


def balance_pendencia(pend_t, ing_preds, res_preds) -> list[float]:
    """Encadena el balance (ajustes = 0, declarado) y aplica no negatividad."""
    out, stock = [], float(pend_t)
    for i, r in zip(ing_preds, res_preds):
        r = min(float(r), stock + float(i))
        stock = max(0.0, stock + float(i) - r)
        out.append(stock)
    return out


def direction_scores(y_true_sig, y_pred_sig, labels=("Aumento", "Descenso")) -> pd.DataFrame:
    rows = []
    t, p = np.asarray(y_true_sig), np.asarray(y_pred_sig)
    for lab in labels:
        tp = int(((p == lab) & (t == lab)).sum())
        fp = int(((p == lab) & (t != lab)).sum())
        fn = int(((p != lab) & (t == lab)).sum())
        prec = tp / (tp + fp) if tp + fp else np.nan
        rec = tp / (tp + fn) if tp + fn else np.nan
        f1 = 2 * prec * rec / (prec + rec) if prec and rec and not np.isnan(prec + rec) else np.nan
        rows.append({"senal": lab, "episodios_reales": tp + fn, "avisos": tp + fp, "precision": prec, "recall": rec, "F1": f1})
    return pd.DataFrame(rows)
