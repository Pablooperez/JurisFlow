"""ETL: carga los CSV brutos del CGPJ y del INE, los valida y construye el panel trimestral.

Una fila = (provincia, area, q). Los flujos (ingresados, resueltos) son del trimestre;
los stocks (pend_ini, pend_fin) son a inicio y cierre del trimestre.

Reglas (guía de corrección, puntos 03–05 y 11):
- Una fila por clave en cada fuente; un duplicado detiene la carga (no se borra en silencio).
- Un hueco es NaN, nunca cero. La rejilla conserva todos los trimestres.
- El TOTAL civil del CGPJ incluye Mercantil (verificado en docs/verificacion/): el área
  modelada «civil» es Civil SIN Mercantil = TOTAL − Mercantil en los cuatro recuentos.
  Los órganos no son aditivos (hay órganos mixtos), así que no se restan.
- Cada dato lleva su fecha de disponibilidad (`disponible_desde`). Si no se conoce la fecha
  exacta de publicación, se usa una aproximación declarada (`*_proxy`).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"

from .provincias import COMUNIDAD, PROVINCIAS as CATALOGO_PROVINCIAS  # noqa: E402


def _provincias_en_datos() -> dict[str, str]:
    """Provincias con datos en data/raw/cgpj (3 en la Comunitat Valenciana, 52 tras el extractor nacional)."""
    f = RAW / "cgpj" / "cgpj_social.csv"
    if not f.exists():
        return dict(CATALOGO_PROVINCIAS)
    cods = sorted(pd.read_csv(f, dtype={"provincia": str}, usecols=["provincia"])["provincia"].unique())
    return {c: CATALOGO_PROVINCIAS.get(c, c) for c in cods}


PROVINCIAS = _provincias_en_datos()
AREAS = {
    "social": "Social",
    "mercantil": "Mercantil",
    "contencioso": "Contencioso-administrativo",
    "civil": "Civil sin Mercantil",
}
RAW_AREAS = ["social", "mercantil", "contencioso", "civil"]
COUNT_COLS = ["pend_ini", "ingresados", "resueltos", "pend_fin"]
KEYS = ["provincia", "area", "q"]
EPA_RETRASO_DIAS = 30  # aproximación: el INE publica la EPA ~4 semanas tras el cierre
INE_ADV_RETRASO_DIAS = 55  # aproximación: el INE publica hipotecas/compraventas ~55 días tras el cierre
INE_ADV_COLS = ["hipotecas_constituidas", "compraventas_vivienda", "efectos_impagados"]


class DataValidationError(ValueError):
    """Error de calidad que impide construir el panel."""


def periodo_to_period(s: pd.Series) -> pd.PeriodIndex:
    """'2024T3' -> Period('2024Q3'). Rechaza formatos no válidos."""
    s = s.astype(str)
    bad = ~s.str.fullmatch(r"\d{4}T[1-4]")
    if bad.any():
        raise DataValidationError(f"Trimestres con formato no válido: {sorted(s[bad].unique())[:5]}")
    return pd.PeriodIndex(s.str.replace("T", "Q"), freq="Q")


def _check_unique(df: pd.DataFrame, keys: list[str], fuente: str) -> None:
    dup = df.duplicated(keys, keep=False)
    if dup.any():
        raise DataValidationError(f"Claves duplicadas en {fuente}: {df.loc[dup, keys].head(5).to_dict('records')}")


def _check_codes(df: pd.DataFrame, fuente: str) -> None:
    bad = ~df["provincia"].isin(CATALOGO_PROVINCIAS)
    if bad.any():
        raise DataValidationError(f"Códigos de provincia desconocidos en {fuente}: {sorted(df.loc[bad, 'provincia'].unique())}")


def validate_cgpj_rows(d: pd.DataFrame, fuente: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devuelve (filas válidas, filas rechazadas con motivo). Los errores de clave detienen la carga."""
    _check_codes(d, fuente)
    _check_unique(d, ["provincia", "periodo"], fuente)
    motivos = pd.Series("", index=d.index)
    for c in COUNT_COLS + ["organos"]:
        neg = d[c].notna() & (d[c] < 0)
        motivos[neg] += f"{c}<0;"
    fecha = pd.to_datetime(d["fecha_informe"], errors="coerce")
    motivos[fecha.isna()] += "fecha_informe no válida;"
    q_end = periodo_to_period(d["periodo"]).end_time
    motivos[fecha.notna() & (fecha < q_end.normalize())] += "informe anterior al cierre del trimestre;"
    rej = d[motivos != ""].assign(fuente=fuente, motivo=motivos[motivos != ""])
    return d[motivos == ""], rej


