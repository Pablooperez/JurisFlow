"""Tests del ETL (puntos 03, 04, 05 y 11 de la guía de corrección)."""
import numpy as np
import pandas as pd
import pytest

from jurisflow import data as D
from jurisflow.recuperar import completar_desde_anual, derivar_trimestre


@pytest.fixture(scope="module")
def panel():
    return D.build_panel()


def test_rejilla_completa_sin_expansion(panel):
    assert len(panel) == len(D.PROVINCIAS) * 4 * 54
    assert not panel.duplicated(D.KEYS).any()
    assert set(panel.groupby(["provincia", "area"]).size()) == {54}


def test_hueco_2019t2_es_nan_no_cero(panel):
    """2019T2 sin ficha trimestral: se deriva de la anual o queda NaN, nunca 0."""
    h = panel[panel["periodo"] == "2019T2"]
    assert len(h) == len(D.PROVINCIAS) * 4
    sin_dato = h[h["ingresados"].isna()]
    assert sin_dato[["resueltos", "pend_ini", "pend_fin"]].isna().all().all()
    assert not sin_dato["publicado"].any()
    con_dato = h[h["ingresados"].notna()]
    assert set(con_dato["origen_dato"]) <= {"derivado_anual", "ficha_trimestral"}
    assert (con_dato[["ingresados", "resueltos"]] >= 0).all().all()


def test_lag4_apunta_al_mismo_trimestre_del_anio_anterior(panel):
    s = panel[(panel.provincia == "46") & (panel.area == "social")].sort_values("q").reset_index(drop=True)
    lag4 = s["q"].shift(4)
    assert all((s["q"][4:] - 4) == lag4[4:])
    # El hueco no desplaza el calendario: 2020T2 apunta a 2019T2 (derivado de la anual), no a 2019T1.
    i = s.index[s["periodo"] == "2020T2"][0]
    assert s.loc[i - 4, "periodo"] == "2019T2" and s.loc[i - 4, "origen_dato"] == "derivado_anual"


def test_civil_es_civil_sin_mercantil(panel):
    raw_civ = pd.read_csv(D.RAW / "cgpj" / "cgpj_civil.csv", dtype={"provincia": str})
    raw_mer = pd.read_csv(D.RAW / "cgpj" / "cgpj_mercantil.csv", dtype={"provincia": str})
    m = raw_civ.merge(raw_mer, on=["provincia", "periodo"], suffixes=("_c", "_m"))
    civ = panel[panel.area == "civil"].set_index(["provincia", "periodo"])
    for _, r in m.sample(20, random_state=0).iterrows():
        for c in D.COUNT_COLS:
            assert civ.loc[(r.provincia, r.periodo), c] == r[f"{c}_c"] - r[f"{c}_m"]
    assert (panel[D.COUNT_COLS].dropna() >= 0).all().all()


def test_duplicado_detiene_la_carga():
    d = pd.read_csv(D.RAW / "cgpj" / "cgpj_social.csv", dtype={"provincia": str})
    with pytest.raises(D.DataValidationError, match="duplicadas"):
        D.validate_cgpj_rows(pd.concat([d, d.head(1)]), "test")


def test_valores_negativos_se_rechazan_con_motivo():
    d = pd.read_csv(D.RAW / "cgpj" / "cgpj_social.csv", dtype={"provincia": str})
    d.loc[0, "ingresados"] = -5
    ok, rej = D.validate_cgpj_rows(d, "test")
    assert len(rej) == 1 and "ingresados<0" in rej["motivo"].iloc[0]
    assert len(ok) == len(d) - 1


def test_codigo_y_trimestre_invalidos():
    with pytest.raises(D.DataValidationError):
        D._check_codes(pd.DataFrame({"provincia": ["99"]}), "test")
    with pytest.raises(D.DataValidationError):
        D.periodo_to_period(pd.Series(["2024T5"]))


def test_epa_en_rango(panel):
    for c in ["tasa_actividad", "tasa_paro", "tasa_empleo"]:
        assert panel[c].dropna().between(0, 100).all()


def test_disponibilidad_oculta_lo_no_publicado():
    # A 1-ago-2026 la ficha de 2026T2 (publicada el 6-oct-2026) no estaba disponible.
    p = D.build_panel(fecha_emision="2026-08-01")
    r = p[(p.periodo == "2026T2") & (p.area == "social")]
    assert r["ingresados"].isna().all()
    assert p[(p.periodo == "2026T1") & (p.area == "social")]["ingresados"].notna().all()
    # Ningún dato visible tiene disponible_desde posterior a la emisión.
    vis = p[p["ingresados"].notna()]
    assert (vis["disponible_desde"] <= pd.Timestamp("2026-08-01")).all()
    # EPA de 2026T2 (disponible ~30-jul) sí; la de 2026T3 no.
    assert p[(p.periodo == "2026T3")]["tasa_paro"].isna().all()


def _t(q, pi, i, r, pf):
    return pd.Series({"periodo": f"2019T{q}", "pend_ini": pi, "ingresados": i, "resueltos": r, "pend_fin": pf, "organos": 10})


def test_derivar_2019t2_desde_anual():
    tri = {1: _t(1, 100, 50, 40, 110), 3: _t(3, 115, 30, 20, 125), 4: _t(4, 125, 40, 45, 120)}
    anual = pd.Series({"pend_ini": 100, "ingresados": 180, "resueltos": 150, "pend_fin": 120, "organos": 10})
    fila, motivo = derivar_trimestre(anual, tri, 2)
    assert motivo == "ok"
    assert fila["ingresados"] == 60 and fila["resueltos"] == 45
    assert fila["pend_ini"] == 110 and fila["pend_fin"] == 115


def test_derivacion_rechaza_flujo_negativo():
    tri = {1: _t(1, 100, 50, 40, 110), 3: _t(3, 115, 30, 20, 125), 4: _t(4, 125, 40, 45, 120)}
    anual = pd.Series({"pend_ini": 100, "ingresados": 100, "resueltos": 150, "pend_fin": 120, "organos": 10})
    fila, motivo = derivar_trimestre(anual, tri, 2)
    assert fila is None and "ingresados" in motivo


def test_completar_desde_anual_no_toca_observados():
    trim = pd.DataFrame([dict(_t(q, 100, 50, 40, 110), provincia="46", fecha_informe="2019-06-01") for q in (1, 3, 4)])
    trim["periodo"] = ["2019T1", "2019T3", "2019T4"]
    trim["pend_ini"], trim["pend_fin"] = [100, 120, 130], [110, 130, 125]
    anual = pd.DataFrame([{"provincia": "46", "periodo": "2019T1T4", "organos": 10, "pend_ini": 100, "ingresados": 210,
                           "resueltos": 170, "pend_fin": 125, "fecha_informe": "2020-03-01"}])
    out = completar_desde_anual(trim.assign(origen_dato="ficha_trimestral"), anual)
    assert len(out) == 4
    t2 = out[out.periodo == "2019T2"].iloc[0]
    assert t2["origen_dato"] == "derivado_anual" and t2["ingresados"] == 60 and t2["pend_ini"] == 110
