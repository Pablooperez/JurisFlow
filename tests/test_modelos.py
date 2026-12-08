"""Tests de modelos, pendencia, Radar, ETA, simulador e integración (puntos 06–18 de la guía)."""
import json
import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from jurisflow import data as D
from jurisflow import models as M
from jurisflow import radar as R
from jurisflow import stock as S
from jurisflow.indicators import eta_suavizado_futuro, meses_equivalentes
from jurisflow.simulator import Escenario, aplicar_escenario, capacidad_para_objetivo, simular

ROOT = Path(__file__).resolve().parents[1]


# ── Radar ─────────────────────────────────────────────────────────────────────
def test_radar_casos_limite():
    s = R.senal_demanda([np.nan, 100, 105, 95, 106, 94, 50], [100, 0, 100, 100, 100, 100, 100])
    assert list(s) == ["Sin datos", "Sin datos", "Estable", "Estable", "Aumento", "Descenso", "Descenso"]


def test_radar_incierto_solo_si_el_rango_admite_ambas_direcciones():
    assert R.senal_demanda([110], [100], 0.05, lo=[90], hi=[120])[0] == "Incierto"
    assert R.senal_demanda([110], [100], 0.05, lo=[101], hi=[120])[0] == "Aumento"


def test_f1_cero_con_soporte_sin_aciertos_y_na_sin_soporte():
    s = R.direction_scores(["Aumento", "Estable"], ["Estable", "Estable"]).set_index("senal")
    assert s.at["Aumento", "F1"] == 0.0
    assert np.isnan(s.at["Descenso", "F1"])


def test_lectura_conjunta_cubre_combinaciones():
    for d in ["Aumento", "Estable", "Descenso"]:
        for p in ["Aumento de presión", "Estabilidad", "Margen para recuperación"]:
            assert R.lectura_conjunta(d, p) not in ("—", "")
    assert "Incierto" in R.lectura_conjunta("Incierto", "Estabilidad")


# ── Simulador ─────────────────────────────────────────────────────────────────
@pytest.mark.parametrize("e,s", [([1, 2], [1]), ([np.nan], [1]), ([], []), ([[1]], [[1]])])
def test_simulador_rechaza_entradas_invalidas(e, s):
    with pytest.raises(ValueError):
        simular(100, e, s)


def test_simulador_porcentaje_invalido_y_escenario_cero():
    with pytest.raises(ValueError):
        aplicar_escenario(100, [10, 10], [10, 10], Escenario("x", cambio_capacidad_pct=-150))
    base = simular(2000, [1000, 1000], [800, 800])
    cero = aplicar_escenario(2000, [1000, 1000], [800, 800], Escenario("cero"))
    assert base.pendientes_final == cero.pendientes_final


def test_intervencion_futura_no_modifica_periodos_pasados():
    r = aplicar_escenario(2000, [1000] * 4, [800] * 4, Escenario("x", cambio_capacidad_pct=50, inicio=2))
    base = simular(2000, [1000] * 4, [800] * 4)
    assert list(r.tabla["pend_fin"][:2]) == list(base.tabla["pend_fin"][:2])
    assert r.tabla["pend_fin"].iloc[2] < base.tabla["pend_fin"].iloc[2]


def test_ejemplo_guia_2160_y_objetivo():
    assert aplicar_escenario(2000, [1000, 1000], [800, 800], Escenario("x", cambio_capacidad_pct=15)).pendientes_final == pytest.approx(2160)
    x = capacidad_para_objetivo(2000, [1000, 1000], [800, 800], 2000)
    assert x == pytest.approx(25)
    assert aplicar_escenario(2000, [1000, 1000], [800, 800], Escenario("x", cambio_capacidad_pct=x)).pendientes_final == pytest.approx(2000)


# ── Pendencia ─────────────────────────────────────────────────────────────────
def test_balance_ajuste_negativo_no_vacia_mas_de_lo_que_hay():
    path, eff = S.balance_path(10, [0], [5], [-100])
    assert path == [0.0] and eff == [-5.0]


def test_backtest_pendencia_evalua_h1_aunque_falte_h2():
    panel = pd.DataFrame({"provincia": "46", "area": "social", "q": pd.period_range("2023Q1", "2023Q2", freq="Q"),
                          "pend_fin": [100.0, 110.0], "cambio_no_explicado": [0.0, 0.0]})
    fp = pd.DataFrame([{"provincia": "46", "area": "social", "origen": pd.Period("2023Q1", "Q"), "h": 1, "var": v, "y_pred": y}
                       for v, y in (("ingresados", 30.0), ("resueltos", 20.0))])
    out = S.balance_backtest(fp, panel)
    assert len(out[out.metodo == "Balance (ajuste cero)"]) == 1
    assert out.loc[out.metodo == "Balance (ajuste cero)", "P_pred"].iloc[0] == 110


# ── ETA ───────────────────────────────────────────────────────────────────────
def test_eta():
    assert meses_equivalentes(2000, 800) == pytest.approx(7.5)
    assert np.isnan(meses_equivalentes(2000, 0)) and np.isnan(meses_equivalentes(2000, -5)) and np.isnan(meses_equivalentes(2000, np.nan))


