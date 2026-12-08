"""Convierte la extracción compacta hecha en el navegador (CGPJ + EPA) a los ficheros del proyecto.

    python scripts/importar_compacto.py <cgpj_compacto.txt> <epa_compacta.txt>

Formato del CGPJ (una línea por registro, separador «|»):
    F|comunidad|provincia_cgpj|nombre|periodo|fecha_informe|sha256|bytes|url   ficha leída
    R|comunidad|provincia_cgpj|periodo|area|fila|organos|pend_ini|ingresados|resueltos|pend_fin
    D|comunidad|provincia_cgpj|periodo|fila|organos|pend_ini|ingresados|resueltos|pend_fin   (detalle Civil)
    E|comunidad|provincia_cgpj|nombre|periodo|motivo                             incidencia
Formato de la EPA:
    SHA|sha256 de la respuesta original del INE|bytes|fecha de descarga
    S|nombre de la serie|AAAAT:valor AAAAT:valor ...

Escribe data/extraccion/jurisflow_{filas,detalle,manifest,errores}_navegador.csv y
data/raw/ine/epa_65349.csv (+ epa_65349_cv.csv), y después ejecuta preparar_extraccion.py.
"""
from __future__ import annotations

import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from jurisflow.provincias import codigo_por_nombre  # noqa: E402

CB = ["comunidad", "provincia_cgpj", "nombre_cgpj", "periodo"]
CN = ["organos", "pend_ini", "ingresados", "resueltos", "pend_fin", "fecha_informe"]


def _escribir(ruta: Path, cols: list[str], filas: list[dict]) -> None:
    with ruta.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(filas)


def importar_cgpj(fichero: Path, destino: Path) -> dict[str, int]:
    fichas: dict[tuple[str, str, str], dict] = {}
    filas, detalle, errores = [], [], []
    for linea in fichero.read_text(encoding="utf-8").splitlines():
        p = linea.split("|")
        if p[0] == "F":
            _, com, prov, nombre, per, fecha, sha, nbytes, url = p[:9]
            fichas[(com, prov, per)] = {"comunidad": com, "provincia_cgpj": prov, "nombre_cgpj": nombre, "periodo": per,
                                        "fecha_informe": fecha, "sha256": sha, "bytes": nbytes,
                                        "url": "https://www.poderjudicial.es" + url if url.startswith("/") else url}
        elif p[0] == "E":
            errores.append(dict(zip(CB + ["motivo"], p[1:6])))
    for linea in fichero.read_text(encoding="utf-8").splitlines():
        p = linea.split("|")
        if p[0] not in ("R", "D"):
            continue
        com, prov, per = p[1], p[2], p[3]
        f = fichas.get((com, prov, per))
        if f is None:
            raise SystemExit(f"Fila sin ficha: {linea}")
        base = {"comunidad": com, "provincia_cgpj": prov, "nombre_cgpj": f["nombre_cgpj"], "periodo": per, "fecha_informe": f["fecha_informe"]}
        if p[0] == "R":
            area, fila, *nums = p[4:]
            filas.append({**base, "area": area, "fila": fila, **dict(zip(CN[:5], nums))})
        else:
            fila, *nums = p[4:]
            detalle.append({**base, "jurisdiccion": "Civil", "fila": fila, **dict(zip(CN[:5], nums))})
    destino.mkdir(parents=True, exist_ok=True)
    _escribir(destino / "jurisflow_filas_navegador.csv", CB + ["area", "fila"] + CN, filas)
    _escribir(destino / "jurisflow_detalle_navegador.csv", CB + ["jurisdiccion", "fila"] + CN, detalle)
    _escribir(destino / "jurisflow_manifest_navegador.csv", CB + ["url", "sha256", "bytes", "fecha_informe"], list(fichas.values()))
    _escribir(destino / "jurisflow_errores_navegador.csv", CB + ["motivo"], errores)
    return {"fichas": len(fichas), "filas": len(filas), "detalle": len(detalle), "errores": len(errores)}


def importar_epa(fichero: Path, salida: Path) -> dict[str, object]:
    lineas = fichero.read_text(encoding="utf-8").splitlines()
    cab = lineas[0].split("|")
    assert cab[0] == "SHA" and lineas[-1] == "FIN_EPA", "EPA compacta incompleta"
    rows: dict[tuple[str, str], dict[str, float]] = {}
    for l in lineas[1:-1]:
        _, nombre, valores = l.split("|", 2)
        if "Ambos sexos" not in nombre:
            continue
        partes = [x.strip() for x in nombre.split(".") if x.strip()]
        code = next((c for c in (codigo_por_nombre(x) for x in partes[1:]) if c), None)
        if code is None:
            continue
        kind = "tasa_actividad" if "actividad" in nombre else "tasa_paro" if "paro" in nombre else "tasa_empleo"
        for tok in valores.split():
            k, v = tok.split(":")
            rows.setdefault((code, f"{k[:4]}T{k[4]}"), {})[kind] = float(v)
    with salida.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["provincia", "periodo", "tasa_actividad", "tasa_paro", "tasa_empleo"])
        for (code, per) in sorted(rows):
            v = rows[(code, per)]
            w.writerow([code, per, v.get("tasa_actividad"), v.get("tasa_paro"), v.get("tasa_empleo")])
    with salida.open(encoding="utf-8") as f, (salida.parent / "epa_65349_cv.csv").open("w", encoding="utf-8", newline="") as g:
        for i, line in enumerate(f):
            if i == 0 or line[:2] in ("03", "12", "46"):
                g.write(line)
    (salida.parent / "procedencia_epa.txt").write_text(
        f"Tabla 65349 del INE (servicios.ine.es/wstempus/js/ES/DATOS_TABLA/65349?nult=80)\n"
        f"Respuesta original: {cab[2]} bytes, sha256 {cab[1]}, descargada {cab[3]} desde el navegador.\n", encoding="utf-8")
    return {"filas": len(rows), "provincias": len({c for c, _ in rows}), "sha256": cab[1]}


if __name__ == "__main__":
    ext = ROOT / "data" / "extraccion"
    print("CGPJ:", importar_cgpj(Path(sys.argv[1]), ext))
    print("EPA:", importar_epa(Path(sys.argv[2]), ROOT / "data" / "raw" / "ine" / "epa_65349.csv"))
    subprocess.run([sys.executable, str(ROOT / "scripts" / "preparar_extraccion.py"), str(ext)], check=True)
