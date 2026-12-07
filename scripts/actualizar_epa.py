"""Descarga las tasas de paro, empleo y actividad de la EPA (INE, tabla 65349) para
Alicante, Castellón y Valencia y escribe data/raw/ine/epa_65349_cv.csv.

    python scripts/actualizar_epa.py

Usa la API pública JSON del INE (servicios.ine.es/wstempus). Necesita conexión a Internet.
"""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import date
import re
import urllib.request
from pathlib import Path

URL = "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/65349?nult=80"
OUT = Path(__file__).resolve().parents[1] / "data" / "raw" / "ine" / "epa_65349_cv.csv"
PROV = {"Alicante": "03", "Castell": "12", "Valencia/": "46"}


def main() -> None:
    with urllib.request.urlopen(URL, timeout=60) as r:
        crudo = r.read()
    # Copia inmutable de la respuesta original del INE + SHA256 (trazabilidad, punto 02)
    copia = OUT.parent / f"respuesta_65349_{date.today().isoformat()}.json"
    copia.write_bytes(crudo)
    print(f"{copia.name}  sha256={hashlib.sha256(crudo).hexdigest()}")
    series = json.loads(crudo)
    rows: dict[tuple[str, str], dict[str, float]] = {}
    for s in series:
        name = s["Nombre"]
        if "Ambos sexos" not in name:
            continue
        code = next((c for k, c in PROV.items() if k in name), None)
        if code is None:
            continue
        kind = "tasa_actividad" if "actividad" in name else "tasa_paro" if "paro" in name else "tasa_empleo"
        for x in s["Data"]:
            if x["Anyo"] < 2012 or x["Valor"] is None:
                continue
            per = f"{x['Anyo']}T{x['FK_Periodo'] - 18}"  # FK_Periodo 19..22 = T1..T4
            rows.setdefault((code, per), {})[kind] = x["Valor"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["provincia", "periodo", "tasa_actividad", "tasa_paro", "tasa_empleo"])
        for (code, per) in sorted(rows):
            v = rows[(code, per)]
            w.writerow([code, per, v.get("tasa_actividad"), v.get("tasa_paro"), v.get("tasa_empleo")])
    print(f"{OUT}: {len(rows)} filas")


if __name__ == "__main__":
    main()