def test_eta_suavizado_amortigua_caida_estacional():
    trimestral = meses_equivalentes(2000, 400)  # agosto: resoluciones a la mitad
    suav = eta_suavizado_futuro([800, 800, 800], [400], [2000])[0]
    assert suav < trimestral


# ── Modelos ───────────────────────────────────────────────────────────────────
@pytest.fixture(scope="module")
def panel():
    return D.build_panel(fecha_emision="2026-12-07")


def test_ridge_se_reconstruye_con_sus_contribuciones(panel):
    sup = M.make_supervised(panel, "ingresados", 1)
    t = pd.Period("2024Q2", "Q")
    tr = M._train_rows(sup, t)
    test = sup[(sup.origen == t) & sup.sn.notna()]
    m, cols = M.fit_ml(tr, M.SPEC["Ridge (judicial)"])
    c = M.ridge_contributions(m, cols, test)
    corr = c.sum(axis=1)
    np.testing.assert_allclose(M._unlog(M._log(test["sn"]) + corr), M.predict_ml(m, cols, test), rtol=1e-9)


def test_entrenamiento_respeta_disponibilidad(panel):
    sup = M.make_supervised(panel, "ingresados", 1)
    for t in [pd.Period("2020Q1", "Q"), pd.Period("2024Q4", "Q")]:
        tr = M._train_rows(sup, t)
        em = sup.loc[sup.origen == t, "emision"].max()
        assert (tr["disp_obj"].dropna() <= em).all()
        assert (tr["objetivo_q"] <= t).all()


def test_epa_disponible_antes_de_la_emision(panel):
    p = panel[panel["publicado"]]
    assert (p["epa_disponible_desde"] <= p["disponible_desde"]).all()


def test_sarima_converge_y_es_finito():
    q = pd.period_range("2013Q1", periods=40, freq="Q")
    y = pd.Series(1000 + 100 * np.sin(np.arange(40) * np.pi / 2) + np.arange(40) * 5, index=q)
    r = M.sarima_forecast(y, 4)
    assert r.converged and not r.fallback and np.all(np.isfinite(r.forecast)) and len(r.forecast) == 4


def test_sarima_recurre_a_seasonal_naive_si_no_hay_ajuste_valido(monkeypatch):
    monkeypatch.setattr(M, "SARIMA_ORDERS", [])
    q = pd.period_range("2013Q1", periods=20, freq="Q")
    r = M.sarima_forecast(pd.Series(np.arange(20, dtype=float), index=q), 4)
    assert r.fallback and list(r.forecast) == [16.0, 17.0, 18.0, 19.0]


def test_backtest_integracion_determinista(panel):
    sub = panel[(panel.area == "social") & (panel.provincia == "46")].copy()
    specs = [M.SPEC[n] for n in ["Persistencia", "Seasonal Naive", "Ridge (judicial)"]]
    a = M.rolling_backtest(sub, specs=specs, with_sarima=False)
    b = M.rolling_backtest(sub, specs=specs, with_sarima=False)
    pd.testing.assert_frame_equal(a.drop(columns="segundos"), b.drop(columns="segundos"))
    assert not a.duplicated(M.KEY + ["modelo"]).any()
    assert set(a["split"]) == {"interna", "validacion", "diagnostico"}
    assert set(a["h"]) == {1, 2, 3, 4}


# ── Coherencia de los resultados publicados ──────────────────────────────────
def test_resultados_publicados_coherentes():
    man = json.loads((ROOT / "models" / "run_manifest.json").read_text(encoding="utf-8"))
    for f, h in man["ficheros"].items():
        assert hashlib.sha256((ROOT / "models" / f).read_bytes()).hexdigest() == h, f
    meta = json.loads((ROOT / "models" / "meta.json").read_text(encoding="utf-8"))
    assert meta["run_id"] == man["run_id"]
    fc = pd.read_csv(ROOT / "models" / "prevision_flujos.csv")
    assert len(fc) == json.loads((ROOT / "models" / "meta.json").read_text(encoding="utf-8"))["n_series"] * 2 * 4 and (fc["y_lo"] <= fc["y_pred"] + 1e-9).all() and (fc["y_pred"] <= fc["y_hi"] + 1e-9).all()
    pe = pd.read_csv(ROOT / "models" / "prevision_pendencia.csv")
    assert (pe[["P_pred", "P_lo", "P_hi"]] >= 0).all().all()
    ex = pd.read_csv(ROOT / "models" / "explicacion_prevision.csv")
    np.testing.assert_allclose((ex["sn"] + 1) * np.exp(ex["ridge_correccion"]) - 1, ex["ridge_pred"], rtol=1e-6)
    sel = pd.read_csv(ROOT / "models" / "seleccion_modelos.csv")
    np.testing.assert_allclose(ex["final"], ex["media_pred"].where(ex["modelo"] == "Media Ridge + SARIMA", ex["final"]), rtol=1e-9)
    assert set(sel["modelo"]) <= set(M.CANDIDATOS)