def load_cgpj_raw(area: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = pd.read_csv(RAW / "cgpj" / f"cgpj_{area}.csv", dtype={"provincia": str})
    if "sin_organos" not in d:
        d["sin_organos"] = 0
    d, rej = validate_cgpj_rows(d, f"cgpj_{area}.csv")
    d = d.assign(origen_dato="ficha_trimestral")
    anual = RAW / "cgpj" / f"cgpj_{area}_anual.csv"
    if anual.exists():
        from .recuperar import completar_desde_anual

        d = completar_desde_anual(d, pd.read_csv(anual, dtype={"provincia": str}))
    return d, rej


def load_cgpj() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Carga las áreas modeladas. «civil» = TOTAL civil − Mercantil (series disjuntas)."""
    raw, rejs = {}, []
    for a in RAW_AREAS:
        raw[a], r = load_cgpj_raw(a)
        rejs.append(r)
    civ = raw["civil"].merge(
        raw["mercantil"][["provincia", "periodo"] + COUNT_COLS + ["organos"]],
        on=["provincia", "periodo"], how="left", suffixes=("", "_merc"), validate="one_to_one",
    )
    for c in COUNT_COLS:
        civ[c] = civ[c] - civ[f"{c}_merc"]
    neg = (civ[COUNT_COLS] < 0).any(axis=1)
    if neg.any():
        raise DataValidationError(f"Civil sin Mercantil negativo en {civ.loc[neg, ['provincia', 'periodo']].to_dict('records')}")
    civ = civ.drop(columns=[c for c in civ.columns if c.endswith("_merc")])
    raw["civil"] = civ
    frames = [raw[a].assign(area=a) for a in AREAS]
    df = pd.concat(frames, ignore_index=True)
    df["q"] = periodo_to_period(df["periodo"])
    df["fecha_informe"] = pd.to_datetime(df["fecha_informe"])
    _check_unique(df, KEYS, "CGPJ (todas las áreas)")
    df["disponible_desde"] = df["fecha_informe"]
    return df, pd.concat(rejs, ignore_index=True)


def load_epa() -> pd.DataFrame:
    nacional = RAW / "ine" / "epa_65349.csv"
    e = pd.read_csv(nacional if nacional.exists() else RAW / "ine" / "epa_65349_cv.csv", dtype={"provincia": str})
    _check_codes(e, "EPA")
    _check_unique(e, ["provincia", "periodo"], "EPA")
    for c in ["tasa_actividad", "tasa_paro", "tasa_empleo"]:
        out = e[c].notna() & ~e[c].between(0, 100)
        if out.any():
            raise DataValidationError(f"{c} fuera de [0, 100] en {e.loc[out, ['provincia', 'periodo']].to_dict('records')}")
    e["q"] = periodo_to_period(e["periodo"])
    e["epa_disponible_desde"] = e["q"].dt.end_time.dt.normalize() + pd.Timedelta(days=EPA_RETRASO_DIAS)
    return e.drop(columns="periodo")


def load_ine_adelantados() -> pd.DataFrame:
    """Carga indicadores adelantados provinciales del INE (hipotecas, compraventas, impagos).

    Si el CSV aún no existe en data/raw/ine/indicadores_adelantados.csv, devuelve un DataFrame
    vacío tipado para que el panel mantenga su estructura sin fallo.
    """
    f = RAW / "ine" / "indicadores_adelantados.csv"
    if not f.exists():
        cols = ["provincia", "q", "ine_adv_disponible_desde"] + INE_ADV_COLS
        empty = pd.DataFrame(columns=cols)
        empty["q"] = pd.PeriodIndex([], freq="Q")
        empty["ine_adv_disponible_desde"] = pd.to_datetime([])
        return empty

    d = pd.read_csv(f, dtype={"provincia": str})
    _check_codes(d, "INE_ADELANTADOS")
    _check_unique(d, ["provincia", "periodo"], "INE_ADELANTADOS")
    for c in INE_ADV_COLS:
        if c not in d.columns:
            d[c] = np.nan
        neg = d[c].notna() & (d[c] < 0)
        if neg.any():
            raise DataValidationError(f"{c} negativo en INE_ADELANTADOS: {d.loc[neg, ['provincia', 'periodo']].to_dict('records')}")
    d["q"] = periodo_to_period(d["periodo"])
    d["ine_adv_disponible_desde"] = d["q"].dt.end_time.dt.normalize() + pd.Timedelta(days=INE_ADV_RETRASO_DIAS)
    return d[["provincia", "q", "ine_adv_disponible_desde"] + INE_ADV_COLS]


def build_panel(last_q: str | None = None, fecha_emision: str | pd.Timestamp | None = None) -> pd.DataFrame:
    """Panel con rejilla regular. Si se da `fecha_emision`, oculta todo lo no publicado aún."""
    cg, _ = load_cgpj()
    q_min = cg["q"].min()
    q_max = pd.Period(last_q, freq="Q") if last_q else cg["q"].max()
    grid = pd.MultiIndex.from_product(
        [sorted(PROVINCIAS), list(AREAS), pd.period_range(q_min, q_max, freq="Q")], names=KEYS
    ).to_frame(index=False)
    df = grid.merge(cg.drop(columns="periodo"), on=KEYS, how="left", validate="one_to_one")
    df = df.merge(load_epa(), on=["provincia", "q"], how="left", validate="many_to_one")
    df = df.merge(load_ine_adelantados(), on=["provincia", "q"], how="left", validate="many_to_one")
    if len(df) != len(grid):
        raise DataValidationError("La unión ha cambiado el número de filas de la rejilla")
    if fecha_emision is not None:
        df = mask_unavailable(df, fecha_emision)
    df = df.sort_values(KEYS).reset_index(drop=True)
    df["publicado"] = df["ingresados"].notna() & df["resueltos"].notna()
    df["ajustes"] = df["pend_fin"] - (df["pend_ini"] + df["ingresados"] - df["resueltos"])
    g = df.groupby(["provincia", "area"], sort=False)
    df["salto_stock"] = df["pend_ini"] - g["pend_fin"].shift(1)
    df["cambio_no_explicado"] = df["pend_fin"] - g["pend_fin"].shift(1) - (df["ingresados"] - df["resueltos"])
    df["trimestre"] = df["q"].dt.quarter
    df["anio"] = df["q"].dt.year
    df["periodo"] = df["q"].astype(str).str.replace("Q", "T")
    df["provincia_nombre"] = df["provincia"].map(CATALOGO_PROVINCIAS)
    df["comunidad"] = df["provincia"].map(COMUNIDAD)
    df = _variables_nacionales(df)
    act = df.groupby(["provincia", "area"])["ingresados"].transform(lambda x: (x.fillna(0) > 0).sum())
    df["modelable"] = act >= 16
    return df


def _variables_nacionales(df: pd.DataFrame) -> pd.DataFrame:
    """Variación interanual mediana del área en todas las provincias (señal común, publicada a la vez)."""
    out = df.copy()
    g = out.groupby(["provincia", "area"], sort=False)
    for c, n in [("ingresados", "nac_yoy_ing"), ("resueltos", "nac_yoy_res")]:
        yoy = np.log(out[c] + 1) - np.log(g[c].shift(4) + 1)
        out[n] = yoy.groupby([out["area"], out["q"]]).transform("median")
    return out


def mask_unavailable(df: pd.DataFrame, fecha_emision) -> pd.DataFrame:
    """Pone a NaN todo dato cuya `disponible_desde` sea posterior a la fecha de emisión."""
    f = pd.Timestamp(fecha_emision)
    out = df.copy()
    cg_cols = ["organos"] + COUNT_COLS + ["fecha_informe", "disponible_desde"]
    late = out["disponible_desde"].notna() & (out["disponible_desde"] > f)
    out.loc[late, cg_cols] = np.nan
    epa_late = out["epa_disponible_desde"].notna() & (out["epa_disponible_desde"] > f)
    out.loc[epa_late, ["tasa_actividad", "tasa_paro", "tasa_empleo"]] = np.nan
    if "ine_adv_disponible_desde" in out.columns:
        adv_late = out["ine_adv_disponible_desde"].notna() & (out["ine_adv_disponible_desde"] > f)
        out.loc[adv_late, [c for c in INE_ADV_COLS if c in out.columns]] = np.nan
    return out


def quality_report(df: pd.DataFrame) -> pd.DataFrame:
    """Resumen de calidad por serie: cobertura, huecos, balance y fuente de cada dato."""
    rows = []
    for (p, a), s in df.groupby(["provincia", "area"]):
        pub = s[s["publicado"]]
        rows.append(
            {
                "provincia": PROVINCIAS[p],
                "area": a,
                "trimestres_rejilla": len(s),
                "trimestres_con_dato": int(pub.shape[0]),
                "huecos": ", ".join(s.loc[~s["publicado"], "periodo"]) or "ninguno",
                "derivados_de_anual": ", ".join(s.loc[s.get("origen_dato", pd.Series(dtype=str)) == "derivado_anual", "periodo"]) or "ninguno",
                "primer": pub["periodo"].iloc[0],
                "ultimo": pub["periodo"].iloc[-1],
                "ajuste_abs_medio_%": round(100 * (pub["ajustes"].abs() / pub["pend_ini"]).mean(), 2),
                "saltos_apertura": int((s["salto_stock"].fillna(0) != 0).sum()),
                "epa_cobertura_%": round(100 * s["tasa_paro"].notna().mean(), 1),
            }
        )
    return pd.DataFrame(rows)


def save_processed(df: pd.DataFrame) -> Path:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    out["q"] = out["q"].astype(str)
    path = PROCESSED / "panel_trimestral.csv"
    out.to_csv(path, index=False)
    _, rej = load_cgpj()
    rej.to_csv(PROCESSED / "filas_rechazadas.csv", index=False)
    quality_report(df).to_csv(PROCESSED / "calidad_por_serie.csv", index=False)
    return path


if __name__ == "__main__":
    panel = build_panel()
    print(save_processed(panel))
    print(quality_report(panel).to_string(index=False))