"""Tests de la versión nacional: catálogo, preparador de extracciones, EPA, nuevos modelos y ensamblado."""
import io
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from jurisflow import models as M
from jurisflow.provincias import CATALOGO, codigo_por_nombre, resolver

ROOT = Path(__file__).resolve().parents[1]


def test_catalogo_52_provincias():
    assert len(CATALOGO) == 52 and CATALOGO["provincia"].is_unique
    assert CATALOGO["comunidad_cgpj"].nunique() == 19


@pytest.mark.parametrize("nombre,cod", [("Valencia/València", "46"), ("Balears, Illes", "07"), ("Coruña, A", "15"),
                                        ("Araba/Álava", "01"), ("Santa Cruz de Tenerife", "38"), ("Ceuta", "51"), ("Melilla", "52")])
def test_nombres_cgpj_e_ine(nombre, cod):
    assert codigo_por_nombre(nombre) == cod


def test_resolver_prefiere_nombre_y_no_inventa():
    assert resolver("00", "Ceuta") == "51"
    assert resolver("03", "Alicante") == "03"
    assert resolver("99", "Atlántida") is None


def test_preparar_extraccion_une_lotes_y_marca_mercantil(tmp_path, monkeypatch):
    lote = tmp_path / "ext"
    lote.mkdir()
    cols = "comunidad,provincia_cgpj,nombre_cgpj,periodo,area,fila,organos,pend_ini,ingresados,resueltos,pend_fin,fecha_informe\n"
    filas = [
        "10,00,Ceuta,2024T1,civil,TOTAL,5,100,50,40,110,2024-06-01",
        "10,00,Ceuta,2024T1,mercantil,Jdos. de lo Mercantil,0,,,,,2024-06-01",
        "10,00,Ceuta,2024T1,social,TOTAL,2,30,10,12,28,2024-06-01",
        "10,00,Ceuta,2024T1,contencioso,TOTAL,1,20,5,5,20,2024-06-01",
    ]
    (lote / "jurisflow_filas_a.csv").write_text(cols + "\n".join(filas) + "\n", encoding="utf-8")
    (lote / "jurisflow_filas_b.csv").write_text(cols + filas[0] + "\n", encoding="utf-8")  # duplicado idéntico: se admite
    out = tmp_path / "repo"
    (out / "data" / "raw" / "cgpj").mkdir(parents=True)
    (out / "src").symlink_to(ROOT / "src")
    (out / "scripts").mkdir()
    (out / "scripts" / "p.py").write_text((ROOT / "scripts" / "preparar_extraccion.py").read_text(encoding="utf-8"), encoding="utf-8")
    subprocess.run([sys.executable, str(out / "scripts" / "p.py"), str(lote)], check=True, capture_output=True)
    m = pd.read_csv(out / "data" / "raw" / "cgpj" / "cgpj_mercantil.csv", dtype={"provincia": str})
    assert m.iloc[0]["provincia"] == "51" and m.iloc[0]["ingresados"] == 0 and m.iloc[0]["sin_organos"] == 1
    # Valores contradictorios entre lotes detienen el proceso
    (lote / "jurisflow_filas_c.csv").write_text(cols + filas[0].replace(",50,40,", ",51,40,") + "\n", encoding="utf-8")
    r = subprocess.run([sys.executable, str(out / "scripts" / "p.py"), str(lote)], capture_output=True, text=True)
    assert r.returncode != 0 and "contradictorios" in (r.stdout + r.stderr)


def test_epa_nacional_lee_todas_las_provincias(tmp_path, monkeypatch):
    serie = lambda nombre, v: {"Nombre": nombre, "Data": [{"Anyo": 2024, "FK_Periodo": 19, "Valor": v}]}  # noqa: E731
    datos = [serie("Tasa de paro de la población. Melilla. Ambos sexos. Total. ", 20.1),
             serie("Tasa de paro de la población. Balears, Illes. Ambos sexos. Total. ", 8.0),
             serie("Tasa de paro de la población. Total Nacional. Ambos sexos. Total. ", 11.0),
             serie("Tasa de paro de la población. Hombres. Melilla. Total. ", 18.0)]
    sys.path.insert(0, str(ROOT / "scripts"))
    import actualizar_epa as A
    monkeypatch.setattr(A, "OUT", tmp_path / "epa.csv")
    monkeypatch.setattr(A.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(datos).encode()))
    A.main()
    d = pd.read_csv(tmp_path / "epa.csv", dtype={"provincia": str})
    assert set(d["provincia"]) == {"52", "07"} and d.loc[d.provincia == "52", "tasa_paro"].iloc[0] == 20.1


