"""Descarga el GeoJSON oficial de las 52 provincias de España con código INE (01-52)."""
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "geo" / "provincias_es.geojson"
URL = "https://raw.githubusercontent.com/codeforgermany/click_that_hood/main/public/data/spain-provinces.geojson"


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(URL, headers={"User-Agent": "JurisFlow/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    for feat in data.get("features", []):
        props = feat.setdefault("properties", {})
        cod = str(props.get("cod_prov", "")).strip().zfill(2)
        props["cod_prov"] = cod

    OUT.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"Guardado {OUT} con {len(data.get('features', []))} provincias.")


if __name__ == "__main__":
    main()