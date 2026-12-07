"""Tests del motor: reproducen los ejemplos de la guía del proyecto (págs. 2, 4, 5 y 6)."""
import math

import numpy as np
import pytest

from jurisflow.indicators import meses_equivalentes, tasa_congestion, tasa_resolucion
from jurisflow.simulator import Escenario, capacidad_para_estabilizar, comparar, simular


def test_ejemplo_pag2_balance():
    r = simular(2000, [1000] * 3, [800] * 3)
    assert list(r.tabla["pend_fin"]) == [2200, 2400, 2600]


@pytest.mark.parametrize(
    "stock,entradas,salidas,esperado",
    [(12000, 4500, 5200, 11300), (8500, 5300, 4200, 9600), (4000, 1500, 1300, 4200)],
)
def test_ejemplo_pag4_radar(stock, entradas, salidas, esperado):
    assert simular(stock, [entradas], [salidas]).pendientes_final == esperado


def test_ejemplo_pag5_eta():
    assert meses_equivalentes(2000, 800) == pytest.approx(7.5)
    assert meses_equivalentes(2200, 800) == pytest.approx(8.25)
    assert math.isnan(meses_equivalentes(2000, 0))


def test_ejemplo_pag6_escenarios():
    escs = [
        Escenario("Sin intervención"),
        Escenario("Capacidad +15 %", cambio_capacidad_pct=15),
        Escenario("Entradas −10 %", cambio_entradas_pct=-10),
        Escenario("Ambas medidas", cambio_entradas_pct=-10, cambio_capacidad_pct=15),
    ]
    t = comparar(2000, [1000, 1000], [800, 800], escs).set_index("escenario")
    assert t.loc["Sin intervención", "pendientes_final"] == pytest.approx(2400)
    assert t.loc["Capacidad +15 %", "pendientes_final"] == pytest.approx(2160)
    assert t.loc["Entradas −10 %", "pendientes_final"] == pytest.approx(2200)
    assert t.loc["Ambas medidas", "pendientes_final"] == pytest.approx(1960)
    assert capacidad_para_estabilizar([1000, 1000], [800, 800]) == pytest.approx(25)
    assert simular(2000, [700, 700], [800, 800]).pendientes_final == 1800


def test_salidas_limitadas_y_no_negativo():
    r = simular(100, [50], [1000])
    assert r.pendientes_final == 0
    assert r.tabla["salidas"].iloc[0] == 150
    assert bool(r.tabla["salidas_limitadas"].iloc[0])
    assert simular(10, [0], [0], ajustes=[-50]).pendientes_final == 0


def test_tasas():
    assert tasa_resolucion(800, 1000) == pytest.approx(0.8)
    assert tasa_congestion(2000, 1000, 800) == pytest.approx(3.75)
    assert np.isnan(tasa_resolucion(5, 0))
