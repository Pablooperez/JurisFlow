"""ETL: carga los CSV brutos del CGPJ y del INE y construye el panel trimestral.

Una fila = (provincia, area, periodo). Los flujos (ingresados, resueltos) son del
trimestre; los stocks (pend_ini, pend_fin) son a inicio y cierre del trimestre.
Nunca se imputa un hueco como cero: los trimestres no publicados quedan como NaN.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"

PROVINCIAS = {"03": "Alicante", "12": "Castellón", "46": "Valencia"}
AREAS = {
    "social": "Social",
    "mercantil": "Mercantil",
    "contencioso": "Contencioso-administrativo",
    "civil": "Civil (1ª instancia y otros)",
}
FLOW_COLS = ["ingresados", "resueltos"]
STOCK_COLS = ["pend_ini", "pend_fin"]


def periodo_to_period(s: pd.Series) -> pd.PeriodIndex:
    """'2024T3' -> Period('2024Q3')."""
    return pd.PeriodIndex(s.str.replace("T", "Q"), freq="Q")


def load_cgpj() -> pd.DataFrame:
    frames = []
    for area in AREAS:
        f = RAW / "cgpj" / f"cgpj_{area}.csv"
        d = pd.read_csv(f, dtype={"provincia": str})
        d["area"] = area
        frames.append(d)
    df = pd.concat(frames, ignore_index=True)
    df["q"] = periodo_to_period(df["periodo"])
    df["fecha_informe"] = pd.to_datetime(df["fecha_informe"])
    return df


def load_epa() -> pd.DataFrame:
    e = pd.read_csv(RAW / "ine" / "epa_65349_cv.csv", dtype={"provincia": str})
    e["q"] = periodo_to_period(e["periodo"])
    return e.drop(columns="periodo")


def build_panel(last_q: str | None = None) -> pd.DataFrame:
    """Panel completo con rejilla regular (los trimestres ausentes quedan en NaN)."""
    cg = load_cgpj()
    q_min = cg["q"].min()
    q_max = pd.Period(last_q, freq="Q") if last_q else cg["q"].max()
    grid = pd.MultiIndex.from_product(
        [sorted(PROVINCIAS), list(AREAS), pd.period_range(q_min, q_max, freq="Q")],
        names=["provincia", "area", "q"],
    ).to_frame(index=False)
    df = grid.merge(cg.drop(columns="periodo"), on=["provincia", "area", "q"], how="left")
    df = df.merge(load_epa(), on=["provincia", "q"], how="left")
    df = df.sort_values(["provincia", "area", "q"]).reset_index(drop=True)

    df["publicado"] = df["ingresados"].notna()
    # Balance contable: pend_fin = pend_ini + ingresados - resueltos + ajustes
    # (ajustes = reiniciados, acumulados, traslados y correcciones de inventario).
    df["ajustes"] = df["pend_fin"] - (df["pend_ini"] + df["ingresados"] - df["resueltos"])
    g = df.groupby(["provincia", "area"], sort=False)
    # Discontinuidad entre el cierre de un trimestre y la apertura del siguiente.
    df["salto_stock"] = df["pend_ini"] - g["pend_fin"].shift(1)
    df["trimestre"] = df["q"].dt.quarter
    df["anio"] = df["q"].dt.year
    df["periodo"] = df["q"].astype(str).str.replace("Q", "T")
    df["provincia_nombre"] = df["provincia"].map(PROVINCIAS)
    return df


def quality_report(df: pd.DataFrame) -> pd.DataFrame:
    """Resumen de calidad por serie: cobertura, huecos y balance."""
    rows = []
    for (p, a), s in df.groupby(["provincia", "area"]):
        pub = s[s["publicado"]]
        rows.append(
            {
                "provincia": PROVINCIAS[p],
                "area": a,
                "trimestres_publicados": int(pub.shape[0]),
                "huecos": ", ".join(s.loc[~s["publicado"], "periodo"]),
                "primer": pub["periodo"].iloc[0],
                "ultimo": pub["periodo"].iloc[-1],
                "ajuste_abs_medio_%": round(
                    100 * (pub["ajustes"].abs() / pub["pend_ini"]).mean(), 2
                ),
                "saltos_stock_no_nulos": int((s["salto_stock"].fillna(0) != 0).sum()),
            }
        )
    return pd.DataFrame(rows)


def save_processed(df: pd.DataFrame) -> Path:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    out["q"] = out["q"].astype(str)
    path = PROCESSED / "panel_trimestral.csv"
    out.to_csv(path, index=False)
    return path


if __name__ == "__main__":
    panel = build_panel()
    print(save_processed(panel))
    print(quality_report(panel).to_string(index=False))
