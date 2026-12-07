"""Prueba el extractor del navegador (scripts/extraer_cgpj_navegador.js) en Node con un PDF sintético.

Comprueba descompresión, lectura de texto, parseo de filas, periodo anual y SHA256.
Se omite si Node no está instalado.
"""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js no disponible")


def test_extractor_pdf_sintetico(tmp_path):
    pdf = tmp_path / "f.pdf"
    subprocess.run([sys.executable, str(ROOT / "tests/js/crear_pdf_sintetico.py"), str(pdf)], check=True)
    src = (ROOT / "scripts/extraer_cgpj_navegador.js").read_text(encoding="utf-8")
    src = src.replace("(() => {", "globalThis.window=globalThis;(() => {", 1)
    i = src.rindex("})();")
    src = src[:i] + "globalThis.__t={pdfLines,parseFicha,descargarPdf,iso};\n" + src[i:]
    src += f"""
const fs=require('fs');
globalThis.fetch=async()=>({{status:200,arrayBuffer:async()=>{{const b=fs.readFileSync({json.dumps(str(pdf))});return b.buffer.slice(b.byteOffset,b.byteOffset+b.length)}}}});
(async()=>{{const d=await __t.descargarPdf('x');const p=await __t.pdfLines(d.buf);const r=__t.parseFicha(p[0]);
process.stdout.write(JSON.stringify({{hash:d.hash, per:(p[0].find(l=>/Trimestre/.test(l))||'').match(/Trimestre\\s+(\\d)\\s+al\\s+(\\d)/).slice(1), fecha:__t.iso(r.fecha), rows:r.rows.map(x=>[x.jur,x.label,x.organos,x.pend_ini,x.ingresados,x.resueltos,x.pend_fin])}}));}})();
"""
    js = tmp_path / "run.js"
    js.write_text(src, encoding="utf-8")
    out = subprocess.run(["node", str(js)], capture_output=True, text=True, check=True).stdout
    o = json.loads(out[out.index("{"):])
    assert o["hash"] == hashlib.sha256(pdf.read_bytes()).hexdigest()
    assert o["per"] == ["1", "4"]
    assert o["fecha"] == "2019-12-12"
    rows = {(r[0], r[1]): r[2:] for r in o["rows"]}
    assert rows[("Civil", "TOTAL")] == ["38", "25942", "9695", "9044", "26471"]
    assert rows[("Social", "TOTAL")] == ["17", "19403", "5390", "3203", "20813"]
    assert rows[("Civil", "Jdos. de lo Mercantil")][1] == "3445"
