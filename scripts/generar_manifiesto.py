"""Genera data/raw/manifest.csv para los datos actuales (extracción del 7-dic-2026).

Para cada provincia, trimestre y área registra la URL de la ficha, la página y fila de
origen, la fecha del informe y el estado de verificación. La extracción original no
guardó los PDF ni su SHA256: esas columnas quedan como «pendiente» hasta ejecutar el
extractor v2 (que sí los calcula) y sustituir este manifiesto por el suyo.

    python scripts/generar_manifiesto.py
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
BASE = "https://www.poderjudicial.es/stfls/CGPJ/ESTADÍSTICA/RESÚMENES ESTADÍSTICOS/FICHERO/"
NOMBRE = {"03": "ALICANTE", "12": "CASTELLON", "46": "VALENCIA"}
FILA = {
    "social": "TOTAL · Jurisdicción Social",
    "contencioso": "TOTAL · Jurisdicción Cont.-Admva.",
    "civil": "TOTAL · Jurisdicción Civil (incluye Mercantil)",
    "mercantil": "Jdos. de lo Mercantil / Sección de lo Mercantil del TI",
}


def url(prov: str, periodo: str) -> str:
    y, q = periodo.split("T")
    return f"{BASE}PROV-{y}-19-{prov}-{NOMBRE[prov]}-T{q}T{q}_1.0.0.pdf"


def main() -> None:
    muestra = pd.read_csv(ROOT / "docs" / "verificacion" / "muestra_contrastada.csv", dtype={"provincia": str})
    contrastadas = set(zip(muestra["provincia"], muestra["periodo"], muestra["area"]))
    rows = []
    for area in FILA:
        d = pd.read_csv(RAW / "cgpj" / f"cgpj_{area}.csv", dtype={"provincia": str})
        for _, r in d.iterrows():
            rows.append({
                "fuente": "CGPJ", "provincia": r.provincia, "periodo": r.periodo, "area": area,
                "url": url(r.provincia, r.periodo), "http": 200, "pagina": 1, "tabla": "Nº de Asuntos",
                "fila": FILA[area], "fecha_informe": r.fecha_informe,
                "fecha_publicacion": "no verificada (se usa fecha_informe como aproximación)",
                "fecha_descarga": "2026-12-07", "sha256": "pendiente (extractor v2)",
                "verificacion_manual": "contrastada" if (r.provincia, r.periodo, area) in contrastadas else "no contrastada",
            })
        for prov in NOMBRE:
            rows.append({
                "fuente": "CGPJ", "provincia": prov, "periodo": "2019T2", "area": area, "url": url(prov, "2019T2"),
                "http": 404, "pagina": "", "tabla": "", "fila": FILA[area], "fecha_informe": "",
                "fecha_publicacion": "", "fecha_descarga": "2026-12-07", "sha256": "",
                "verificacion_manual": "ficha trimestral inexistente; la anual T1T4 de 2019 sí existe (comprobado 7-dic-2026)",
            })
    e = pd.read_csv(RAW / "ine" / "epa_65349_cv.csv", dtype={"provincia": str})
    for _, r in e.iterrows():
        rows.append({
            "fuente": "INE EPA tabla 65349", "provincia": r.provincia, "periodo": r.periodo, "area": "economia",
            "url": "https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/65349", "http": 200, "pagina": "", "tabla": "65349",
            "fila": "Tasas de actividad, paro y empleo. Ambos sexos", "fecha_informe": "",
            "fecha_publicacion": "aproximada: cierre del trimestre + 30 días", "fecha_descarga": "2026-12-07",
            "sha256": "pendiente (actualizar_epa.py guarda la respuesta)", "verificacion_manual": "suma de control 22055.34",
        })
    out = pd.DataFrame(rows).sort_values(["fuente", "area", "provincia", "periodo"])
    out.to_csv(RAW / "manifest.csv", index=False)
    print(f"{RAW / 'manifest.csv'}: {len(out)} filas; contrastadas a mano: {(out.verificacion_manual == 'contrastada').sum()}")


if __name__ == "__main__":
    main()
