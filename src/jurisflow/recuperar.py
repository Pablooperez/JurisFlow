"""Recuperación de trimestres sin ficha trimestral a partir de la ficha ANUAL (T1T4).

El CGPJ no publica la ficha provincial de 2019T2 (404), pero sí la anual de 2019
(PROV-2019-19-<prov>-<NOMBRE>-T1T4_1.0.0.pdf, comprobado el 7-dic-2026). Con ella:

    flujo(T2) = flujo(anual) − flujo(T1) − flujo(T3) − flujo(T4)      (ingresados, resueltos)
    pend_ini(T2) = pend_fin(T1)          pend_fin(T2) = pend_ini(T3)

Se marca `origen_dato = "derivado_anual"`. Si la identidad no se sostiene (flujo derivado
negativo, o los stocks del anual no cuadran con T1/T4 más allá de la tolerancia), el
trimestre se deja sin dato y se explica el motivo.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FLOWS = ["ingresados", "resueltos"]
TOLERANCIA_STOCK = 0.02  # 2 % de discrepancia admitida entre el anual y los trimestres


def derivar_trimestre(anual: pd.Series, trimestres: dict[int, pd.Series], falta: int) -> tuple[dict | None, str]:
    """Devuelve (fila derivada, motivo). `trimestres` contiene los otros tres trimestres del año."""
    if set(trimestres) != {1, 2, 3, 4} - {falta}:
        return None, "faltan otros trimestres del año"
    fila = {}
    for c in FLOWS:
        v = anual[c] - sum(trimestres[k][c] for k in trimestres)
        if not np.isfinite(v) or v < 0:
            return None, f"{c} derivado no válido ({v})"
        fila[c] = float(v)
    prev, nxt = trimestres.get(falta - 1), trimestres.get(falta + 1)
    fila["pend_ini"] = float(prev["pend_fin"]) if prev is not None else float(anual["pend_ini"])
    fila["pend_fin"] = float(nxt["pend_ini"]) if nxt is not None else float(anual["pend_fin"])
    for col, ref in (("pend_ini", trimestres.get(1)), ("pend_fin", trimestres.get(4))):
        if ref is not None and anual[col] > 0:
            k = "pend_ini" if col == "pend_ini" else "pend_fin"
            if abs(anual[col] - ref[k]) / anual[col] > TOLERANCIA_STOCK:
                return None, f"{col} del anual no cuadra con el trimestre ({anual[col]} vs {ref[k]})"
    fila["organos"] = float(anual["organos"])
    return fila, "ok"


def completar_desde_anual(trim: pd.DataFrame, anual: pd.DataFrame) -> pd.DataFrame:
    """Añade los trimestres ausentes de los años con ficha anual. No toca los ya observados."""
    out = [trim]
    for _, a in anual.iterrows():
        p, y = a["provincia"], int(str(a["periodo"])[:4])
        sub = trim[(trim["provincia"] == p) & trim["periodo"].str.startswith(str(y))]
        presentes = {int(s[-1]) for s in sub["periodo"]}
        faltan = {1, 2, 3, 4} - presentes
        if len(faltan) != 1:
            continue
        falta = faltan.pop()
        tri = {int(r["periodo"][-1]): r for _, r in sub.iterrows()}
        fila, motivo = derivar_trimestre(a, tri, falta)
        if fila is None:
            continue
        out.append(pd.DataFrame([{"provincia": p, "periodo": f"{y}T{falta}", **fila,
                                  "fecha_informe": a["fecha_informe"], "origen_dato": "derivado_anual"}]))
    return pd.concat(out, ignore_index=True)
