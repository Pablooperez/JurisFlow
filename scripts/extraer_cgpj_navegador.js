/*
 * JurisFlow · Extractor de las Fichas Provinciales trimestrales del CGPJ
 * ---------------------------------------------------------------------
 * Es el código usado para construir data/raw/cgpj/*.csv (7-dic-2026).
 *
 * Uso:
 *  1. Abre en el navegador:
 *     https://www.poderjudicial.es/cgpj/es/Temas/Estadistica-Judicial/Estadistica-por-temas/Actividad-de-los-organos-judiciales/Juzgados-y-Tribunales/Informes-por-territorios-sobre-la-actividad-de-los-organos-judiciales/
 *  2. Abre la consola de desarrollador (F12 → Consola), pega este archivo y pulsa Enter.
 *  3. Ejecuta:  await jurisflowExtraer(2013, 2026)
 *     Se descargan (versión 2):
 *       cgpj_<area>.csv            fichas trimestrales (social, mercantil, contencioso, civil)
 *       cgpj_<area>_anual.csv      fichas ANUALES (T1T4): permiten derivar 2019T2
 *       cgpj_detalle_filas.csv     todas las filas de la página «Nº de Asuntos» (control Civil/Mercantil)
 *       manifest.csv               URL, estado HTTP, SHA256, tamaño, periodo leído y fecha de descarga
 *     Copia los cgpj_*.csv a data/raw/cgpj/ y manifest.csv a data/raw/, y ejecuta
 *       python scripts/verificar_extraccion.py   y   python -m jurisflow.pipeline
 *  Nota: la parte de fichas anuales y SHA256 se añadió el 7-dic-2026 sin poder ejecutarla
 *  en el navegador; la lectura de fichas trimestrales es la misma que generó los datos.
 *
 * Sin librerías externas: descomprime los PDF con DecompressionStream (nativo del navegador)
 * y lee los operadores de texto de la página "Nº de Asuntos".
 */
