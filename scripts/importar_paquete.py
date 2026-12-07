"""Importa el paquete único que genera la extracción automática en el navegador.

    python scripts/importar_paquete.py jurisflow_espana.json

El paquete contiene los CSV del extractor del CGPJ (por comunidad) y la respuesta original del INE
(tabla 65349) con su SHA256. Este script:
  1. escribe los CSV en data/extraccion/,
  2. guarda la respuesta del INE y comprueba su SHA256,
  3. ejecuta preparar_extraccion.py y actualizar_epa.py sobre esos ficheros.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(paquete: Path) -> None:
    d = json.loads(paquete.read_text(encoding="utf-8"))
    ext = ROOT / "data" / "extraccion"
    ext.mkdir(parents=True, exist_ok=True)
    for nombre, texto in d["cgpj"].items():
        if not nombre.startswith("jurisflow_") or "/" in nombre or "\\" in nombre or not nombre.endswith(".csv"):
            raise SystemExit(f"Nombre de fichero no válido en el paquete: {nombre!r}")
        (ext / nombre).write_text(texto, encoding="utf-8")
    print(f"{len(d['cgpj'])} ficheros del CGPJ en {ext}")

    crudo = d["epa_raw"].encode("utf-8")
    sha = hashlib.sha256(crudo).hexdigest()
    if sha != d["epa_sha256"]:
        raise SystemExit(f"El SHA256 de la respuesta del INE no coincide ({sha} ≠ {d['epa_sha256']})")
    fecha = d.get("fecha", "")[:10] or "sin_fecha"
    epa = ROOT / "data" / "raw" / "ine" / f"respuesta_65349_{fecha}.json"
    epa.write_bytes(crudo)
    print(f"INE: {epa.name} sha256={sha}")

    subprocess.run([sys.executable, str(ROOT / "scripts" / "preparar_extraccion.py"), str(ext)], check=True)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "actualizar_epa.py"), str(epa)], check=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
