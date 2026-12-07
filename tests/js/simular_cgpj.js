// Prueba del extractor nacional con una página del CGPJ simulada (jsdom) y PDFs sintéticos.
// Uso: node tests/js/simular_cgpj.js <ruta_jsdom_node_modules> <extractor.js> <salida_dir>
const path = require('path');
const fs = require('fs');
const zlib = require('zlib');
const { JSDOM } = require(path.join(process.argv[2], 'jsdom'));
const SRC = fs.readFileSync(process.argv[3], 'utf8');
const OUT = process.argv[4];

// Comunidades simuladas: CV con 3 provincias y Ceuta sin provincias (solo nivel TSJ)
const PROVS = { '19': [['00', 'Datos a nivel TSJ'], ['03', 'Alicante'], ['12', 'Castellón/Castelló'], ['46', 'Valencia/València']], '10': [['00', 'Datos a nivel TSJ']] };
const html = `<select id="comunidad" name="comunidad"><option value="">Seleccione</option><option value="19">Comunidad Valenciana</option><option value="10">Ceuta</option></select><select name="provincia"></select>`;
const dom = new JSDOM(html, { url: 'https://www.poderjudicial.es/cgpj/es/x/', runScripts: 'outside-only' });
const w = dom.window;
w.actualizarComboProv = () => {
  const sel = w.document.querySelector('select[name=provincia]');
  sel.innerHTML = '';
  for (const [v, t] of PROVS[w.document.getElementById('comunidad').value] || []) { const o = w.document.createElement('option'); o.value = v; o.text = t; sel.appendChild(o); }
};

function pdf(q, prov, anual) {
  const L = [];
  const bt = (x, y, t) => L.push(`BT\n/F1 9 Tf\n1 0 0 1 ${x} ${y} Tm\n[(${t})] TJ\nET`);
  const row = (y, label, n) => { bt(100, y, label); n.forEach((v, i) => bt(300 + 40 * i, y, v)); };
  bt(100, 700, 'Nº de Asuntos'); bt(100, 680, `Año:  2019     Trimestre   ${anual ? '1 al 4' : q + ' al ' + q}`);
  bt(100, 660, 'Jurisdicción Civil ( 1 ):');
  const k = anual ? 4 : 1, base = Number(prov) || 51;
  row(640, 'Jdos. 1ª Instancia', ['10', String(1000 * base), String(400 * k), '40,00', String(380 * k), '38,00', '1.020', '102,00']);
  row(620, 'Jdos. de lo Mercantil', ['2', '300', String(50 * k), '25,00', String(40 * k), '20,00', '310', '155,00']);
  row(600, 'Jdos. 1ª Instª. e Instr. con competencia mercantil', ['1', '5', '1', '1,00', '1', '1,00', '5', '5,00']);
  row(580, 'TOTAL', ['13', String(1000 * base + 305), String(451 * k), '34,69', String(421 * k), '32,38', '1.335', '102,69']);
  bt(100, 560, 'Jurisdicción Social:');
  row(540, 'TOTAL', ['3', '900', String(200 * k), '66,67', String(180 * k), '60,00', '920', '306,67']);
  bt(100, 500, 'Fecha Informe: 12 dic. 2019');
  const comp = zlib.deflateSync(Buffer.from(L.join('\n'), 'latin1'));
  return Buffer.concat([Buffer.from(`%PDF-1.7\n4 0 obj\n<</Filter/FlateDecode/Length ${comp.length}>>\nstream\n`), comp, Buffer.from('\nendstream\nendobj\n%%EOF\n')]);
}
const PERCODE = { 'c1d5': 1, '0216': 2, 'de46': 3, '3986': 4, 'f8b5': 'A' };
w.fetch = async (url, opt) => {
  if (opt && opt.method === 'POST') {
    const p = new URLSearchParams(opt.body.toString());
    const q = PERCODE[p.get('periodo').slice(0, 4)];
    if (q === 2 && p.get('filtroAnio') === '2019') return { text: async () => '<a href="/otra.pdf">nada</a>' };  // hueco real
    const prov = p.get('provincia');
    const txt = prov === '00' ? 'Ficha TSJ: Ceuta' : 'Ficha Provincial: datos';
    return { text: async () => `<a href="/stfls/FICHERO/PROV-${prov}-${q}.pdf">${txt}</a>` };
  }
  const m = url.match(/PROV-(\d+)-(\w)\.pdf/);
  const b = pdf(m[2], m[1], m[2] === 'A');
  return { status: 200, arrayBuffer: async () => b.buffer.slice(b.byteOffset, b.byteOffset + b.length) };
};
const descargas = {};
w.URL.createObjectURL = blob => { const id = 'blob:' + Math.random(); descargas[id] = blob; return id; };
w.HTMLAnchorElement.prototype.click = function () { const b = descargas[this.href]; b.text().then(t => fs.writeFileSync(path.join(OUT, this.download), t)); };
for (const k of ['DecompressionStream', 'Blob', 'Response', 'TextDecoder', 'crypto', 'URLSearchParams']) Object.defineProperty(w, k, { value: globalThis[k], configurable: true, writable: true });
w.eval(SRC);
w.jurisflowExtraer({ desde: 2019, hasta: 2019, paralelo: 4 }).then(r => { setTimeout(() => { fs.writeFileSync(path.join(OUT, 'resumen.json'), JSON.stringify(r)); }, 300); });
