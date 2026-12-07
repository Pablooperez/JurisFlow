"""Une los lotes del extractor nacional y escribe los CSV que usa el pipeline.

    python scripts/preparar_extraccion.py [carpeta]      (por defecto data/extraccion/)

Entrada: jurisflow_filas_*.csv, jurisflow_detalle_*.csv, jurisflow_manifest_*.csv, jurisflow_errores_*.csv
Salida (data/raw/cgpj/): cgpj_<area>.csv, cgpj_<area>_anual.csv, cgpj_detalle_filas.csv, incidencias.csv
         y data/raw/manifest_cgpj.csv

Reglas:
- Código INE por nombre del CGPJ (catálogo en src/jurisflow/provincias.py). Un territorio sin
  código detiene el proceso: hay que añadir el alias, no adivinar.
- Lotes repetidos: se admiten filas idénticas; dos valores distintos para la misma clave detienen el proceso.
- Mercantil: si la ficha existe pero no tiene juzgados de lo Mercantil (fila con 0 órganos y
  «-», o sin fila), se escribe 0 asuntos con `sin_organos=1`. Si hay más de una fila propia de
  Mercantil en la ficha, se suman y se anota en incidencias.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from jurisflow.provincias import PROVINCIAS, resolver  # noqa: E402

CAMPOS = ["organos", "pend_ini", "ingresados", "resueltos", "pend_fin"]
AREAS = ["social", "mercantil", "contencioso", "civil"]


def leer(carpeta: Path, patron: str) -> pd.DataFrame:
    fs = sorted(carpeta.glob(patron))
    if not fs:
        return pd.DataFrame()
    return pd.concat([pd.read_csv(f, dtype=str).assign(lote=f.stem) for f in fs], ignore_index=True)


def asignar_ine(df: pd.DataFrame) -> pd.DataFrame:
    terr = df[["provincia_cgpj", "nombre_cgpj"]].drop_duplicates()
    terr["provincia"] = [resolver(c, n) for c, n in zip(terr["provincia_cgpj"], terr["nombre_cgpj"])]
    sin = terr[terr["provincia"].isna()]
    if len(sin):
        raise SystemExit(f"Territorios sin código INE (añade el alias en provincias.py): {sin.to_dict('records')}")
    return df.merge(terr, on=["provincia_cgpj", "nombre_cgpj"], how="left")


def sin_conflictos(df: pd.DataFrame, clave: list[str], nombre: str) -> pd.DataFrame:
    d = df.drop(columns=["lote"], errors="ignore").drop_duplicates()
    dup = d.duplicated(clave, keep=False)
    if dup.any():
        raise SystemExit(f"Valores contradictorios entre lotes en {nombre}: {d.loc[dup, clave].head(10).to_dict('records')}")
    return d


def main(carpeta: Path) -> None:
    filas = leer(carpeta, "jurisflow_filas_*.csv")
    if filas.empty:
        raise SystemExit(f"No hay ficheros jurisflow_filas_*.csv en {carpeta}")
    filas = asignar_ine(filas)
    for c in CAMPOS:
        filas[c] = pd.to_numeric(filas[c], errors="coerce")
    incid = []
    # Mercantil: sumar si hay varias filas propias en la misma ficha
    merc = filas[filas["area"] == "mercantil"]
    varias = merc.groupby(["provincia", "periodo"]).size()
    for (p, per), n in varias[varias > 1].items():
        incid.append({"provincia": p, "periodo": per, "incidencia": f"{n} filas de Mercantil sumadas"})
    merc = merc.groupby(["provincia", "periodo"], as_index=False).agg(
        {**{c: lambda s: s.sum(min_count=1) for c in CAMPOS}, "fecha_informe": "first"}).assign(area="mercantil")
    resto = filas[filas["area"] != "mercantil"].drop(columns=["fila"])
    base = pd.concat([resto, merc], ignore_index=True)
    base = sin_conflictos(base[["provincia", "periodo", "area"] + CAMPOS + ["fecha_informe"]], ["provincia", "periodo", "area"], "filas")
    # Fichas sin juzgados de lo Mercantil → 0 con marca
    fichas = base[base["area"] == "civil"][["provincia", "periodo", "fecha_informe"]]
    m = fichas.merge(base[base["area"] == "mercantil"][["provincia", "periodo"]], how="left", indicator=True)
    faltan = m[m["_merge"] == "left_only"].drop(columns="_merge")
    base = pd.concat([base, faltan.assign(area="mercantil", **{c: 0.0 for c in CAMPOS})], ignore_index=True)
    mm = base["area"] == "mercantil"
    cero = mm & base["organos"].fillna(0).eq(0) & base[["pend_ini", "ingresados", "resueltos", "pend_fin"]].isna().all(axis=1)
    base.loc[cero, ["pend_ini", "ingresados", "resueltos", "pend_fin"]] = 0.0
    base["sin_organos"] = (mm & base["organos"].fillna(0).eq(0)).astype(int)
    # Otras áreas con «-» (sin órganos): se dejan vacías y se anotan
    for _, r in base[~mm & base["ingresados"].isna()].iterrows():
        incid.append({"provincia": r.provincia, "periodo": r.periodo, "incidencia": f"{r.area} sin datos en la ficha"})

    out = ROOT / "data" / "raw" / "cgpj"
    out.mkdir(parents=True, exist_ok=True)
    cols = ["provincia", "periodo"] + CAMPOS + ["fecha_informe"]
    for area in AREAS:
        a = base[base["area"] == area].copy()
        tri = a[a["periodo"].str.fullmatch(r"\d{4}T[1-4]")].sort_values(["provincia", "periodo"])
        anu = a[a["periodo"].str.fullmatch(r"\d{4}A")].assign(periodo=lambda d: d["periodo"].str[:4] + "T1T4").sort_values(["provincia", "periodo"])
        tri[cols + (["sin_organos"] if area == "mercantil" else [])].to_csv(out / f"cgpj_{area}.csv", index=False, float_format="%.0f")
        anu[cols].to_csv(out / f"cgpj_{area}_anual.csv", index=False, float_format="%.0f")
        print(f"cgpj_{area}.csv: {len(tri)} filas · {tri['provincia'].nunique()} provincias · anual: {len(anu)}")
    det = leer(carpeta, "jurisflow_detalle_*.csv")
    if not det.empty:
        det = asignar_ine(det).drop(columns=["lote"]).drop_duplicates()
        det.to_csv(out / "cgpj_detalle_filas.csv", index=False)
    man = leer(carpeta, "jurisflow_manifest_*.csv")
    if not man.empty:
        man = asignar_ine(man).drop(columns=["lote"]).drop_duplicates(["provincia", "periodo", "sha256"])
        man.to_csv(ROOT / "data" / "raw" / "manifest_cgpj.csv", index=False)
    err = leer(carpeta, "jurisflow_errores_*.csv")
    if not err.empty:
        err = asignar_ine(err)
        incid += [{"provincia": r.provincia, "periodo": r.periodo, "incidencia": r.motivo} for _, r in err.iterrows()]
    pd.DataFrame(incid, columns=["provincia", "periodo", "incidencia"]).drop_duplicates().to_csv(out / "incidencias.csv", index=False)
    faltan_prov = sorted(set(PROVINCIAS) - set(base["provincia"]))
    print(f"Provincias con datos: {base['provincia'].nunique()} de 52." + (f" Faltan: {[PROVINCIAS[p] for p in faltan_prov]}" if faltan_prov else ""))
    print(f"Incidencias: {len(incid)} (ver data/raw/cgpj/incidencias.csv)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "extraccion")
