"""Prueba de la app con Streamlit AppTest: todas las provincias, áreas, horizontes y pestañas sin excepciones."""
from pathlib import Path

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")
APP = str(Path(__file__).resolve().parents[1] / "app" / "streamlit_app.py")


@pytest.mark.parametrize("prov", ["03", "12", "46"])
@pytest.mark.parametrize("area", ["social", "mercantil", "contencioso", "civil"])
def test_app_sin_errores(prov, area):
    at = st_testing.AppTest.from_file(APP, default_timeout=120)
    at.run()
    at.sidebar.selectbox[1].set_value(prov)
    at.sidebar.selectbox[2].set_value(area)
    at.run()
    assert not at.exception, at.exception
    for key in ["hr", "he", "hx"]:
        for h in [1, 2, 3, 4]:
            at.radio(key=key).set_value(h)
            at.run()
            assert not at.exception, (key, h, at.exception)
    at.selectbox(key="ini").set_value(0)  # intervención en un trimestre pasado: debe avisar, no fallar
    at.run()
    assert not at.exception
    assert any("ya terminó" in w.value for w in at.warning)


def test_app_detecta_mezcla_de_versiones(tmp_path, monkeypatch):
    import json
    import shutil
    root = Path(APP).parents[1]
    man = root / "models" / "run_manifest.json"
    backup = man.read_text(encoding="utf-8")
    try:
        d = json.loads(backup)
        d["ficheros"]["prevision_flujos.csv"] = "0" * 64
        man.write_text(json.dumps(d), encoding="utf-8")
        at = st_testing.AppTest.from_file(APP, default_timeout=60)
        at.run()
        assert any("misma ejecución" in e.value for e in at.error)
    finally:
        man.write_text(backup, encoding="utf-8")
