"""Incertidumbre conjunta por trayectorias (punto 13 de la guía).

Para cada (serie, origen) de VALIDACIÓN con horizontes 1…H completos se guarda el vector de
errores emparejados de ingresos y resoluciones, log(y/ŷ), y el error del cambio no explicado
relativo al stock. Cada vector conserva la dependencia entre variables y horizontes.
Aplicando todos los vectores a la previsión actual y propagando el balance se obtienen
trayectorias de stock y de ETA, y de ellas los cuantiles. Nunca se suman extremos de
intervalos marginales.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .models import HORIZONS, _log, _unlog
from .stock import balance_path

MAX_VECTORES = 400


def error_vectors(flow_preds_sel: pd.DataFrame, panel: pd.DataFrame, split: str = "validacion") -> list[dict]:
    d = flow_preds_sel[flow_preds_sel["split"] == split]
    wide_p = d.pivot_table(index=["provincia", "area", "origen", "h"], columns="var", values="y_pred")
    wide_t = d.pivot_table(index=["provincia", "area", "origen", "h"], columns="var", values="y_true")
    U = panel.set_index(["provincia", "area", "q"])["cambio_no_explicado"]
    P = panel.set_index(["provincia", "area", "q"])["pend_fin"]
    vecs = []
    for (p, a, o), g in wide_p.groupby(level=[0, 1, 2]):
        hs = [h for h in HORIZONS if (p, a, o, h) in g.index]
        if hs != list(HORIZONS):
            continue
        t = wide_t.loc[[(p, a, o, h) for h in hs]]
        gp = g.loc[[(p, a, o, h) for h in hs]]
        ei = (_log(t["ingresados"].to_numpy()) - _log(gp["ingresados"].to_numpy()))
        er = (_log(t["resueltos"].to_numpy()) - _log(gp["resueltos"].to_numpy()))
        p0 = P.get((p, a, o), np.nan)
        eu = np.array([U.get((p, a, o + h), np.nan) for h in hs]) / p0 if p0 and np.isfinite(p0) else np.full(len(hs), np.nan)
        if np.all(np.isfinite(ei)) and np.all(np.isfinite(er)):
            vecs.append({"area": a, "e_ing": ei, "e_res": er, "e_u": np.nan_to_num(eu)})
    return vecs


def simulate(p0: float, ing: np.ndarray, res: np.ndarray, vecs: list[dict], area: str | None = None,
             cambio_entradas_pct: float = 0.0, cambio_capacidad_pct: float = 0.0, inicio: int = 0) -> dict[str, np.ndarray]:
    """Trayectorias (n_vec × H) de ingresos, resoluciones, stock y ETA para una previsión central.

    Los escenarios se aplican desde el periodo `inicio` (0 = primero) sobre cada trayectoria.
    Si hay vectores del mismo área se usan; si son menos de 10, se usan todos.
    """
    v = [x for x in vecs if area is None or x["area"] == area]
    if len(v) < 10:
        v = vecs
    if len(v) > MAX_VECTORES:  # submuestra fija para que la escala nacional sea rápida
        idx = np.random.default_rng(0).choice(len(v), MAX_VECTORES, replace=False)
        v = [v[i] for i in sorted(idx)]
    H = len(ing)
    I = np.array([_unlog(_log(ing) + x["e_ing"][:H]) for x in v])
    R = np.array([_unlog(_log(res) + x["e_res"][:H]) for x in v])
    I, R = np.maximum(I, 0), np.maximum(R, 0)
    fe = np.ones(H)
    fe[inicio:] = 1 + cambio_entradas_pct / 100
    fc = np.ones(H)
    fc[inicio:] = 1 + cambio_capacidad_pct / 100
    I, R = I * fe, R * fc
    S = np.array([balance_path(p0, I[k], R[k], np.zeros(H))[0] for k in range(len(v))])
    with np.errstate(divide="ignore", invalid="ignore"):
        ETA = np.where(R > 0, 3 * S / R, np.nan)
    return {"ing": I, "res": R, "stock": S, "eta": ETA}


def bands(traj: np.ndarray, q=(0.1, 0.5, 0.9)) -> np.ndarray:
    """Cuantiles por periodo; ordenados y finitos (ignora NaN)."""
    out = np.nanquantile(traj, q, axis=0)
    return np.sort(out, axis=0)
