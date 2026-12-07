"""Extractor nacional (v3) contra una página del CGPJ simulada con jsdom y PDFs sintéticos.

Requiere Node y `npm install` en tests/js (o la variable JSDOM_NODE_MODULES). Si no, se omite.
"""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NM = Path(os.environ.get("JSDOM_NODE_MODULES", ROOT / "tests" / "js" / "node_modules"))
pytestmark = pytest.mark.skipif(shutil.which("node") is None or not (NM / "jsdom").exists(), reason="Node o jsdom no disponibles")


def test_extractor_nacional_simulado(tmp_path):
    subprocess.run(["node", str(ROOT / "tests/js/simular_cgpj.js"), str(NM), str(ROOT / "scripts/extraer_cgpj_navegador.js"), str(tmp_path)],
                   check=True, capture_output=True, timeout=120)
    for _ in range(50):
        if (tmp_path / "resumen.json").exists():
            break
        time.sleep(0.1)
    r = json.loads((tmp_path / "resumen.json").read_text())
    assert r == {"territorios": 4, "fichas": 16, "filas": 48, "errores": 4}
    f = pd.read_csv(tmp_path / "jurisflow_filas_espana_2019-2019.csv", dtype=str)
    assert set(f["nombre_cgpj"]) == {"Alicante", "Castellón/Castelló", "Valencia/València", "Ceuta"}
    merc = f[f["area"] == "mercantil"]
    assert (merc["fila"] == "Jdos. de lo Mercantil").all()  # no la fila de 1ª Inst. con competencia mercantil
    e = pd.read_csv(tmp_path / "jurisflow_errores_espana_2019-2019.csv", dtype=str)
    assert set(e["periodo"]) == {"2019T2"}
    m = pd.read_csv(tmp_path / "jurisflow_manifest_espana_2019-2019.csv", dtype=str)
    assert m["sha256"].str.fullmatch(r"[0-9a-f]{64}").all()
