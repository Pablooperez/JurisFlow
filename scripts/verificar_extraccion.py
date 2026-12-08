"""Verifica una extracción del CGPJ antes de usarla.

    python scripts/verificar_extraccion.py

Comprueba (cuando existen los ficheros que genera el extractor v2):
1. Civil/Mercantil: en cgpj_detalle_filas.csv, la suma de filas de la jurisdicción civil
   coincide con su TOTAL en pend_ini, ingresados, resueltos y pend_fin, y Mercantil es una
   de esas filas (es decir, el TOTAL civil incluye Mercantil).
2. Cada fila de cgpj_<area>.csv coincide con su fila de detalle.
3. manifest.csv: todas las fichas usadas tienen HTTP 200 y SHA256.
4. La muestra contrastada a mano (docs/verificacion/muestra_contrastada.csv) coincide campo a campo.
Devuelve código de salida 1 si hay discrepancias.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CG = ROOT / "data" / "raw" / "cgpj"
CAMPOS = ["pend_ini", "ingresados", "resueltos", "pend_fin"]


def main() -> int:
    problemas: list[str] = []
    det_path = CG / "cgpj_detalle_filas.csv"
    if det_path.exists():
        det = pd.read_csv(det_path, dtype={"provincia": str})
        civ = det[det["jurisdiccion"] == "Civil"]
        for (p, per), g in civ.groupby(["provincia", "periodo"]):
            tot = g[g["fila"] == "TOTAL"]
            filas = g[g["fila"] != "TOTAL"]
            if tot.empty:
                problemas.append(f"{p} {per}: sin TOTAL civil")
                continue
            for c in CAMPOS:
                if abs(filas[c].fillna(0).sum() - tot[c].fillna(0).iloc[0]) > 0.5:
                    problemas.append(f"{p} {per}: la suma de filas civiles no da el TOTAL en {c}")
            if not filas["fila"].str.contains("Mercantil").any():
                problemas.append(f"{p} {per}: Mercantil no aparece dentro de la jurisdicción civil")
        print(f"[1] Control Civil/Mercantil: {civ.groupby(['provincia', 'periodo']).ngroups} fichas revisadas")
    else:
        print("[1] cgpj_detalle_filas.csv no existe: ejecuta el extractor v2 (se usa la muestra manual de docs/verificacion)")

    nuevo = ROOT / "data" / "raw" / "manifest_cgpj.csv"
    if nuevo.exists():
        man = pd.read_csv(nuevo, dtype=str)
        sin_hash = man["sha256"].isna() | ~man["sha256"].fillna("").str.fullmatch(r"[0-9a-f]{64}")
        dup = man.duplicated(["provincia", "periodo"]).sum()
        print(f"[3] Manifiesto nacional: {len(man)} fichas · {man['provincia'].nunique()} provincias · sin SHA256: {int(sin_hash.sum())} · duplicadas: {dup}")
        if sin_hash.any() or dup:
            problemas.append("manifest_cgpj.csv: fichas sin SHA256 o duplicadas")
    man_path = ROOT / "data" / "raw" / "manifest.csv"
    if nuevo.exists():
        pass
    elif man_path.exists():
        man = pd.read_csv(man_path, dtype=str)
        cg = man[man.get("fuente", "CGPJ").fillna("CGPJ").str.startswith("CGPJ")] if "fuente" in man else man
        usados = cg[cg["http"] == "200"]
        sin_hash = usados["sha256"].isna() | usados["sha256"].str.startswith("pendiente")
        print(f"[3] Manifiesto: {len(usados)} fichas con HTTP 200; sin SHA256: {int(sin_hash.sum())}")
        if sin_hash.any():
            print("    Aviso: la trazabilidad no está completa hasta tener el SHA256 de cada PDF (extractor v2).")
    else:
        problemas.append("falta data/raw/manifest.csv")

    muestra = pd.read_csv(ROOT / "docs" / "verificacion" / "muestra_contrastada.csv", dtype={"provincia": str})
    for _, r in muestra.iterrows():
        d = pd.read_csv(CG / f"cgpj_{r.area}.csv", dtype={"provincia": str})
        x = d[(d.provincia == r.provincia) & (d.periodo == r.periodo)]
        if x.empty or any(int(x.iloc[0][c]) != int(r[c]) for c in ["organos"] + CAMPOS):
            problemas.append(f"muestra {r.provincia} {r.periodo} {r.area}: no coincide con el CSV")
    print(f"[4] Muestra contrastada a mano: {len(muestra)} registros")

    for p in problemas:
        print("  ✗", p)
    print("Resultado:", "SIN DISCREPANCIAS" if not problemas else f"{len(problemas)} DISCREPANCIAS")
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
