"""Simulador de escenarios de pendencia (balance de asuntos).

Reglas (guía del proyecto, pág. 6):
- Cada periodo se recalcula con el stock anterior.
- Las salidas no pueden superar los asuntos disponibles (stock + entradas).
- La pendencia nunca es negativa.
- Los cambios porcentuales son supuestos, no un número de jueces ni una
  productividad causal estimada.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class Escenario:
    nombre: str
    cambio_entradas_pct: float = 0.0  # -10 => 10 % menos entradas
    cambio_capacidad_pct: float = 0.0  # +15 => 15 % más resoluciones
    ajustes: list[float] | None = None  # ajustes contables por periodo; None => 0


@dataclass
class ResultadoSimulacion:
    nombre: str
    tabla: pd.DataFrame = field(repr=False)

    @property
    def pendientes_final(self) -> float:
        return float(self.tabla["pend_fin"].iloc[-1])


def simular(stock_inicial: float, entradas, salidas, ajustes=None, nombre="Escenario") -> ResultadoSimulacion:
    """Propaga el balance periodo a periodo con las restricciones del simulador."""
    entradas = np.asarray(entradas, dtype=float)
    salidas = np.asarray(salidas, dtype=float)
    if entradas.shape != salidas.shape:
        raise ValueError("entradas y salidas deben tener la misma longitud")
    if stock_inicial < 0 or (entradas < 0).any() or (salidas < 0).any():
        raise ValueError("stock, entradas y salidas deben ser no negativos")
    ajustes = np.zeros_like(entradas) if ajustes is None else np.asarray(ajustes, dtype=float)

    filas, stock = [], float(stock_inicial)
    for i, (e, s, a) in enumerate(zip(entradas, salidas, ajustes), start=1):
        disponibles = stock + e
        s_efectiva = min(s, disponibles)
        fin = max(0.0, disponibles - s_efectiva + a)
        filas.append(
            {
                "periodo": i,
                "pend_ini": stock,
                "entradas": e,
                "salidas": s_efectiva,
                "salidas_limitadas": s_efectiva < s,
                "ajustes": a,
                "pend_fin": fin,
            }
        )
        stock = fin
    return ResultadoSimulacion(nombre, pd.DataFrame(filas))


def aplicar_escenario(stock_inicial, entradas_base, salidas_base, esc: Escenario) -> ResultadoSimulacion:
    e = np.asarray(entradas_base, float) * (1 + esc.cambio_entradas_pct / 100)
    s = np.asarray(salidas_base, float) * (1 + esc.cambio_capacidad_pct / 100)
    return simular(stock_inicial, e, s, esc.ajustes, esc.nombre)


def comparar(stock_inicial, entradas_base, salidas_base, escenarios: list[Escenario]) -> pd.DataFrame:
    filas = []
    for esc in escenarios:
        r = aplicar_escenario(stock_inicial, entradas_base, salidas_base, esc)
        filas.append(
            {
                "escenario": esc.nombre,
                "entradas_total": r.tabla["entradas"].sum(),
                "salidas_total": r.tabla["salidas"].sum(),
                "pendientes_final": r.pendientes_final,
                "variacion_stock": r.pendientes_final - stock_inicial,
            }
        )
    return pd.DataFrame(filas)


def capacidad_para_estabilizar(entradas, salidas) -> float:
    """% de aumento de resoluciones necesario para que salidas = entradas en el horizonte."""
    e, s = float(np.sum(entradas)), float(np.sum(salidas))
    if s <= 0:
        return float("nan")
    return 100 * (e / s - 1)
