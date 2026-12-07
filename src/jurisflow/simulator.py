"""Simulador de escenarios de pendencia (punto 15 de la guía).

Reglas:
- Cada periodo se recalcula con el stock anterior; las salidas no superan los asuntos
  disponibles y la pendencia nunca es negativa. Todo recorte queda registrado.
- Entradas validadas: vectores 1D, no vacíos, de igual longitud y finitos; stock y flujos
  no negativos; porcentajes ≥ −100 %.
- `inicio` = primer periodo en el que actúa la medida. Los periodos anteriores (por ejemplo,
  un trimestre ya terminado o en curso) quedan como en el escenario base: no es retroactivo.
- Un % de capacidad es un supuesto, no un número de jueces ni una productividad causal.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class Escenario:
    nombre: str
    cambio_entradas_pct: float = 0.0
    cambio_capacidad_pct: float = 0.0
    inicio: int = 0
    ajustes: list[float] | None = None


@dataclass
class ResultadoSimulacion:
    nombre: str
    tabla: pd.DataFrame = field(repr=False)

    @property
    def pendientes_final(self) -> float:
        return float(self.tabla["pend_fin"].iloc[-1])


def _vec(x, nombre: str) -> np.ndarray:
    a = np.asarray(x, dtype=float)
    if a.ndim != 1 or a.size == 0:
        raise ValueError(f"{nombre}: vector vacío o no unidimensional")
    if not np.all(np.isfinite(a)):
        raise ValueError(f"{nombre}: valores no finitos")
    return a


def simular(stock_inicial: float, entradas, salidas, ajustes=None, nombre="Escenario") -> ResultadoSimulacion:
    entradas, salidas = _vec(entradas, "entradas"), _vec(salidas, "salidas")
    ajustes = np.zeros_like(entradas) if ajustes is None else _vec(ajustes, "ajustes")
    if not (entradas.shape == salidas.shape == ajustes.shape):
        raise ValueError("Longitudes incompatibles")
    if not np.isfinite(stock_inicial) or stock_inicial < 0 or (entradas < 0).any() or (salidas < 0).any():
        raise ValueError("stock, entradas y salidas deben ser finitos y no negativos")
    filas, stock = [], float(stock_inicial)
    for i, (e, s, a) in enumerate(zip(entradas, salidas, ajustes), start=1):
        disponibles = stock + e
        s_ef = min(s, disponibles)
        fin = disponibles - s_ef + a
        a_ef = a if fin >= 0 else -(disponibles - s_ef)
        fin = max(0.0, fin)
        filas.append({"periodo": i, "pend_ini": stock, "entradas": e, "salidas_previstas": s, "salidas": s_ef,
                      "salidas_limitadas": s_ef < s, "ajustes": a, "ajuste_efectivo": a_ef, "pend_fin": fin})
        stock = fin
    return ResultadoSimulacion(nombre, pd.DataFrame(filas))


def _factor(n: int, pct: float, inicio: int) -> np.ndarray:
    if pct < -100:
        raise ValueError("Un porcentaje no puede ser inferior a −100 %")
    if not 0 <= inicio <= n:
        raise ValueError("Periodo de inicio fuera del horizonte")
    f = np.ones(n)
    f[inicio:] = 1 + pct / 100
    return f


def aplicar_escenario(stock_inicial, entradas_base, salidas_base, esc: Escenario) -> ResultadoSimulacion:
    e = _vec(entradas_base, "entradas")
    s = _vec(salidas_base, "salidas")
    return simular(stock_inicial, e * _factor(e.size, esc.cambio_entradas_pct, esc.inicio),
                   s * _factor(s.size, esc.cambio_capacidad_pct, esc.inicio), esc.ajustes, esc.nombre)


def comparar(stock_inicial, entradas_base, salidas_base, escenarios: list[Escenario]) -> pd.DataFrame:
    filas = []
    for esc in escenarios:
        r = aplicar_escenario(stock_inicial, entradas_base, salidas_base, esc)
        filas.append({"escenario": esc.nombre, "entradas_total": r.tabla["entradas"].sum(),
                      "salidas_total": r.tabla["salidas"].sum(), "pendientes_final": r.pendientes_final,
                      "variacion_stock": r.pendientes_final - stock_inicial})
    return pd.DataFrame(filas)


def capacidad_para_estabilizar(entradas, salidas) -> float:
    """% de aumento de resoluciones para que salidas = entradas en el horizonte."""
    e, s = float(np.sum(entradas)), float(np.sum(salidas))
    return float("nan") if s <= 0 else 100 * (e / s - 1)


def capacidad_para_objetivo(stock_inicial, entradas, salidas, objetivo_final: float, inicio: int = 0) -> float:
    """% de cambio de capacidad desde `inicio` para terminar el horizonte con `objetivo_final` pendientes.

    Resuelve el balance sin ajustes: objetivo = stock + Σe − Σs_antes − (1+x)·Σs_desde.
    Devuelve NaN si no hay periodos sobre los que actuar.
    """
    e, s = _vec(entradas, "entradas"), _vec(salidas, "salidas")
    desde = s[inicio:].sum()
    if desde <= 0:
        return float("nan")
    necesario = stock_inicial + e.sum() - s[:inicio].sum() - objetivo_final
    return 100 * (necesario / desde - 1)
