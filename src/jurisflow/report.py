"""Genera docs/resultados.md a partir de los ficheros de una ejecución (models/runs/<run_id>/)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

AREAS = {"social": "Social", "mercantil": "Mercantil", "contencioso": "Contencioso", "civil": "Civil sin Mercantil"}


def _md(df: pd.DataFrame, floatfmt=".1f", index=False) -> str:
    return df.to_markdown(index=index, floatfmt=floatfmt)


def write_report(run_dir: Path, meta: dict) -> None:
    r = lambda n: pd.read_csv(run_dir / n)  # noqa: E731
    met, sel, abl = r("metricas_global.csv"), r("seleccion_modelos.csv"), r("ablacion_epa_reforma.csv")
    pend, psel, eta = r("metricas_pendencia.csv"), r("seleccion_pendencia.csv"), r("metricas_eta.csv")
    sig, psig, cov, covs = r("senales_demanda.csv"), r("senales_pendencia.csv"), r("cobertura_intervalos.csv"), r("cobertura_pendencia.csv")
    calidad = pd.read_csv(run_dir.parents[2] / "data" / "processed" / "calidad_por_serie.csv")

    principales = ["Persistencia", "Seasonal Naive", "Ridge (judicial)", "Ridge (judicial + EPA)", "Ridge (judicial + nacional)",
                   "HGB (judicial)", "HGB (judicial + EPA)", "CatBoost (judicial + nacional)", "CatBoost (judicial + nacional + EPA)",
                   "SARIMA", "ETS (Holt-Winters amortiguado)", "Media Ridge + SARIMA", "Ensamblado ponderado"]
    pesos = r("pesos_ensamblado.csv").pivot_table(index="modelo", columns=["var", "h"], values="peso").round(2)
    v2 = r("seleccion_regla_v2.csv")
    piv = lambda sp: met[(met["split"] == sp) & met["modelo"].isin(principales)].pivot_table(  # noqa: E731
        index="modelo", columns=["var", "h"], values="WAPE_%").round(1)

    def ablacion_resumen(split):
        a = abl[(abl["split"] == split)]
        g = a.groupby(["base", "alternativa"]).apply(
            lambda x: pd.Series({"celdas": len(x), "mejora_en": int((x["mejora_pp"] > 0).sum()),
                                 "mejora_media_pp": x["mejora_pp"].mean()}), include_groups=False).reset_index()
        return g.astype({"celdas": int, "mejora_en": int})

    soc = abl[(abl["split"] == "validacion") & (abl["area"] == "social")].groupby(["alternativa", "var"])["mejora_pp"].mean().unstack().round(2)
    reforma = abl[(abl["split"] == "diagnostico") & (abl["alternativa"] == "Ridge (judicial + EPA)")].groupby(["periodo_reforma"])["mejora_pp"].mean().round(2)
    pendp = pend.pivot_table(index="metodo", columns=["split", "h"], values="WAPE_%").round(2)
    pdir = pend[pend["split"] == "diagnostico"].pivot_table(index="metodo", columns="h", values="acierto_direccion_%").round(0)
    etap = eta.pivot_table(index="metodo", columns=["split", "h"], values="MAE_meses").round(2)
    s_main = sig[(sig["enfoque"] == meta["radar"]["enfoque"])]
    s_tab = s_main.pivot_table(index=["split", "h"], columns="senal", values=["recall", "precision"]).round(2)
    s_inc = sig[sig["enfoque"] == "Continua + Incierto"].groupby(["split", "h"])[["abstenciones", "n"]].first()
    macro = sig.groupby(["split", "enfoque"])["macro_F1"].mean().unstack().round(3)
    covp = cov.groupby(["var", "h"]).apply(lambda x: pd.Series({"n": x["n"].sum(), "cobertura_80_%": 100 * (x["cobertura_80"] * x["n"]).sum() / x["n"].sum(),
                                                                "anchura_media_%": (x["anchura_media_rel_pct"] * x["n"]).sum() / x["n"].sum()}), include_groups=False).reset_index().astype({"n": int})
    covs = covs.assign(cobertura_80=100 * covs["cobertura_80"]).rename(columns={"cobertura_80": "cobertura_80_%"}).astype({"h": int, "n": int})
    horiz = pd.DataFrame([{"h": k, **v} for k, v in meta["horizontes"].items()])

    L = [
        "# JurisFlow · Resultados", "",
        f"Ejecución `{meta['run_id']}` · fecha de emisión {meta['fecha_emision']} · último trimestre publicado {meta['ultimo_trimestre_publicado']} "
        f"(informe del {meta['fecha_publicacion_ultimo']}, fecha usada como aproximación de la publicación).", "",
        "## Qué se puede prever hoy", "",
        _md(horiz), "",
        "Un trimestre ya terminado pero no publicado se estima (nowcast); solo los trimestres futuros son anticipación real.", "",
        "## Datos", "",
        "Fichas provinciales trimestrales del CGPJ (2013T1–2026T2) y EPA del INE (tabla 65349). «Civil» es **Civil sin Mercantil** "
        "(el TOTAL civil del CGPJ incluye Mercantil; verificado en docs/verificacion/). 2019T2 no se recuperó con el procedimiento utilizado: "
        "no existe ficha trimestral, pero sí la anual de 2019, de la que el extractor v2 puede derivarlo.", "",
        _md(calidad, ".2f"), "",
        "## Diseño de la evaluación", "",
        f"Entrenamiento {meta['train']}; validación {meta['validacion']}; diagnóstico {meta['diagnostico']}. Origen expansivo y "
        "disponibilidad simulada: en cada origen solo se usan datos y etiquetas ya publicados en la fecha de su informe. "
        "La selección usa solo la validación con un criterio fijado antes: menor WAPE por objetivo (variable × horizonte); "
        "empate (< 0,1 pp) → menor MAE medio por serie. **El periodo de diagnóstico ya se inspeccionó en la versión 1: no es una prueba ciega.** "
        "La primera evaluación ciega será 2026T3 cuando se publique (`scripts/evaluar_ciego.py`).", "",
        "## Flujos: ingresados y resueltos (WAPE %, menor es mejor)", "",
        "### Validación 2023–2024", "", piv("validacion").to_markdown(), "",
        "### Diagnóstico 2025–2026", "", piv("diagnostico").to_markdown(), "",
        "### Regla de selección", "",
        "Por defecto se usa el **ensamblado ponderado con pesos móviles**: en cada origen, los pesos (≥ 0 y que suman 1) se "
        "recalculan con los errores de todas las previsiones cuyo resultado ya se conocía, así que se adaptan a cambios de régimen "
        "usando solo el pasado. Otro candidato lo sustituye solo si mejora el WAPE de validación con probabilidad ≥ 0,90 en un "
        "bootstrap por orígenes. **Transparencia:** esta regla, la variante del ensamblado (elegida en validación entre pesos fijos o "
        "móviles, con o sin componentes EPA) y los nuevos algoritmos se añadieron el 7-dic-2026 tras haber visto los resultados de "
        "2025–2026 de la versión 2. Por eso el diagnóstico tampoco es ciego para esta versión; la prueba ciega será 2026T3.", "",
        "### Modelo elegido por objetivo", "", _md(sel, ".2f"), "",
        "Regla de la versión 2 (menor WAPE de validación, sin protección frente al ruido), para comparar:", "", _md(v2, ".2f"), "",
        "### Pesos actuales del ensamblado (con todo lo observado)", "", pesos.to_markdown(), "",
        "### Fiabilidad en el diagnóstico (informativa, no se usa para elegir)", "", _md(pd.DataFrame(meta["fiabilidad_flujos"]), ".1f"), "",
        "Donde el modelo elegido no supera a la referencia en el diagnóstico, la app lo marca como de baja fiabilidad y muestra la referencia. "
        "A +3 y +4 trimestres, los modelos con EPA elegidos en validación empeoran tras la reforma de 2025.", "",
        "## Ablación: ¿aportan la economía (EPA) y la reforma?", "",
        "Cada fila cambia un solo bloque de información, con los mismos periodos, parámetros y claves. «mejora_en» = celdas (área × variable × horizonte) en las que la alternativa reduce el WAPE.", "",
        "### Validación", "", _md(ablacion_resumen("validacion"), ".2f"), "",
        "### Diagnóstico", "", _md(ablacion_resumen("diagnostico"), ".2f"), "",
        "Social (validación), mejora media en puntos de WAPE al añadir cada bloque:", "", soc.to_markdown(), "",
        f"Ridge + EPA frente a Ridge en el diagnóstico, antes y después de la entrada en vigor de la reforma (2025T2): {reforma.to_dict()}.", "",
        "La variable de reforma solo puede aprenderse cuando hay datos posteriores a 2025T2 en entrenamiento, por lo que no cambia nada en validación. "
        "Una mejora predictiva no prueba que el paro cause litigios.", "",
        "## Pendencia (stock)", "",
        f"Ajuste del balance elegido en validación: {meta['ajuste_pendencia'].get('ajuste_elegido')}. "
        "Todas las alternativas se evalúan sobre la misma intersección de claves; el diagnóstico incluye 72 filas a +1T.", "",
        "### WAPE %", "", pendp.to_markdown(), "",
        "### Método elegido por horizonte (validación)", "", _md(psel, ".2f"), "",
        "### Acierto de dirección del cambio en el diagnóstico (%)", "", pdir.to_markdown(), "",
        "La persistencia no predice ningún cambio, así que no tiene acierto de dirección (NaN).", "",
        "## Radar", "",
        f"Episodio real de demanda = ingresos acumulados fuera de ±{100 * meta['radar']['umbral_episodio']:.0f} % frente a los mismos trimestres del año anterior. "
        f"Enfoque elegido en validación: **{meta['radar']['enfoque']}**; umbral de decisión por h: {meta['radar']['umbral_por_h']}.", "",
        "### Macro-F1 medio por enfoque", "", macro.to_markdown(), "",
        "### Precisión y recall del enfoque elegido", "", s_tab.to_markdown(), "",
        "### Abstenciones con la categoría «Incierto»", "", s_inc.to_markdown(), "",
        "### Señales de pendencia (±2 %)", "", _md(psig.round(2), ".2f"), "",
        "Las matrices de confusión completas están en models/radar_confusion.csv.", "",
        "## Meses equivalentes de pendencia (ETA) · MAE en meses", "", etap.to_markdown(), "",
        "## Incertidumbre", "",
        "Rangos del 80 % calibrados en validación por variable × horizonte × área (contraídos hacia el global si hay pocas muestras). "
        "El stock y el ETA usan trayectorias conjuntas de errores emparejados (no se suman extremos marginales).", "",
        "### Flujos: cobertura en el diagnóstico", "", _md(covp, ".1f"), "",
        "### Pendencia: cobertura en el diagnóstico", "", _md(covs, ".1f"), "",
        "El 80 % es un objetivo nominal, no una garantía para cada caso.", "",
        "## Reproducibilidad", "",
        f"SARIMA: {meta['sarima']['ajustes']} ajustes (serie × origen); en {meta['sarima']['con_orden_descartado_por_convergencia']} se descartó al menos un orden por no converger; "
        f"recurso explícito a Seasonal Naive: {meta['sarima']['fallback_seasonal_naive']}. Entorno: {meta['entorno']}. "
        f"Hash de entradas: `{meta['hash_entradas'][:16]}…`. Duración: {meta['segundos']} s.", "",
        "## Límites", "",
        "- Planificación agregada: no predice expedientes, sentencias ni plazos individuales; no evalúa personas.",
        "- La reforma de 2025 rompe las series; ningún modelo entrenado con el pasado la anticipa.",
        "- Fechas de publicación del CGPJ aproximadas por la fecha del informe; la EPA, por cierre + 30 días.",
        "- La utilidad práctica no está validada con usuarios profesionales (ver docs/protocolo_pruebas_usuarios.md).",
    ]
    (run_dir / "resultados.md").write_text("\n".join(L), encoding="utf-8")
