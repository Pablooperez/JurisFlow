/*
 * JurisFlow · Extractor NACIONAL de las Fichas Provinciales del CGPJ (versión 3)
 * ------------------------------------------------------------------------------
 * Recorre todas las comunidades y provincias del buscador «Informes por territorios»
 * (52 provincias, incluidas Ceuta y Melilla) y lee la página «Nº de Asuntos» de cada ficha
 * trimestral y anual. Sin librerías externas: descomprime los PDF con DecompressionStream.
 *
 * Uso:
 *  1. Abre en el navegador:
 *     https://www.poderjudicial.es/cgpj/es/Temas/Estadistica-Judicial/Estadistica-por-temas/Actividad-de-los-organos-judiciales/Juzgados-y-Tribunales/Informes-por-territorios-sobre-la-actividad-de-los-organos-judiciales/
 *  2. F12 → Consola, pega este archivo entero y pulsa Enter.
 *     (Chrome puede pedir que escribas «allow pasting» la primera vez.)
 *  3. Ejecuta una de estas órdenes:
 *       await jurisflowExtraer()                                   // España completa, 2013–año actual
 *       await jurisflowExtraer({ comunidades: ['01', '09'] })      // solo Andalucía y Cataluña
 *       await jurisflowExtraer({ desde: 2024, hasta: 2026 })        // solo años recientes
 *     Para España completa son unas 3.600 fichas (~1 GB de PDF leídos, no guardados) y puede
 *     tardar 30–60 minutos. Puedes hacerlo por comunidades en varias sesiones.
 *     Si el navegador pregunta, permite que la página descargue varios archivos.
 *  4. Se descargan, con un sufijo por lote:
 *       jurisflow_filas_<lote>.csv     filas TOTAL de cada jurisdicción y filas de Mercantil
 *       jurisflow_detalle_<lote>.csv   todas las filas de «Nº de Asuntos» (control Civil/Mercantil)
 *       jurisflow_manifest_<lote>.csv  URL, HTTP, SHA256, tamaño, periodo leído y fecha de descarga
 *       jurisflow_errores_<lote>.csv   fichas no encontradas o ilegibles
 *  5. Copia todos esos ficheros a data/extraccion/ y ejecuta:
 *       python scripts/preparar_extraccion.py     (une lotes, asigna códigos INE y valida)
 *       python scripts/verificar_extraccion.py
 *       python -m jurisflow.pipeline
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
  const JMAP = { 'Civil': 'civil', 'Cont.-Admva.': 'contencioso', 'Social': 'social' };
  // Fila propia de los juzgados/secciones de lo Mercantil (no «1ª Inst. con competencia mercantil»)
  const RE_MERCANTIL = /^(Jdos\.?|Juzgados?|Secci[oó]n)\s+de\s+lo\s+Mercantil/i;
  const sleep = ms => new Promise(r => setTimeout(r, ms));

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


  const iso = f => { const m = String(f).toLowerCase().replace(/\./g, '').match(/(\d{1,2})\s*([a-z]{3})\s*(\d{4})/); return m ? `${m[3]}-${MES[m[2]]}-${m[1].padStart(2, '0')}` : ''; };
  const csvCell = v => (v === undefined || v === null ? '' : /[",\n]/.test(String(v)) ? '"' + String(v).replace(/"/g, '""') + '"' : String(v));
  const toCsv = (cols, rows) => cols.join(',') + '\n' + rows.map(r => cols.map(c => csvCell(r[c])).join(',')).join('\n') + '\n';

  function descargar(nombre, texto) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([texto], { type: 'text/csv;charset=utf-8' }));
    a.download = nombre; a.click();
  }

  async function conReintentos(fn, intentos = 3) {
    let ultimo;
    for (let i = 0; i < intentos; i++) {
      try { return await fn(); } catch (e) { ultimo = e; await sleep(1500 * (i + 1)); }
    }
    throw ultimo;
  }

  /** Comunidades y provincias tal como las ofrece el buscador (código y nombre del CGPJ). */
  async function listarTerritorios(comunidades) {
    const selCom = document.getElementById('comunidad');
    const selProv = document.querySelector('select[name=provincia]');
    if (!selCom || !selProv || typeof actualizarComboProv !== 'function') throw new Error('Abre la página de «Informes por territorios» del CGPJ antes de ejecutar el extractor');
    const out = [];
    for (const o of [...selCom.options].filter(o => o.value)) {
      if (comunidades && !comunidades.includes(o.value)) continue;
      selCom.value = o.value;
      actualizarComboProv();
      let provs = [];
      for (let i = 0; i < 40; i++) {  // espera a que el combo de provincias se rellene
        await sleep(100);
        provs = [...selProv.options].map(p => ({ codigo: p.value, nombre: p.text.trim() }));
        if (provs.some(p => p.codigo && p.codigo !== '00') || i > 15) break;
      }
      const reales = provs.filter(p => p.codigo && p.codigo !== '00');
      // Ceuta y Melilla (u otra comunidad sin provincias en el combo): se usa el nivel TSJ
      const lista = reales.length ? reales : [{ codigo: '00', nombre: o.text.trim() }];
      for (const p of lista) out.push({ comunidad: o.value, comunidad_nombre: o.text.trim(), provincia_cgpj: p.codigo, nombre_cgpj: p.nombre });
    }
    return out;
  }

  async function fichaUrl(t, anio, q) {
    const fd = new URLSearchParams({ comunidad: t.comunidad, provincia: t.provincia_cgpj, filtroAnio: String(anio), periodo: PER[q], esLimpiar: '' });
    const html = await conReintentos(() => fetch(FORM, { method: 'POST', body: fd, headers: { 'Content-Type': 'application/x-www-form-urlencoded' } }).then(r => r.text()));
    const doc = new DOMParser().parseFromString(html, 'text/html');
    const links = [...doc.querySelectorAll('a')].filter(a => /FICHERO\/.*\.pdf/i.test(a.getAttribute('href') || ''));
    const a = links.find(a => /Ficha Provincial/i.test(a.textContent)) || (t.provincia_cgpj === '00' ? links.find(a => /Ficha/i.test(a.textContent)) : null);
    return a ? a.getAttribute('href') : null;
  }

  async function procesarFicha(t, y, q, res) {
    const etiqueta = q === 'A' ? `${y}A` : `${y}T${q}`;
    const base = { comunidad: t.comunidad, provincia_cgpj: t.provincia_cgpj, nombre_cgpj: t.nombre_cgpj, periodo: etiqueta };
    const u = await fichaUrl(t, y, q);
    if (!u) { res.errores.push({ ...base, motivo: 'sin ficha en el buscador' }); return; }
    const d = await conReintentos(() => descargarPdf(u));
    const m = { ...base, url: location.origin + u, http: d.status, sha256: d.hash, bytes: d.buf.length, fecha_descarga: new Date().toISOString() };
    res.manifest.push(m);
    if (d.status !== 200) { res.errores.push({ ...base, motivo: `HTTP ${d.status}` }); return; }
    const pages = await pdfLines(d.buf);
    const pg = pages.find(p => p.some(l => /Nº de Asuntos/.test(l)));
    if (!pg) { res.errores.push({ ...base, motivo: 'sin página «Nº de Asuntos»' }); return; }
    const per = (pg.find(l => /Trimestre/.test(l)) || '').match(/Trimestre\s+(\d)\s+al\s+(\d)/);
    const esperado = q === 'A' ? ['1', '4'] : [String(q), String(q)];
    m.periodo_leido = per ? `${per[1]}-${per[2]}` : '';
    if (!per || per[1] !== esperado[0] || per[2] !== esperado[1]) { res.errores.push({ ...base, motivo: `periodo inesperado (${m.periodo_leido})` }); return; }
    const r = parseFicha(pg);
    m.fecha_informe = iso(r.fecha);
    m.titulo = (pg.find(l => /Resumenes por|Resúmenes por/i.test(l)) || '').slice(0, 120);
    for (const x of r.rows) {
      res.detalle.push({ ...base, jurisdiccion: x.jur, fila: x.label, organos: x.organos, pend_ini: x.pend_ini, ingresados: x.ingresados,
                         resueltos: x.resueltos, pend_fin: x.pend_fin, fecha_informe: iso(r.fecha) });
      let area = null;
      if (x.jur === 'Civil' && RE_MERCANTIL.test(x.label)) area = 'mercantil';
      else if (x.label === 'TOTAL' && x.jur in JMAP) area = JMAP[x.jur];
      if (area) res.filas.push({ ...base, area, fila: x.label, organos: x.organos, pend_ini: x.pend_ini, ingresados: x.ingresados,
                                 resueltos: x.resueltos, pend_fin: x.pend_fin, fecha_informe: iso(r.fecha) });
    }
  }

  async function enParalelo(tareas, n, alAvanzar) {
    let i = 0, hechas = 0;
    const trabajador = async () => {
      while (i < tareas.length) { const k = i++; await tareas[k](); hechas++; if (alAvanzar) alAvanzar(hechas, tareas.length); }
    };
    await Promise.all(Array.from({ length: Math.min(n, tareas.length) }, trabajador));
  }

  window.jurisflowExtraer = async function (opciones = {}) {
    const { desde = 2013, hasta = new Date().getFullYear(), comunidades = null, conAnual = true, paralelo = 6, lote = null } = opciones;
    const t0 = Date.now();
    const territorios = await listarTerritorios(comunidades);
    console.log(`JurisFlow: ${territorios.length} territorios`, territorios.map(t => t.nombre_cgpj).join(', '));
    const res = { filas: [], detalle: [], manifest: [], errores: [] };
    const periodos = conAnual ? [1, 2, 3, 4, 'A'] : [1, 2, 3, 4];
    const tareas = [];
    for (const t of territorios) for (let y = desde; y <= hasta; y++) for (const q of periodos) {
      tareas.push(() => procesarFicha(t, y, q, res).catch(e => res.errores.push({ comunidad: t.comunidad, provincia_cgpj: t.provincia_cgpj, nombre_cgpj: t.nombre_cgpj, periodo: `${y}${q === 'A' ? 'A' : 'T' + q}`, motivo: String(e) })));
    }
    await enParalelo(tareas, paralelo, (h, n) => { if (h % 50 === 0 || h === n) console.log(`JurisFlow: ${h}/${n} fichas (${Math.round((Date.now() - t0) / 1000)} s)`); });
    const sufijo = lote || (comunidades ? comunidades.join('-') : 'espana') + `_${desde}-${hasta}`;
    const cb = ['comunidad', 'provincia_cgpj', 'nombre_cgpj', 'periodo'];
    const cn = ['organos', 'pend_ini', 'ingresados', 'resueltos', 'pend_fin', 'fecha_informe'];
    descargar(`jurisflow_filas_${sufijo}.csv`, toCsv([...cb, 'area', 'fila', ...cn], res.filas));
    await sleep(400);
    descargar(`jurisflow_detalle_${sufijo}.csv`, toCsv([...cb, 'jurisdiccion', 'fila', ...cn], res.detalle));
    await sleep(400);
    descargar(`jurisflow_manifest_${sufijo}.csv`, toCsv([...cb, 'url', 'http', 'sha256', 'bytes', 'periodo_leido', 'fecha_informe', 'titulo', 'fecha_descarga'], res.manifest));
    await sleep(400);
    descargar(`jurisflow_errores_${sufijo}.csv`, toCsv([...cb, 'motivo'], res.errores));
    console.log(`JurisFlow: terminado en ${Math.round((Date.now() - t0) / 60000)} min · ${res.filas.length} filas · ${res.errores.length} incidencias`);
    return { territorios: territorios.length, fichas: res.manifest.length, filas: res.filas.length, errores: res.errores.length };
  };
  console.log('JurisFlow v3 (nacional) listo. Ejecuta:  await jurisflowExtraer()');
})();
