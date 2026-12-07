"""Ejecuta todo el flujo: ETL → backtest → selección → previsión → artefactos.

    python -m jurisflow.pipeline

Escribe en models/ los CSV que lee la app y en docs/resultados.md el informe.
"""
from __future__ import annotations

import json
import warnings
from datetime import date

import numpy as np
import pandas as pd

from . import data as D
from . import models as M
from . import radar as R
from .indicators import add_indicators

warnings.filterwarnings("ignore")
OUT = D.ROOT / "models"
DOCS = D.ROOT / "docs"
CANDIDATOS = ["Seasonal Naive", "Ridge (judicial)", "Ridge (judicial + EPA)", "HGB (judicial + EPA)", "SARIMA", M.ENSEMBLE]


def pend_backtest(preds: pd.DataFrame, panel: pd.DataFrame, modelo: str) -> pd.DataFrame:
    """Evalúa la pendencia encadenando el balance con ingresos y resoluciones previstos."""
    d = preds[preds["modelo"] == modelo]
    wide = d.pivot_table(index=["provincia", "area", "origen", "h"], columns="var", values="y_pred").reset_index()
    stock = panel.set_index(["provincia", "area", "q"])["pend_fin"]
    rows = []
    for (p, a, o), g in wide.groupby(["provincia", "area", "origen"]):
        g = g.set_index("h")
        if not {1, 2}.issubset(g.index) or g[["ingresados", "resueltos"]].isna().any().any():
            continue
        p0 = stock.get((p, a, o), np.nan)
        if np.isnan(p0):
            continue
        path = R.balance_pendencia(p0, g.loc[[1, 2], "ingresados"], g.loc[[1, 2], "resueltos"])
        for h, val in zip((1, 2), path):
            real = stock.get((p, a, o + h), np.nan)
            if not np.isnan(real):
                rows.append({"provincia": p, "area": a, "origen": o, "h": h, "objetivo_q": o + h,
                             "pend_real": real, "pend_pred": val, "pend_persist": p0, "pend_t": p0})
    out = pd.DataFrame(rows)
    out["split"] = out["objetivo_q"].map(M.split_label)
    return out


def main() -> dict:
    OUT.mkdir(exist_ok=True)
    DOCS.mkdir(exist_ok=True)
    panel = D.build_panel()
    D.save_processed(panel)
    ind = add_indicators(panel)
    last = panel.loc[panel["publicado"], "q"].max()

    preds = M.run_backtests(panel)
    preds.to_csv(OUT / "backtest_predicciones.csv", index=False)
    met = M.metrics(preds, by=("split", "var", "h", "modelo"))
    met.to_csv(OUT / "metricas_global.csv", index=False)
    met_area = M.metrics(preds, by=("split", "area", "var", "h", "modelo"))
    met_area.to_csv(OUT / "metricas_por_area.csv", index=False)

    # Selección SOLO con validación: menor WAPE medio (ingresados+resueltos, h=1,2).
    val = met[(met["split"] == "validacion") & met["modelo"].isin(CANDIDATOS)]
    ranking = val.groupby("modelo")["WAPE_%"].mean().sort_values()
    elegido = ranking.index[0]
    spec = next((s for s in M.SPECS if s.nombre == elegido), elegido)

    qtab = M.residual_quantiles(preds, elegido)
    qtab.to_csv(OUT / "cuantiles_error.csv", index=False)

    # Cobertura del intervalo 80 % en test
    tst = preds[(preds["modelo"] == elegido) & (preds["split"] == "test")].merge(qtab, on=["var", "h"])
    lo = np.exp(M._log(tst["y_pred"]) + tst["lo"]) - M.EPS
    hi = np.exp(M._log(tst["y_pred"]) + tst["hi"]) - M.EPS
    cobertura = float(((tst["y_true"] >= lo) & (tst["y_true"] <= hi)).mean())

    # Pendencia
    pb = pend_backtest(preds, panel, elegido)
    pb_sn = pend_backtest(preds, panel, "Seasonal Naive")
    pend_rows = []
    for name, d, col in [(elegido, pb, "pend_pred"), ("Seasonal Naive (balance)", pb_sn, "pend_pred"), ("Persistencia del stock", pb, "pend_persist")]:
        for (sp, h), g in d.groupby(["split", "h"]):
            e = g[col] - g["pend_real"]
            pend_rows.append({"split": sp, "h": h, "modelo": name, "n": len(g), "MAE": e.abs().mean(),
                              "RMSE": np.sqrt((e ** 2).mean()), "WAPE_%": 100 * e.abs().sum() / g["pend_real"].sum()})
    pend_met = pd.DataFrame(pend_rows)
    pend_met.to_csv(OUT / "metricas_pendencia.csv", index=False)

    # Señales de demanda: ¿acierta el Radar la dirección frente al mismo trimestre del año anterior?
    ing = preds[(preds["modelo"] == elegido) & (preds["var"] == "ingresados")]
    sig = []
    for sp, g in ing.groupby("split"):
        s = R.direction_scores(R.senal_demanda(g["y_true"], g["sn"]), R.senal_demanda(g["y_pred"], g["sn"]))
        sig.append(s.assign(split=sp))
    sig = pd.concat(sig, ignore_index=True)
    sig.to_csv(OUT / "senales_demanda.csv", index=False)

    # Previsión real desde el último trimestre publicado
    fc = M.forecast(panel, spec, qtab)
    fc_sn = M.forecast(panel, next(s for s in M.SPECS if s.nombre == "Seasonal Naive"))
    fc["modelo"] = elegido
    fc["sn_pred"] = fc_sn["y_pred"].to_numpy()
    fc.to_csv(OUT / "prevision.csv", index=False)

    meta = {
        "generado": date.today().isoformat(),
        "ultimo_trimestre_publicado": str(last).replace("Q", "T"),
        "fecha_publicacion_ultimo": str(panel.loc[panel["q"] == last, "fecha_informe"].max().date()),
        "modelo_elegido": elegido,
        "ranking_validacion_WAPE": ranking.round(2).to_dict(),
        "cobertura_intervalo_80_test": round(cobertura, 3),
        "train": f"hasta {str(M.TRAIN_END).replace('Q', 'T')}",
        "validacion": "2023T1–2024T4",
        "test": f"2025T1–{str(last).replace('Q', 'T')}",
    }
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    write_report(meta, met, met_area, pend_met, sig, D.quality_report(panel), ind)
    return meta


