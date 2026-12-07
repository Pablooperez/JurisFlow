"""Descarga las tasas de paro, empleo y actividad de la EPA (INE, tabla 65349) para las
52 provincias y escribe data/raw/ine/epa_65349.csv (y epa_65349_cv.csv con la Comunitat Valenciana).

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
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "ine" / "epa_65349.csv"
import sys  # noqa: E402
sys.path.insert(0, str(ROOT / "src"))
from jurisflow.provincias import codigo_por_nombre  # noqa: E402


def main(fichero: str | None = None) -> None:
    """Sin argumentos descarga de la API; con un fichero usa una respuesta del INE ya descargada."""
    if fichero:
        crudo = Path(fichero).read_bytes()
    else:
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
        partes = [x.strip() for x in name.split(".") if x.strip()]
        # El INE escribe «Tasa de actividad. Ambos sexos. Valencia/València. Total.»; la provincia
        # puede ir en cualquier posición, así que se busca la parte que corresponde a una provincia.
        code = next((c for c in (codigo_por_nombre(x) for x in partes[1:]) if c), None)
        if code is None:
            continue  # Total Nacional u otros agregados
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
    print(f"{OUT}: {len(rows)} filas · {len({c for c, _ in rows})} provincias")
    cv = OUT.parent / "epa_65349_cv.csv"
    with OUT.open(encoding="utf-8") as f, cv.open("w", encoding="utf-8", newline="") as g:
        for i, line in enumerate(f):
            if i == 0 or line[:2] in ("03", "12", "46"):
                g.write(line)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
