"""Ejecuta todo el flujo y publica una versión coherente de resultados.

    python -m jurisflow.pipeline [--fecha-emision AAAA-MM-DD]

1. ETL validado y disponibilidad a la fecha de emisión.
2. Backtest de flujos (h = 1…4), selección por objetivo, ablación EPA/reforma.
3. Pendencia: balance con variantes de ajuste, modelo directo, persistencia, combinación.
4. Radar (umbral ajustado en validación), ETA evaluado, incertidumbre por trayectorias.
5. Previsión desde el último dato publicado, con explicación de cada componente.
Todo se escribe en models/runs/<run_id>/ y solo al terminar se copia a models/ junto con
run_manifest.json (hashes de entradas y salidas). La app se niega a mezclar versiones.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import time
from datetime import date, datetime
from importlib.metadata import version

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from . import data as D
from . import models as M
from . import radar as R
from . import stock as S
from . import trayectorias as T
from .indicators import add_indicators, meses_equivalentes

OUT = D.ROOT / "models"
DOCS = D.ROOT / "docs"
lab = lambda q: str(q).replace("Q", "T")  # noqa: E731


def sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def estado_periodo(q: pd.Period, fecha: pd.Timestamp) -> str:
    if q.end_time < fecha:
        return "terminado sin publicar (nowcast)"
    if q.start_time <= fecha:
        return "en curso"
    return "futuro"


# ── Radar: evaluación ─────────────────────────────────────────────────────────
def radar_table(flow_sel: pd.DataFrame) -> pd.DataFrame:
    """Ingresos acumulados t+1…t+h (previstos, reales y referencia del año anterior)."""
    d = flow_sel[flow_sel["var"] == "ingresados"].sort_values("h")
    rows = []
    for (p, a, o), g in d.groupby(["provincia", "area", "origen"]):
        g = g.set_index("h")
        acc_p = acc_t = acc_r = 0.0
        for h in M.HORIZONS:
            if h not in g.index:
                break
            acc_p += g.at[h, "y_pred"]
            acc_t += g.at[h, "y_true"]
            acc_r += g.at[h, "sn"]
            rows.append({"provincia": p, "area": a, "origen": o, "h": h, "objetivo_q": o + h, "split": g.at[h, "split"],
                         "pred_acum": acc_p, "real_acum": acc_t, "ref_acum": acc_r})
    t = pd.DataFrame(rows)
    t["clase_real"] = R.clasificar(R._ratio(t["real_acum"], t["ref_acum"]), R.UMBRAL_EPISODIO)
    return t


def radar_evaluation(flow_sel: pd.DataFrame, panel: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    t = radar_table(flow_sel)
    t["r_pred"] = R._ratio(t["pred_acum"], t["ref_acum"])
    # Errores del acumulado en validación → rango para «Incierto»
    t["lerr"] = M._log(t["real_acum"]) - M._log(t["pred_acum"])
    qerr = t[t["split"] == "validacion"].groupby("h")["lerr"].quantile([0.1, 0.9]).unstack()
    t["lo"] = M._unlog(M._log(t["pred_acum"]) + t["h"].map(qerr[0.1]))
    t["hi"] = M._unlog(M._log(t["pred_acum"]) + t["h"].map(qerr[0.9]))
    # 1) Clasificación por predicción continua: umbral por h elegido en validación (macro-F1)
    umbral = {}
    for h, g in t[t["split"] == "validacion"].groupby("h"):
        sc = {u: R.macro_f1(g["clase_real"], R.clasificar(g["r_pred"], u)) for u in R.UMBRALES_CANDIDATOS}
        umbral[h] = max(sc, key=sc.get)
    t["clase_continua"] = [R.clasificar([r], umbral[h])[0] for r, h in zip(t["r_pred"], t["h"])]
    t["clase_continua_incierto"] = [R.senal_demanda([p], [rf], umbral[h], [lo], [hi])[0]
                                    for p, rf, h, lo, hi in zip(t["pred_acum"], t["ref_acum"], t["h"], t["lo"], t["hi"])]
    # 2) Clasificación directa (logística multinomial) con las variables del modelo
    t["clase_directa"] = "Sin datos"
    for h in M.HORIZONS:
        sup = M.make_supervised(panel, "ingresados", h)
        cols = M.feature_cols(sup)
        idx = t["h"] == h
        sub = t[idx].merge(sup[["provincia", "area", "origen"] + cols], on=["provincia", "area", "origen"], how="left")
        preds = []
        for o, g in sub.groupby("origen"):
            tr = t[(t["h"] == h) & (t["objetivo_q"] <= o)].merge(sup[["provincia", "area", "origen"] + cols], on=["provincia", "area", "origen"])
            tr = tr[tr["clase_real"] != "Sin datos"]
            if tr["clase_real"].nunique() < 2:
                preds.append(pd.Series("Sin datos", index=g.index))
                continue
            clf = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=2000, C=0.5))
            clf.fit(tr[cols], tr["clase_real"])
            preds.append(pd.Series(clf.predict(g[cols]), index=g.index))
        t.loc[idx, "clase_directa"] = pd.concat(preds).sort_index().to_numpy() if preds else "Sin datos"
    # Puntuaciones
    rows, conf = [], []
    for (sp, h), g in t[t["split"] != "train"].groupby(["split", "h"]):
        for enfoque, col in [("Continua (umbral ajustado)", "clase_continua"), ("Continua + Incierto", "clase_continua_incierto"),
                             ("Directa (logística)", "clase_directa"), ("Continua (umbral fijo 5 %)", None)]:
            pred = R.clasificar(g["r_pred"], 0.05) if col is None else g[col]
            s = R.direction_scores(g["clase_real"], pred)
            s["macro_F1"] = R.macro_f1(g["clase_real"], pred)
            rows.append(s.assign(split=sp, h=h, enfoque=enfoque))
            c = R.confusion(g["clase_real"], pred).stack().rename("n").reset_index()
            conf.append(c.assign(split=sp, h=h, enfoque=enfoque))
    scores = pd.concat(rows, ignore_index=True)
    val = scores[scores["split"] == "validacion"].groupby("enfoque")["macro_F1"].mean()
    elegido = val[val.index != "Continua + Incierto"].idxmax()
    info = {"umbral_por_h": umbral, "enfoque_elegido": elegido, "macroF1_validacion": val.round(3).to_dict(),
            "cuantiles_error_acumulado": {int(h): [float(qerr.loc[h, 0.1]), float(qerr.loc[h, 0.9])] for h in qerr.index}}
    return scores, pd.concat(conf, ignore_index=True), info


# ── ETA: evaluación ───────────────────────────────────────────────────────────
def eta_evaluation(stock_sel: pd.DataFrame, flow_sel: pd.DataFrame, panel: pd.DataFrame) -> pd.DataFrame:
    res = flow_sel[flow_sel["var"] == "resueltos"][["provincia", "area", "origen", "h", "y_pred", "y_true"]]
    d = stock_sel.merge(res, on=["provincia", "area", "origen", "h"])
    ind = add_indicators(panel).set_index(["provincia", "area", "q"])["eta_meses"]
    d["eta_real"] = meses_equivalentes(d["P_true"], d["y_true"])
    d["eta_pred"] = meses_equivalentes(d["P_pred"], d["y_pred"])
    d["eta_persist"] = [ind.get((p, a, o), np.nan) for p, a, o in zip(d["provincia"], d["area"], d["origen"])]
    d["eta_estacional"] = [ind.get((p, a, q - 4), np.nan) for p, a, q in zip(d["provincia"], d["area"], d["objetivo_q"])]
    rows = []
    for (sp, h), g in d.groupby(["split", "h"]):
        for nombre, col in [("Modelo (stock y resoluciones previstos)", "eta_pred"), ("Persistencia del ETA", "eta_persist"),
                            ("ETA del mismo trimestre del año anterior", "eta_estacional")]:
            e = (g[col] - g["eta_real"]).abs()
            rows.append({"split": sp, "h": h, "metodo": nombre, "n": int(e.notna().sum()), "MAE_meses": e.mean()})
    return pd.DataFrame(rows)


# ── Cobertura de intervalos ───────────────────────────────────────────────────
def coverage_flows(resid: pd.DataFrame, qt: pd.DataFrame) -> pd.DataFrame:
    d = resid[resid["split"] == "diagnostico"].merge(qt, on=["var", "h", "area"], how="left")
    d["lo_v"] = M._unlog(M._log(d["y_pred"]) + d["lo"])
    d["hi_v"] = M._unlog(M._log(d["y_pred"]) + d["hi"])
    d["dentro"] = (d["y_true"] >= d["lo_v"]) & (d["y_true"] <= d["hi_v"])
    d["anchura_rel_%"] = 100 * (d["hi_v"] - d["lo_v"]) / np.maximum(d["y_pred"], 1.0)
    return d.groupby(["var", "h", "area"]).agg(n=("dentro", "size"), cobertura_80=("dentro", "mean"),
                                               anchura_media_rel_pct=("anchura_rel_%", "mean")).reset_index()


def coverage_stock(flow_sel: pd.DataFrame, panel: pd.DataFrame, vecs: list[dict]) -> pd.DataFrame:
    d = flow_sel[flow_sel["split"] == "diagnostico"]
    wide = d.pivot_table(index=["provincia", "area", "origen", "h"], columns="var", values="y_pred")
    P = panel.set_index(["provincia", "area", "q"])["pend_fin"]
    rows = []
    for (p, a, o), g in wide.groupby(level=[0, 1, 2]):
        hs = [h for h in M.HORIZONS if (p, a, o, h) in g.index]
        hs = [h for i, h in enumerate(hs) if h == i + 1]
        if not hs or not np.isfinite(P.get((p, a, o), np.nan)):
            continue
        gp = g.loc[[(p, a, o, h) for h in hs]]
        tr = T.simulate(P[(p, a, o)], gp["ingresados"].to_numpy(), gp["resueltos"].to_numpy(), vecs, a)
        b = T.bands(tr["stock"])
        for i, h in enumerate(hs):
            real = P.get((p, a, o + h), np.nan)
            if np.isfinite(real):
                denom = max(float(b[1, i]), 1.0)
                rows.append({"h": h, "area": a, "dentro": b[0, i] <= real <= b[2, i], "anchura_rel_%": 100 * (b[2, i] - b[0, i]) / denom})
    r = pd.DataFrame(rows)
    return r.groupby("h").agg(n=("dentro", "size"), cobertura_80=("dentro", "mean"), anchura_media_rel_pct=("anchura_rel_%", "mean")).reset_index()


# ── Principal ─────────────────────────────────────────────────────────────────
def main(fecha_emision: str | None = None) -> dict:
    t0 = time.time()
    fecha = pd.Timestamp(fecha_emision or date.today().isoformat())
    entradas = sorted((D.RAW).rglob("*.csv"))
    in_hash = hashlib.sha256("".join(sha256(p) for p in entradas).encode()).hexdigest()
    run_id = f"{datetime.now():%Y%m%d-%H%M%S}-{in_hash[:8]}"
    run_dir = OUT / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    panel_todo = D.build_panel(fecha_emision=fecha)
    D.save_processed(panel_todo)
    panel = panel_todo[panel_todo["modelable"]].copy()  # excluye Mercantil donde no hay juzgados
    last = panel.loc[panel["publicado"], "q"].max()

    # Flujos
    sar_log: list = []
    preds = M.rolling_backtest(panel, specs=[M.SPEC[n] for n in M.CANDIDATOS] + M.ABLATION, sarima_log=sar_log)
    preds.to_csv(run_dir / "backtest_predicciones.csv", index=False)
    pd.DataFrame(sar_log).to_csv(run_dir / "sarima_ajustes.csv", index=False)
    met = M.metrics(preds, by=("split", "var", "h", "modelo"))
    met.to_csv(run_dir / "metricas_global.csv", index=False)
    M.metrics(preds, by=("split", "area", "var", "h", "modelo")).to_csv(run_dir / "metricas_por_area.csv", index=False)
    sel = M.select_per_target(preds)
    sel.to_csv(run_dir / "seleccion_modelos.csv", index=False)
    M.select_min_wape(preds).to_csv(run_dir / "seleccion_regla_v2.csv", index=False)
    pesos = M.ensemble_weights(preds)  # pesos con todo lo ya observado: se usan para prever el futuro
    pesos.to_csv(run_dir / "pesos_ensamblado.csv", index=False)
    flow_sel = preds.merge(sel[["var", "h", "modelo"]], on=["var", "h", "modelo"])
    # Fiabilidad: ¿el modelo elegido en validación supera a la referencia en el diagnóstico?
    # (Se informa; NO se usa para volver a elegir, porque el diagnóstico ya no es ciego.)
    dg = met[met["split"] == "diagnostico"]
    fiab = []
    for _, r_ in sel.iterrows():
        w_el = dg.loc[(dg["var"] == r_["var"]) & (dg["h"] == r_["h"]) & (dg["modelo"] == r_["modelo"]), "WAPE_%"].iloc[0]
        w_sn = dg.loc[(dg["var"] == r_["var"]) & (dg["h"] == r_["h"]) & (dg["modelo"] == "Seasonal Naive"), "WAPE_%"].iloc[0]
        fiab.append({"var": r_["var"], "h": int(r_["h"]), "modelo": r_["modelo"], "WAPE_diag": round(w_el, 1),
                     "WAPE_diag_referencia": round(w_sn, 1), "supera_referencia": bool(w_el <= w_sn)})

    # Ablación EPA y reforma (mismas claves, mismos periodos)
    pares = [("Ridge (judicial)", "Ridge (judicial + EPA)"), ("Ridge (judicial)", "Ridge (judicial + EPA retardos 1,2,4)"),
             ("HGB (judicial)", "HGB (judicial + EPA)"), ("HGB (judicial)", "HGB (judicial + EPA retardos 1,2,4)"),
             ("Ridge (judicial)", "Ridge (judicial + reforma)"), ("Ridge (judicial)", "Ridge (judicial + nacional)"),
             ("CatBoost (judicial + nacional)", "CatBoost (judicial + nacional + EPA)")]
    abl = []
    p2 = preds.assign(periodo_reforma=np.where(preds["objetivo_q"] >= M.REFORMA_VIGOR, "tras la reforma", "antes de la reforma"))
    for base, alt in pares:
        d = p2[p2["modelo"].isin([base, alt])]
        for keys, g in d.groupby(["split", "periodo_reforma", "area", "var", "h"]):
            m = M.metrics(g, by=("modelo",)).set_index("modelo")
            if base in m.index and alt in m.index:
                abl.append(dict(zip(["split", "periodo_reforma", "area", "var", "h"], keys), base=base, alternativa=alt,
                                WAPE_base=m.at[base, "WAPE_%"], WAPE_alt=m.at[alt, "WAPE_%"], n=int(m.at[base, "n"]),
                                mejora_pp=m.at[base, "WAPE_%"] - m.at[alt, "WAPE_%"]))
    abl = pd.DataFrame(abl)
    abl.to_csv(run_dir / "ablacion_epa_reforma.csv", index=False)

    # Balance y ajustes (punto 06)
    aj = panel[panel["publicado"]][["provincia", "area", "periodo", "pend_ini", "pend_fin", "ajustes", "salto_stock", "cambio_no_explicado"]]
    aj.to_csv(run_dir / "balance_ajustes.csv", index=False)

    # Pendencia
    allp, stock_info = S.stock_backtest(flow_sel, panel)
    allp.to_csv(run_dir / "backtest_pendencia.csv", index=False)
    pend_met = S.stock_metrics(allp)
    pend_met.to_csv(run_dir / "metricas_pendencia.csv", index=False)
    stock_sel_tab = S.select_stock(allp)
    stock_sel_tab.to_csv(run_dir / "seleccion_pendencia.csv", index=False)
    stock_sel = allp.merge(stock_sel_tab[["h", "metodo"]], on=["h", "metodo"])

    # Radar
    rscores, rconf, rinfo = radar_evaluation(flow_sel, panel)
    rscores.to_csv(run_dir / "senales_demanda.csv", index=False)
    rconf.to_csv(run_dir / "radar_confusion.csv", index=False)
    ps = stock_sel.copy()
    ps["real"] = R.senal_pendencia(ps["P_t"], ps["P_true"])
    ps["pred"] = R.senal_pendencia(ps["P_t"], ps["P_pred"])
    pscores = pd.concat([R.direction_scores(g["real"], g["pred"], ("Aumento de presión", "Margen para recuperación")).assign(split=sp, h=h)
                         for (sp, h), g in ps.groupby(["split", "h"])], ignore_index=True)
    pscores.to_csv(run_dir / "senales_pendencia.csv", index=False)

    # ETA
    eta_eval = eta_evaluation(stock_sel, flow_sel, panel)
    eta_eval.to_csv(run_dir / "metricas_eta.csv", index=False)

    # Incertidumbre
    resid = M.residual_table(preds, sel)
    qt = M.quantile_table(resid)
    qt.to_csv(run_dir / "cuantiles_error.csv", index=False)
    cov = coverage_flows(resid, qt)
    cov.to_csv(run_dir / "cobertura_intervalos.csv", index=False)
    vecs = T.error_vectors(flow_sel, panel)
    pd.DataFrame([{"area": v["area"], "k": k, **{f"e_ing_h{h}": v["e_ing"][h - 1] for h in M.HORIZONS},
                   **{f"e_res_h{h}": v["e_res"][h - 1] for h in M.HORIZONS}} for k, v in enumerate(vecs)]).to_csv(run_dir / "trayectorias_errores.csv", index=False)
    cov_stock = coverage_stock(flow_sel, panel, vecs)
    cov_stock.to_csv(run_dir / "cobertura_pendencia.csv", index=False)

    # Previsión actual
    fc, expl, fc_log = M.forecast(panel, sel, pesos)
    fc = fc.merge(qt[["var", "h", "area", "lo", "hi"]], on=["var", "h", "area"], how="left")
    fc["y_lo"] = M._unlog(M._log(fc["y_pred"]) + fc["lo"])
    fc["y_hi"] = M._unlog(M._log(fc["y_pred"]) + fc["hi"])
    fc["estado"] = fc["objetivo_q"].map(lambda q: estado_periodo(q, fecha))
    fc.drop(columns=["lo", "hi"]).to_csv(run_dir / "prevision_flujos.csv", index=False)
    expl.to_csv(run_dir / "explicacion_prevision.csv", index=False)
    pd.DataFrame(fc_log).to_csv(run_dir / "sarima_prevision.csv", index=False)
    dfc = S.direct_forecast(panel)
    pend_rows = []
    P = panel.set_index(["provincia", "area", "q"])
    for (p, a), g in fc.groupby(["provincia", "area"]):
        gi = g[g["var"] == "ingresados"].set_index("h").sort_index()
        gr = g[g["var"] == "resueltos"].set_index("h").sort_index()
        p0 = P.at[(p, a, last), "pend_fin"]
        s = panel[(panel.provincia == p) & (panel.area == a)].sort_values("q")
        aj_var = stock_info["ajuste_elegido"].iloc[0].split("ajuste ")[1].rstrip(")")
        adj = [S.ajuste_estimado(s, last, last + h, aj_var) for h in M.HORIZONS]
        bal, _ = S.balance_path(p0, gi["y_pred"], gr["y_pred"], adj)
        tr = T.simulate(p0, gi["y_pred"].to_numpy(), gr["y_pred"].to_numpy(), vecs, a)
        sb, eb = T.bands(tr["stock"]), T.bands(tr["eta"])
        d = dfc[(dfc.provincia == p) & (dfc.area == a)].set_index("h")
        for i, h in enumerate(M.HORIZONS):
            metodo = stock_sel_tab.loc[stock_sel_tab["h"] == h, "metodo"].iloc[0]
            if metodo.startswith("Balance") or metodo.startswith("Combinación"):
                central = bal[i]
            elif metodo.startswith("Directo"):
                central = d.at[h, "directo"]
            elif metodo.startswith("Estacionalidad"):
                central = d.at[h, "estacional"]
            else:
                central = p0
            despl = central - sb[1, i]  # la banda se centra en el método elegido
            pend_rows.append({"provincia": p, "area": a, "origen": last, "h": h, "objetivo_q": last + h,
                              "estado": estado_periodo(last + h, fecha), "P_t": p0, "metodo": metodo, "P_pred": central,
                              "P_balance": bal[i], "P_directo": d.at[h, "directo"], "P_estacional": d.at[h, "estacional"],
                              "P_lo": max(0.0, sb[0, i] + despl), "P_hi": max(0.0, sb[2, i] + despl),
                              "eta_pred": float(meses_equivalentes(central, gr.at[h, "y_pred"])),
                              "eta_lo": eb[0, i], "eta_hi": eb[2, i], "ajuste_previsto": adj[i]})
    pd.DataFrame(pend_rows).to_csv(run_dir / "prevision_pendencia.csv", index=False)

    # Metadatos y manifiesto
    meta = {
        "run_id": run_id, "generado": datetime.now().isoformat(timespec="seconds"), "fecha_emision": fecha.date().isoformat(),
        "ultimo_trimestre_publicado": lab(last),
        "fecha_publicacion_ultimo": str(panel.loc[panel["q"] == last, "fecha_informe"].max().date()),
        "fecha_publicacion_es_aproximada": True,
        "horizontes": {f"h{h}": {"trimestre": lab(last + h), "estado": estado_periodo(last + h, fecha),
                                 "dias_hasta_cierre": int((pd.Timestamp((last + h).end_time).normalize() - fecha).days)} for h in M.HORIZONS},
        "seleccion_flujos": sel[["var", "h", "modelo"]].assign(h=sel["h"].astype(int)).to_dict("records"),
        "seleccion_pendencia": stock_sel_tab[["h", "metodo"]].assign(h=stock_sel_tab["h"].astype(int)).to_dict("records"),
        "ajuste_pendencia": stock_info.iloc[0].to_dict(),
        "fiabilidad_flujos": fiab,
        "radar": {"enfoque": rinfo["enfoque_elegido"], "umbral_por_h": {int(k): v for k, v in rinfo["umbral_por_h"].items()},
                  "macroF1_validacion": rinfo["macroF1_validacion"], "cuantiles_error_acumulado": rinfo["cuantiles_error_acumulado"],
                  "umbral_episodio": R.UMBRAL_EPISODIO, "umbral_presion": R.UMBRAL_PRESION},
        "train": f"hasta {lab(M.TRAIN_END)}", "validacion": "2023T1–2024T4", "diagnostico": f"2025T1–{lab(last)} (ya inspeccionado en v1)",
        "n_series": int(panel.groupby(["provincia", "area"]).ngroups), "n_provincias": int(panel["provincia"].nunique()),
        "regla_seleccion": (
            "Ensamblado ponderado (pesos móviles con decaimiento exponencial λ = 0,88) por defecto; "
            "otro modelo solo si mejora el WAPE de validación con prob. bootstrap ≥ 0,90 "
            "(en h ≥ 3 se excluyen modelos con bloque EPA)"
        ),
        "sarima": {"ajustes": len(sar_log), "con_orden_descartado_por_convergencia": int(sum("convergencia" in s["avisos"] for s in sar_log)),
                   "fallback_seasonal_naive": int(sum(s["fallback"] for s in sar_log))},
        "entorno": {"python": platform.python_version(), "sistema": platform.platform(),
                    **{p: version(p) for p in ["pandas", "numpy", "scikit-learn", "statsmodels", "streamlit"]}},
        "hash_entradas": in_hash, "segundos": round(time.time() - t0, 1),
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    from .report import write_report
    write_report(run_dir, meta)
    # Publicación atómica: se copia todo y el manifiesto se escribe el último
    for f in run_dir.iterdir():
        if f.is_file() and f.name != "resultados.md":
            shutil.copy2(f, OUT / f.name)
    shutil.copy2(run_dir / "resultados.md", DOCS / "resultados.md")
    manifest = {"run_id": run_id, "ficheros": {f.name: sha256(f) for f in sorted(run_dir.iterdir()) if f.is_file() and f.name != "resultados.md"},
                "entradas": {str(p.relative_to(D.ROOT)): sha256(p) for p in entradas}}
    (OUT / "run_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--fecha-emision", default=None, help="AAAA-MM-DD (por defecto, hoy)")
    m = main(ap.parse_args().fecha_emision)
    print(json.dumps({k: m[k] for k in ["run_id", "fecha_emision", "ultimo_trimestre_publicado", "horizontes", "segundos"]}, ensure_ascii=False, indent=2))