/* Posventa Sebigus — la pantalla.
   Mismo esqueleto que la Preventa y Compras: barra con temporada y rubro, menú, y vistas por
   ruta (#/planilla, #/cargar, #/encuestas, #/encuesta/ID, #/usuarios). Sin dependencias. */
'use strict';

// ------------------------------------------------------------------ utilidades
const esc = (s) => String(s === null || s === undefined ? '' : s)
  .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#39;');
const $ = (s, r) => (r || document).querySelector(s);
const $$ = (s, r) => Array.from((r || document).querySelectorAll(s));
const app = () => document.getElementById('app');
const normal = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
const NF = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 1 });
const NF0 = new Intl.NumberFormat('es-AR', { maximumFractionDigits: 0 });
const num = (x, d) => (x === null || x === undefined || x === '') ? '' : (d === 0 ? NF0 : NF).format(x);
const pct = (x) => (x === null || x === undefined) ? '' : NF0.format(x) + '%';

const S = { usuario: null, temporadas: [], temporada: null, pv: null, planilla: null, opciones: {} };

async function api(ruta, o) {
  o = o || {};
  const init = { method: o.metodo || 'GET', headers: {}, credentials: 'same-origin' };
  if (o.cuerpo !== undefined) { init.body = JSON.stringify(o.cuerpo); init.headers['Content-Type'] = 'application/json'; }
  const r = await fetch(ruta, init);
  if (r.status === 401 && !o.sinLogin) { pintarEntrar(); throw new Error('hay que entrar'); }
  let d = null;
  try { d = await r.json(); } catch (e) { d = null; }
  if (!r.ok) throw new Error((d && d.detail) || ('error ' + r.status));
  return d;
}

let _toast = null;
function aviso(texto, mal) {
  let t = $('.toast');
  if (!t) { t = document.createElement('div'); document.body.appendChild(t); }
  t.className = 'toast' + (mal ? ' mal' : '');
  t.textContent = texto;
  clearTimeout(_toast);
  _toast = setTimeout(() => t.remove(), mal ? 6000 : 3000);
}

function fotoGrande(src) {
  const d = document.createElement('div');
  d.className = 'foto-grande';
  d.innerHTML = '<img src="' + esc(src) + '" alt="">';
  d.onclick = () => d.remove();
  document.body.appendChild(d);
}

function piel(nueva) {
  const p = nueva || localStorage.getItem('pv_piel') || 'claro';
  document.documentElement.dataset.piel = p;
  localStorage.setItem('pv_piel', p);
}

// ------------------------------------------------------------------ entrar
function pintarEntrar(msg) {
  $('#nav').innerHTML = ''; $('#quien').innerHTML = '';
  $('#selTemporada').hidden = true; $('#selRubro').hidden = true;
  app().innerHTML = `
    <form class="entrar" id="fEntrar">
      <div class="grande">Posventa</div>
      <p>El sell-out de nuestros clientes: cuánto vendieron de lo que les vendimos.</p>
      <label>Mail<input name="email" type="email" autocomplete="username" required></label>
      <label>Clave<input name="clave" type="password" autocomplete="current-password" required></label>
      <button class="chip acti" type="submit">Entrar</button>
      <p class="mini" id="eMsg">${esc(msg || '')}</p>
    </form>`;
  $('#fEntrar').onsubmit = async (e) => {
    e.preventDefault();
    const f = e.target;
    try {
      S.usuario = await api('/api/sesion', { metodo: 'POST', cuerpo: { email: f.email.value, clave: f.clave.value }, sinLogin: true });
      await arrancarAdentro();
    } catch (err) { $('#eMsg').textContent = err.message; }
  };
}

// ------------------------------------------------------------------ barra y rutas
const MENU = [['planilla', 'PLANILLA'], ['cargar', 'Cargar feedback', 'puede_cargar'], ['encuestas', 'Encuestas'],
  ['usuarios', 'Usuarios', 'puede_administrar']];

function pintarBarra() {
  const u = S.usuario;
  $('#nav').innerHTML = MENU.filter((m) => !m[2] || u[m[2]])
    .map((m) => `<a href="#/${m[0]}" data-id="${m[0]}">${esc(m[1])}</a>`).join('');
  $('#quien').innerHTML = `<button class="icono" style="width:auto;padding:0 10px;color:#fff;font-size:12.5px" id="btnQuien"
     title="${esc(u.email)} · ${esc(u.rol_nombre)}">${esc(u.nombre)} ▾</button>`;
  $('#btnQuien').onclick = menuQuien;
  const st = $('#selTemporada'), sr = $('#selRubro');
  st.hidden = false; sr.hidden = false;
  st.innerHTML = S.temporadas.map((t) => `<option>${esc(t.temporada)}</option>`).join('');
  st.value = S.temporada;
  const rubros = (S.temporadas.find((t) => t.temporada === S.temporada) || { rubros: [] }).rubros;
  sr.innerHTML = rubros.map((r) => `<option value="${esc(r.clave)}">${esc(r.titulo || r.rubro)}</option>`).join('');
  if (!rubros.some((r) => r.clave === S.pv)) S.pv = rubros.length ? rubros[0].clave : null;
  sr.value = S.pv || '';
  st.onchange = () => { S.temporada = st.value; S.pv = null; pintarBarra(); guardarEleccion(); navegar(); };
  sr.onchange = () => { S.pv = sr.value; guardarEleccion(); navegar(); };
  $('#franja').innerHTML = u.ambiente === 'prod' ? '' : '<div class="franja-pruebas">PRUEBAS · lo que se carga acá no es el dato real</div>';
}

function menuQuien() {
  const u = S.usuario;
  dialogo('Tu usuario', `
    <p style="margin:0 0 12px"><b>${esc(u.nombre)}</b><br><span style="color:var(--tinta-2)">${esc(u.email)} · ${esc(u.rol_nombre)}</span></p>
    <label class="r" style="display:block;margin-bottom:8px">Clave actual<br><input class="campo" type="password" id="cAct" style="width:100%"></label>
    <label class="r" style="display:block">Clave nueva (8 o más)<br><input class="campo" type="password" id="cNue" style="width:100%"></label>`,
  [['Salir', async () => { await api('/api/salir', { metodo: 'POST', cuerpo: {} }); location.hash = ''; pintarEntrar(); return true; }],
    ['Cambiar clave', async () => {
      await api('/api/clave', { metodo: 'POST', cuerpo: { actual: $('#cAct').value, nueva: $('#cNue').value } });
      aviso('Clave cambiada'); return true;
    }, true]]);
}

function guardarEleccion() { localStorage.setItem('pv_eleccion', JSON.stringify({ t: S.temporada, pv: S.pv })); }

