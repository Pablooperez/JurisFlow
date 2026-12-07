"""Evaluación ciega: compara una previsión congelada con los datos publicados después.

El periodo 2025–2026 ya se inspeccionó durante el desarrollo, así que no sirve como prueba
independiente. La primera evaluación ciega real es el primer trimestre publicado DESPUÉS de
congelar la previsión (2026T3 para la ejecución del 7-dic-2026).

Uso, cuando el CGPJ publique nuevos trimestres:
  1. Copia la carpeta de la ejecución congelada (models/runs/<run_id>/) en un lugar seguro.
  2. Actualiza data/raw/cgpj/ con el extractor (no vuelvas a ejecutar el pipeline sobre esa carpeta).
  3. python scripts/evaluar_ciego.py models/runs/<run_id>
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from jurisflow.data import build_panel  # noqa: E402


def main(run_dir: Path) -> None:
    fc = pd.read_csv(run_dir / "prevision_flujos.csv", dtype={"provincia": str})
    pe = pd.read_csv(run_dir / "prevision_pendencia.csv", dtype={"provincia": str})
    panel = build_panel()
    real = panel[panel["publicado"]].assign(objetivo_q=lambda d: d["q"].astype(str))
    d = fc.merge(real[["provincia", "area", "objetivo_q", "ingresados", "resueltos"]], on=["provincia", "area", "objetivo_q"])
    if d.empty:
        print("Todavía no hay ningún trimestre previsto con dato publicado. Vuelve a intentarlo tras la próxima publicación del CGPJ.")
        return
    d["y_true"] = np.where(d["var"] == "ingresados", d["ingresados"], d["resueltos"])
    rows = []
    for (var, h), g in d.groupby(["var", "h"]):
        for nombre, col in [("Modelo elegido", "y_pred"), ("Seasonal Naive", "sn"), ("Persistencia", "persist")]:
            e = g[col] - g["y_true"]
            rows.append({"var": var, "h": h, "metodo": nombre, "n": len(g), "WAPE_%": 100 * e.abs().sum() / g["y_true"].sum(),
                         "cobertura_80_%": 100 * ((g["y_true"] >= g["y_lo"]) & (g["y_true"] <= g["y_hi"])).mean() if nombre == "Modelo elegido" else np.nan})
    out = pd.DataFrame(rows)
    p = pe.merge(real[["provincia", "area", "objetivo_q", "pend_fin"]], on=["provincia", "area", "objetivo_q"])
    if not p.empty:
        e = p["P_pred"] - p["pend_fin"]
        print(f"Pendencia: WAPE {100 * e.abs().sum() / p['pend_fin'].sum():.2f} % (n={len(p)}); "
              f"persistencia {100 * (p['P_t'] - p['pend_fin']).abs().sum() / p['pend_fin'].sum():.2f} %; "
              f"cobertura 80 %: {100 * ((p['pend_fin'] >= p['P_lo']) & (p['pend_fin'] <= p['P_hi'])).mean():.0f} %")
    print(out.round(2).to_string(index=False))
    out.to_csv(run_dir / "evaluacion_ciega.csv", index=False)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
