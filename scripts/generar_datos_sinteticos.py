"""Genera datos SINTÉTICOS de 52 provincias para probar la escala del pipeline (no son datos reales).

    python scripts/generar_datos_sinteticos.py <carpeta_destino>

Copia el proyecto en <carpeta_destino> y sustituye data/raw por series inventadas: cada
provincia toma una serie real de la Comunitat Valenciana, la escala y le añade ruido. Sirve
solo para medir tiempos y detectar fallos con 208 series; sus métricas no significan nada.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from jurisflow.provincias import CATALOGO  # noqa: E402


def main(dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(ROOT, dest, ignore=shutil.ignore_patterns(".git", "models", "__pycache__", ".pytest_cache", "node_modules"))
    (dest / "models").mkdir()
    rng = np.random.default_rng(42)
    origen = {a: pd.read_csv(ROOT / "data/raw/cgpj" / f"cgpj_{a}.csv", dtype={"provincia": str}) for a in ["social", "mercantil", "contencioso", "civil"]}
    epa = pd.read_csv(ROOT / "data/raw/ine/epa_65349_cv.csv", dtype={"provincia": str})
    fuentes = ["03", "12", "46"]
    out = {a: [] for a in origen}
    out_epa = []
    for i, cod in enumerate(CATALOGO["provincia"]):
        f = fuentes[i % 3]
        k = float(np.exp(rng.normal(-0.8, 0.7)))  # tamaño relativo de la provincia
        sin_merc = i % 9 == 8  # algunas provincias sin juzgados de lo Mercantil
        for a, d in origen.items():
            s = d[d.provincia == f].copy()
            s["provincia"] = cod
            ruido = np.exp(rng.normal(0, 0.06, len(s)))
            for c in ["pend_ini", "ingresados", "resueltos", "pend_fin"]:
                s[c] = np.round(s[c] * k * ruido).astype(int)
            s["organos"] = np.maximum(1, np.round(s["organos"] * k)).astype(int)
            if a == "mercantil":
                s["sin_organos"] = 0
                if sin_merc:
                    s[["organos", "pend_ini", "ingresados", "resueltos", "pend_fin"]] = 0
                    s["sin_organos"] = 1
            out[a].append(s)
        e = epa[epa.provincia == f].copy()
        e["provincia"] = cod
        e[["tasa_actividad", "tasa_paro", "tasa_empleo"]] = (e[["tasa_actividad", "tasa_paro", "tasa_empleo"]] + rng.normal(0, 1)).clip(0, 100).round(2)
        out_epa.append(e)
    # Civil sintético = civil sin mercantil fuente + mercantil sintético (respeta TOTAL ⊇ Mercantil)
    for a, frames in out.items():
        d = pd.concat(frames, ignore_index=True)
        if a == "civil":
            m = pd.concat(out["mercantil"], ignore_index=True).set_index(["provincia", "periodo"])
            d = d.set_index(["provincia", "periodo"])
            for c in ["pend_ini", "ingresados", "resueltos", "pend_fin"]:
                d[c] = d[c] + m[c].reindex(d.index).fillna(0).astype(int)
            d = d.reset_index()
        d.to_csv(dest / "data/raw/cgpj" / f"cgpj_{a}.csv", index=False)
    pd.concat(out_epa).to_csv(dest / "data/raw/ine/epa_65349.csv", index=False)
    print(f"Datos sintéticos de {len(CATALOGO)} provincias en {dest}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