async function navegar() {
  const h = location.hash.replace(/^#\/?/, '') || 'planilla';
  const [vista, arg] = h.split('/');
  $$('.foto-flota').forEach((x) => x.remove());
  $$('#nav a').forEach((a) => a.classList.toggle('acti', a.dataset.id === vista || (vista === 'encuesta' && a.dataset.id === 'encuestas')));
  if (!S.pv && vista !== 'usuarios') { app().innerHTML = '<div class="vacio">No hay preventas para mostrar.</div>'; return; }
  try {
    if (vista === 'cargar') await vistaCargar(arg ? decodeURIComponent(arg) : null);
    else if (vista === 'encuestas') await vistaEncuestas();
    else if (vista === 'encuesta') await vistaEncuesta(arg);
    else if (vista === 'nueva-encuesta') await vistaNuevaEncuesta();
    else if (vista === 'usuarios') await vistaUsuarios();
    else await vistaPlanilla();
  } catch (e) {
    if (e.message !== 'hay que entrar') app().innerHTML = `<div class="vacio">No se pudo cargar: ${esc(e.message)}</div>`;
  }
}

async function arrancarAdentro() {
  S.temporadas = await api('/api/temporadas');
  let el = {};
  try { el = JSON.parse(localStorage.getItem('pv_eleccion') || '{}'); } catch (e) { el = {}; }
  // Diciembre 26 es la primera que se releva: si no hay nada elegido, arranca ahí.
  const dic = S.temporadas.find((t) => /DIC/i.test(t.temporada) && /26/.test(t.temporada));
  S.temporada = (S.temporadas.find((t) => t.temporada === el.t) || dic || S.temporadas[0] || {}).temporada;
  S.pv = el.pv || null;
  pintarBarra();
  window.onhashchange = navegar;
  await navegar();
}

async function arrancar() {
  piel();
  $('#btnPiel').onclick = () => piel(document.documentElement.dataset.piel === 'oscuro' ? 'claro' : 'oscuro');
  try {
    S.usuario = await api('/api/sesion', { sinLogin: true });
  } catch (e) { pintarEntrar(); return; }
  await arrancarAdentro();
}

// ------------------------------------------------------------------ diálogo
function dialogo(titulo, html, botones) {
  const d = document.createElement('div');
  d.className = 'o-dialogo';
  d.innerHTML = `<div class="o-dialogo-caja"><h2>${esc(titulo)}</h2><div class="o-dialogo-cuerpo">${html}</div>
    <div class="o-dialogo-pie"></div></div>`;
  const pie = $('.o-dialogo-pie', d);
  const cerrar = () => d.remove();
  (botones || []).concat([['Cerrar', () => true]]).forEach(([txt, fn, prim]) => {
    const b = document.createElement('button');
    b.className = 'btn' + (prim ? ' prim' : '');
    b.textContent = txt;
    b.onclick = async () => {
      b.disabled = true;
      try { if (await fn(d)) cerrar(); } catch (e) { aviso(e.message, true); } finally { b.disabled = false; }
    };
    pie.appendChild(b);
  });
  d.addEventListener('click', (e) => { if (e.target === d) cerrar(); });
  document.body.appendChild(d);
  const primero = $('input, select, textarea', d);
  if (primero) primero.focus();
  return d;
}

// ------------------------------------------------------------------ PLANILLA (lo que ve Santi)
const PL = { q: '', sec: '', marca: '', soloDato: false, clientes: 'relevados', orden: null, desc: true, tope: 250,
  z: Number(localStorage.getItem('pv_zoom')) || 1.15 };
const ZOOMS = [0.85, 1, 1.15, 1.3, 1.5, 1.75];

const COLS = [
  { k: 'foto', t: '', cls: 'foto' },
  { k: 'codigo', t: 'Código', cls: 'cod' },
  { k: 'descripcion', t: 'Descripción', cls: 'desc' },
  { k: 'marca', t: 'Marca' },
  { k: 'uxb', t: 'UxB', n: 1 },
  { k: 'stock', t: 'Stock', n: 1 },
  { k: 'vendido', t: 'Vendido', n: 1 },
  { k: 'pct', t: '% Venta', n: 1, f: (p) => p.pct === null || p.pct === undefined ? '' : pct(p.pct * 100) },
  { k: 'clientes', t: 'Clientes', n: 1, pv: 1 },
  { k: 'vendido_cli', t: 'Vendido a clientes', n: 1, pv: 1 },
  { k: 'relevados', t: 'Relevado', n: 1, pv: 1, f: (p) => p.clientes ? `${p.relevados}/${p.clientes}` + (p.cobertura ? ` <small style="color:var(--tinta-3)">${pct(p.cobertura * 100)}</small>` : '') : '' },
  { k: 'sellout', t: 'Sell-out', n: 1, pv: 1 },
  { k: 'pct_sellout', t: '% Sell-out', n: 1, pv: 1, f: (p) => p.pct_sellout === null ? '' : pct(p.pct_sellout) + `<span class="pct-barra"><i style="width:${Math.min(100, p.pct_sellout)}%"></i></span>` },
  { k: 'puntaje', t: 'Puntaje', n: 1, pv: 1, f: (p) => p.puntaje === null ? '' : NF0.format(p.puntaje) },
  { k: 'senal', t: 'Señal', pv: 1, f: (p) => p.senal ? `<span class="senal ${p.senal.color}${p.senal.debil ? ' debil' : ''}" title="${p.senal.debil ? 'poca cobertura: ' : ''}${esc(p.senal.color)}"></span>` : '' },
];

async function vistaPlanilla() {
  app().innerHTML = '<div class="vacio">Cargando la planilla…</div>';
  const d = await api('/api/planilla/' + encodeURIComponent(S.pv));
  S.planilla = d;
  if (!d.filas.length) {
    app().innerHTML = `<div class="vacio" style="padding:60px 20px;font-size:14px"><b>${esc(d.titulo || S.pv)} · ${esc(d.temporada || '')}</b><br><br>
      La Preventa no tiene productos con pedidos para esta temporada y rubro, así que todavía no hay nada para relevar.<br>
      Probá con otra temporada en el selector de arriba.</div>`;
    return;
  }
  const r = d.resumen;
  const secciones = [...new Set(d.filas.map((f) => f.seccion).filter(Boolean))].sort();
  const marcas = [...new Set(d.filas.map((f) => f.marca).filter(Boolean))].sort();
  app().innerHTML = `
  <div class="pv-hoja">
    <div class="kpis pv-kpis">
      <div class="kpi destacado"><div class="rot">% Sell-out</div><div class="val">${r.pct_sellout === null ? '—' : pct(r.pct_sellout)}</div>
        <div class="pie">de lo que les vendimos a los clientes relevados</div>
        <span class="barrita"><i style="width:${Math.min(100, r.pct_sellout || 0)}%"></i></span></div>
      <div class="kpi"><div class="rot">Sell-out</div><div class="val">${num(r.sellout, 0)}<small>b</small></div>
        <div class="pie">lo que declararon vender los clientes</div></div>
      <div class="kpi"><div class="rot">Relevado</div><div class="val">${num(r.relevado_b, 0)}<small>b</small></div>
        <div class="pie">${r.cobertura === null ? '' : pct(r.cobertura * 100) + ' de lo vendido a clientes'}</div></div>
      <div class="kpi"><div class="rot">Vendido a clientes</div><div class="val">${num(r.vendido, 0)}<small>b</small></div>
        <div class="pie">nuestra venta de la preventa</div></div>
      <div class="kpi"><div class="rot">Clientes relevados</div><div class="val">${r.clientes_relevados}<small>de ${r.clientes}</small></div>
        <div class="pie">${r.productos_con_dato} de ${r.productos} productos con dato</div></div>
    </div>
    <div class="pv-barra">
      <input type="search" class="campo" id="qProd" placeholder="Buscar código o descripción" value="${esc(PL.q)}" style="width:250px">
      <select class="campo" id="fSec"><option value="">Todas las secciones</option>${secciones.map((s) => `<option ${s === PL.sec ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>
      <select class="campo" id="fMarca"><option value="">Todas las marcas</option>${marcas.map((s) => `<option ${s === PL.marca ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>
      <label style="font-size:13px"><input type="checkbox" id="fDato" ${PL.soloDato ? 'checked' : ''}> Sólo con feedback</label>
      <select class="campo" id="fCli" title="Qué clientes van como columnas">
        <option value="relevados" ${PL.clientes === 'relevados' ? 'selected' : ''}>Columnas: clientes relevados</option>
        <option value="todos" ${PL.clientes === 'todos' ? 'selected' : ''}>Columnas: todos los clientes</option>
        <option value="ninguno" ${PL.clientes === 'ninguno' ? 'selected' : ''}>Sin columnas de clientes</option></select>
      <span class="zoom" title="Tamaño de la planilla"><button type="button" id="zMenos">A−</button><span id="zVal"></span><button type="button" id="zMas">A+</button></span>
      <span class="sep"></span>
      <span class="cuenta" id="cuenta"></span>
      <span class="cuenta"><span class="senal verde"></span> ≥ ${r.verde}% · <span class="senal amarillo"></span> ≥ ${r.amarillo}% · <span class="senal rojo"></span> menos · apagado: poca cobertura</span>
    </div>
    <div class="pv-scroll" id="scroll"><table class="xl" id="tabla"></table></div>
  </div>`;
  const re = () => { PL.tope = 250; pintarTabla(); };
  $('#qProd').oninput = (e) => { PL.q = e.target.value; re(); };
  $('#qProd').onkeydown = (e) => { if (e.key === 'Escape') { e.target.value = ''; PL.q = ''; re(); } };
  $('#fSec').onchange = (e) => { PL.sec = e.target.value; re(); };
  $('#fMarca').onchange = (e) => { PL.marca = e.target.value; re(); };
  $('#fDato').onchange = (e) => { PL.soloDato = e.target.checked; re(); };
  $('#fCli').onchange = (e) => { PL.clientes = e.target.value; re(); };
  const zoom = (paso) => {
    const i = Math.max(0, Math.min(ZOOMS.length - 1, ZOOMS.indexOf(PL.z) + paso));
    if (ZOOMS.indexOf(PL.z) < 0) PL.z = 1.15; else PL.z = ZOOMS[i];
    localStorage.setItem('pv_zoom', PL.z);
    $('#tabla').style.setProperty('--z', PL.z);
    $('#zVal').textContent = Math.round(PL.z * 100) + '%';
  };
  $('#zMenos').onclick = () => zoom(-1);
  $('#zMas').onclick = () => zoom(1);
  zoom(0);
  let flota = null;
  $('#scroll').addEventListener('mouseover', (e) => {
    const img = e.target.closest('td.foto img');
    if (!img) return;
    if (!flota) { flota = document.createElement('div'); flota.className = 'foto-flota'; flota.innerHTML = '<img alt="">'; document.body.appendChild(flota); }
    $('img', flota).src = img.dataset.g;
    const r = img.getBoundingClientRect();
    flota.style.left = (r.right + 12) + 'px';
    flota.style.top = Math.max(60, Math.min(window.innerHeight - 345, r.top - 140)) + 'px';
    flota.hidden = false;
  });
  $('#scroll').addEventListener('mouseout', (e) => { if (flota && e.target.closest('td.foto img')) flota.hidden = true; });
  $('#scroll').onscroll = (e) => {
    if (flota) flota.hidden = true;
    const s = e.target;
    if (s.scrollTop + s.clientHeight > s.scrollHeight - 600 && PL.tope < PL._total) { PL.tope += 250; pintarTabla(true); }
  };
  pintarTabla();
}

function filasFiltradas() {
  const d = S.planilla;
  const palabras = normal(PL.q).split(/\s+/).filter(Boolean);
  let filas = d.filas.filter((f) => {
    if (PL.sec && f.seccion !== PL.sec) return false;
    if (PL.marca && f.marca !== PL.marca) return false;
    if (PL.soloDato && !f.relevados && !f.puntaje) return false;
    if (palabras.length) {
      const t = normal(f.codigo + ' ' + (f.descripcion || f.nombre || '') + ' ' + (f.marca || ''));
      if (!palabras.every((p) => t.includes(p))) return false;
    }
    return true;
  });
  if (PL.orden) {
    const k = PL.orden, s = PL.desc ? -1 : 1;
    const v = (f) => (k === 'senal' ? f.pct_sellout : f[k]);
    filas = filas.slice().sort((a, b) => {
      const x = v(a), y = v(b);
      if (x === y) return 0;
      if (x === null || x === undefined) return 1;
      if (y === null || y === undefined) return -1;
      return (x < y ? -1 : 1) * s;
    });
  }
  return filas;
}

function pintarTabla(soloMas) {
  const d = S.planilla;
  const filas = filasFiltradas();
  PL._total = filas.length;
  const clientes = PL.clientes === 'ninguno' ? [] : d.clientes.filter((c) => PL.clientes === 'todos' || c.relevado);
  $('#cuenta').textContent = `${NF0.format(filas.length)} de ${NF0.format(d.filas.length)} productos · ${clientes.length} columnas de clientes`;
  const puede = S.usuario.puede_cargar;
  const celdaCli = (f, c) => {
    const comprado = (d.vendidos[c.clave] || {})[f.codigo];
    if (!comprado) return '<td class="cc gris"></td>';
    const x = (d.celdas[c.clave] || {})[f.codigo];
    const at = ` data-c="${esc(c.clave)}" data-p="${esc(f.codigo)}"`;
    if (!x || x.b === null || x.b === undefined) {
      const p = x && x.p !== null && x.p !== undefined ? `★${NF0.format(x.p)}` : '';
      return `<td class="cc vend${p ? ' dato' : ''}"${at} title="le vendimos ${num(comprado)} b${puede ? ' · clic para cargar' : ''}">${p}<small>${num(comprado)}</small></td>`;
    }
    return `<td class="cc dato vend"${at} title="vendió ${num(x.b)} de ${num(comprado)} b${x.c ? ' · ' + esc(x.c) : ''}">${num(x.b)}<small>de ${num(comprado)}</small></td>`;
  };
  const filaHtml = (f) => '<tr>' + COLS.map((c) => {
    let v;
    if (c.k === 'foto') {
      const ft = f.fotos && f.fotos[0];
      // la grande y no la miniatura: a 64 px la miniatura se ve borrosa
      v = ft ? `<img loading="lazy" decoding="async" src="${esc(ft.grande)}" data-g="${esc(ft.grande)}" alt="">` : '';
    } else if (c.k === 'descripcion') {
      v = esc(f.descripcion || f.nombre || '') + (f.nuevo ? '<span class="nuevo-tag">NEW</span>' : '');
    } else if (c.f) v = c.f(f);
    else v = c.n ? num(f[c.k]) : esc(f[c.k]);
    return `<td class="${c.cls || ''}${c.n ? ' n' : ''}${c.pv ? ' pvc' : ''}">${v}</td>`;
  }).join('') + clientes.map((c) => celdaCli(f, c)).join('') + '</tr>';
  const cuerpo = filas.slice(0, PL.tope).map(filaHtml).join('');
  const t = $('#tabla');
  if (soloMas && t.tBodies[0]) { t.tBodies[0].innerHTML = cuerpo; return; }
  const tot = filas.reduce((a, f) => {
    a.vc += f.vendido_cli || 0; if (f.relevados) { a.rb += f.relevado_b || 0; a.so += f.sellout || 0; } return a;
  }, { vc: 0, rb: 0, so: 0 });
  t.innerHTML = `<thead><tr>${COLS.map((c) => `<th class="${c.k !== 'foto' ? 'ordenable' : ''}${c.pv ? ' pv-col' : ''}${PL.orden === c.k ? ' ord' : ''}${c.n ? ' n' : ''}" data-k="${c.k}">${esc(c.t)}${PL.orden === c.k ? (PL.desc ? ' ↓' : ' ↑') : ''}</th>`).join('')}
    ${clientes.map((c) => `<th class="cli${c.relevado ? ' rel' : ''}" title="${esc(c.nombre)} · ${num(c.bultos)} b · ${c.con_feedback}/${c.productos} con dato">${esc(c.nombre)}</th>`).join('')}</tr></thead>
    <tbody>${cuerpo}</tbody>
    <tfoot><tr><td colspan="9">Total de lo filtrado</td><td class="n">${num(tot.vc, 0)}</td><td class="n">${num(tot.rb, 0)} b</td>
      <td class="n">${num(tot.so, 0)}</td><td class="n">${tot.rb ? pct(tot.so * 100 / tot.rb) : ''}</td><td></td><td></td>
      ${clientes.map(() => '<td></td>').join('')}</tr></tfoot>`;
  $$('th.ordenable', t).forEach((th) => th.onclick = () => {
    const k = th.dataset.k;
    if (PL.orden === k) { if (PL.desc) PL.desc = false; else PL.orden = null; } else { PL.orden = k; PL.desc = true; }
    PL.tope = 250; pintarTabla();
  });
  t.onclick = (e) => {
    const img = e.target.closest('img[data-g]');
    if (img) { fotoGrande(img.dataset.g); return; }
    const td = e.target.closest('td.cc.vend');
    if (td) editarCelda(td.dataset.c, td.dataset.p);
  };
}

function editarCelda(cliente, codigo) {
  const d = S.planilla;
  const c = d.clientes.find((x) => x.clave === cliente);
  const f = d.filas.find((x) => x.codigo === codigo);
  const comprado = (d.vendidos[cliente] || {})[codigo];
  const x = (d.celdas[cliente] || {})[codigo] || {};
  const puede = S.usuario.puede_cargar;
  const ro = puede ? '' : 'disabled';
  dialogo(`${c ? c.nombre : cliente}`, `
    <p style="margin:0 0 12px"><b>${esc(codigo)}</b> ${esc(f ? (f.descripcion || f.nombre) : '')}<br>
      <span style="color:var(--tinta-2)">Le vendimos <b>${num(comprado)} b</b></span></p>
    <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px">
      <label class="r">Vendió (b)<input class="campo" id="eB" type="number" min="0" step="any" value="${x.b ?? ''}" ${ro}></label>
      <label class="r">o en %<input class="campo" id="eP" type="number" min="0" max="150" step="any" value="${x.pct ?? ''}" ${ro}></label>
      <label class="r">Puntaje 0–100<input class="campo" id="eS" type="number" min="0" max="100" step="any" value="${x.p ?? ''}" ${ro}></label>
    </div>
    <label class="r" style="display:block;margin-top:10px">Comentario<input class="campo" id="eC" style="width:100%" value="${esc(x.c || '')}" ${ro}></label>
    <p style="font-size:12px;color:var(--tinta-3);margin:10px 0 0">${x.o ? 'Último dato: ' + esc(x.o) : 'Sin dato todavía'} · <a href="#" id="eHist" style="color:var(--marca)">ver historial</a></p>
    <div id="eHistCaja"></div>`,
  puede ? [['Borrar el dato', async () => {
    await guardarItems([{ cliente, codigo, borrar: true }], 'manual'); await vistaPlanilla(); return true;
  }], ['Guardar', async () => {
    const it = { cliente, codigo, comentario: $('#eC').value };
    if ($('#eB').value !== '') it.bultos = $('#eB').value; else if ($('#eP').value !== '') it.pct = $('#eP').value;
    if ($('#eS').value !== '') it.puntaje = $('#eS').value;
    const r = await guardarItems([it], 'manual');
    if (r.rechazados.length) throw new Error(r.rechazados[0].motivo);
    const sc = $('#scroll') ? $('#scroll').scrollTop : 0;
    await vistaPlanilla(); if ($('#scroll')) $('#scroll').scrollTop = sc;
    return true;
  }, true]] : []);
  $('#eB') && ($('#eB').oninput = () => { if ($('#eB').value !== '') $('#eP').value = NF.format($('#eB').value * 100 / comprado).replace(',', '.'); });
  $('#eP') && ($('#eP').oninput = () => { if ($('#eP').value !== '') $('#eB').value = Math.round(comprado * $('#eP').value) / 100; });
  $('#eHist').onclick = async (e) => {
    e.preventDefault();
    const h = await api(`/api/historial?pv=${encodeURIComponent(S.pv)}&cliente=${encodeURIComponent(cliente)}&codigo=${encodeURIComponent(codigo)}`);
    $('#eHistCaja').innerHTML = h.length ? `<table class="datos" style="margin-top:8px"><tr><th>Cuándo</th><th>Quién</th><th>Origen</th><th>Dato</th></tr>
      ${h.map((x) => `<tr><td>${esc(x.cuando)}</td><td>${esc(x.usuario)}</td><td>${esc(x.origen)}</td><td>${x.despues ? (x.despues.borrado ? 'borrado' : `${num(x.despues.bultos)} b · ${pct(x.despues.pct)} · ${num(x.despues.puntaje)} pts`) : ''}</td></tr>`).join('')}</table>`
      : '<p style="font-size:12px">Sin cambios.</p>';
  };
}

async function guardarItems(items, origen) {
  return api('/api/feedback', { metodo: 'POST', cuerpo: { preventa: S.pv, origen, items } });
}

// ------------------------------------------------------------------ CARGAR (administrativos)
const CG = { escala: 'diez', q: '', sec: '' };

async function opciones() {
  if (!S.opciones[S.pv]) S.opciones[S.pv] = await api('/api/opciones/' + encodeURIComponent(S.pv));
  return S.opciones[S.pv];
}

async function vistaCargar(cliente) {
  if (!S.usuario.puede_cargar) { location.hash = '#/planilla'; return; }
  const op = await opciones();
  if (!cliente) {
    let relevados = new Set();
    try { relevados = new Set((S.planilla && S.planilla.preventa === S.pv ? S.planilla : await api('/api/planilla/' + encodeURIComponent(S.pv))).clientes.filter((c) => c.relevado).map((c) => c.clave)); } catch (e) { /* sin marca */ }
    app().innerHTML = `<div class="pagina">
      <div class="titulo-pag"><h1>Cargar feedback</h1><span class="sub">Elegí el cliente: aparecen sólo los productos que le vendimos en esta preventa.</span></div>
      <div class="tarjeta" style="padding:14px">
        <input type="search" class="campo" id="qCli" placeholder="Buscar cliente o vendedor" style="width:340px;margin-bottom:10px">
        <div class="lista-cli" id="listaCli"></div>
      </div></div>`;
    const pintar = () => {
      const ps = normal($('#qCli').value).split(/\s+/).filter(Boolean);
      const lista = op.clientes.filter((c) => ps.every((p) => normal(c.nombre + ' ' + (c.vendedor || '')).includes(p)));
      $('#listaCli').innerHTML = lista.map((c) => `<div class="it${relevados.has(c.clave) ? ' rel' : ''}" data-c="${esc(c.clave)}"><b>${esc(c.nombre)}</b>
        <small>${esc(c.vendedor || '')} · ${c.productos} productos · ${num(c.bultos, 0)} b</small></div>`).join('') || '<div class="vacio">Ningún cliente.</div>';
    };
    $('#qCli').oninput = pintar;
    $('#listaCli').onclick = (e) => { const it = e.target.closest('.it'); if (it) location.hash = '#/cargar/' + encodeURIComponent(it.dataset.c); };
    pintar();
    $('#qCli').focus();
    return;
  }
  const d = await api(`/api/cliente?pv=${encodeURIComponent(S.pv)}&cliente=${encodeURIComponent(cliente)}`);
  const secciones = [...new Set(d.filas.map((f) => f.seccion).filter(Boolean))].sort();
  app().innerHTML = `<div class="pagina">
    <div class="titulo-pag"><h1>${esc(d.nombre)}</h1><span class="sub">${esc(d.vendedor || '')} · ${d.filas.length} productos vendidos en esta preventa ·
      <a href="#/cargar" style="color:var(--marca)">otro cliente</a></span></div>
    <div class="masivo">
      <b>Carga masiva:</b>
      <select class="campo" id="mSec"><option value="">Todos los productos</option>${secciones.map((s) => `<option>${esc(s)}</option>`).join('')}</select>
      vendió <input class="campo" id="mPct" type="number" min="0" max="150" style="width:70px" placeholder="%"> %
      · puntaje <span id="mPunt"></span>
      <button class="btn chico" id="mAplicar">Aplicar a la lista</button>
      <span style="flex:1"></span>
      <button class="btn chico" id="mPegar">Pegar desde Excel</button>
      Escala: <select class="campo" id="mEsc"><option value="estrellas">★ 1 a 5</option><option value="diez">1 a 10</option><option value="porciento">0 a 100%</option></select>
    </div>
    <div class="tarjeta"><div class="tabla-scroll"><table class="datos" id="tCarga"></table></div></div>
    <div style="display:flex;gap:10px;justify-content:flex-end;margin-top:14px;align-items:center">
      <span id="cuentaCambios" style="color:var(--tinta-2);font-size:13px"></span>
      <button class="btn prim" id="bGuardar">Guardar</button></div>
  </div>`;
  $('#mEsc').value = CG.escala;
  const cambios = new Map();
  const marcar = () => { $('#cuentaCambios').textContent = cambios.size ? `${cambios.size} productos con cambios sin guardar` : ''; };
  const visibles = () => d.filas.filter((f) => !CG.sec || f.seccion === CG.sec);
  const valorEscala = (f) => {
    const c = cambios.get(f.codigo) || {};
    if (c.valor !== undefined) return c.valor;
    if (f.escala === CG.escala) return f.valor;
    if (f.puntaje === null || f.puntaje === undefined) return null;
    const [lo, hi] = CG.escala === 'estrellas' ? [1, 5] : CG.escala === 'diez' ? [1, 10] : [0, 100];
    return Math.round(lo + f.puntaje * (hi - lo) / 100);
  };
  const widget = (cod, v) => {
    if (CG.escala === 'estrellas') return `<span class="estrellas" data-c="${esc(cod)}">${[1, 2, 3, 4, 5].map((i) => `<button type="button" data-v="${i}" class="${v >= i ? 'on' : ''}">★</button>`).join('')}</span>`;
    if (CG.escala === 'diez') return `<span class="dieces" data-c="${esc(cod)}">${[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((i) => `<button type="button" data-v="${i}" class="${v === i ? 'on' : ''}">${i}</button>`).join('')}</span>`;
    return `<input class="celda-in" data-c="${esc(cod)}" data-campo="valor" type="number" min="0" max="100" value="${v ?? ''}">`;
  };
  const pintar = () => {
    const fs = visibles();
    $('#tCarga').innerHTML = `<thead><tr><th></th><th>Código</th><th>Descripción</th><th class="der">Le vendimos</th>
      <th class="der">Vendió (b)</th><th class="der">%</th><th>Puntaje</th><th>Comentario</th><th>Último dato</th></tr></thead>
      <tbody>${fs.map((f) => {
    const c = cambios.get(f.codigo) || {};
    const b = c.bultos !== undefined ? c.bultos : f.bultos;
    const p = c.pct !== undefined ? c.pct : f.pct;
    const ft = f.fotos && f.fotos[0];
    return `<tr data-c="${esc(f.codigo)}"><td class="mini-foto">${ft ? `<img loading="lazy" src="${esc(ft.mini)}" data-g="${esc(ft.grande)}" alt="">` : ''}</td>
      <td class="codigo">${esc(f.codigo)}</td><td>${esc(f.descripcion || '')}</td><td class="num der">${num(f.comprado)}</td>
      <td class="der"><input class="celda-in${c.bultos !== undefined ? ' cambio' : ''}" data-c="${esc(f.codigo)}" data-campo="bultos" type="number" min="0" step="any" value="${b ?? ''}"></td>
      <td class="der"><input class="celda-in${c.pct !== undefined ? ' cambio' : ''}" data-c="${esc(f.codigo)}" data-campo="pct" type="number" min="0" max="150" step="any" value="${p === null || p === undefined ? '' : Math.round(p * 10) / 10}"></td>
      <td>${widget(f.codigo, valorEscala(f))}</td>
      <td><input class="celda-in txt${c.comentario !== undefined ? ' cambio' : ''}" data-c="${esc(f.codigo)}" data-campo="comentario" value="${esc(c.comentario !== undefined ? c.comentario : (f.comentario || ''))}"></td>
      <td style="font-size:11.5px;color:var(--tinta-3)">${f.actualizado ? esc(f.origen) + '<br>' + esc(f.actualizado.slice(0, 16)) : ''}</td></tr>`;
  }).join('')}</tbody>`;
  };
  const poner = (cod, campo, valor) => {
    const f = d.filas.find((x) => x.codigo === cod);
    const c = cambios.get(cod) || {};
    if (campo === 'bultos') { c.bultos = valor; delete c.pct; }
    else if (campo === 'pct') { c.pct = valor; delete c.bultos; }
    else if (campo === 'valor') { c.valor = valor === '' ? undefined : Number(valor); c.escala = CG.escala; }
    else c[campo] = valor;
    cambios.set(cod, c);
    // el otro de bultos/% se muestra calculado
    const tr = $(`tr[data-c="${CSS.escape(cod)}"]`);
    if (tr && f && f.comprado) {
      if (campo === 'bultos') { const i = $('input[data-campo="pct"]', tr); i.value = valor === '' ? '' : Math.round(valor * 1000 / f.comprado) / 10; }
      if (campo === 'pct') { const i = $('input[data-campo="bultos"]', tr); i.value = valor === '' ? '' : Math.round(f.comprado * valor) / 100; }
    }
    marcar();
  };
  $('#tCarga').addEventListener('input', (e) => {
    const i = e.target.closest('input[data-campo]');
    if (!i) return;
    i.classList.add('cambio');
    poner(i.dataset.c, i.dataset.campo, i.value);
  });
  $('#tCarga').addEventListener('keydown', (e) => {
    const i = e.target.closest('input[data-campo]');
    if (!i || (e.key !== 'Enter' && e.key !== 'ArrowDown' && e.key !== 'ArrowUp')) return;
    const todos = $$(`input[data-campo="${i.dataset.campo}"]`, $('#tCarga'));
    const k = todos.indexOf(i) + (e.key === 'ArrowUp' ? -1 : 1);
    if (todos[k]) { e.preventDefault(); todos[k].focus(); todos[k].select(); }
  });
  $('#tCarga').addEventListener('click', (e) => {
    const img = e.target.closest('img[data-g]');
    if (img) { fotoGrande(img.dataset.g); return; }
    const b = e.target.closest('.estrellas button, .dieces button');
    if (!b) return;
    const caja = b.parentElement;
    poner(caja.dataset.c, 'valor', b.dataset.v);
    $$('button', caja).forEach((x) => x.classList.toggle('on', CG.escala === 'estrellas' ? Number(x.dataset.v) <= Number(b.dataset.v) : x === b));
  });
  $('#mSec').onchange = (e) => { CG.sec = e.target.value; pintar(); };
  $('#mEsc').onchange = (e) => { CG.escala = e.target.value; pintarMasivoPunt(); pintar(); };
  const pintarMasivoPunt = () => {
    $('#mPunt').innerHTML = CG.escala === 'porciento' ? '<input class="campo" id="mVal" type="number" min="0" max="100" style="width:70px">'
      : `<select class="campo" id="mVal"><option value="">—</option>${(CG.escala === 'estrellas' ? [1, 2, 3, 4, 5] : [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]).map((i) => `<option>${i}</option>`).join('')}</select>`;
  };
  pintarMasivoPunt();
  $('#mAplicar').onclick = () => {
    const p = $('#mPct').value, v = $('#mVal').value;
    if (p === '' && v === '') { aviso('Poné un % o un puntaje para aplicar', true); return; }
    visibles().forEach((f) => { if (p !== '') poner(f.codigo, 'pct', p); if (v !== '') poner(f.codigo, 'valor', v); });
    pintar(); marcar();
    aviso(`Aplicado a ${visibles().length} productos: falta Guardar`);
  };
  $('#mPegar').onclick = () => {
    dialogo('Pegar desde Excel', `<p style="margin:0 0 8px;font-size:13px">Una fila por producto, con las columnas
      <b>código · vendió (bultos) · puntaje en la escala elegida · comentario</b> (las últimas dos son opcionales).
      Si la segunda columna termina en %, se toma como porcentaje.</p>
      <textarea class="campo" id="tPegar" rows="12" style="width:100%;font-family:var(--mono)"></textarea>`,
    [['Cargar', () => {
      const cods = new Set(d.filas.map((f) => f.codigo));
      let ok = 0; const malos = [];
      $('#tPegar').value.split(/\r?\n/).forEach((l) => {
        const c = l.split('\t').map((x) => x.trim());
        if (!c[0]) return;
        if (!cods.has(c[0])) { malos.push(c[0]); return; }
        if (c[1]) { if (/%$/.test(c[1])) poner(c[0], 'pct', c[1].replace('%', '').replace(',', '.')); else poner(c[0], 'bultos', c[1].replace(',', '.')); }
        if (c[2]) poner(c[0], 'valor', c[2].replace(',', '.'));
        if (c[3]) poner(c[0], 'comentario', c[3]);
        ok++;
      });
      pintar(); marcar();
      aviso(`${ok} filas cargadas (falta Guardar)` + (malos.length ? `. No se le vendieron: ${malos.slice(0, 8).join(', ')}${malos.length > 8 ? '…' : ''}` : ''), malos.length > 0);
      return true;
    }, true]]);
  };
  $('#bGuardar').onclick = async () => {
    if (!cambios.size) { aviso('No hay cambios'); return; }
    const items = [...cambios.entries()].map(([codigo, c]) => {
      const it = { cliente, codigo };
      if (c.bultos !== undefined) it.bultos = c.bultos;
      if (c.pct !== undefined) it.pct = c.pct;
      if (c.valor !== undefined) { it.escala = c.escala; it.valor = c.valor; }
      if (c.comentario !== undefined) it.comentario = c.comentario;
      return it;
    });
    $('#bGuardar').disabled = true;
    try {
      const r = await guardarItems(items, cambios.size > 1 ? 'masivo' : 'manual');
      S.planilla = null;
      if (r.rechazados.length) {
        aviso(`Se guardaron ${r.guardados}. Rechazados ${r.rechazados.length}: ${r.rechazados.slice(0, 3).map((x) => x.codigo + ' (' + x.motivo + ')').join('; ')}`, true);
      } else aviso(`Guardado: ${r.guardados} productos`);
      await vistaCargar(cliente);
    } finally { const b = $('#bGuardar'); if (b) b.disabled = false; }
  };
  pintar();
}

// ------------------------------------------------------------------ ENCUESTAS
const ESCALAS = {
  estrellas: { t: '★ 1 a 5 estrellas', m: '<div class="muestra">★★★★☆</div>', d: 'La más rápida: un toque por producto.' },
  diez: { t: 'Puntaje del 1 al 10', m: '<div class="muestra diez">1 2 3 4 5 6 <b style="color:var(--marca)">7</b> 8 9 10</div>', d: 'Más fino que las estrellas.' },
  porciento: { t: '0 a 100% vendido', m: '<div class="muestra pct">▮▮▮▮▮▮▯▯▯▯ 60%</div>', d: 'Pregunta cuánto vendió: va directo al sell-out.' },
};

async function vistaEncuestas() {
  const lista = await api('/api/encuestas?pv=' + encodeURIComponent(S.pv));
  app().innerHTML = `<div class="pagina">
    <div class="titulo-pag"><h1>Encuestas</h1><span class="sub">Mini encuestas con un link por cliente, para que vote desde el celular.</span>
      <span style="flex:1"></span>${S.usuario.puede_cargar ? '<a class="btn prim" href="#/nueva-encuesta">+ Nueva encuesta</a>' : ''}</div>
    <div class="tarjeta">${lista.length ? `<table class="datos"><thead><tr><th>#</th><th>Título</th><th>Escala</th><th>Creada</th><th>Vence</th>
      <th class="der">Links</th><th class="der">Abiertos</th><th class="der">Respondidos</th><th>Estado</th></tr></thead><tbody>
      ${lista.map((e) => `<tr style="cursor:pointer" data-id="${e.id}"><td>${e.id}</td><td><b>${esc(e.titulo)}</b></td><td>${esc(e.escala_nombre)}</td>
        <td>${esc((e.creada || '').slice(0, 16))}<br><small style="color:var(--tinta-3)">${esc(e.creada_por || '')}</small></td><td>${esc((e.vence || '').slice(0, 10))}</td>
        <td class="num der">${e.links}</td><td class="num der">${e.abiertos || 0}</td><td class="num der">${e.respondidos || 0}</td>
        <td>${e.cerrada ? '<span class="estado-pill neu">Cerrada</span>' : e.vencida ? '<span class="estado-pill mal">Vencida</span>' : '<span class="estado-pill ok">Abierta</span>'}</td></tr>`).join('')}
      </tbody></table>` : '<div class="vacio">Todavía no hay encuestas en esta preventa.</div>'}</div></div>`;
  $$('tr[data-id]').forEach((tr) => tr.onclick = () => { location.hash = '#/encuesta/' + tr.dataset.id; });
}

async function vistaNuevaEncuesta() {
  if (!S.usuario.puede_cargar) { location.hash = '#/encuestas'; return; }
  const op = await opciones();
  const st = { escala: 'estrellas' };
  app().innerHTML = `<div class="pagina" style="max-width:1100px">
    <div class="titulo-pag"><h1>Nueva encuesta</h1><span class="sub">A cada cliente le llegan sólo los productos de la encuesta que le vendimos.</span></div>
    <div class="tarjeta" style="padding:18px"><div class="form-enc">
      <label class="r">Título<input class="campo" id="nTit" placeholder="Ej.: ¿Cómo se vendieron las muñecas?" maxlength="120"></label>
      <label class="r">Pregunta (opcional)<input class="campo" id="nPreg" placeholder="Si queda vacía se usa la de la escala" maxlength="300"></label>
      <div><div style="font-size:11.5px;font-weight:650;letter-spacing:.04em;text-transform:uppercase;color:var(--tinta-2);margin-bottom:6px">Escala</div>
        <div class="escalas">${Object.entries(ESCALAS).map(([k, e]) => `<div class="escala${k === st.escala ? ' acti' : ''}" data-k="${k}"><h3>${e.t}</h3>${e.m}<p style="font-size:12px;color:var(--tinta-2);margin:8px 0 0">${e.d}</p></div>`).join('')}</div></div>
      <div class="rejilla r2">
        <label class="r">Secciones (vacío = todas)<div class="casillas" id="nSec">${op.secciones.map((s) => `<label><input type="checkbox" value="${esc(s)}">${esc(s)}</label>`).join('') || '<i>sin secciones</i>'}</div></label>
        <label class="r">Marcas (vacío = todas)<div class="casillas" id="nMar">${op.marcas.map((s) => `<label><input type="checkbox" value="${esc(s)}">${esc(s)}</label>`).join('') || '<i>sin marcas</i>'}</div></label>
      </div>
      <label class="r">Códigos sueltos (uno por línea o separados por coma; se suman a lo de arriba)<textarea class="campo" id="nCod" rows="3"></textarea></label>
      <label class="r">Clientes <span style="text-transform:none;font-weight:400" id="nCliCuenta"></span>
        <div style="display:flex;gap:8px;margin:4px 0"><input type="search" class="campo" id="nCliQ" placeholder="Buscar cliente" style="width:260px">
          <button type="button" class="btn chico" id="nTodos">Marcar los visibles</button><button type="button" class="btn chico" id="nNinguno">Ninguno</button></div>
        <div class="casillas" id="nCli" style="max-height:300px"></div></label>
      <label class="r" style="max-width:200px">Vence en (días)<input class="campo" id="nDias" type="number" min="1" max="120" value="15"></label>
      <div style="display:flex;justify-content:flex-end;gap:10px"><a class="btn" href="#/encuestas">Cancelar</a><button class="btn prim" id="nCrear">Crear y generar links</button></div>
    </div></div></div>`;
  $$('.escala').forEach((x) => x.onclick = () => { st.escala = x.dataset.k; $$('.escala').forEach((y) => y.classList.toggle('acti', y === x)); });
  const elegidos = new Set();
  const pintarCli = () => {
    const ps = normal($('#nCliQ').value).split(/\s+/).filter(Boolean);
    $('#nCli').innerHTML = op.clientes.filter((c) => ps.every((p) => normal(c.nombre + ' ' + (c.vendedor || '')).includes(p)))
      .map((c) => `<label><input type="checkbox" value="${esc(c.clave)}" ${elegidos.has(c.clave) ? 'checked' : ''}>${esc(c.nombre)} <small style="color:var(--tinta-3)">${c.productos}</small></label>`).join('');
    $('#nCliCuenta').textContent = `(${elegidos.size} elegidos de ${op.clientes.length})`;
  };
  $('#nCliQ').oninput = pintarCli;
  $('#nCli').onchange = (e) => { const i = e.target; if (i.checked) elegidos.add(i.value); else elegidos.delete(i.value); pintarCli(); };
  $('#nTodos').onclick = () => { $$('#nCli input').forEach((i) => elegidos.add(i.value)); pintarCli(); };
  $('#nNinguno').onclick = () => { elegidos.clear(); pintarCli(); };
  pintarCli();
  $('#nCrear').onclick = async () => {
    const marcados = (id) => $$(`#${id} input:checked`).map((i) => i.value);
    const cuerpo = {
      preventa: S.pv, titulo: $('#nTit').value, pregunta: $('#nPreg').value, escala: st.escala, dias: $('#nDias').value,
      clientes: [...elegidos],
      alcance: { secciones: marcados('nSec'), marcas: marcados('nMar'), codigos: $('#nCod').value.split(/[\s,;]+/).filter(Boolean) },
    };
    if (!cuerpo.clientes.length) { aviso('Elegí al menos un cliente', true); return; }
    $('#nCrear').disabled = true;
    try {
      const r = await api('/api/encuestas', { metodo: 'POST', cuerpo });
      aviso(`Encuesta creada: ${r.links.length} links` + (r.sin_link.length ? ` (${r.sin_link.length} clientes sin productos de la encuesta)` : ''));
      location.hash = '#/encuesta/' + r.id;
    } catch (e) { aviso(e.message, true); } finally { const b = $('#nCrear'); if (b) b.disabled = false; }
  };
}

async function vistaEncuesta(id) {
  const e = await api('/api/encuestas/' + encodeURIComponent(id));
  const base = location.origin;
  const alc = e.alcance || {};
  const alcTxt = [alc.secciones && alc.secciones.length ? 'Secciones: ' + alc.secciones.join(', ') : '',
    alc.marcas && alc.marcas.length ? 'Marcas: ' + alc.marcas.join(', ') : '',
    alc.codigos && alc.codigos.length ? alc.codigos.length + ' códigos sueltos' : ''].filter(Boolean).join(' · ') || 'Todos los productos';
  const msg = (l) => `Hola! Te pedimos 1 minuto para contarnos cómo se vendieron estos productos: ${base}/e/${l.token}`;
  app().innerHTML = `<div class="pagina" style="max-width:1200px">
    <div class="titulo-pag"><h1>${esc(e.titulo)}</h1><span class="sub">${esc(e.escala_nombre)} · ${esc(alcTxt)} · vence ${esc((e.vence || '').slice(0, 10))}</span>
      <span style="flex:1"></span>
      ${S.usuario.puede_cargar ? `<button class="btn" id="bEstado">${e.cerrada ? 'Reabrir (15 días)' : 'Cerrar encuesta'}</button>` : ''}
      <a class="btn" href="#/encuestas">Volver</a></div>
    <div class="tarjeta"><table class="datos"><thead><tr><th>Cliente</th><th class="der">Productos</th><th>Abierto</th><th>Respondido</th>
      <th>Comentario</th><th>Link</th><th></th></tr></thead><tbody>
      ${e.links.map((l) => `<tr><td><b>${esc(l.nombre)}</b></td><td class="num der">${l.productos}</td>
        <td>${l.abierto ? esc(l.abierto.slice(0, 16)) : '<span class="estado-pill neu">no</span>'}</td>
        <td>${l.respondido ? `<span class="estado-pill ok">${l.respuestas} resp.</span> ${esc(l.respondido.slice(0, 16))}` : '<span class="estado-pill avi">pendiente</span>'}</td>
        <td style="max-width:240px">${esc(l.comentario || '')}</td>
        <td><span class="link-txt">${esc(base + '/e/' + l.token)}</span></td>
        <td style="white-space:nowrap"><button class="btn chico" data-copiar="${esc(base + '/e/' + l.token)}">Copiar</button>
          <a class="btn chico wa" target="_blank" rel="noopener" href="https://wa.me/?text=${encodeURIComponent(msg(l))}">WhatsApp</a>
          <a class="btn chico" target="_blank" rel="noopener" href="/e/${esc(l.token)}">Ver</a></td></tr>`).join('')}
    </tbody></table></div>
    <p style="font-size:12px;color:var(--tinta-3)">Las respuestas entran como feedback con origen «encuesta» y se ven en la planilla. El link no pide usuario: compartilo sólo con ese cliente.</p></div>`;
  $$('[data-copiar]').forEach((b) => b.onclick = async () => {
    try { await navigator.clipboard.writeText(b.dataset.copiar); aviso('Link copiado'); } catch (err) { aviso('No se pudo copiar: ' + b.dataset.copiar, true); }
  });
  const be = $('#bEstado');
  if (be) be.onclick = async () => {
    await api(`/api/encuestas/${e.id}/estado`, { metodo: 'POST', cuerpo: e.cerrada ? { cerrada: false, dias: 15 } : { cerrada: true } });
    vistaEncuesta(id);
  };
}

// ------------------------------------------------------------------ USUARIOS
async function vistaUsuarios() {
  if (!S.usuario.puede_administrar) { location.hash = '#/planilla'; return; }
  const d = await api('/api/usuarios');
  const roles = d.roles.map((r) => `<option value="${r.rol}">${esc(r.nombre)}</option>`).join('');
  app().innerHTML = `<div class="pagina" style="max-width:1100px">
    <div class="titulo-pag"><h1>Usuarios</h1><span class="sub">Los de Posventa: no dependen de la Preventa.</span>
      <span style="flex:1"></span><button class="btn prim" id="bNuevo">+ Usuario</button></div>
    <div class="tarjeta"><table class="datos"><thead><tr><th>Nombre</th><th>Mail</th><th>Rol</th><th>Acceso</th><th>Último ingreso</th><th></th></tr></thead><tbody>
    ${d.usuarios.map((u) => `<tr><td>${esc(u.nombre || '')}</td><td>${esc(u.email)}</td><td>${esc(u.rol_nombre)}</td>
      <td>${u.activo ? '<span class="estado-pill ok">sí</span>' : '<span class="estado-pill neu">cortado</span>'}</td>
      <td>${esc((u.ultimo_ingreso || '').slice(0, 16))}</td><td><button class="btn chico" data-e="${esc(u.email)}">Editar</button></td></tr>`).join('')}
    </tbody></table></div>
    <p style="font-size:12px;color:var(--tinta-3)">Dirección (Santi) ve la planilla y no carga. Administrativo de ventas carga feedback y arma encuestas. Administrador además maneja los usuarios.</p></div>`;
  const editar = (u) => {
    dialogo(u ? 'Editar usuario' : 'Nuevo usuario', `
      <label class="r" style="display:block;margin-bottom:8px">Mail<input class="campo" id="uMail" style="width:100%" value="${esc(u ? u.email : '')}" ${u ? 'disabled' : ''}></label>
      <label class="r" style="display:block;margin-bottom:8px">Nombre<input class="campo" id="uNom" style="width:100%" value="${esc(u ? u.nombre || '' : '')}"></label>
      <label class="r" style="display:block;margin-bottom:8px">Rol<select class="campo" id="uRol" style="width:100%">${roles}</select></label>
      ${u ? `<label style="display:block;margin-bottom:8px"><input type="checkbox" id="uAct" ${u.activo ? 'checked' : ''}> Tiene acceso</label>` : ''}
      <label class="r" style="display:block">${u ? 'Clave nueva (vacío = no cambia)' : 'Clave (8 o más)'}<input class="campo" id="uClave" type="text" style="width:100%" autocomplete="off"></label>`,
    [['Guardar', async () => {
      const cuerpo = { email: u ? u.email : $('#uMail').value, nombre: $('#uNom').value, rol: $('#uRol').value };
      if (u) cuerpo.activo = $('#uAct').checked;
      if ($('#uClave').value) cuerpo.clave = $('#uClave').value;
      await api('/api/usuarios', { metodo: 'POST', cuerpo });
      aviso('Usuario guardado'); vistaUsuarios(); return true;
    }, true]]);
    if (u) $('#uRol').value = u.rol; else $('#uRol').value = 'administrativo';
  };
  $('#bNuevo').onclick = () => editar(null);
  $$('[data-e]').forEach((b) => b.onclick = () => editar(d.usuarios.find((u) => u.email === b.dataset.e)));
}

arrancar();