(() => {
  const PER = {
    1: 'c1d50c3bb1b0a210VgnVCM100000cb34e20a____',
    2: '02160c3bb1b0a210VgnVCM100000cb34e20a____',
    3: 'de460c3bb1b0a210VgnVCM100000cb34e20a____',
    4: '39860c3bb1b0a210VgnVCM100000cb34e20a____',
    A: 'f8b50c3bb1b0a210VgnVCM100000cb34e20a____',  // anual (Trimestre 1 al 4)
  };
  const FORM = '/cgpj/es/Temas/Estadistica-Judicial/Estadistica-por-temas/Actividad-de-los-organos-judiciales/Juzgados-y-Tribunales/Informes-por-territorios-sobre-la-actividad-de-los-organos-judiciales/';
  const MES = { ene: '01', jan: '01', feb: '02', mar: '03', abr: '04', apr: '04', may: '05', jun: '06', jul: '07', ago: '08', aug: '08', sep: '09', oct: '10', nov: '11', dic: '12', dec: '12' };
  const JMAP = { 'Civil': 'civil', 'Cont.-Admva.': 'contencioso', 'Mercantil': 'mercantil', 'Social': 'social' };

  async function inflate(bytes) {
    const ds = new DecompressionStream('deflate');
    const w = ds.writable.getWriter();
    w.write(bytes).catch(() => {}); w.close().catch(() => {});
    const r = ds.readable.getReader(); const chunks = [];
    try { for (;;) { const { done, value } = await r.read(); if (done) break; chunks.push(value); } } catch (e) { /* cola del stream */ }
    const n = chunks.reduce((a, c) => a + c.length, 0); const out = new Uint8Array(n); let o = 0;
    for (const c of chunks) { out.set(c, o); o += c.length; }
    return new TextDecoder('latin1').decode(out);
  }

  async function descargarPdf(url) {
    const r = await fetch(url);
    const buf = new Uint8Array(await r.arrayBuffer());
    const hash = [...new Uint8Array(await crypto.subtle.digest('SHA-256', buf))].map(b => b.toString(16).padStart(2, '0')).join('');
    return { status: r.status, buf, hash };
  }

  async function pdfStreams(buf) {
    const latin = new TextDecoder('latin1').decode(buf); const res = []; let i = 0;
    while ((i = latin.indexOf('stream', i)) !== -1) {
      if (latin.slice(i - 3, i) === 'end') { i += 6; continue; }
      let s = i + 6; if (latin[s] === '\r') s++; if (latin[s] === '\n') s++;
      const dict = latin.slice(latin.lastIndexOf(' obj', i), i);
      const L = +(dict.match(/\/Length (\d+)/) || [])[1];
      const e = L ? s + L : latin.indexOf('endstream', s);
      let txt = null; if (/FlateDecode/.test(dict) && !/Image/.test(dict)) txt = await inflate(buf.slice(s, e));
      res.push({ dict, txt }); i = e;
    }
    return res;
  }

  async function pdfLines(buf) {
    const st = await pdfStreams(buf); const pages = [];
    for (const s of st) {
      if (!s.txt || !/BT/.test(s.txt) || /^\d+ 0 \d+/.test(s.txt)) continue;
      const items = []; const re = /BT([\s\S]*?)ET/g; let m;
      while ((m = re.exec(s.txt))) {
        const b = m[1]; const tm = b.match(/([-\d.]+) ([-\d.]+) Tm/); if (!tm) continue;
        let str = ''; const sre = /\[((?:[^\]\\]|\\.)*)\]\s*TJ|\(((?:[^)\\]|\\.)*)\)\s*Tj/g; let q;
        while ((q = sre.exec(b))) {
          if (q[1] !== undefined) str += (q[1].match(/\(((?:[^)\\]|\\.)*)\)/g) || []).map(z => z.slice(1, -1)).join('');
          else str += q[2];
        }
        items.push({ x: +tm[1], y: +tm[2], s: str.replace(/\\(.)/g, '$1') });
      }
      const rows = {}; for (const it of items) { const k = Math.round(it.y); (rows[k] = rows[k] || []).push(it); }
      pages.push(Object.keys(rows).map(Number).sort((a, b) => b - a)
        .map(y => rows[y].sort((a, b) => a.x - b.x).map(i => i.s.trim()).filter(Boolean).join(' | ')));
    }
    return pages;
  }

  const num = s => (s === '-' ? '' : s.replace(/\./g, '').replace(',', '.'));

  function parseFicha(lines) {
    const out = []; let jur = null; let pend = null;
    const fecha = (lines.find(l => /Fecha Informe/.test(l)) || '').replace(/.*Fecha Informe:\s*/, '');
    for (let i = 0; i < lines.length; i++) {
      const l = lines[i];
      const mj = l.match(/^Jurisdicción ([^(:]+)/); if (mj) { jur = mj[1].trim(); continue; }
      const parts = l.split(' | ');
      const isNums = p => p.length >= 8 && p.slice(-8).every(x => /^-?[\d.,]+$|^-$/.test(x));
      let label = null, nums = null;
      if (isNums(parts) && parts.length > 8) { label = parts.slice(0, parts.length - 8).join(' '); nums = parts.slice(-8); }
      else if (isNums(parts) && parts.length === 8) { label = (pend || '').trim(); nums = parts; }
      else {
        pend = (/^\(|^Fecha|^Página/.test(l)) ? null
          : ((pend && !/TOTAL/.test(pend) && lines[i - 1] && !isNums(lines[i - 1].split(' | '))) ? pend + ' ' + parts.join(' ') : parts.join(' '));
        continue;
      }
      pend = null;
      if (/TOTAL JURISDICCIONES/.test(label)) jur = 'TODAS';
      out.push({ jur, label: label.replace(/\s+/g, ' '), organos: num(nums[0]), pend_ini: num(nums[1]), ingresados: num(nums[2]), resueltos: num(nums[4]), pend_fin: num(nums[6]) });
    }
    return { fecha, rows: out };
  }

  async function fichaUrl(prov, anio, q) {
    const fd = new URLSearchParams({ comunidad: '19', provincia: prov, filtroAnio: String(anio), periodo: PER[q], esLimpiar: '' });
    const html = await fetch(FORM, { method: 'POST', body: fd, headers: { 'Content-Type': 'application/x-www-form-urlencoded' } }).then(r => r.text());
    const doc = new DOMParser().parseFromString(html, 'text/html');
    const a = [...doc.querySelectorAll('a')].find(a => /Ficha Provincial/.test(a.textContent));
    return a ? a.getAttribute('href') : null;
  }

  const iso = f => { const m = f.toLowerCase().replace(/\./g, '').match(/(\d{1,2})\s*([a-z]{3})\s*(\d{4})/); return m ? `${m[3]}-${MES[m[2]]}-${m[1].padStart(2, '0')}` : ''; };

  function descargar(nombre, texto) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([texto], { type: 'text/csv' }));
    a.download = nombre; a.click();
  }

  const csvCell = v => (v === undefined || v === null ? '' : /[",\n]/.test(String(v)) ? '"' + String(v).replace(/"/g, '""') + '"' : String(v));

  async function procesarFicha(prov, y, q, filas, detalle, manifest, errores) {
    const etiqueta = q === 'A' ? `${y}A` : `${y}T${q}`;
    const u = await fichaUrl(prov, y, q);
    if (!u) { errores.push(`${prov} ${etiqueta}: sin ficha en el buscador`); manifest.push({ prov, periodo: etiqueta, url: '', http: 'sin_enlace' }); return; }
    const d = await descargarPdf(u);
    const m = { prov, periodo: etiqueta, url: location.origin + u, http: d.status, sha256: d.hash, bytes: d.buf.length, descargado: new Date().toISOString() };
    manifest.push(m);
    if (d.status !== 200) { errores.push(`${prov} ${etiqueta}: HTTP ${d.status}`); return; }
    const pages = await pdfLines(d.buf);
    const pg = pages.find(p => p.some(l => /Nº de Asuntos/.test(l))) || pages[0];
    const per = (pg.find(l => /Trimestre/.test(l)) || '').match(/Trimestre\s+(\d)\s+al\s+(\d)/);
    const esperado = q === 'A' ? ['1', '4'] : [String(q), String(q)];
    m.periodo_leido = per ? `${per[1]}-${per[2]}` : '';
    if (!per || per[1] !== esperado[0] || per[2] !== esperado[1]) { errores.push(`${prov} ${etiqueta}: periodo inesperado`); return; }
    const r = parseFicha(pg);
    m.fecha_informe = iso(r.fecha); m.pagina = 1; m.tabla = 'Nº de Asuntos';
    for (const x of r.rows) {
      detalle.push({ prov, periodo: etiqueta, jur: x.jur, fila: x.label, ...x, fecha: iso(r.fecha) });
      const jur = /Mercantil/.test(x.label) ? 'Mercantil' : x.jur;
      if (!(jur in JMAP) || (jur !== 'Mercantil' && x.label !== 'TOTAL')) continue;
      filas.push({ area: JMAP[jur], prov, periodo: etiqueta, anual: q === 'A', ...x, fecha: iso(r.fecha) });
    }
  }

  window.jurisflowExtraer = async function (desde = 2013, hasta = new Date().getFullYear(), provincias = ['03', '12', '46'], conAnual = true) {
    const filas = [], detalle = [], manifest = [], errores = [];
    for (let y = desde; y <= hasta; y++) {
      const periodos = conAnual ? [1, 2, 3, 4, 'A'] : [1, 2, 3, 4];
      await Promise.all(provincias.flatMap(prov => periodos.map(q =>
        procesarFicha(prov, y, q, filas, detalle, manifest, errores).catch(e => errores.push(`${prov} ${y}${q}: ${e}`)))));
      console.log(`JurisFlow: ${y} listo (${filas.length} filas)`);
    }
    const cab = 'provincia,periodo,organos,pend_ini,ingresados,resueltos,pend_fin,fecha_informe\n';
    for (const area of Object.values(JMAP)) {
      for (const anual of [false, true]) {
        const rows = filas.filter(f => f.area === area && f.anual === anual).sort((a, b) => (a.prov + a.periodo).localeCompare(b.prov + b.periodo));
        if (!rows.length) continue;
        const csv = cab + rows.map(f => [f.prov, anual ? `${f.periodo.slice(0, 4)}T1T4` : f.periodo, f.organos, f.pend_ini, f.ingresados, f.resueltos, f.pend_fin, f.fecha].join(',')).join('\n') + '\n';
        descargar(`cgpj_${area}${anual ? '_anual' : ''}.csv`, csv);
      }
    }
    descargar('cgpj_detalle_filas.csv', 'provincia,periodo,jurisdiccion,fila,organos,pend_ini,ingresados,resueltos,pend_fin,fecha_informe\n' +
      detalle.map(f => [f.prov, f.periodo, f.jur, f.fila, f.organos, f.pend_ini, f.ingresados, f.resueltos, f.pend_fin, f.fecha].map(csvCell).join(',')).join('\n') + '\n');
    descargar('manifest.csv', 'provincia,periodo,url,http,sha256,bytes,periodo_leido,pagina,tabla,fecha_informe,fecha_descarga\n' +
      manifest.map(m => [m.prov, m.periodo, m.url, m.http, m.sha256, m.bytes, m.periodo_leido, m.pagina, m.tabla, m.fecha_informe, m.descargado].map(csvCell).join(',')).join('\n') + '\n');
    console.table(errores);
    return { filas: filas.length, errores };
  };
  console.log('JurisFlow v2: ejecuta  await jurisflowExtraer(2013, 2026)');
})();
