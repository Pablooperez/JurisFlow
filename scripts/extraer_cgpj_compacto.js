/*
 * JurisFlow · Extracción compacta de las 52 provincias (CGPJ), todo en un paso.
 * 1. Abre en Chrome la página «Informes por territorios» del CGPJ:
 *    https://www.poderjudicial.es/cgpj/es/Temas/Estadistica-Judicial/Estadistica-por-temas/Actividad-de-los-organos-judiciales/Juzgados-y-Tribunales/Informes-por-territorios-sobre-la-actividad-de-los-organos-judiciales/
 * 2. F12 → Consola → pega este archivo entero y pulsa Intro (Chrome puede pedir escribir «allow pasting»).
 * 3. Espera unos 15-20 minutos sin cerrar la pestaña: el título de la pestaña muestra el progreso.
 * 4. Al terminar se descarga UN archivo: jurisflow_cgpj_compacto.txt. Adjúntalo al chat o ejecuta:
 *      python scripts/importar_compacto.py jurisflow_cgpj_compacto.txt data/raw/ine/epa_65349_compacta_2026-12-08.txt
 */
(() => {
  const PER = {1:'c1d50c3bb1b0a210VgnVCM100000cb34e20a____',2:'02160c3bb1b0a210VgnVCM100000cb34e20a____',3:'de460c3bb1b0a210VgnVCM100000cb34e20a____',4:'39860c3bb1b0a210VgnVCM100000cb34e20a____',A:'f8b50c3bb1b0a210VgnVCM100000cb34e20a____'};
  const FORM = '/cgpj/es/Temas/Estadistica-Judicial/Estadistica-por-temas/Actividad-de-los-organos-judiciales/Juzgados-y-Tribunales/Informes-por-territorios-sobre-la-actividad-de-los-organos-judiciales/';
  const MES = { ene:'01',jan:'01',feb:'02',mar:'03',abr:'04',apr:'04',may:'05',jun:'06',jul:'07',ago:'08',aug:'08',sep:'09',oct:'10',nov:'11',dic:'12',dec:'12' };
  const JMAP = { 'Civil':'civil','Cont.-Admva.':'contencioso','Social':'social' };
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


  const iso = f => { const m = String(f).toLowerCase().replace(/\./g,'').match(/(\d{1,2})\s*([a-z]{3})\s*(\d{4})/); return m ? `${m[3]}-${MES[m[2]]}-${m[1].padStart(2,'0')}` : ''; };
  async function conReintentos(fn,intentos=4){let u;for(let i=0;i<intentos;i++){try{return await fn();}catch(e){u=e;await sleep(2000*(i+1));}}throw u;}
  async function listarTerritorios(){const selCom=document.getElementById('comunidad');const selProv=document.querySelector('select[name=provincia]');if(!selCom||!selProv||typeof actualizarComboProv!=='function')throw new Error('Abre la página «Informes por territorios» del CGPJ');const out=[];for(const o of [...selCom.options].filter(o=>o.value)){selCom.value=o.value;actualizarComboProv();let provs=[];for(let i=0;i<40;i++){await sleep(100);provs=[...selProv.options].map(p=>({codigo:p.value,nombre:p.text.trim()}));if(provs.some(p=>p.codigo&&p.codigo!=='00')||i>15)break;}const reales=provs.filter(p=>p.codigo&&p.codigo!=='00');const lista=reales.length?reales:[{codigo:'00',nombre:o.text.trim()}];for(const p of lista)out.push({comunidad:o.value,provincia_cgpj:p.codigo,nombre_cgpj:p.nombre});}return out;}
  async function fichaUrl(t,anio,q){const fd=new URLSearchParams({comunidad:t.comunidad,provincia:t.provincia_cgpj,filtroAnio:String(anio),periodo:PER[q],esLimpiar:''});const html=await conReintentos(()=>fetch(FORM,{method:'POST',body:fd,headers:{'Content-Type':'application/x-www-form-urlencoded'}}).then(r=>r.text()));const doc=new DOMParser().parseFromString(html,'text/html');const links=[...doc.querySelectorAll('a')].filter(a=>/FICHERO\/.*\.pdf/i.test(a.getAttribute('href')||''));const a=links.find(a=>/Ficha Provincial/i.test(a.textContent))||(t.provincia_cgpj==='00'?links.find(a=>/Ficha/i.test(a.textContent)):null);return a?a.getAttribute('href'):null;}
  async function procesar(J,t,y,q){const per=q==='A'?`${y}A`:`${y}T${q}`;const k=`${t.comunidad}|${t.provincia_cgpj}`;const u=await fichaUrl(t,y,q);if(!u){J.E.push(`E|${k}|${t.nombre_cgpj}|${per}|sin ficha`);return;}const d=await conReintentos(()=>descargarPdf(u));if(d.status!==200){J.E.push(`E|${k}|${t.nombre_cgpj}|${per}|HTTP ${d.status}`);return;}const pages=await pdfLines(d.buf);const pg=pages.find(p=>p.some(l=>/Nº de Asuntos/.test(l)));if(!pg){J.E.push(`E|${k}|${t.nombre_cgpj}|${per}|sin pagina`);return;}const pr=(pg.find(l=>/Trimestre/.test(l))||'').match(/Trimestre\s+(\d)\s+al\s+(\d)/);const esp=q==='A'?['1','4']:[String(q),String(q)];if(!pr||pr[1]!==esp[0]||pr[2]!==esp[1]){J.E.push(`E|${k}|${t.nombre_cgpj}|${per}|periodo ${pr?pr[1]+'-'+pr[2]:''}`);return;}const r=parseFicha(pg);J.F.push(`F|${k}|${t.nombre_cgpj}|${per}|${iso(r.fecha)}|${d.hash}|${d.buf.length}|${u}`);for(const x of r.rows){let area=null;if(x.jur==='Civil'&&RE_MERCANTIL.test(x.label))area='mercantil';else if(x.label==='TOTAL'&&x.jur in JMAP)area=JMAP[x.jur];if(area)J.R.push(`R|${k}|${per}|${area}|${x.label}|${x.organos}|${x.pend_ini}|${x.ingresados}|${x.resueltos}|${x.pend_fin}`);if(x.jur==='Civil')J.D.push(`D|${k}|${per}|${x.label}|${x.organos}|${x.pend_ini}|${x.ingresados}|${x.resueltos}|${x.pend_fin}`);}}
  (async () => {
    const J = window.__J = {F:[],R:[],E:[],D:[]};
    const ts = await listarTerritorios(); const tareas = [];
    for (const t of ts) for (let y = 2013; y <= new Date().getFullYear(); y++) for (const q of [1,2,3,4,'A'])
      tareas.push(() => procesar(J,t,y,q).catch(e => J.E.push(`E|${t.comunidad}|${t.provincia_cgpj}|${t.nombre_cgpj}|${y}${q==='A'?'A':'T'+q}|${String(e).slice(0,60)}`)));
    let i = 0, h = 0; const tr = async () => { while (i < tareas.length) { const k = i++; await tareas[k](); h++; document.title = `JurisFlow ${h}/${tareas.length}`; } };
    await Promise.all(Array.from({length: 6}, tr));
    // Segundo intento para las fichas con fallo de red
    const fallos = J.E.filter(e => /Failed|fetch|TypeError/i.test(e)); J.E = J.E.filter(e => !fallos.includes(e));
    for (const e of fallos) { const p = e.split('|'); const t = ts.find(t => t.comunidad === p[1] && t.provincia_cgpj === p[2]); const per = p[4]; const y = +per.slice(0,4); const q = per.endsWith('A') ? 'A' : +per.slice(-1); await procesar(J,t,y,q).catch(err => J.E.push(e)); }
    const txt = [...J.F, ...J.R, ...J.D, ...J.E, 'FIN_CGPJ'].join('\n');
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([txt], {type: 'text/plain'})); a.download = 'jurisflow_cgpj_compacto.txt'; document.body.appendChild(a); a.click();
    document.title = `JurisFlow TERMINADO (${J.F.length} fichas)`; console.log('JurisFlow terminado', J.F.length, 'fichas', J.E.length, 'incidencias');
  })().catch(e => { document.title = 'JurisFlow ERROR'; console.error(e); });
})();