def _fmt(df: pd.DataFrame) -> str:
    return df.to_markdown(index=False, floatfmt=".1f")


def write_report(meta, met, met_area, pend_met, sig, quality, ind):
    el = meta["modelo_elegido"]
    g = met[met["modelo"].isin(["Seasonal Naive", "Persistencia", "Ridge (judicial)", "Ridge (judicial + EPA)", "HGB (judicial + EPA)", "SARIMA", M.ENSEMBLE])]
    piv = lambda sp: g[g["split"] == sp].pivot_table(index="modelo", columns=["var", "h"], values="WAPE_%").round(1)  # noqa: E731
    a = met_area[(met_area["split"] == "test") & met_area["modelo"].isin(["Seasonal Naive", el])]
    a = a.pivot_table(index=["area", "var", "h"], columns="modelo", values="WAPE_%").round(1).reset_index()
    a["mejora_vs_SN_pp"] = (a["Seasonal Naive"] - a[el]).round(1)
    pm = pend_met.pivot_table(index="modelo", columns=["split", "h"], values="WAPE_%").round(2)
    lines = [
        "# JurisFlow · Resultados del prototipo",
        "",
        f"Generado el {meta['generado']}. Último trimestre publicado por el CGPJ: **{meta['ultimo_trimestre_publicado']}** "
        f"(ficha publicada el {meta['fecha_publicacion_ultimo']}).",
        "",
        "## Datos",
        "",
        "Fichas provinciales trimestrales del CGPJ (2013T1–2026T2) para Alicante, Castellón y Valencia y cuatro áreas, "
        "más tasas de paro, empleo y actividad de la EPA (INE, tabla 65349). El CGPJ no publicó 2019T2: queda como hueco, no como cero.",
        "",
        _fmt(quality),
        "",
        "## Diseño de la evaluación",
        "",
        f"Entrenamiento {meta['train']}, validación {meta['validacion']}, test {meta['test']}. Origen expansivo: en cada "
        "trimestre de origen el modelo se reentrena solo con objetivos ya observados. El modelo se elige **solo con validación**; "
        "el test no se usa para elegir.",
        "",
        "Métrica principal: WAPE (error absoluto total / volumen real, en %). También se guardan MAE y RMSE en `models/`.",
        "",
        "## Ingresados y resueltos · WAPE % (todas las series)",
        "",
        "### Validación (2023–2024)",
        "",
        piv("validacion").to_markdown(),
        "",
        "### Test (2025–último dato)",
        "",
        piv("test").to_markdown(),
        "",
        f"Ranking en validación (WAPE medio): {meta['ranking_validacion_WAPE']}. **Modelo elegido: {el}.**",
        "",
        "## Test por área: modelo elegido frente a Seasonal Naive",
        "",
        _fmt(a),
        "",
        "Valores positivos en `mejora_vs_SN_pp` = el modelo mejora a la referencia.",
        "",
        "## Pendencia (balance encadenado, ajustes = 0) · WAPE %",
        "",
        pm.to_markdown(),
        "",
        "## Señales de demanda del Radar (dirección vs. mismo trimestre del año anterior, umbral ±5 %)",
        "",
        _fmt(sig),
        "",
        f"Cobertura empírica del intervalo del 80 % en test: **{meta['cobertura_intervalo_80_test']:.0%}** "
        "(calibrado con los errores de validación).",
        "",
        "## Lectura honesta",
        "",
        "- Los datos económicos (EPA) **no mejoran** al modelo con solo historial judicial en validación. Se documenta y se conserva el modelo más sencillo.",
        "- **SARIMA** (un modelo por serie, log, diferencia estacional anual, intervención en 2020T2, órdenes elegidos por AIC en cada origen) supera a Ridge en validación, y la **media de Ridge y SARIMA** es aún mejor: combina un modelo conjunto de las 12 series con uno específico de cada serie.",
        "- 2025 contiene una ruptura estructural: la LO 1/2025 (requisito de MASC previo y tribunales de instancia). En civil se ve un pico de entradas en 2025T1 y una caída en 2025T3. Ningún modelo entrenado con el pasado puede anticiparla; por eso el test es más duro que la validación.",
        "- Donde el modelo no mejora a la Seasonal Naive, la app lo indica y el usuario puede ver ambas previsiones.",
        "- Las previsiones son agregadas por provincia y área; no dicen nada de expedientes concretos.",
    ]
    (DOCS / "resultados.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    print(json.dumps(main(), ensure_ascii=False, indent=2))
