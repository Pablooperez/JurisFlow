"""Descarga indicadores adelantados provinciales del INE (Hipotecas, Compraventas, Efectos impagados)
consultando la API Tempus3 serie a serie (evita los 503 de descarga masiva de tabla) y los
agrega por trimestre en data/raw/ine/indicadores_adelantados.csv.
"""
from __future__ import annotations

import re
import time
import unicodedata
from pathlib import Path

import pandas as pd
import requests
import urllib3

from jurisflow.provincias import PROVINCIAS

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "ine" / "indicadores_adelantados.csv"

TABLAS_INE = {
    "hipotecas_constituidas": "24455",
    "compraventas_vivienda": "24365",
    "efectos_impagados": "25166",
}

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "es-ES,es;q=0.9",
    "Referer": "https://www.ine.es/jaxiT3/Tabla.htm",
})


def _norm(txt: str) -> str:
    txt = unicodedata.normalize("NFKD", str(txt)).encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9]+", " ", txt).strip()


PROV_LOOKUP = {}
for cod, nom in PROVINCIAS.items():
    for parte in nom.split("/"):
        PROV_LOOKUP[_norm(parte)] = cod
PROV_LOOKUP.update({
    "araba alava": "01",
    "alicante alacant": "03",
    "castellon castello": "12",
    "valencia valencia": "46",
    "balears illes": "07",
    "coruna a": "15",
    "rioja la": "26",
    "palmas las": "35",
    "bizkaia": "48",
    "gipuzkoa": "20",
})


def _match_prov(texto: str) -> str | None:
    n = _norm(texto)
    for k, cod in sorted(PROV_LOOKUP.items(), key=lambda x: -len(x[0])):
        if re.search(rf"\b{re.escape(k)}\b", n):
            return cod
    return None


def _get_json(url: str, intentos: int = 3):
    for i in range(intentos):
        r = SESSION.get(url, timeout=30, verify=False)
        if r.status_code == 200:
            return r.json()
        if r.status_code in (429, 502, 503, 504) and i < intentos - 1:
            time.sleep(2 * (i + 1))
            continue
        r.raise_for_status()
    raise RuntimeError(f"Error HTTP en {url}")


def descargar_tabla_por_series(tabla_id: str, col_name: str) -> pd.DataFrame:
    print(f"Consultando metadatos de series para {col_name} (tabla {tabla_id})...")
    series_meta = _get_json(f"https://servicios.ine.es/wstempus/js/ES/SERIES_TABLA/{tabla_id}")
    seleccionadas: dict[str, str] = {}
    for s in series_meta:
        nom = s.get("Nombre", "")
        n = _norm(nom)
        cod_serie = s.get("COD")
        if not cod_serie:
            continue
        # Filtrar serie principal (número total de operaciones, no importe ni variaciones)
        if any(x in n for x in ("importe", "variacion", "tasa", "media", "capital")):
            continue
        if "total" not in n and "numero" not in n and "vivienda" not in n:
            continue
        prov = _match_prov(nom)
        if prov and prov not in seleccionadas:
            seleccionadas[prov] = cod_serie

    print(f"  -> {len(seleccionadas)} series provinciales identificadas; descargando datos...")
    rows = []
    for prov, cod_serie in sorted(seleccionadas.items()):
        data = _get_json(f"https://servicios.ine.es/wstempus/js/ES/DATOS_SERIE/{cod_serie}?nult=168")
        for d in data.get("Data", []):
            anio = d.get("Anyo")
            mes = d.get("FK_Periodo")
            val = d.get("Valor")
            if anio and mes in range(1, 13) and val is not None and anio >= 2013:
                rows.append({"provincia": prov, "periodo": f"{anio}T{(mes - 1) // 3 + 1}", col_name: float(val)})
        time.sleep(0.15)

    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=["provincia", "periodo", col_name])
    grp = df.groupby(["provincia", "periodo"], as_index=False).agg(val=(col_name, "sum"), n=(col_name, "count"))
    grp.loc[grp["n"] < 3, "val"] = float("nan")
    return grp[["provincia", "periodo", "val"]].rename(columns={"val": col_name})


def main() -> None:
    # Inicializar cookie de sesión en ine.es
    try:
        SESSION.get("https://www.ine.es/jaxiT3/Tabla.htm?t=24455", timeout=20, verify=False)
    except Exception:  # noqa: BLE001
        pass

    frames = []
    for col, tid in TABLAS_INE.items():
        try:
            frames.append(descargar_tabla_por_series(tid, col))
        except Exception as exc:  # noqa: BLE001
            print(f"Aviso: fallo descargando {col} ({tid}): {exc}")
    if not frames:
        print("El servidor del INE sigue devolviendo 503; el pipeline continuará sin indicadores adelantados extra.")
        return
    base = frames[0]
    for f in frames[1:]:
        base = base.merge(f, on=["provincia", "periodo"], how="outer")
    base = base.sort_values(["provincia", "periodo"]).reset_index(drop=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    base.to_csv(OUT, index=False)
    print(f"Guardado {OUT} ({len(base)} filas, provincias={base['provincia'].nunique()})")


if __name__ == "__main__":
    main()