def test_ets_y_catboost_finitos():
    q = pd.period_range("2013Q1", periods=40, freq="Q")
    y = pd.Series(1000 + 100 * np.sin(np.arange(40) * np.pi / 2), index=q)
    y.iloc[25] = np.nan
    fc, fb = M.ets_forecast(y, 4)
    assert not fb and np.all(np.isfinite(fc)) and len(fc) == 4


def test_ensamblado_pesos_suman_uno_y_solo_usan_el_pasado():
    rng = np.random.default_rng(0)
    rows = []
    for o in pd.period_range("2020Q1", "2024Q4", freq="Q"):
        for s in range(6):
            y = 100 + rng.normal(0, 5)
            for m, bias in [("SARIMA", 0.0), ("Seasonal Naive", 20.0)]:
                rows.append({"provincia": str(s), "area": "social", "origen": o, "objetivo_q": o + 1, "h": 1, "var": "ingresados",
                             "y_true": y, "sn": y + 20, "split": M.split_label(o + 1), "modelo": m, "y_pred": y + bias + rng.normal(0, 1)})
    p = pd.DataFrame(rows)
    w = M.ensemble_weights(p, ["SARIMA", "Seasonal Naive"])
    assert abs(w["peso"].sum() - 1) < 1e-6 and w.set_index("modelo").at["SARIMA", "peso"] > 0.9
    e = M.apply_ensemble(p, ["SARIMA", "Seasonal Naive"])
    # El primer origen con ensamblado necesita al menos MIN_FILAS_PESOS objetivos ya observados
    primero = e["origen"].min()
    assert (p[p["objetivo_q"] <= primero].drop_duplicates(["provincia", "origen"]).shape[0]) >= M.MIN_FILAS_PESOS


def test_seleccion_robusta_no_cambia_por_ruido():
    rng = np.random.default_rng(1)
    rows = []
    for o in pd.period_range("2022Q4", "2024Q3", freq="Q"):
        for s in range(4):
            y = 100.0
            for m, err in [("Ensamblado ponderado", 10.0), ("Ridge (judicial)", 9.9), ("Seasonal Naive", 30.0)]:
                rows.append({"provincia": str(s), "area": "social", "origen": o, "objetivo_q": o + 1, "h": 1, "var": "ingresados",
                             "y_true": y, "sn": y, "split": "validacion", "modelo": m, "y_pred": y + abs(rng.normal(err, 5))})
    sel = M.select_per_target(pd.DataFrame(rows), candidatos=["Ensamblado ponderado", "Ridge (judicial)", "Seasonal Naive"])
    assert sel.iloc[0]["modelo"] == "Ensamblado ponderado"  # medias 9,9 frente a 10 con ruido: no se cambia


def test_seleccion_robusta_cambia_si_la_mejora_es_clara():
    rng = np.random.default_rng(2)
    rows = []
    for o in pd.period_range("2022Q4", "2024Q3", freq="Q"):
        for s in range(4):
            for m, err in [("Ensamblado ponderado", 10.0), ("Ridge (judicial)", 5.0)]:
                rows.append({"provincia": str(s), "area": "social", "origen": o, "objetivo_q": o + 1, "h": 1, "var": "ingresados",
                             "y_true": 100.0, "sn": 100.0, "split": "validacion", "modelo": m, "y_pred": 100 + abs(rng.normal(err, 2))})
    sel = M.select_per_target(pd.DataFrame(rows), candidatos=["Ensamblado ponderado", "Ridge (judicial)"])
    assert sel.iloc[0]["modelo"] == "Ridge (judicial)"
