'use strict';
// Audiolector para el celular.
//
// Abre los paquetes que arma Audiolector en el computador (un .zip con el
// audio, las paginas y el texto en frases), los guarda en el telefono
// (IndexedDB) y los reproduce resaltando la frase que suena, en el texto y
// sobre la pagina, como visor.html. No se conecta a ningun sitio: el paquete
// llega por el selector de archivos y se queda en el telefono.

const VERSION = '1.0.0';
const VOCES = {ef_dora: 'Dora', em_alex: 'Alex', em_santa: 'Santa', af_heart: 'Heart', af_bella: 'Bella',
               am_michael: 'Michael', bf_emma: 'Emma'};
const VELOCIDADES = [0.75, 1, 1.15, 1.25, 1.5, 1.75, 2];
const SALTO = 15;                                   // segundos de los botones de atras y adelante
const LETRAS = [15, 16, 17, 18, 19, 20, 22, 24, 27];
const MESES = 'ene feb mar abr may jun jul ago sep oct nov dic'.split(' ');
const QUIETA = 2000;                                // sin tocarla este rato, la vista vuelve sola si la frase se ve
const CACHE_COMPARTIDO = 'audiolector-compartido';

const $ = id => document.getElementById(id);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

// Vibracion sutil en Android (iOS Safari no expone navigator.vibrate y lo ignora).
function vibrar(patron = 10) {
  try {
    if (navigator && typeof navigator.vibrate === 'function') navigator.vibrate(patron);
  } catch (e) { /* sin vibracion */ }
}

// ----------------------------------------------------------------------
//  Preferencias de quien usa el telefono (letra, velocidad...). Si el
//  navegador no deja guardarlas, se usan las de siempre.
// ----------------------------------------------------------------------
const Pref = {
  leer(clave, porDefecto) {
    try {
      const v = localStorage.getItem('audiolector.' + clave);
      return v === null ? porDefecto : JSON.parse(v);
    } catch (e) { return porDefecto; }
  },
  poner(clave, valor) {
    try { localStorage.setItem('audiolector.' + clave, JSON.stringify(valor)); } catch (e) { /* sin guardar */ }
  },
};

// ----------------------------------------------------------------------
//  Apariencia (Auto / Claro / Oscuro) y color de la barra del sistema
// ----------------------------------------------------------------------
const Tema = (() => {
  const ORDEN = ['auto', 'claro', 'oscuro'];
  const ETIQUETAS = {auto: 'Automática', claro: 'Clara', oscuro: 'Oscura'};
  const COLOR = {claro: '#F6F3EC', oscuro: '#12110F'};
  const mqOscuro = matchMedia('(prefers-color-scheme: dark)');
  let actual = 'auto';

  function actualizarBarraSistema() {
    const metas = document.querySelectorAll('meta[data-tema-meta]');
    if (actual === 'claro' || actual === 'oscuro') {
      const c = COLOR[actual];
      for (const m of metas) m.setAttribute('content', c);
    } else {
      for (const m of metas) m.setAttribute('content', m.dataset.temaMeta === 'oscuro' ? COLOR.oscuro : COLOR.claro);
    }
  }

  function pintarControles() {
    const b = $('b-tema');
    if (b) {
      b.dataset.icono = actual;
      b.setAttribute('aria-label', 'Apariencia: ' + ETIQUETAS[actual]);
      b.title = 'Apariencia: ' + ETIQUETAS[actual];
    }
    for (const s of document.querySelectorAll('#tema-selector .seg[data-tema]')) {
      s.setAttribute('aria-pressed', String(s.dataset.tema === actual));
    }
  }

  function aplicar(modo, guardar = true) {
    actual = ORDEN.includes(modo) ? modo : 'auto';
    if (actual === 'auto') delete document.documentElement.dataset.tema;
    else document.documentElement.dataset.tema = actual;
    if (guardar) Pref.poner('tema', actual);
    actualizarBarraSistema();
    pintarControles();
  }

  function alternar() {
    const sig = ORDEN[(ORDEN.indexOf(actual) + 1) % ORDEN.length];
    aplicar(sig, true);
    vibrar(8);
    aviso('Apariencia: ' + ETIQUETAS[sig], 1800);
  }

  function iniciar() {
    aplicar(Pref.leer('tema', 'auto'), false);
    if (mqOscuro.addEventListener) mqOscuro.addEventListener('change', actualizarBarraSistema);
  }

  return {iniciar, aplicar, alternar, get actual() { return actual; }};
})();

// ----------------------------------------------------------------------
//  Lo guardado en el telefono (IndexedDB)
//
//  lecturas    la ficha de cada lectura: titulo, voz, por donde va. Es chica,
//              y es lo unico que se reescribe mientras suena.
//  contenidos  el texto en bloques y la tabla de frases.
//  archivos    el audio y las paginas, como Blob, con clave "id/audio",
//              "id/pag/3", "id/mini". Nunca se vuelven a guardar despues de
//              leerlos: en Safari eso los puede danar.
//  notas       lo que se resalta, se subraya y se anota en el texto: un
//              registro por lectura, con su arreglo de notas.
// ----------------------------------------------------------------------
const BD = (() => {
  let abierta = null;

  function abrir() {
    if (!abierta) {
      abierta = new Promise((ok, mal) => {
        const p = indexedDB.open('audiolector', 2);
        p.onupgradeneeded = () => {
          const b = p.result;
          if (!b.objectStoreNames.contains('lecturas')) b.createObjectStore('lecturas', {keyPath: 'id'});
          if (!b.objectStoreNames.contains('contenidos')) b.createObjectStore('contenidos', {keyPath: 'id'});
          if (!b.objectStoreNames.contains('archivos')) b.createObjectStore('archivos');
          if (!b.objectStoreNames.contains('notas')) b.createObjectStore('notas', {keyPath: 'id'});
        };
        p.onsuccess = () => {
          const b = p.result;
          b.onversionchange = () => { b.close(); abierta = null; };
          ok(b);
        };
        p.onerror = () => { abierta = null; mal(p.error); };
      });
    }
    return abierta;
  }

  const pedir = r => new Promise((ok, mal) => { r.onsuccess = () => ok(r.result); r.onerror = () => mal(r.error); });
  const terminar = t => new Promise((ok, mal) => {
    t.oncomplete = () => ok();
    t.onerror = () => mal(t.error);
    t.onabort = () => mal(t.error || new DOMException('Transacción cancelada', 'AbortError'));
  });
  const rango = id => IDBKeyRange.bound(id + '/', id + '/￿');

  async function obtener(almacen, clave) {
    const b = await abrir();
    return pedir(b.transaction(almacen).objectStore(almacen).get(clave));
  }
  async function todas() {
    const b = await abrir();
    return pedir(b.transaction('lecturas').objectStore('lecturas').getAll());
  }
  async function ficha(f) {
    const b = await abrir();
    const t = b.transaction('lecturas', 'readwrite');
    t.objectStore('lecturas').put(f);
    return terminar(t);
  }
  // Todo de una vez: si algo falla, no queda una lectura a medias.
  async function guardar(f, contenido, archivos) {
    const b = await abrir();
    const t = b.transaction(['lecturas', 'contenidos', 'archivos'], 'readwrite');
    const a = t.objectStore('archivos');
    a.delete(rango(f.id));
    for (const [clave, blob] of archivos) a.put(blob, f.id + '/' + clave);
    t.objectStore('contenidos').put(contenido);
    t.objectStore('lecturas').put(f);
    return terminar(t);
  }
  async function clavesArchivos(id) {
    const b = await abrir();
    return pedir(b.transaction('archivos').objectStore('archivos').getAllKeys(rango(id)));
  }
  async function borrarArchivos(id) {
    const b = await abrir();
    const t = b.transaction('archivos', 'readwrite');
    t.objectStore('archivos').delete(rango(id));
    return terminar(t);
  }
  async function borrarClavesArchivos(claves) {
    if (!claves || !claves.length) return;
    const b = await abrir();
    const t = b.transaction('archivos', 'readwrite');
    const a = t.objectStore('archivos');
    for (const k of claves) a.delete(k);
    return terminar(t);
  }
  async function guardarLoteArchivos(id, pares) {
    if (!pares || !pares.length) return;
    const b = await abrir();
    const t = b.transaction('archivos', 'readwrite');
    const a = t.objectStore('archivos');
    for (const [clave, blob] of pares) a.put(blob, id + '/' + clave);
    return terminar(t);
  }
  async function guardarMeta(f, contenido) {
    const b = await abrir();
    const t = b.transaction(['lecturas', 'contenidos'], 'readwrite');
    t.objectStore('contenidos').put(contenido);
    t.objectStore('lecturas').put(f);
    return terminar(t);
  }
  async function quitar(id) {
    const b = await abrir();
    const t = b.transaction(['lecturas', 'contenidos', 'archivos', 'notas'], 'readwrite');
    t.objectStore('archivos').delete(rango(id));
    t.objectStore('contenidos').delete(id);
    t.objectStore('lecturas').delete(id);
    t.objectStore('notas').delete(id);
    return terminar(t);
  }
  // Las notas van en su propio almacen y en su propia transaccion: el de los
  // archivos no se toca (en Safari, reescribir esos Blob los dana).
  async function notas(id) {
    const r = await obtener('notas', id);
    return r && Array.isArray(r.notas) ? r.notas : [];
  }
  async function ponerNotas(id, notas, extra) {
    const b = await abrir();
    const t = b.transaction('notas', 'readwrite');
    const reg = Object.assign({id, notas: Array.isArray(notas) ? notas : [], cambiadas: Date.now(), enviadas: 0}, extra || {});
    reg.id = id;
    t.objectStore('notas').put(reg);
    return terminar(t);
  }
  return {
    obtener, todas, ficha, guardar, quitar, notas, ponerNotas,
    clavesArchivos, borrarArchivos, borrarClavesArchivos, guardarLoteArchivos, guardarMeta,
  };
})();

// ----------------------------------------------------------------------
//  Textos
// ----------------------------------------------------------------------
function reloj(seg) {
  seg = Math.max(0, Math.floor(seg || 0));
  const h = Math.floor(seg / 3600), m = Math.floor(seg % 3600 / 60), s = seg % 60;
  const ss = String(s).padStart(2, '0');
  return h ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`;
}

function duracionCorta(seg) {
  seg = seg || 0;
  if (seg < 600) return reloj(seg);
  const min = Math.round(seg / 60);
  return min < 60 ? `${min} min` : `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, '0')} min`;
}

function cuando(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return '';
  const hoy = new Date(), dia = x => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const dias = Math.round((dia(hoy) - dia(d)) / 86400000);
  if (dias === 0) return 'hoy';
  if (dias === 1) return 'ayer';
  return `${d.getDate()} ${MESES[d.getMonth()]}` + (d.getFullYear() === hoy.getFullYear() ? '' : ` ${d.getFullYear()}`);
}

function megas(n) {
  const mb = (n || 0) / 1048576;
  return mb >= 10 ? `${Math.round(mb)} MB` : `${mb.toFixed(1).replace('.', ',')} MB`;
}

const nombreVoz = v => VOCES[v] || v || '';
const conComa = v => String(v).replace('.', ',');

// "nota al pie" -> "6 notas al pie"; "número de página" -> "2 números de página".
function plural(n, clase) {
  if (n === 1) return `1 ${clase}`;
  const [primera, ...resto] = clase.split(' ');
  const p = primera.endsWith('ón') ? primera.slice(0, -2) + 'ones'
          : primera + (/[nlr]$/.test(primera) ? 'es' : 's');
  return `${n} ${[p, ...resto].join(' ')}`;
}

// ----------------------------------------------------------------------
//  Avisos, hojas y velo
// ----------------------------------------------------------------------
let tToast = 0;
function aviso(texto, ms = 3600) {
  const t = $('toast');
  t.textContent = texto;
  t.hidden = false;
  requestAnimationFrame(() => t.classList.add('visible'));
  clearTimeout(tToast);
  tToast = setTimeout(() => {
    t.classList.remove('visible');
    setTimeout(() => { t.hidden = true; }, 250);
  }, ms);
}

let volverFoco = null;
function abrirHoja(id) {
  cerrarHojas(true);
  limpiarSelPdf();
  $('barrita').hidden = true;
  volverFoco = document.activeElement;
  $('velo').hidden = false;
  const h = $(id);
  h.hidden = false;
  requestAnimationFrame(() => { $('velo').classList.add('visible'); h.classList.add('visible'); });
  const primero = h.querySelector('button:not([hidden]), input');
  if (primero && id !== 'h-cargando' && id !== 'h-nota') setTimeout(() => primero.focus({preventScroll: true}), 60);
}

function cerrarHojas(rapido) {
  // El editor de una nota guarda siempre, se cierre como se cierre.
  if (!$('h-nota').hidden) cerrarEditorNota();
  const abiertas = [...document.querySelectorAll('.hojita:not([hidden])')];
  if (!abiertas.length) return;
  $('velo').classList.remove('visible');
  for (const h of abiertas) {
    h.classList.remove('visible', 'arrastrando');
    h.style.transform = '';
  }
  const esconder = () => { $('velo').hidden = true; for (const h of abiertas) h.hidden = true; };
  if (rapido) esconder(); else setTimeout(esconder, 260);
  if (volverFoco && volverFoco.focus) volverFoco.focus({preventScroll: true});
  volverFoco = null;
}

// Deslizar hacia abajo para cerrar cualquier hoja (como los sheets nativos de iOS y Android).
for (const h of document.querySelectorAll('.hojita')) {
  if (h.id === 'h-cargando') continue;
  let y0 = 0, t0 = 0, dy = 0, activo = false;
  h.addEventListener('touchstart', e => {
    if (e.touches.length !== 1 || h.hidden) return;
    if (/TEXTAREA|INPUT/.test(e.target.tagName)) return;
    // Si hay una lista interna desplazada hacia abajo, no robar el scroll.
    const sc = e.target.closest('.lista-notas, .titulos-indice');
    if (sc && sc.scrollTop > 2) return;
    if (h.scrollTop > 2) return;
    y0 = e.touches[0].clientY;
    t0 = Date.now();
    dy = 0;
    activo = true;
  }, {passive: true});
  h.addEventListener('touchmove', e => {
    if (!activo || e.touches.length !== 1) return;
    const d = e.touches[0].clientY - y0;
    if (d <= 0) {
      if (dy > 0) { dy = 0; h.style.transform = ''; h.classList.remove('arrastrando'); }
      return;
    }
    if (d > 10) {
      dy = d;
      h.classList.add('arrastrando');
      h.style.transform = `translateY(${Math.round(dy)}px)`;
    }
  }, {passive: true});
  const soltarHojaGesto = () => {
    if (!activo) return;
    activo = false;
    h.classList.remove('arrastrando');
    const rapido = dy > 36 && Date.now() - t0 < 230;
    if (dy > 82 || rapido) {
      vibrar(8);
      cerrarHojas();
    } else if (dy > 0) {
      h.style.transform = '';
    }
    dy = 0;
  };
  h.addEventListener('touchend', soltarHojaGesto, {passive: true});
  h.addEventListener('touchcancel', soltarHojaGesto, {passive: true});
}

document.addEventListener('click', e => {
  if (e.target.closest('[data-cerrar]')) cerrarHojas();
});
$('velo').addEventListener('click', () => { if ($('h-cargando').hidden) cerrarHojas(); });
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && $('h-cargando').hidden) cerrarHojas();
});

// ----------------------------------------------------------------------
//  Mis lecturas
// ----------------------------------------------------------------------
let urlsMiniaturas = [];
let todasLasLecturas = [];

// ---- Etiquetas: las pone el computador (vienen en el paquete) o este celular.
// Se guardan en la ficha de cada lectura; nunca en los archivos (ver BD).
const SIN_ETIQUETA = '\u0000sin';                  // el filtro de las que no tienen ninguna
const limpiarEtiqueta = t => String(t || '').replace(/\s+/g, ' ').trim().slice(0, 40);
const ordenar = lista => [...lista].sort((a, b) => a.localeCompare(b, 'es', {sensitivity: 'base'}));

// ---- El color de cada estanteria (etiqueta). Es una copia exacta de PALETA_ESTANTES,
// plano y colorEstante de ui_web/assets/app.js, para que cada etiqueta salga del mismo
// color en el computador y en el celular: si se cambian alla, cambiarlos aqui tambien.
const PALETA_ESTANTES = [
  '#2D6F5B', // bosque
  '#35627E', // pizarra azul
  '#605088', // ciruela sobria
  '#8A651E', // ocre editorial
  '#75533E', // nogal
  '#913A46', // burdeos
  '#4D6B4A', // oliva
  '#2A6B78', // azul petroleo
  '#8E4A2F', // terracota tostada
  '#6E4860', // malva vino
];

function plano(texto) {
  return String(texto ?? '')
    .normalize('NFKD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[+_\-.]+/g, ' ');
}

function colorEstante(etiqueta) {
  const clave = plano(etiqueta).trim();
  if (!clave) return PALETA_ESTANTES[0];
  let h = 2166136261;
  for (let i = 0; i < clave.length; i++) {
    h ^= clave.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return PALETA_ESTANTES[(h >>> 0) % PALETA_ESTANTES.length];
}

// El puntito de color de una estanteria. El color va por style (CSSOM), que la
// regla de seguridad de la pagina si deja; un atributo style="" no lo dejaria.
function puntoEstante(etiqueta) {
  const p = document.createElement('span');
  p.className = 'punto';
  p.setAttribute('aria-hidden', 'true');
  p.style.background = colorEstante(etiqueta);
  return p;
}

function etiquetasDe(f) {
  const vistas = new Set(), salen = [];
  for (const t of Array.isArray(f && f.etiquetas) ? f.etiquetas : []) {
    const e = limpiarEtiqueta(t);
    if (e && !vistas.has(e.toLowerCase())) { vistas.add(e.toLowerCase()); salen.push(e); }
  }
  return salen;
}

function unirEtiquetas(a, b) {
  return etiquetasDe({etiquetas: [...(a || []), ...(b || [])]});
}

// Todas las etiquetas que hay en el celular, con cuantas lecturas tiene cada una.
function conteoEtiquetas(lecturas) {
  const cuenta = new Map();
  for (const f of lecturas) {
    for (const e of etiquetasDe(f)) {
      const k = [...cuenta.keys()].find(x => x.toLowerCase() === e.toLowerCase()) || e;
      cuenta.set(k, (cuenta.get(k) || 0) + 1);
    }
  }
  return new Map(ordenar([...cuenta.keys()]).map(k => [k, cuenta.get(k)]));
}

const tiene = (f, e) => etiquetasDe(f).some(x => x.toLowerCase() === e.toLowerCase());

function pintarFiltro(lecturas) {
  const cuenta = conteoEtiquetas(lecturas);
  const caja = $('filtro');
  let elegido = Pref.leer('filtroEtiqueta', null);
  const sinNinguna = lecturas.filter(f => !etiquetasDe(f).length).length;
  if (elegido === SIN_ETIQUETA ? !sinNinguna : elegido && ![...cuenta.keys()].some(k => k.toLowerCase() === elegido.toLowerCase())) {
    elegido = null;                                  // esa etiqueta ya no la tiene ninguna lectura
    Pref.poner('filtroEtiqueta', null);
  }
  caja.hidden = !cuenta.size;
  if (!cuenta.size) return null;
  const chip = (texto, n, valor) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'chip';
    b.textContent = texto;
    if (valor !== null && valor !== SIN_ETIQUETA) b.prepend(puntoEstante(valor));
    const s = document.createElement('small');
    s.textContent = n;
    b.append(s);
    const activo = valor === null ? elegido === null : elegido !== null && valor.toLowerCase() === elegido.toLowerCase();
    b.setAttribute('aria-pressed', String(activo));
    b.addEventListener('click', () => {
      Pref.poner('filtroEtiqueta', activo ? null : valor);
      pintarBiblioteca();
    });
    return b;
  };
  const chips = [chip('Todas', lecturas.length, null)];
  for (const [e, n] of cuenta) chips.push(chip(e, n, e));
  if (sinNinguna) chips.push(chip('Sin etiqueta', sinNinguna, SIN_ETIQUETA));
  caja.replaceChildren(...chips);
  const activo = caja.querySelector('[aria-pressed="true"]');
  if (activo && activo !== chips[0]) activo.scrollIntoView({block: 'nearest', inline: 'nearest'});
  return elegido;
}

let consultaBusqueda = '';

function pintarContinuar(lecturas, ocultar) {
  const caja = $('continuar');
  if (!caja) return;
  const candidata = !ocultar && lecturas.length >= 2
    ? lecturas.find(f => (f.posicion || 0) > 3 && !f.terminada)
    : null;
  if (!candidata) { caja.hidden = true; caja.replaceChildren(); return; }
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'reanudar-btn';
  btn.setAttribute('aria-label', 'Seguir escuchando ' + candidata.titulo);
  btn.addEventListener('click', () => { vibrar(8); abrirLectura(candidata.id); });

  const mini = document.createElement('div');
  mini.className = 'mini';
  const im = document.createElement('img');
  im.alt = '';
  mini.append(im);
  BD.obtener('archivos', candidata.id + '/mini').then(blob => {
    if (!blob) return;
    const u = URL.createObjectURL(blob);
    urlsMiniaturas.push(u);
    im.src = u;
  }).catch(() => {});

  const col = document.createElement('div');
  col.className = 'col';
  const etq = document.createElement('p');
  etq.className = 'reanudar-etq';
  etq.textContent = 'Seguir escuchando';
  const h = document.createElement('h3');
  h.textContent = candidata.titulo;
  const va = document.createElement('p');
  va.className = 'va';
  const falta = Math.max(0, (candidata.duracion || 0) - (candidata.posicion || 0));
  va.textContent = falta > 10 ? `Faltan ${duracionCorta(falta)}` : `Vas en ${reloj(candidata.posicion)}`;
  const barraP = document.createElement('span');
  barraP.className = 'progreso';
  const lleno = document.createElement('i');
  lleno.style.width = clamp((candidata.posicion || 0) / (candidata.duracion || 1) * 100, 3, 100) + '%';
  barraP.append(lleno);
  va.prepend(barraP);
  col.append(etq, h, va);

  const play = document.createElement('span');
  play.className = 'reanudar-play';
  play.setAttribute('aria-hidden', 'true');
  play.innerHTML = '<svg viewBox="0 0 24 24"><path d="M8 5.5v13a1 1 0 0 0 1.5.86l10.4-6.5a1 1 0 0 0 0-1.72L9.5 4.64A1 1 0 0 0 8 5.5z"/></svg>';

  btn.append(mini, col, play);
  caja.replaceChildren(btn);
  caja.hidden = false;
}

function coincideBusqueda(f, palabras) {
  if (!palabras.length) return true;
  const textoF = plano([f.titulo, nombreVoz(f.voz), ...etiquetasDe(f)].join(' '));
  return palabras.every(p => textoF.includes(p));
}

async function pintarBiblioteca() {
  let lecturas = [];
  try {
    lecturas = await BD.todas();
  } catch (e) {
    aviso('No pude abrir lo que está guardado en este celular.');
  }
  lecturas.sort((a, b) => (b.escuchada || b.agregada || 0) - (a.escuchada || a.agregada || 0));
  todasLasLecturas = lecturas;
  const busqWrap = $('busqueda-wrap');
  if (busqWrap) busqWrap.hidden = lecturas.length < 4 && !consultaBusqueda;
  const elegido = pintarFiltro(lecturas);
  let vistas = elegido === null ? lecturas
    : elegido === SIN_ETIQUETA ? lecturas.filter(f => !etiquetasDe(f).length)
    : lecturas.filter(f => tiene(f, elegido));
  const palabras = plano(consultaBusqueda).trim().split(/\s+/).filter(Boolean);
  if (palabras.length) vistas = vistas.filter(f => coincideBusqueda(f, palabras));
  for (const u of urlsMiniaturas) URL.revokeObjectURL(u);
  urlsMiniaturas = [];
  pintarContinuar(lecturas, !!palabras.length || elegido !== null);
  $('lista').replaceChildren(...vistas.map(tarjeta));
  $('vacia').hidden = lecturas.length > 0;
  const sinRes = $('sin-resultados');
  if (sinRes) sinRes.hidden = !(lecturas.length > 0 && vistas.length === 0);
  pintarEspacio(lecturas);
}

if ($('i-buscar')) {
  $('i-buscar').addEventListener('input', e => {
    consultaBusqueda = e.target.value || '';
    $('b-limpiar-buscar').hidden = !consultaBusqueda;
    pintarBiblioteca();
  });
  $('b-limpiar-buscar').addEventListener('click', () => {
    consultaBusqueda = '';
    $('i-buscar').value = '';
    $('b-limpiar-buscar').hidden = true;
    pintarBiblioteca();
    $('i-buscar').focus();
  });
}

// ---- La hoja para poner y quitar etiquetas de una lectura
let etiquetando = null;
let enLaHoja = [];          // las que se ofrecen: no se van de la hoja al quitarlas, por si fue sin querer

function abrirEtiquetas(f) {
  etiquetando = f.id;
  enLaHoja = unirEtiquetas([...conteoEtiquetas(todasLasLecturas).keys()], etiquetasDe(f));
  $('etiquetas-titulo').textContent = f.titulo;
  $('i-etiqueta').value = '';
  pintarHojaEtiquetas(f);
  abrirHoja('h-etiquetas');
}

function pintarHojaEtiquetas(f) {
  const propias = etiquetasDe(f);
  enLaHoja = unirEtiquetas(enLaHoja, propias);
  const todas = ordenar(enLaHoja);
  const caja = $('etiquetas-todas');
  if (!todas.length) {
    const p = document.createElement('p');
    p.className = 'vacio';
    p.textContent = 'Todavía no hay etiquetas. Escribe una abajo.';
    caja.replaceChildren(p);
    return;
  }
  caja.replaceChildren(...todas.map(e => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'chip';
    b.textContent = e;
    b.prepend(puntoEstante(e));
    const puesta = propias.some(x => x.toLowerCase() === e.toLowerCase());
    b.setAttribute('aria-pressed', String(puesta));
    b.addEventListener('click', () => cambiarEtiqueta(e, !puesta));
    return b;
  }));
}

async function cambiarEtiqueta(e, poner) {
  const id = etiquetando;
  if (!id) return;
  try {
    // Se relee la ficha: lo guardado manda (por donde va, cuando se oyo).
    const f = await BD.obtener('lecturas', id);
    if (!f) return;
    const antes = etiquetasDe(f);
    f.etiquetas = poner ? unirEtiquetas(antes, [e]) : antes.filter(x => x.toLowerCase() !== e.toLowerCase());
    await BD.ficha(f);
    await pintarBiblioteca();
    if (etiquetando === id) pintarHojaEtiquetas(f);
  } catch (err) {
    aviso('No pude guardar la etiqueta: ' + (err && err.message || err));
  }
}

$('f-etiqueta').addEventListener('submit', ev => {
  ev.preventDefault();
  const e = limpiarEtiqueta($('i-etiqueta').value);
  $('i-etiqueta').value = '';
  if (e) cambiarEtiqueta(e, true);
});

function tarjeta(f) {
  const el = document.createElement('article');
  el.className = 'tarjeta';
  el.dataset.id = f.id;

  const abrirB = document.createElement('button');
  abrirB.type = 'button';
  abrirB.className = 'abrir';
  abrirB.setAttribute('aria-label', 'Abrir ' + f.titulo);
  abrirB.addEventListener('click', () => abrirLectura(f.id));

  const mini = document.createElement('div');
  mini.className = 'mini';
  const img = document.createElement('img');
  img.alt = '';
  mini.append(img);
  BD.obtener('archivos', f.id + '/mini').then(blob => {
    if (!blob) return;
    const u = URL.createObjectURL(blob);
    urlsMiniaturas.push(u);
    img.src = u;
  }).catch(() => {});

  const col = document.createElement('div');
  col.className = 'col';
  const h = document.createElement('h3');
  h.textContent = f.titulo;
  const meta = document.createElement('p');
  meta.className = 'meta';
  meta.textContent = [duracionCorta(f.duracion), nombreVoz(f.voz), cuando(f.fecha)].filter(Boolean).join(' · ');
  if (f.prueba) {
    const b = document.createElement('span');
    b.className = 'insignia';
    b.textContent = 'Prueba';
    meta.prepend(b);
  }
  BD.obtener('notas', f.id).then(reg => {
    const n = reg && Array.isArray(reg.notas) ? reg.notas.filter(x => !x.borrada).length : 0;
    if (n && meta.isConnected) meta.append(` · ${n === 1 ? '1 nota' : n + ' notas'}`);
  }).catch(() => {});
  const va = document.createElement('p');
  va.className = 'va';
  const pos = f.posicion || 0;
  if (f.terminada) va.textContent = 'Terminada';
  else if (pos > 3) {
    va.textContent = `Vas en ${reloj(pos)} de ${reloj(f.duracion)}`;
    const barra = document.createElement('span');
    barra.className = 'progreso';
    const lleno = document.createElement('i');
    lleno.style.width = clamp(pos / (f.duracion || 1) * 100, 2, 100) + '%';
    barra.append(lleno);
    va.prepend(barra);
  } else va.textContent = 'Sin empezar';
  col.append(h, meta, va);
  const etiquetas = ordenar(etiquetasDe(f));
  if (etiquetas.length) {
    const fila = document.createElement('p');
    fila.className = 'etiquetas-tarjeta';
    for (const e of etiquetas) {
      const s = document.createElement('span');
      s.className = 'etiqueta';
      const nombre = document.createElement('span');
      nombre.textContent = e;
      s.append(puntoEstante(e), nombre);
      fila.append(s);
    }
    col.append(fila);
  }
  abrirB.append(mini, col);

  const etiquetarB = document.createElement('button');
  etiquetarB.type = 'button';
  etiquetarB.className = 'etiquetar';
  etiquetarB.setAttribute('aria-label', 'Etiquetas de ' + f.titulo);
  etiquetarB.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3.5 12.2V4.5a1 1 0 0 1 1-1h7.7l8.3 8.3a1.4 1.4 0 0 1 0 2l-6.2 6.2a1.4 1.4 0 0 1-2 0z"/><circle cx="8.2" cy="8.2" r="1.5"/></svg>';
  etiquetarB.addEventListener('click', () => abrirEtiquetas(f));

  const quitarB = document.createElement('button');
  quitarB.type = 'button';
  quitarB.className = 'quitar';
  quitarB.setAttribute('aria-label', 'Quitar ' + f.titulo + ' de este celular');
  quitarB.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 7h14M10 7V4.6h4V7M7 7l.8 12.2a1 1 0 0 0 1 .9h6.4a1 1 0 0 0 1-.9L17 7M10.3 10.5v6M13.7 10.5v6"/></svg>';
  quitarB.addEventListener('click', () => confirmarQuitar(f));
  el.append(abrirB, etiquetarB, quitarB);
  return el;
}

async function pintarEspacio(lecturas) {
  const p = $('espacio');
  if (!lecturas.length) { p.textContent = ''; return; }
  const total = lecturas.reduce((s, f) => s + (f.bytes || 0), 0);
  p.textContent = `${lecturas.length === 1 ? '1 lectura' : lecturas.length + ' lecturas'} · ocupan ${megas(total)} en este celular.`;
}

let porQuitar = null;
function confirmarQuitar(f) {
  porQuitar = f;
  $('confirmar-titulo').textContent = f.titulo;
  abrirHoja('h-confirmar');
}
$('b-quitar').addEventListener('click', async () => {
  const f = porQuitar;
  porQuitar = null;
  cerrarHojas();
  if (!f) return;
  try {
    await BD.quitar(f.id);
    aviso('Quitada de este celular.');
  } catch (e) {
    aviso('No pude quitarla: ' + (e && e.message || e));
  }
  pintarBiblioteca();
});

// ----------------------------------------------------------------------
//  Agregar una lectura: el paquete que guardo el computador
// ----------------------------------------------------------------------
$('elegir').addEventListener('change', e => {
  const archivo = e.target.files && e.target.files[0];
  e.target.value = '';
  if (archivo) agregar(archivo);
});

function pedirQueSeQuede() {
  // Que el sistema no borre las lecturas para hacer espacio sin preguntar.
  try {
    if (navigator.storage && navigator.storage.persist) navigator.storage.persist().catch(() => {});
  } catch (e) { /* no importa */ }
}

let importando = false;
let actualizacionPendiente = false;

function mostrarAvisoActualizacion() {
  const b = $('aviso-actualizacion');
  if (b) b.hidden = false;
}

function tipoImagen(nombre, tipo) {
  if (tipo) return tipo;
  if (/\.webp$/i.test(nombre || '')) return 'image/webp';
  if (/\.png$/i.test(nombre || '')) return 'image/png';
  return 'image/jpeg';
}

function leerRespaldoPendiente() {
  const r = Pref.leer('respaldoPendiente', {});
  return r && typeof r === 'object' ? r : {};
}

function guardarRespaldoPendiente(mapa) {
  Pref.poner('respaldoPendiente', mapa || {});
}

async function exportarRespaldo() {
  try {
    const lecturas = await BD.todas();
    if (!lecturas.length) {
      aviso('Todavía no hay lecturas guardadas para respaldar.');
      return;
    }
    const items = [];
    for (const f of lecturas) {
      const ns = await BD.notas(f.id).catch(() => []);
      items.push({
        id: f.id,
        titulo: f.titulo || '',
        posicion: f.posicion || 0,
        terminada: !!f.terminada,
        escuchada: f.escuchada || 0,
        etiquetas: etiquetasDe(f),
        notas: ns.map(({perdida, ...resto}) => resto),
      });
    }
    const datos = {
      formato: 'audiolector-respaldo',
      version: 1,
      hecho: new Date().toISOString(),
      lecturas: items,
    };
    const fecha = new Date().toISOString().slice(0, 10);
    const nombre = `Audiolector respaldo ${fecha}.json`;
    const blob = new Blob([JSON.stringify(datos, null, 2)], {type: 'application/json'});
    let file = null;
    try { file = new File([blob], nombre, {type: 'application/json'}); } catch (e) { file = null; }
    let puede = false;
    try { puede = !!(file && navigator.canShare && navigator.canShare({files: [file]})); } catch (e) { puede = false; }
    if (puede) {
      await navigator.share({files: [file], title: 'Respaldo de Audiolector'});
    } else {
      const url = URL.createObjectURL(blob), a = document.createElement('a');
      a.href = url;
      a.download = nombre;
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    }
    aviso(`Respaldo guardado (${items.length} ${items.length === 1 ? 'lectura' : 'lecturas'}).`);
  } catch (e) {
    if (e && e.name === 'AbortError') return;
    aviso('No pude crear el respaldo: ' + (e && e.message || e), 5000);
  }
}

async function restaurarRespaldo(d) {
  if (!d || d.formato !== 'audiolector-respaldo' || !Array.isArray(d.lecturas)) {
    aviso('Ese archivo no es un respaldo de Audiolector.');
    return;
  }
  const pendientes = leerRespaldoPendiente();
  let actualizadas = 0, guardadasPend = 0;
  for (const item of d.lecturas) {
    if (!item || typeof item.id !== 'string') continue;
    const f = await BD.obtener('lecturas', item.id).catch(() => null);
    if (f) {
      if ((item.posicion || 0) > (f.posicion || 0) || !f.posicion) f.posicion = item.posicion || 0;
      if (item.terminada) f.terminada = true;
      if ((item.escuchada || 0) > (f.escuchada || 0)) f.escuchada = item.escuchada;
      f.etiquetas = unirEtiquetas(f.etiquetas, item.etiquetas);
      await BD.ficha(f);
      if (Array.isArray(item.notas) && item.notas.length) {
        const prev = await BD.notas(item.id).catch(() => []);
        const reg = await BD.obtener('notas', item.id).catch(() => null);
        const unidas = unirNotas(prev, item.notas);
        await BD.ponerNotas(item.id, unidas, {enviadas: reg ? reg.enviadas || 0 : 0});
        if (L && L.id === item.id) { L.notas = unidas; pintarNotas(); }
      }
      delete pendientes[item.id];
      actualizadas++;
    } else {
      pendientes[item.id] = {
        posicion: item.posicion || 0,
        terminada: !!item.terminada,
        escuchada: item.escuchada || 0,
        etiquetas: Array.isArray(item.etiquetas) ? item.etiquetas : [],
        notas: Array.isArray(item.notas) ? item.notas : [],
      };
      guardadasPend++;
    }
  }
  guardarRespaldoPendiente(pendientes);
  await pintarBiblioteca();
  const partes = [];
  if (actualizadas) partes.push(`${actualizadas} al día`);
  if (guardadasPend) partes.push(`${guardadasPend} pendientes al agregarlas`);
  aviso(partes.length ? `Respaldo restaurado: ${partes.join(', ')}.` : 'El respaldo no traía lecturas.', 5000);
}

async function agregar(archivo) {
  // Un .json chiquito puede ser notas del PC o un respaldo de progreso.
  if (archivo.size < 5 * 1048576) {
    let crudo = null;
    try {
      const punta = await archivo.slice(0, 64).text();
      if (punta.replace(/^\uFEFF/, '').trimStart().startsWith('{')) crudo = await archivo.text();
    } catch (e) { /* se sigue como zip */ }
    if (crudo != null) {
      let d = null;
      try { d = JSON.parse(crudo.replace(/^\uFEFF/, '')); } catch (e) { d = null; }
      if (d && d.formato === 'audiolector-notas') { await juntarNotasDeArchivo(d); return; }
      if (d && d.formato === 'audiolector-respaldo') { await restaurarRespaldo(d); return; }
    }
  }
  let zip, m;
  try {
    zip = await Zip.abrir(archivo);
    const pj = await zip.pedazo('paquete.json');
    if (!pj) throw new Error('no-paquete');
    m = JSON.parse(await pj.text());
  } catch (err) {
    aviso(err && err.message === 'zip-comprimido'
      ? 'Ese paquete está comprimido de otra forma. Vuelve a guardarlo desde Audiolector en el computador.'
      : 'Ese archivo no es una lectura de Audiolector. Elige el .zip que guardó el computador.', 5200);
    return;
  }
  if (!m || m.formato !== 'audiolector-paquete' || !m.id || !Array.isArray(m.frases) || !m.audio) {
    aviso('Ese archivo no es una lectura de Audiolector.');
    return;
  }
  if ((m.version || 1) > 1) {
    aviso('Esta lectura es de una versión más nueva de Audiolector. Abre la app con internet para que se actualice.', 6000);
    return;
  }
  const estadoEl = $('cargando-estado');
  const ponerEstado = t => { if (estadoEl) estadoEl.textContent = t; };
  $('cargando-titulo').textContent = m.titulo || '';
  $('cargando-barra').style.width = '0%';
  ponerEstado('Preparando la lectura…');
  importando = true;
  abrirHoja('h-cargando');
  const previa = await BD.obtener('lecturas', m.id).catch(() => null);
  try {
    const piezasPag = [];
    for (const [n, p] of Object.entries(m.paginas || {})) {
      piezasPag.push(['pag/' + n, p.archivo, tipoImagen(p.archivo, p.tipo)]);
    }
    if (m.miniatura) piezasPag.push(['mini', m.miniatura, tipoImagen(m.miniatura)]);
    for (const [n, nombre] of Object.entries(m.miniaturas || {})) {
      piezasPag.push(['mpag/' + n, nombre, tipoImagen(nombre)]);
    }
    const tamAudio = (zip.entradas.get(m.audio.archivo) || {}).tamano || 0;
    const total = tamAudio + piezasPag.reduce((s, [, nombre]) => s + ((zip.entradas.get(nombre) || {}).tamano || 0), 0) || 1;
    let llevo = 0;
    const escritas = new Set();

    // Paso 1: guardar el audio primero y liberar su memoria inmediatamente.
    ponerEstado('Guardando audio…');
    const audioRes = await zip.pedazoPropio(m.audio.archivo, m.audio.tipo || 'audio/mpeg');
    if (!audioRes) throw new Error('Al paquete le falta el audio.');
    await BD.guardarLoteArchivos(m.id, [['audio', audioRes.blob]]);
    escritas.add(m.id + '/audio');
    llevo += audioRes.bytes;
    $('cargando-barra').style.width = Math.min(95, Math.round(llevo / total * 95)) + '%';

    // Paso 2: leer y guardar páginas/miniaturas en lotes paralelos para mantener baja la RAM.
    const PARALELO = 8;
    const LOTE_MAX_ITEMS = 24;
    const LOTE_MAX_BYTES = 4 * 1024 * 1024;
    const totalPags = Object.keys(m.paginas || {}).length;
    let pagsListas = 0;
    let lote = [], bytesLote = 0;

    const vaciarLote = async () => {
      if (!lote.length) return;
      const aGuardar = lote;
      lote = [];
      bytesLote = 0;
      await BD.guardarLoteArchivos(m.id, aGuardar);
      for (const [clave] of aGuardar) escritas.add(m.id + '/' + clave);
    };

    for (let i = 0; i < piezasPag.length; i += PARALELO) {
      const grupo = piezasPag.slice(i, i + PARALELO);
      const leidos = await Promise.all(grupo.map(async ([clave, nombre, tipo]) => {
        const res = await zip.pedazoPropio(nombre, tipo);
        return res ? {clave, blob: res.blob, bytes: res.bytes} : null;
      }));
      for (const item of leidos) {
        if (!item) continue;
        lote.push([item.clave, item.blob]);
        bytesLote += item.bytes;
        llevo += item.bytes;
        if (item.clave.startsWith('pag/')) pagsListas++;
        if (lote.length >= LOTE_MAX_ITEMS || bytesLote >= LOTE_MAX_BYTES) {
          await vaciarLote();
        }
      }
      if (totalPags) ponerEstado(`Guardando páginas (${Math.min(pagsListas, totalPags)} de ${totalPags})…`);
      $('cargando-barra').style.width = Math.min(96, Math.round(llevo / total * 96)) + '%';
    }
    await vaciarLote();

    // Paso 3: confirmar ficha, contenido, notas y limpiar archivos sobrantes si la lectura ya existia.
    ponerEstado('Finalizando…');
    const pendientes = leerRespaldoPendiente();
    const resp = pendientes[m.id] || null;
    const misma = !!previa && previa.fecha === m.fecha;     // la misma lectura, no una rehecha
    const f = {
      id: m.id, titulo: m.titulo || 'Lectura', voz: m.voz || '', idioma: m.idioma || '',
      duracion: +m.duracion || 0, tramo: m.tramo || '', prueba: !!m.prueba, fecha: m.fecha || '',
      // Las del paquete se suman a las que ya se le habian puesto en el celular (y al respaldo si habia).
      etiquetas: unirEtiquetas(unirEtiquetas(previa ? previa.etiquetas : [], m.etiquetas), resp ? resp.etiquetas : []),
      saltos: m.saltos || {}, bytes: llevo, agregada: Date.now(),
      escuchada: Math.max(misma ? previa.escuchada || 0 : 0, resp ? resp.escuchada || 0 : 0),
      posicion: misma ? (previa.posicion || 0) : (resp ? (resp.posicion || 0) : 0),
      terminada: misma ? !!previa.terminada : !!(resp && resp.terminada),
      paginas: Object.keys(m.paginas || {}).length,
    };
    await BD.guardarMeta(f, {
      id: m.id, bloques: m.bloques || [], frases: m.frases, paginas: m.paginas || {},
      indice: Array.isArray(m.indice) ? m.indice : null,
    });
    if (previa) {
      const viejas = await BD.clavesArchivos(m.id).catch(() => []);
      const sobrantes = viejas.filter(k => !escritas.has(k));
      if (sobrantes.length) await BD.borrarClavesArchivos(sobrantes).catch(() => {});
    }
    // Las notas que venian en el paquete (y en un respaldo pendiente) se juntan con las del telefono.
    try {
      const delTelefono = await BD.notas(m.id);
      const reg = await BD.obtener('notas', m.id);
      const enviadas = reg ? reg.enviadas || 0 : 0;
      let notasJuntas = unirNotas(delTelefono, Array.isArray(m.notas) ? m.notas : []);
      if (resp && Array.isArray(resp.notas) && resp.notas.length) notasJuntas = unirNotas(notasJuntas, resp.notas);
      await BD.ponerNotas(m.id, notasJuntas, {enviadas});
    } catch (e) { /* sin notas */ }
    if (resp) {
      delete pendientes[m.id];
      guardarRespaldoPendiente(pendientes);
    }
    $('cargando-barra').style.width = '100%';
    pedirQueSeQuede();
    cerrarHojas();
    await pintarBiblioteca();
    aviso(previa ? 'Lectura actualizada.' : resp ? 'Lista para oír, con tu avance restaurado.' : 'Lista para oír, también sin internet.');
  } catch (err) {
    if (!previa) await BD.borrarArchivos(m.id).catch(() => {});
    cerrarHojas();
    const lleno = err && (err.name === 'QuotaExceededError' || /quota/i.test(err.message || ''));
    aviso(lleno ? 'No hay espacio en el celular para esta lectura. Quita alguna que ya no uses.'
                : 'No pude guardar la lectura: ' + (err && err.message || err), 6000);
  } finally {
    importando = false;
    if (actualizacionPendiente) mostrarAvisoActualizacion();
  }
}

// ----------------------------------------------------------------------
//  El lector
// ----------------------------------------------------------------------
const audio = $('audio'), hoja = $('hoja'), vistaHoja = $('vista-hoja'), marco = $('marco'),
      texto = $('texto'), cajaTexto = $('texto-caja'), barra = $('barra');
const cajaEl = document.createElement('div');
cajaEl.id = 'caja';
cajaEl.className = 'caja';
const MAX_URLS_PAGINA = 24;
const forzarServicio = new URLSearchParams(location.search).get('audio') === 'servicio';
let L = null;                       // la lectura abierta
let velocidad = Pref.leer('velocidad', 1);
let modoPagina = Pref.leer('modoPagina', 'columna');
const VISTAS = ['ambos', 'hoja', 'texto'];
const ETIQUETAS_VISTA = {ambos: 'PDF y texto', hoja: 'Solo PDF', texto: 'Solo texto'};
let vistaLector = (() => {
  const guardada = Pref.leer('vistaLector', null);
  if (VISTAS.includes(guardada)) return guardada;
  return Pref.leer('verHoja', true) ? 'ambos' : 'texto';
})();
let letra = clamp(Pref.leer('letra', 3), 0, LETRAS.length - 1);
const renglones = [];

function duracion() {
  return (L && (isFinite(audio.duration) && audio.duration > 0 && L.armado ? audio.duration : L.ficha.duracion)) || 0;
}

function ahora() {
  if (!L) return 0;
  if (!L.armado) return L.pos;
  if (L.saltoPendiente != null) return L.saltoPendiente;
  return audio.currentTime || 0;
}

// Que la lectura no se detenga con el telefono en silencio o la pantalla
// bloqueada (Safari 16.4 en adelante).
function sesionDeAudio() {
  try {
    if (navigator.audioSession && navigator.audioSession.type !== 'playback') navigator.audioSession.type = 'playback';
  } catch (e) { /* no lo tiene */ }
}

async function abrirLectura(id) {
  let f, c, regNotas = null;
  try {
    [f, c, regNotas] = await Promise.all([BD.obtener('lecturas', id), BD.obtener('contenidos', id),
                                          BD.obtener('notas', id).catch(() => null)]);
  } catch (e) { f = null; }
  if (!f || !c) {
    aviso('No encontré esa lectura en este celular.');
    pintarBiblioteca();
    return;
  }
  cerrarLectura();
  L = {
    id, ficha: f, F: c.frases, bloques: c.bloques, paginas: c.paginas || {}, columnas: anchosDeColumna(c.frases),
    spans: [], actual: -1, pagina: 0, urls: new Map(), urlAudio: null, blobAudio: null, armado: false,
    pos: 0, saltoPendiente: null, libreTexto: 0, libreHoja: 0, guardadoEn: 0, intentos: 0, pw: 0,
    porServicio: forzarServicio, segundo: -1, arrastrando: false,
    indice: c.indice || indiceDeBloques(c.bloques || [], c.frases), urlsMini: new Map(), seccion: -1,
    spansK: [], nDeK: [], notas: regNotas && Array.isArray(regNotas.notas) ? regNotas.notas : [],
    enviadas: regNotas ? regNotas.enviadas || 0 : 0, zoomExtra: 1, pellizcoEn: 0,
    pags: new Map(), pagNums: [], pagCaja: 0, vigiaPags: null, enScrollHoja: 0,
  };
  const dur = f.duracion || 0;
  L.pos = (f.terminada || (f.posicion || 0) > dur - 3) ? 0 : (f.posicion || 0);
  $('l-titulo').textContent = f.titulo;
  $('l-detalle').textContent = [nombreVoz(f.voz), duracionCorta(dur), f.tramo].filter(Boolean).join(' · ');
  barra.max = Math.max(1, Math.ceil(dur));
  texto.lang = f.idioma || 'es';          // para partir bien las palabras y para VoiceOver
  construirPaginas();
  pintarTexto();
  aplicarLetra();
  $('aviso-audio').hidden = true;
  // Una lectura sin paginas (no se encontro el PDF) se ve solo con el texto.
  document.body.classList.toggle('sin-paginas', !L.pagNums.length);
  document.body.classList.add('en-lector');
  if (!history.state || !history.state.lector) history.pushState({lector: id}, '');
  aplicarHoja();
  // Antes de la primera frase, la que va a sonar.
  marcar(Math.max(0, cualSuena(L.pos * 1000)), true);
  pintarTiempo(L.pos, true);
  ui();
  metadatos();
  try {
    const blob = await BD.obtener('archivos', id + '/audio');
    if (!L || L.id !== id) return;
    if (!blob) throw new Error('sin audio');
    L.blobAudio = blob.type ? blob : new Blob([blob], {type: 'audio/mpeg'});
    L.urlAudio = URL.createObjectURL(L.blobAudio);
  } catch (e) {
    avisoAudio('Falta el audio de esta lectura. Quítala y vuelve a agregarla desde Google Drive.');
  }
  f.escuchada = Date.now();
  BD.ficha(f).catch(() => {});
}

function cerrarLectura() {
  if (!L) return;
  if (!$('h-nota').hidden) cerrarEditorNota();
  guardarNotasAhora();
  limpiarSelPdf();
  $('barrita').hidden = true;
  clearTimeout(tSeleccion);
  seleccion = null;
  guardarPosicion();
  audio.pause();
  Despierta.soltar();
  Sueno.limpiar(false);
  clearTimeout(L.vigia);
  audio.removeAttribute('src');
  try { audio.load(); } catch (e) { /* nada */ }
  if (L.urlAudio) URL.revokeObjectURL(L.urlAudio);
  if (L.vigiaPags) L.vigiaPags.disconnect();
  if (L.enScrollHoja) cancelAnimationFrame(L.enScrollHoja);
  for (const u of L.urls.values()) if (u) URL.revokeObjectURL(u);
  for (const u of L.urlsMini.values()) if (u) URL.revokeObjectURL(u);
  if (vigiaMinis) vigiaMinis.disconnect();
  marco.replaceChildren();
  renglones.length = 0;
  L = null;
  if ('mediaSession' in navigator) {
    try { navigator.mediaSession.metadata = null; navigator.mediaSession.playbackState = 'none'; } catch (e) { /* nada */ }
  }
}

function volverABiblioteca() {
  cerrarHojas(true);
  cerrarLectura();
  document.body.classList.remove('en-lector');
  pintarBiblioteca();
}

$('b-volver').addEventListener('click', () => {
  if (history.state && history.state.lector) history.back();
  else volverABiblioteca();
});
addEventListener('popstate', () => {
  if (document.body.classList.contains('en-lector') && !(history.state && history.state.lector)) volverABiblioteca();
});

// ---------------------------- El texto ----------------------------
function pintarTexto() {
  const frag = document.createDocumentFragment();
  L.spans = [];
  L.spansK = [];
  L.nDeK = [];
  let k = 0;
  for (const b of L.bloques) {
    if (b.tipo === 'omitido') {
      const d = document.createElement('details');
      d.className = 'omitido';
      const s = document.createElement('summary');
      const cuentas = new Map();
      for (const it of b.items) cuentas.set(it.clase, (cuentas.get(it.clase) || 0) + 1);
      s.textContent = 'Se saltó: ' + [...cuentas].sort((a, z) => z[1] - a[1]).map(([k, n]) => plural(n, k)).join(', ');
      const ul = document.createElement('ul');
      for (const it of b.items) {
        const li = document.createElement('li');
        const fuerte = document.createElement('b');
        fuerte.textContent = it.clase;
        li.append(fuerte, `, p. ${it.pagina}: ${it.texto || '(sin texto)'}`);
        ul.append(li);
      }
      d.append(s, ul);
      frag.append(d);
      continue;
    }
    const el = document.createElement(b.tipo === 'titulo' ? 'h2' : 'p');
    b.frases.forEach((f, i) => {
      if (i) el.append(' ');
      const s = document.createElement('span');
      s.className = f.n == null ? 'f muda' : 'f';
      s.dataset.k = k;
      L.spansK[k] = s;
      L.nDeK[k] = f.n == null ? null : f.n;
      k++;
      if (f.n != null) {
        s.dataset.n = f.n;
        L.spans[f.n] = s;
      }
      let pos = 0;
      for (const [a, z] of f.citas || []) {
        if (a > pos) s.append(f.texto.slice(pos, a));
        const del = document.createElement('del');
        del.textContent = f.texto.slice(a, z);
        s.append(del);
        pos = z;
      }
      s.append(f.texto.slice(pos));
      el.append(s);
    });
    frag.append(el);
  }
  texto.replaceChildren(frag);
  cajaTexto.scrollTop = 0;
  pintarNotas();
}

texto.addEventListener('click', e => {
  if (!L) return;
  const m = e.target.closest('mark.nota');
  if (m && m.dataset.nota) {
    abrirEditorNota(m.dataset.nota, false);
    return;
  }
  if (seleccionActiva() || !$('barrita').hidden) return;
  const s = e.target.closest('.f[data-n]');
  if (!s) return;
  irAFrase(+s.dataset.n);
  reproducir();
});

// ----------------------------------------------------------------------
//  Notas: resaltar, subrayar y anotar
//
//  Cada nota marca un pedazo del texto, desde la frase k0 (letra o0) hasta
//  la k1 (letra o1). k cuenta todas las frases, tambien las mudas. Se
//  guardan en IndexedDB y viajan al computador como un .json.
// ----------------------------------------------------------------------
let seleccion = null, selPdf = null, editando = null, tSeleccion = 0, tEscribirNota = 0;

const vivas = () => (L && Array.isArray(L.notas) ? L.notas.filter(x => !x.borrada) : []);
const nuevoId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);

// Union por id: gana la de editada mayor; si empatan, la de a.
function unirNotas(a, b) {
  const porId = new Map();
  for (const x of a || []) if (x && x.id) porId.set(x.id, x);
  for (const x of b || []) {
    if (!x || !x.id) continue;
    const previa = porId.get(x.id);
    if (!previa || (x.editada || 0) > (previa.editada || 0)) porId.set(x.id, x);
  }
  return [...porId.values()].sort((x, y) => (x.k0 || 0) - (y.k0 || 0) || (x.o0 || 0) - (y.o0 || 0));
}

function nCercano(k) {
  if (!L || !L.nDeK.length) return -1;
  k = clamp(Math.trunc(+k) || 0, 0, L.nDeK.length - 1);
  for (let j = k; j < L.nDeK.length; j++) if (L.nDeK[j] != null) return L.nDeK[j];
  for (let j = k; j >= 0; j--) if (L.nDeK[j] != null) return L.nDeK[j];
  return -1;
}

// La letra off de la frase k, como (nodo de texto, posicion).
function punto(k, off) {
  const s = L.spansK[k];
  if (!s) return null;
  const w = document.createTreeWalker(s, NodeFilter.SHOW_TEXT);
  let llevo = 0, ultimo = null;
  while (w.nextNode()) {
    const t = w.currentNode;
    if (off < llevo + t.length) return {node: t, offset: off - llevo};
    llevo += t.length;
    ultimo = t;
  }
  return ultimo ? {node: ultimo, offset: ultimo.length} : null;
}

function offsetEn(s, nodo, pos) {
  const r = document.createRange();
  r.selectNodeContents(s);
  r.setEnd(nodo, pos);
  return r.toString().length;
}

// Lo seleccionado, como frases y letras. null si no toca el texto.
function anclasDe(r) {
  let a = null, b = null;
  for (let k = 0; k < L.spansK.length; k++) {
    const s = L.spansK[k];
    if (!s || !r.intersectsNode(s)) continue;
    if (a === null) a = k;
    b = k;
  }
  if (a === null) return null;
  let o0 = L.spansK[a].contains(r.startContainer) ? offsetEn(L.spansK[a], r.startContainer, r.startOffset) : 0;
  let o1 = L.spansK[b].contains(r.endContainer) ? offsetEn(L.spansK[b], r.endContainer, r.endOffset) : L.spansK[b].textContent.length;
  if (b > a && o1 === 0) { b--; o1 = L.spansK[b].textContent.length; }
  if (b > a && o0 >= L.spansK[a].textContent.length) { a++; o0 = 0; }
  if (a > b) return null;
  const ta = L.spansK[a].textContent, tb = L.spansK[b].textContent;
  while (o0 < ta.length && /\s/.test(ta[o0])) o0++;
  while (o1 > 0 && /\s/.test(tb[o1 - 1])) o1--;
  if (a === b && o1 <= o0) return null;
  return {k0: a, o0, k1: b, o1};
}

function citaDe(x) {
  if (x.k0 === x.k1) return L.spansK[x.k0].textContent.slice(x.o0, x.o1);
  const partes = [L.spansK[x.k0].textContent.slice(x.o0)];
  for (let k = x.k0 + 1; k < x.k1; k++) if (L.spansK[k]) partes.push(L.spansK[k].textContent);
  partes.push(L.spansK[x.k1].textContent.slice(0, x.o1));
  return partes.join(' ').replace(/\s+/g, ' ').trim();
}

// Si el texto cambio (la lectura se rehizo), se busca la cita.
function buscarCita(cita) {
  const inicios = [];
  let todo = '';
  L.spansK.forEach((s, k) => {
    if (!s) return;
    inicios.push([k, todo.length]);
    todo += s.textContent.replace(/\s+/g, ' ') + ' ';
  });
  const i = todo.indexOf(cita);
  if (i < 0) return null;
  const donde = pos => {
    let j = 0;
    while (j + 1 < inicios.length && inicios[j + 1][1] <= pos) j++;
    return [inicios[j][0], pos - inicios[j][1]];
  };
  const [k0, o0] = donde(i), [k1, o1] = donde(i + cita.length);
  return {k0, o0, k1, o1};
}

function clasesDe(x) {
  return 'nota ' + (x.estilo === 'subrayado' ? 'sub' : 'c-' + x.color) + ((x.nota || '').trim() ? ' con-nota' : '');
}

function ponerClases(x) {
  const ms = texto.querySelectorAll('mark[data-nota="' + x.id + '"]');
  ms.forEach((m, i) => { m.className = clasesDe(x) + (i === ms.length - 1 ? ' fin' : ''); });
}

function envolver(x) {
  const a = punto(x.k0, x.o0), b = punto(x.k1, x.o1);
  if (!a || !b) return false;
  const r = document.createRange();
  try { r.setStart(a.node, a.offset); r.setEnd(b.node, b.offset); } catch (e) { return false; }
  const raiz = r.commonAncestorContainer.nodeType === 1 ? r.commonAncestorContainer : r.commonAncestorContainer.parentNode;
  const w = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT), nodos = [];
  while (w.nextNode()) {
    const t = w.currentNode;
    if (r.intersectsNode(t) && t.parentNode.closest('.f[data-k]')) nodos.push(t);
  }
  for (const t of nodos) {
    const ini = t === a.node ? a.offset : 0, fin = t === b.node ? b.offset : t.length;
    if (fin <= ini) continue;
    let pieza = t;
    if (fin < pieza.length) pieza.splitText(fin);
    if (ini > 0) pieza = pieza.splitText(ini);
    const m = document.createElement('mark');
    m.dataset.nota = x.id;
    pieza.parentNode.insertBefore(m, pieza);
    m.appendChild(pieza);
  }
  ponerClases(x);
  return true;
}

function desenvolver(id) {
  texto.querySelectorAll('mark[data-nota="' + id + '"]').forEach(m => {
    const padre = m.parentNode;
    while (m.firstChild) padre.insertBefore(m.firstChild, m);
    padre.removeChild(m);
    padre.normalize();
  });
}

function desenvolverTodas() {
  for (const m of [...texto.querySelectorAll('mark[data-nota]')]) {
    const padre = m.parentNode;
    while (m.firstChild) padre.insertBefore(m.firstChild, m);
    padre.removeChild(m);
  }
  for (const s of L.spansK) if (s) s.normalize();
}

function ubicarNota(x) {
  if (x.color === 'rosa') x.color = 'rojo';           // 'rosa' viejo ahora es rojo
  if (!x.color) x.color = 'amarillo';
  if (x.estilo !== 'subrayado') x.estilo = 'resaltado';
  const limpio = t => (t || '').replace(/\s+/g, ' ').trim();
  const cita = limpio(x.cita);
  x.perdida = false;
  if (!cita) { x.perdida = true; return; }
  x.cita = cita;
  x.k0 = Math.trunc(+x.k0) || 0;
  x.k1 = Math.trunc(+x.k1) || 0;
  x.o0 = Math.max(0, Math.trunc(+x.o0) || 0);
  x.o1 = Math.max(0, Math.trunc(+x.o1) || 0);
  if (!(x.k1 >= x.k0 && L.spansK[x.k0] && L.spansK[x.k1] && limpio(citaDe(x)) === cita)) {
    const otra = buscarCita(cita);
    if (!otra) { x.perdida = true; return; }
    Object.assign(x, otra);
  }
  if (!envolver(x)) x.perdida = true;
}

function pintarNotas() {
  if (!L) return;
  desenvolverTodas();
  for (const x of vivas()) ubicarNota(x);
  pintarListaNotas();
  pintarMarcasPagina();
}

function pintarCuentaNotas() {
  const n = vivas().length, b = $('n-notas');
  b.textContent = n ? String(n) : '';
  b.hidden = !n;
}

// En las paginas del PDF, los renglones de las frases marcadas.
function pintarMarcasPagina() {
  marco.querySelectorAll('.marca-pag').forEach(d => d.remove());
  if (!L || !L.pags || !L.pags.size) return;
  for (const x of vivas()) {
    if (x.perdida) continue;
    for (let k = Math.max(0, x.k0); k <= Math.min(x.k1, L.nDeK.length - 1); k++) {
      const n = L.nDeK[k];
      if (n == null) continue;
      const f = L.F[n];
      if (!f || !f.lin) continue;
      const p = L.pags.get(f.pag);
      if (!p) continue;
      for (const l of f.lin) {
        const d = document.createElement('div');
        d.className = 'marca-pag ' + (x.estilo === 'subrayado' ? 'c-sub' : 'c-' + x.color);
        d.dataset.nota = x.id;
        ubicar(d, l);
        if (cajaEl.parentNode === p.el) p.el.insertBefore(d, cajaEl);
        else p.el.append(d);
      }
    }
  }
}

// ---- Guardar en el telefono ----
function guardarNotasAhora() {
  if (!L) return;
  clearTimeout(tEscribirNota);
  const limpias = L.notas.map(({perdida, ...resto}) => resto);
  BD.ponerNotas(L.id, limpias, {enviadas: L.enviadas || 0})
    .catch(() => aviso('No pude guardar las notas en este celular.'));
  pintarCuentaNotas();
  pintarEstadoEnvio();
}

function pintarEstadoEnvio() {
  if (!L) return;
  let t = 'Guárdalas en la carpeta de Google Drive donde están los paquetes; '
        + 'Audiolector las junta solo al abrir Mis lecturas en el PC.';
  if (L.notas.some(x => (x.editada || x.creada || 0) > (L.enviadas || 0))) t += ' Hay notas sin enviar al PC.';
  $('notas-envio').textContent = t;
}

// ---- La barrita al seleccionar y el editor ----
function seleccionActiva() {
  const sel = getSelection();
  if (!sel || !sel.rangeCount || sel.isCollapsed) return false;
  return texto.contains(sel.getRangeAt(0).commonAncestorContainer);
}

function kDeN(n) {
  if (!L || n < 0 || !L.spans[n]) return -1;
  return +L.spans[n].dataset.k;
}

function anclasDeFrases(n0, n1) {
  if (!L) return null;
  const a = Math.min(n0, n1), b = Math.max(n0, n1);
  const k0 = kDeN(a), k1 = kDeN(b);
  if (k0 < 0 || k1 < 0 || !L.spansK[k0] || !L.spansK[k1]) return null;
  const ta = L.spansK[k0].textContent, tb = L.spansK[k1].textContent;
  let o0 = 0, o1 = tb.length;
  while (o0 < ta.length && /\s/.test(ta[o0])) o0++;
  while (o1 > 0 && /\s/.test(tb[o1 - 1])) o1--;
  if (k0 === k1 && o1 <= o0) return null;
  return {k0, o0, k1, o1};
}

function notaEnFrase(n) {
  const k = kDeN(n);
  if (k < 0) return null;
  return vivas().find(x => !x.perdida && x.k0 <= k && k <= x.k1) || null;
}

function pintarSelPdf(n0, n1) {
  marco.querySelectorAll('.sel-pag').forEach(d => d.remove());
  if (!L) return;
  const a = Math.min(n0, n1), b = Math.max(n0, n1);
  for (let i = a; i <= b; i++) {
    const f = L.F[i];
    if (!f) continue;
    const p = L.pags.get(f.pag);
    if (!p) continue;
    for (const l of f.lin && f.lin.length ? f.lin : f.caja ? [f.caja] : []) {
      const d = document.createElement('div');
      d.className = 'sel-pag';
      ubicar(d, l);
      p.el.append(d);
    }
  }
}

function limpiarSelPdf() {
  if (selPdf) {
    selPdf = null;
    marco.querySelectorAll('.sel-pag').forEach(d => d.remove());
  }
  const sb = $('sel-pdf-barra');
  if (sb) sb.hidden = true;
}

function mostrarBarrita() {
  const b = $('barrita'), sb = $('sel-pdf-barra');
  const base = Math.max(8, innerHeight - $('mandos').getBoundingClientRect().top + 8);
  b.hidden = false;
  b.style.bottom = base + 'px';
  if (selPdf && sb) {
    const cant = Math.abs(selPdf.n1 - selPdf.n0) + 1;
    $('sel-pdf-info').textContent = cant === 1 ? '1 frase' : cant + ' frases';
    $('b-sel-ant').disabled = selPdf.n0 <= 0;
    $('b-sel-sig').disabled = !L || selPdf.n1 >= L.F.length - 1;
    sb.hidden = false;
    sb.style.bottom = (base + b.offsetHeight + 8) + 'px';
  } else if (sb) {
    sb.hidden = true;
  }
}

function seleccionarFrasesPdf(n0, n1, ancla) {
  if (!L || !L.F.length) return false;
  const a = clamp(Math.min(n0, n1), 0, L.F.length - 1);
  const b = clamp(Math.max(n0, n1), 0, L.F.length - 1);
  const anc = anclasDeFrases(a, b);
  if (!anc) return false;
  const sel = getSelection();
  if (sel && !sel.isCollapsed) sel.removeAllRanges();
  selPdf = {n0: a, n1: b, ancla: ancla != null ? ancla : a};
  seleccion = anc;
  pintarSelPdf(a, b);
  mostrarBarrita();
  return true;
}

function mirarSeleccion() {
  const b = $('barrita');
  if (!L || document.querySelector('.hojita:not([hidden])')) {
    limpiarSelPdf();
    b.hidden = true;
    return;
  }
  const sel = getSelection();
  const hayTexto = !!(sel && sel.rangeCount && !sel.isCollapsed && texto.contains(sel.getRangeAt(0).commonAncestorContainer));
  if (!hayTexto) {
    if (!selPdf) b.hidden = true;
    return;
  }
  if (document.body.classList.contains('solo-hoja') && !document.body.classList.contains('sin-paginas')) {
    b.hidden = true;
    return;
  }
  limpiarSelPdf();
  const a = anclasDe(sel.getRangeAt(0));
  if (!a) { b.hidden = true; return; }
  seleccion = a;
  mostrarBarrita();
}

document.addEventListener('selectionchange', () => {
  clearTimeout(tSeleccion);
  tSeleccion = setTimeout(mirarSeleccion, 250);
});

function crearNota(props) {
  if (!L || !seleccion) return null;
  const dup = vivas().find(n => !n.perdida && n.k0 === seleccion.k0 && n.o0 === seleccion.o0 &&
                                n.k1 === seleccion.k1 && n.o1 === seleccion.o1);
  let x;
  if (dup) {
    x = dup;
    if (props.estilo === 'subrayado') x.estilo = 'subrayado';
    else if (props.color) { x.estilo = 'resaltado'; x.color = props.color; }
    x.editada = Date.now();
  } else {
    x = Object.assign({id: nuevoId(), k0: seleccion.k0, o0: seleccion.o0, k1: seleccion.k1, o1: seleccion.o1,
                       cita: citaDe(seleccion), color: 'amarillo', estilo: 'resaltado', nota: '',
                       creada: Date.now(), editada: Date.now()}, props);
    L.notas.push(x);
  }
  seleccion = null;
  limpiarSelPdf();
  const sel = getSelection();
  if (sel) sel.removeAllRanges();
  $('barrita').hidden = true;
  vibrar(12);
  pintarNotas();
  guardarNotasAhora();
  return x;
}

$('sel-pdf-barra').addEventListener('mousedown', e => e.preventDefault());
$('b-sel-ant').addEventListener('click', () => {
  if (!selPdf || !L || selPdf.n0 <= 0) return;
  vibrar(6);
  seleccionarFrasesPdf(selPdf.n0 - 1, selPdf.n1, selPdf.ancla);
});
$('b-sel-sig').addEventListener('click', () => {
  if (!selPdf || !L || selPdf.n1 >= L.F.length - 1) return;
  vibrar(6);
  seleccionarFrasesPdf(selPdf.n0, selPdf.n1 + 1, selPdf.ancla);
});
$('b-sel-cerrar').addEventListener('click', () => {
  limpiarSelPdf();
  seleccion = null;
  $('barrita').hidden = true;
});

// Que tocar la barrita no borre lo seleccionado.
$('barrita').addEventListener('mousedown', e => e.preventDefault());
$('barrita').addEventListener('click', e => {
  const b = e.target.closest('button');
  if (!b) return;
  if (b.dataset.color) crearNota({color: b.dataset.color});
  else if (b.dataset.accion === 'subrayar') crearNota({estilo: 'subrayado'});
  else if (b.dataset.accion === 'nota') { const x = crearNota({}); if (x) abrirEditorNota(x.id, true); }
});

function pintarEditor(x) {
  const sub = x.estilo === 'subrayado';
  $('c-nota-sub').checked = sub;
  for (const b of $('colores-nota').querySelectorAll('button[data-color]')) {
    const sel = !sub && b.dataset.color === x.color;
    b.classList.toggle('sel', sel);
    b.setAttribute('aria-pressed', String(sel));
  }
}

function abrirEditorNota(id, escribir) {
  if (!L) return;
  const x = L.notas.find(n => n.id === id && !n.borrada);
  if (!x) return;
  if (document.querySelector('.hojita:not([hidden])')) cerrarHojas(true);
  editando = x;
  $('barrita').hidden = true;
  $('cita-nota').textContent = '«' + x.cita + '»';
  $('texto-nota').value = x.nota || '';
  pintarEditor(x);
  abrirHoja('h-nota');
  // El teclado solo sale si el foco se pide dentro del mismo toque.
  if (escribir) $('texto-nota').focus();
  else setTimeout(() => {
    const b = $('h-nota').querySelector('button');
    if (b) b.focus({preventScroll: true});
  }, 60);
}

// Cierra el editor; lo escrito queda guardado siempre.
function cerrarEditorNota() {
  const x = editando;
  if (!x) return;
  const nuevo = $('texto-nota').value;
  if ((x.nota || '') !== nuevo) {
    x.nota = nuevo;
    x.editada = Date.now();
    ponerClases(x);
  }
  editando = null;
  guardarNotasAhora();
}

$('colores-nota').addEventListener('click', e => {
  const b = e.target.closest('button[data-color]');
  if (!b || !editando) return;
  const x = editando;
  x.color = b.dataset.color;
  x.estilo = 'resaltado';
  x.editada = Date.now();
  pintarEditor(x);
  ponerClases(x);
  pintarMarcasPagina();
  guardarNotasAhora();
});

$('c-nota-sub').addEventListener('change', e => {
  if (!editando) return;
  const x = editando;
  x.estilo = e.target.checked ? 'subrayado' : 'resaltado';
  x.editada = Date.now();
  pintarEditor(x);
  ponerClases(x);
  pintarMarcasPagina();
  guardarNotasAhora();
});

$('texto-nota').addEventListener('input', () => {
  const x = editando;
  if (!x) return;
  x.nota = $('texto-nota').value;
  x.editada = Date.now();
  ponerClases(x);
  clearTimeout(tEscribirNota);
  tEscribirNota = setTimeout(guardarNotasAhora, 600);
});

$('h-nota').addEventListener('click', e => {
  const b = e.target.closest('button[data-accion]');
  if (!b || !editando) return;
  const x = editando, accion = b.dataset.accion;
  if (accion === 'listo') { cerrarHojas(); return; }
  if (accion === 'escuchar') {
    const n = nCercano(x.k0);
    cerrarHojas();
    if (n >= 0) { irAFrase(n); reproducir(); }
    return;
  }
  if (accion === 'borrar') {
    x.borrada = true;
    x.editada = Date.now();
    editando = null;
    cerrarHojas();
    pintarNotas();
    guardarNotasAhora();
  }
});

// ---- La lista de notas y lo que se manda al PC ----
function pintarListaNotas() {
  const lista = $('lista-notas');
  if (!L) { lista.replaceChildren(); pintarCuentaNotas(); return; }
  const v = vivas().slice().sort((a, b) => a.k0 - b.k0 || a.o0 - b.o0);
  const filas = [];
  if (!v.length) {
    const li = document.createElement('li');
    li.className = 'vacio';
    li.textContent = 'Mantén el dedo sobre el texto para seleccionar un pedazo; luego elige un color, Subrayar o Nota.';
    filas.push(li);
  }
  for (const x of v) {
    const li = document.createElement('li'), cita = document.createElement('div'), donde = document.createElement('div');
    li.className = (x.estilo === 'subrayado' ? 'c-sub' : 'c-' + x.color) + (x.perdida ? ' perdida' : '');
    li.dataset.nota = x.id;
    cita.className = 'cita-nota';
    cita.textContent = '«' + x.cita + '»';
    li.append(cita);
    if ((x.nota || '').trim()) {
      const t = document.createElement('div');
      t.className = 'nota-texto';
      t.textContent = x.nota.trim();
      li.append(t);
    }
    const n0 = nCercano(x.k0), k = n0 >= 0 ? seccionDe(n0) : -1;
    donde.className = 'donde';
    donde.textContent = x.perdida ? 'No encontré este pedazo en el texto de ahora.'
      : [n0 >= 0 ? 'p. ' + L.F[n0].pag : '', n0 >= 0 ? reloj(L.F[n0].ini / 1000) : '',
         k >= 0 ? L.indice[k].t : ''].filter(Boolean).join(' · ');
    li.append(donde);
    filas.push(li);
  }
  lista.replaceChildren(...filas);
  pintarCuentaNotas();
  pintarEstadoEnvio();
}

$('lista-notas').addEventListener('click', e => {
  const li = e.target.closest('li[data-nota]');
  if (!li || !L) return;
  const x = L.notas.find(n => n.id === li.dataset.nota);
  if (!x || x.borrada || x.perdida) return;
  const n = nCercano(x.k0);
  cerrarHojas();
  soltarTexto(false);
  soltarHoja(false);
  if (n >= 0) irAFrase(n);
  const ms = texto.querySelectorAll('mark[data-nota="' + x.id + '"]');
  if (ms[0]) ms[0].scrollIntoView({block: 'center', behavior: 'smooth'});
  ms.forEach(m => m.classList.add('destello'));
  setTimeout(() => ms.forEach(m => m.classList.remove('destello')), 1400);
});

function aMarkdown() {
  if (!L) return '';
  const v = vivas().filter(x => !x.perdida).sort((a, b) => a.k0 - b.k0 || a.o0 - b.o0);
  if (!v.length) return '';
  const hoy = new Date().toLocaleDateString('es-CO', {day: 'numeric', month: 'long', year: 'numeric'});
  const r = ['# Notas: ' + L.ficha.titulo, '', 'Notas de Audiolector, ' + hoy + '.', ''];
  let sec = -2;
  for (const x of v) {
    const n0 = nCercano(x.k0), k = n0 >= 0 ? seccionDe(n0) : -1;
    if (k !== sec) { sec = k; if (k >= 0) r.push('## ' + L.indice[k].t, ''); }
    const pag = n0 >= 0 ? L.F[n0].pag : null;
    r.push('> ' + x.cita + (pag ? ' (p. ' + pag + ')' : ''), '');
    if ((x.nota || '').trim()) r.push(x.nota.trim(), '');
  }
  return r.join('\n');
}

function nombreArchivoNotas(titulo) {
  const limpio = String(titulo || 'Lectura').replace(/[/\\:*?"<>|]/g, ' ')
    .replace(/\s+/g, ' ').trim().slice(0, 60).trim();
  const sufijo = enIOS() ? ' (notas del iPhone).json' : ' (notas del celular).json';
  return (limpio || 'Lectura') + sufijo;
}

async function enviarNotasPC() {
  if (!L) return;
  const datos = {formato: 'audiolector-notas', version: 1, id: L.id, titulo: L.ficha.titulo,
                 desde: enIOS() ? 'iphone' : 'celular',
                 hecho: new Date().toISOString(),
                 notas: L.notas.map(({perdida, ...resto}) => resto)};
  const nombre = nombreArchivoNotas(L.ficha.titulo);
  const blob = new Blob([JSON.stringify(datos)], {type: 'application/json'});
  try {
    let file = null;
    try { file = new File([blob], nombre, {type: 'application/json'}); } catch (e) { file = null; }
    let puede = false;
    try { puede = !!(file && navigator.canShare && navigator.canShare({files: [file]})); } catch (e) { puede = false; }
    if (puede) {
      await navigator.share({files: [file], title: 'Notas de Audiolector'});
    } else {
      const url = URL.createObjectURL(blob), a = document.createElement('a');
      a.href = url;
      a.download = nombre;
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    }
    L.enviadas = Date.now();
    guardarNotasAhora();
    pintarListaNotas();
    aviso('Notas listas para el computador.');
  } catch (e) {
    if (e && e.name === 'AbortError') return;
    aviso('No pude enviar las notas: ' + (e && e.message || e), 5000);
  }
}

// Junta las notas de un .json que mando el computador.
async function juntarNotasDeArchivo(d) {
  const id = d && d.id;
  if (!id) { aviso('Ese archivo no trae notas de una lectura.'); return; }
  let ficha = null, previas = [], reg = null;
  try { ficha = await BD.obtener('lecturas', id); } catch (e) { ficha = null; }
  if (!ficha) {
    aviso('Primero agrega la lectura; estas notas son de una que no está en este celular.', 5200);
    return;
  }
  try { previas = await BD.notas(id); } catch (e) { previas = []; }
  try { reg = await BD.obtener('notas', id); } catch (e) { reg = null; }
  const unidas = unirNotas(previas, Array.isArray(d.notas) ? d.notas : []);
  const tenia = new Set(previas.map(x => x.id));
  const nuevas = unidas.filter(x => !x.borrada && !tenia.has(x.id)).length;
  const enviadas = reg ? reg.enviadas || 0 : 0;
  try {
    await BD.ponerNotas(id, unidas, {enviadas});
  } catch (e) {
    aviso('No pude guardar esas notas en este celular.');
    return;
  }
  if (L && L.id === id) {
    L.notas = unidas;
    L.enviadas = enviadas;
    pintarNotas();
  }
  aviso(nuevas === 1 ? 'Notas juntadas: 1 nueva.' : `Notas juntadas: ${nuevas} nuevas.`);
}

$('b-notas').addEventListener('click', () => {
  if (!L) return;
  pintarListaNotas();
  abrirHoja('h-notas');
});
$('b-copiar-notas').addEventListener('click', async () => {
  const md = aMarkdown();
  if (!md) { aviso('Todavía no hay notas que copiar.'); return; }
  try {
    await navigator.clipboard.writeText(md);
    aviso('Copiado.');
  } catch (e) {
    aviso('No pude copiar las notas: ' + (e && e.message || e));
  }
});
$('b-enviar-notas').addEventListener('click', enviarNotasPC);

function aplicarLetra() {
  const px = LETRAS[letra];
  texto.style.fontSize = px + 'px';
  const v = $('letra-valor');
  if (v) v.textContent = px + ' px';
}

// La frase que suena en ms: la ultima que ya empezo.
function cualSuena(ms) {
  if (!L) return -1;
  const F = L.F;
  let a = 0, b = F.length - 1, r = -1;
  while (a <= b) {
    const m = (a + b) >> 1;
    if (F[m].ini <= ms) { r = m; a = m + 1; } else b = m - 1;
  }
  return r;
}

function marcar(i, inmediato) {
  if (!L || i === L.actual) return;
  const antes = L.spans[L.actual];
  if (antes) antes.classList.remove('suena');
  L.actual = i;
  Sueno.alCambiarFrase(i);
  if (!$('h-indice').hidden) marcarIndice();
  if (i < 0) {
    cajaEl.style.display = 'none';
    ponerRenglones([]);
    return;
  }
  const f = L.F[i], s = L.spans[i];
  if (s) {
    s.classList.add('suena');
    if (!L.libreTexto) llevarTexto(s, inmediato);
  }
  if (!L.libreHoja) {
    mostrarPagina(f.pag);
    colocar(f, inmediato);
  } else {
    colocar(f, true, false);
  }
}

function llevarTexto(s, inmediato) {
  const rc = cajaTexto.getBoundingClientRect(), rs = s.getBoundingClientRect();
  const alto = cajaTexto.clientHeight;
  if (!alto) return;
  const arriba = rs.top - rc.top, abajo = rs.bottom - rc.top;
  if (arriba < alto * 0.12 || abajo > alto * 0.86) {
    const destino = cajaTexto.scrollTop + (arriba + Math.min(abajo, arriba + alto * 0.6)) / 2 - alto * 0.38;
    L.moviendoTexto = Date.now();
    cajaTexto.scrollTo({top: Math.max(0, destino), behavior: inmediato ? 'auto' : 'smooth'});
  }
}

// ---------------------------- La pagina ----------------------------
// Cada frase sabe en que recuadro (parrafo) esta. Para acercar la pagina sin
// que salte con cada titulo corto se usa el ancho de su columna: entre los
// parrafos anchos de esa pagina que pasan por el centro de la frase, el mas
// ancho de los que caben en media pagina (una de dos columnas); si no hay
// ninguno o si la frase misma va a todo lo ancho, el mas ancho de todos
// (pagina de una columna, o un resumen que ocupa todo el ancho).
function anchosDeColumna(F) {
  const anchas = new Map();
  for (const f of F) {
    if (f.caja && f.caja[2] - f.caja[0] >= 250) {
      if (!anchas.has(f.pag)) anchas.set(f.pag, []);
      anchas.get(f.pag).push(f.caja);
    }
  }
  const media = c => c[2] <= 560 || c[0] >= 440;
  const mas = (a, c) => (!a || c[2] - c[0] > a[1] - a[0]) ? [c[0], c[2]] : a;
  return F.map(f => {
    if (!f.caja) return null;
    const cx = (f.caja[0] + f.caja[2]) / 2;
    let columna = null, entera = null;
    for (const c of anchas.get(f.pag) || []) {
      if (c[0] > cx || cx > c[2]) continue;
      if (media(c)) columna = mas(columna, c); else entera = mas(entera, c);
    }
    // Un parrafo propio que cruza la mitad (un resumen a todo lo ancho) no es de una columna.
    if (f.caja[0] < 400 && f.caja[2] > 600) columna = null;
    return columna || entera || [f.caja[0], f.caja[2]];
  });
}

function construirPaginas() {
  marco.replaceChildren();
  renglones.length = 0;
  L.pags = new Map();
  L.pagNums = Object.keys(L.paginas).map(Number).sort((a, b) => a - b);
  L.pagCaja = 0;
  L.pw = 0;
  const hay = L.pagNums.length > 0;
  $('hoja-nada').hidden = hay;
  marco.hidden = !hay;
  if (!hay) { $('n-pagina').textContent = ''; return; }
  const frag = document.createDocumentFragment();
  for (const n of L.pagNums) {
    const info = L.paginas[n] || {};
    const ancho = info.ancho || 1000, alto = info.alto || 1414;
    const el = document.createElement('div');
    el.className = 'pag-hoja';
    el.dataset.p = String(n);
    el.style.aspectRatio = `${ancho} / ${alto}`;
    const im = document.createElement('img');
    im.alt = 'Página ' + n;
    im.draggable = false;
    im.className = 'cargando';
    im.addEventListener('load', () => im.classList.remove('cargando'));
    el.append(im);
    frag.append(el);
    L.pags.set(n, {n, el, img: im, ancho, alto, quiere: false, cargando: false});
  }
  marco.append(frag);
  hoja.scrollTop = 0;
  hoja.scrollLeft = 0;
  if ('IntersectionObserver' in window) {
    L.vigiaPags = new IntersectionObserver(entradas => {
      if (!L) return;
      for (const e of entradas) {
        const n = +e.target.dataset.p;
        if (e.isIntersecting) {
          const p = L.pags.get(n);
          if (p) { p.quiere = true; cargarPaginaEl(n); }
        } else {
          descargarPaginaEl(n);
        }
      }
    }, {root: hoja, rootMargin: '900px 0px'});
    for (const p of L.pags.values()) L.vigiaPags.observe(p.el);
  }
}

function recortarCacheUrls() {
  if (!L || L.urls.size <= MAX_URLS_PAGINA) return;
  for (const [n, u] of L.urls) {
    if (L.urls.size <= MAX_URLS_PAGINA) break;
    const p = L.pags.get(n);
    if (p && p.img.getAttribute('src')) continue;
    L.urls.delete(n);
    if (u) URL.revokeObjectURL(u);
  }
}

async function urlPagina(n) {
  if (!L) return '';
  if (L.urls.has(n)) {
    const u = L.urls.get(n);
    L.urls.delete(n);
    L.urls.set(n, u);
    return u;
  }
  const id = L.id;
  try {
    const blob = await BD.obtener('archivos', id + '/pag/' + n);
    if (!L || L.id !== id) return '';
    const u = blob ? URL.createObjectURL(blob) : '';
    L.urls.set(n, u);
    recortarCacheUrls();
    return u;
  } catch (e) { return ''; }
}

function cargarPaginaEl(n) {
  if (!L) return;
  const p = L.pags.get(n);
  if (!p || p.img.getAttribute('src') || p.cargando) return;
  p.cargando = true;
  p.img.classList.add('cargando');
  const id = L.id;
  urlPagina(n).then(u => {
    p.cargando = false;
    if (!L || L.id !== id || !p.quiere || p.img.getAttribute('src')) return;
    if (u) p.img.src = u;
  });
}

function descargarPaginaEl(n) {
  if (!L) return;
  const p = L.pags.get(n);
  if (!p) return;
  p.quiere = false;
  if (n === L.pagina || (L.actual >= 0 && L.F[L.actual] && L.F[L.actual].pag === n)) return;
  if (p.img.getAttribute('src')) {
    p.img.removeAttribute('src');
    p.img.classList.add('cargando');
    recortarCacheUrls();
  }
}

function precargarVecinas(n) {
  if (!L) return;
  const idx = L.pagNums.indexOf(n);
  if (idx < 0) return;
  for (const d of [0, -1, 1]) {
    const k = L.pagNums[idx + d];
    if (k == null) continue;
    const p = L.pags.get(k);
    if (p) { p.quiere = true; cargarPaginaEl(k); }
  }
}

function ajustarAnchoPaginas(pw) {
  if (!L || !pw || pw === L.pw) return false;
  L.pw = pw;
  marco.style.width = pw + 'px';
  for (const p of L.pags.values()) {
    p.el.style.height = Math.round(pw * p.alto / p.ancho) + 'px';
  }
  return true;
}

function mostrarPagina(n) {
  if (!L) return;
  const antes = L.pags.get(L.pagina);
  if (antes && antes.img.id === 'pagina' && n !== L.pagina) antes.img.removeAttribute('id');
  L.pagina = n;
  const p = L.pags.get(n);
  $('n-pagina').textContent = p ? `p. ${n}` : '';
  if (p) {
    p.img.id = 'pagina';
    precargarVecinas(n);
  }
}

function paginaEnCentro() {
  if (!L || !L.pagNums.length) return 0;
  const y = hoja.scrollTop + hoja.clientHeight * 0.45;
  let a = 0, b = L.pagNums.length - 1, r = 0;
  while (a <= b) {
    const m = (a + b) >> 1;
    const p = L.pags.get(L.pagNums[m]);
    if (p.el.offsetTop <= y) { r = m; a = m + 1; } else b = m - 1;
  }
  return L.pagNums[r];
}

function actualizarPaginaVisible() {
  if (!L) return;
  L.enScrollHoja = 0;
  if (!L.libreHoja || !L.pagNums.length) return;
  const vis = paginaEnCentro();
  if (vis && vis !== L.pagina) mostrarPagina(vis);
}

hoja.addEventListener('scroll', () => {
  if (L && L.libreHoja && !L.enScrollHoja) {
    L.enScrollHoja = requestAnimationFrame(actualizarPaginaVisible);
  }
}, {passive: true});

// Las cajas vienen en milesimas de la pagina: x/10 es el porcentaje.
function ubicar(el, [x0, y0, x1, y1]) {
  el.style.display = 'block';
  el.style.left = x0 / 10 + '%';
  el.style.top = y0 / 10 + '%';
  el.style.width = (x1 - x0) / 10 + '%';
  el.style.height = (y1 - y0) / 10 + '%';
}

function ponerRenglones(lista, cont) {
  while (renglones.length < lista.length) {
    const d = document.createElement('div');
    d.className = 'renglon';
    renglones.push(d);
  }
  renglones.forEach((d, k) => {
    if (k < lista.length) {
      if (cont && d.parentNode !== cont) cont.append(d);
      ubicar(d, lista[k]);
    } else {
      d.style.display = 'none';
    }
  });
}

function colocar(f, inmediato, mover = true) {
  const p = L && f ? L.pags.get(f.pag) : null;
  if (!p || !f.caja) {
    cajaEl.style.display = 'none';
    ponerRenglones([]);
    return;
  }
  if (L.pagCaja !== f.pag || cajaEl.parentNode !== p.el) {
    p.el.append(cajaEl);
    for (const d of renglones) p.el.append(d);
    L.pagCaja = f.pag;
  }
  const lineas = f.lin || [];
  // Con los renglones de la frase, el parrafo queda solo con su borde; sin ellos, se rellena.
  cajaEl.classList.toggle('lleno', !lineas.length);
  ubicar(cajaEl, f.caja);
  ponerRenglones(lineas, p.el);
  if (mover) encuadrar(L.actual, inmediato);
}

function zoomDe(k) {
  const col = L.columnas[k];
  const base = (modoPagina !== 'columna' || !col) ? 1 : clamp(940 / Math.max(col[1] - col[0], 80), 1, 2.6);
  return clamp(base * (L && L.zoomExtra ? L.zoomExtra : 1), 0.9, 3.8);
}

function encuadrar(k, inmediato) {
  if (!L || k < 0) return;
  const f = L.F[k], p = L.pags.get(f.pag);
  if (!p || !f.caja) return;
  const W = hoja.clientWidth, H = hoja.clientHeight;
  if (W < 40 || H < 40) return;
  const pw = Math.round(W * zoomDe(k));
  if (ajustarAnchoPaginas(pw)) inmediato = true;
  precargarVecinas(f.pag);
  const pagTop = p.el.offsetTop, ph = p.el.offsetHeight || Math.round(pw * p.alto / p.ancho);
  const foco = f.lin && f.lin.length ? f.lin : [f.caja];
  const y0 = pagTop + Math.min(...foco.map(l => l[1])) / 1000 * ph;
  const y1 = pagTop + Math.max(...foco.map(l => l[3])) / 1000 * ph;
  const col = L.columnas[k] || [f.caja[0], f.caja[2]];
  const x0 = col[0] / 1000 * pw, x1 = col[1] / 1000 * pw;
  let left = hoja.scrollLeft, top = hoja.scrollTop;
  if (x0 < left || x1 > left + W) left = x1 - x0 <= W ? (x0 + x1) / 2 - W / 2 : x0 - 6;
  if (y0 < top + H * 0.1 || y1 > top + H * 0.9) top = (y0 + Math.min(y1, y0 + H * 0.7)) / 2 - H * 0.4;
  left = clamp(left, 0, Math.max(0, pw - W));
  top = clamp(top, 0, Math.max(0, marco.offsetHeight - H));
  if (Math.abs(left - hoja.scrollLeft) > 1 || Math.abs(top - hoja.scrollTop) > 1) {
    hoja.scrollTo({left, top, behavior: inmediato ? 'auto' : 'smooth'});
  }
}

// Pellizcar con dos dedos sobre la página permite acercar libremente figuras y tablas.
(() => {
  let dist0 = 0, extra0 = 1, fx = 0.5, fyPag = 0.5, pagAncla = null;
  const dist = ts => Math.hypot(ts[0].clientX - ts[1].clientX, ts[0].clientY - ts[1].clientY);
  const centro = ts => [(ts[0].clientX + ts[1].clientX) / 2, (ts[0].clientY + ts[1].clientY) / 2];

  hoja.addEventListener('touchstart', e => {
    if (!L || e.touches.length !== 2 || !L.pagNums.length) return;
    dist0 = dist(e.touches);
    if (dist0 < 10) return;
    extra0 = L.zoomExtra || 1;
    const r = hoja.getBoundingClientRect(), [cx, cy] = centro(e.touches);
    const pw = Math.max(1, marco.offsetWidth);
    const yDoc = hoja.scrollTop + (cy - r.top);
    const hit = document.elementFromPoint(cx, cy)?.closest('.pag-hoja');
    pagAncla = hit || (L.pags.get(paginaEnCentro()) || {}).el || null;
    fx = clamp((hoja.scrollLeft + (cx - r.left)) / pw, 0, 1);
    fyPag = pagAncla ? clamp((yDoc - pagAncla.offsetTop) / Math.max(1, pagAncla.offsetHeight), 0, 1) : 0.5;
    L.pellizcoEn = Date.now();
    soltar('hoja');
  }, {passive: true});

  hoja.addEventListener('touchmove', e => {
    if (!L || !dist0 || e.touches.length !== 2 || !L.pagNums.length) return;
    const d = dist(e.touches);
    if (!d) return;
    e.preventDefault();
    const W = hoja.clientWidth, H = hoja.clientHeight;
    if (W < 40 || H < 40) return;
    L.zoomExtra = clamp(extra0 * (d / dist0), 0.9, 3.2);
    L.pellizcoEn = Date.now();
    const k = Math.max(0, L.actual);
    const pw = Math.round(W * zoomDe(k));
    if (ajustarAnchoPaginas(pw)) {
      const r = hoja.getBoundingClientRect(), [cx, cy] = centro(e.touches);
      hoja.scrollLeft = clamp(fx * pw - (cx - r.left), 0, Math.max(0, pw - W));
      if (pagAncla) {
        const yObj = pagAncla.offsetTop + fyPag * pagAncla.offsetHeight - (cy - r.top);
        hoja.scrollTop = clamp(yObj, 0, Math.max(0, marco.offsetHeight - H));
      }
    }
  }, {passive: false});

  const finPellizco = e => { if (e.touches.length < 2) { dist0 = 0; pagAncla = null; } };
  hoja.addEventListener('touchend', finPellizco, {passive: true});
  hoja.addEventListener('touchcancel', finPellizco, {passive: true});
})();

function fraseEnPunto(pagEl, clientX, clientY) {
  if (!L || !pagEl) return -1;
  const pagNum = +pagEl.dataset.p;
  const r = pagEl.getBoundingClientRect();
  if (!r.width || !r.height) return -1;
  const x = (clientX - r.left) / r.width * 1000, y = (clientY - r.top) / r.height * 1000;
  let mejor = -1, dist = Infinity;
  L.F.forEach((f, k) => {
    if (f.pag !== pagNum) return;
    for (const l of f.lin && f.lin.length ? f.lin : f.caja ? [f.caja] : []) {
      const dx = x < l[0] ? l[0] - x : x > l[2] ? x - l[2] : 0;
      const dy = y < l[1] ? l[1] - y : y > l[3] ? y - l[3] : 0;
      const d = dx + dy * 2;
      if (d < dist) { dist = d; mejor = k; }
    }
  });
  return mejor >= 0 && dist < 30 ? mejor : -1;
}

// Mantener presionado sobre una frase del PDF la selecciona para resaltar, subrayar o anotar
// (si ya tenia marca, abre su editor sin duplicarla).
(() => {
  let timer = 0, x0 = 0, y0 = 0, pagObj = null;
  const cancelar = () => { if (timer) { clearTimeout(timer); timer = 0; } pagObj = null; };

  marco.addEventListener('pointerdown', e => {
    cancelar();
    if (!L || !e.isPrimary || e.button > 0) return;
    const pagEl = e.target.closest('.pag-hoja');
    if (!pagEl) return;
    x0 = e.clientX;
    y0 = e.clientY;
    pagObj = pagEl;
    timer = setTimeout(() => {
      timer = 0;
      const p = pagObj;
      pagObj = null;
      if (!L || !p || (L.pellizcoEn && Date.now() - L.pellizcoEn < 400)) return;
      const n = fraseEnPunto(p, x0, y0);
      if (n < 0) return;
      L.toqueLargoEn = Date.now();
      vibrar(14);
      const ex = notaEnFrase(n);
      if (ex) {
        limpiarSelPdf();
        seleccion = null;
        $('barrita').hidden = true;
        abrirEditorNota(ex.id, false);
      } else {
        seleccionarFrasesPdf(n, n, n);
      }
    }, 420);
  });
  marco.addEventListener('pointermove', e => {
    if (timer && Math.hypot(e.clientX - x0, e.clientY - y0) > 10) cancelar();
  }, {passive: true});
  marco.addEventListener('pointerup', cancelar, {passive: true});
  marco.addEventListener('pointercancel', cancelar, {passive: true});
  hoja.addEventListener('touchstart', e => { if (e.touches.length > 1) cancelar(); }, {passive: true});
  marco.addEventListener('contextmenu', e => { if (e.target.closest('.pag-hoja')) e.preventDefault(); });
})();

// Tocar un renglon de cualquier pagina salta a esa frase; si hay seleccion en el PDF, la amplia.
// Doble toque en zona vacía alterna zoom.
let ultimoToqueVacio = 0;
marco.addEventListener('click', e => {
  if (!L) return;
  if (L.pellizcoEn && Date.now() - L.pellizcoEn < 350) return;
  if (L.toqueLargoEn && Date.now() - L.toqueLargoEn < 500) return;
  const pagEl = e.target.closest('.pag-hoja');
  if (!pagEl) return;
  const mejor = fraseEnPunto(pagEl, e.clientX, e.clientY);
  if (selPdf) {
    if (mejor >= 0) {
      vibrar(6);
      seleccionarFrasesPdf(selPdf.ancla, mejor, selPdf.ancla);
    } else {
      limpiarSelPdf();
      seleccion = null;
      $('barrita').hidden = true;
    }
    return;
  }
  if (mejor >= 0) {
    soltarHoja(false);
    irAFrase(mejor);
    reproducir();
  } else {
    const t = Date.now();
    if (t - ultimoToqueVacio < 280) {
      ultimoToqueVacio = 0;
      $('b-zoom').click();
    } else {
      ultimoToqueVacio = t;
    }
  }
});

// Mover la vista con el dedo la deja donde quedo, con un boton para volver a la
// frase que suena. Vuelve a seguir la voz sola solo si la frase queda otra vez
// a la vista (la voz llego hasta ahi, o regresaste a mano).
function seguirPorDedo(el, cual) {
  let dedo = false;
  el.addEventListener('touchstart', () => { dedo = true; }, {passive: true});
  const fuera = () => { dedo = false; };
  el.addEventListener('touchend', fuera, {passive: true});
  el.addEventListener('touchcancel', fuera, {passive: true});
  el.addEventListener('wheel', () => soltar(cual), {passive: true});
  // Despues de soltar el dedo la vista sigue resbalando: eso tambien cuenta.
  el.addEventListener('scroll', () => {
    if (dedo || (L && (cual === 'texto' ? L.libreTexto : L.libreHoja))) soltar(cual);
  }, {passive: true});
}

function soltar(cual) {
  if (!L) return;
  if (cual === 'texto') { L.libreTexto = Date.now(); $('b-seguir-texto').hidden = false; }
  else { L.libreHoja = Date.now(); $('b-seguir-hoja').hidden = false; }
}

function fraseALaVista() {
  const s = L.spans[L.actual], alto = cajaTexto.clientHeight;
  if (!s || !alto) return false;
  const rc = cajaTexto.getBoundingClientRect(), rs = s.getBoundingClientRect();
  return rs.top - rc.top >= alto * 0.12 && rs.bottom - rc.top <= alto * 0.86;
}

function renglonALaVista() {
  const f = L && L.actual >= 0 ? L.F[L.actual] : null;
  if (!f || !L.pags.has(f.pag) || marco.hidden) return false;
  const el = renglones.find(d => d.style.display !== 'none') || cajaEl;
  if (el.style.display === 'none') return false;
  const r = el.getBoundingClientRect(), h = hoja.getBoundingClientRect();
  return r.top >= h.top && r.bottom <= h.bottom && r.left >= h.left - 1 && r.right <= h.right + 1;
}

function quizaSoltar(ahoraMs) {
  if (L.actual < 0 || ahoraMs - (L.revisado || 0) < 400) return;
  L.revisado = ahoraMs;
  if (L.libreTexto && ahoraMs - L.libreTexto > QUIETA && fraseALaVista()) soltarTexto(false);
  if (L.libreHoja && ahoraMs - L.libreHoja > QUIETA && renglonALaVista()) soltarHoja(false);
}

function soltarTexto(volver) {
  if (!L) return;
  L.libreTexto = 0;
  $('b-seguir-texto').hidden = true;
  if (volver && L.spans[L.actual]) llevarTexto(L.spans[L.actual]);
}

function soltarHoja(volver) {
  if (!L) return;
  L.libreHoja = 0;
  $('b-seguir-hoja').hidden = true;
  if (volver && L.actual >= 0) {
    L.zoomExtra = 1;
    mostrarPagina(L.F[L.actual].pag);
    colocar(L.F[L.actual]);
  }
}

seguirPorDedo(cajaTexto, 'texto');
seguirPorDedo(hoja, 'hoja');
$('b-seguir-texto').addEventListener('click', () => soltarTexto(true));
$('b-seguir-hoja').addEventListener('click', () => soltarHoja(true));

function pintarZoom() {
  $('b-zoom').textContent = modoPagina === 'columna' ? 'Página entera' : 'Acercar';
}
$('b-zoom').addEventListener('click', () => {
  modoPagina = modoPagina === 'columna' ? 'entera' : 'columna';
  Pref.poner('modoPagina', modoPagina);
  pintarZoom();
  if (L) L.zoomExtra = 1;
  if (L && L.actual >= 0) {
    soltarHoja(false);
    colocar(L.F[L.actual], true);
  }
});

function pintarControlesVista() {
  const b = $('b-ver-hoja');
  if (b) {
    b.dataset.vista = vistaLector;
    const etq = 'Vista: ' + ETIQUETAS_VISTA[vistaLector] + '. Toca para cambiar';
    b.setAttribute('aria-label', etq);
    b.title = ETIQUETAS_VISTA[vistaLector];
  }
  for (const s of document.querySelectorAll('#vista-selector .seg[data-vista]')) {
    s.setAttribute('aria-pressed', String(s.dataset.vista === vistaLector));
  }
}

function ponerVista(modo, {guardar = true, avisar = false} = {}) {
  vistaLector = VISTAS.includes(modo) ? modo : 'ambos';
  if (guardar) {
    Pref.poner('vistaLector', vistaLector);
    Pref.poner('verHoja', vistaLector !== 'texto');
  }
  aplicarHoja();
  if (avisar) {
    vibrar(8);
    aviso('Vista: ' + ETIQUETAS_VISTA[vistaLector], 1600);
  }
}

// El tamano de la pagina se cambia arrastrando la barrita de en medio.
function aplicarHoja() {
  const sinPaginas = document.body.classList.contains('sin-paginas');
  const efectiva = sinPaginas ? 'texto' : vistaLector;
  document.body.classList.toggle('sin-hoja', efectiva === 'texto');
  document.body.classList.toggle('solo-hoja', efectiva === 'hoja');
  pintarControlesVista();
  if (efectiva === 'texto' && selPdf) {
    limpiarSelPdf();
    seleccion = null;
    $('barrita').hidden = true;
  }
  if (efectiva === 'hoja') {
    if (!selPdf) $('barrita').hidden = true;
    const sel = getSelection();
    if (sel && !sel.isCollapsed && sel.rangeCount && texto.contains(sel.getRangeAt(0).commonAncestorContainer)) {
      sel.removeAllRanges();
    }
  }
  const cuerpo = vistaHoja.parentElement;
  if (efectiva === 'ambos' && !apaisado()) {
    vistaHoja.style.height = altoDeHoja(cuerpo.clientHeight * Pref.leer('altoHoja', 0.42)) + 'px';
  } else {
    vistaHoja.style.height = '';
  }
  // Con otro tamano (girar el telefono, cambiar de vista) se vuelve a poner
  // a la vista la frase que suena, en la pagina y en el texto.
  requestAnimationFrame(() => {
    if (!L || L.actual < 0) return;
    if (efectiva !== 'texto') {
      if (!L.libreHoja) {
        mostrarPagina(L.F[L.actual].pag);
        colocar(L.F[L.actual], true);
      } else if (L.pagNums.length) {
        const W = hoja.clientWidth;
        if (W >= 40) ajustarAnchoPaginas(Math.round(W * zoomDe(L.actual)));
      }
    }
    if (efectiva !== 'hoja' && !L.libreTexto && L.spans[L.actual]) {
      llevarTexto(L.spans[L.actual], true);
    }
  });
}

const apaisado = () => matchMedia('(min-width: 700px) and (min-aspect-ratio: 5/4)').matches;

// El alto de la pagina, sin dejar el texto con menos de 140 px ni la pagina con menos de 90.
function altoDeHoja(px) {
  const alto = vistaHoja.parentElement.clientHeight;
  return Math.round(clamp(px, 90, Math.max(90, alto - 140 - 20)));
}

$('b-ver-hoja').addEventListener('click', () => {
  const sig = VISTAS[(VISTAS.indexOf(vistaLector) + 1) % VISTAS.length];
  ponerVista(sig, {guardar: true, avisar: true});
});

$('asa').addEventListener('pointerdown', e => {
  const asa = $('asa'), cuerpo = vistaHoja.parentElement;
  asa.setPointerCapture(e.pointerId);
  const y0 = e.clientY, h0 = vistaHoja.offsetHeight, alto = cuerpo.clientHeight;
  asa.classList.add('activa');
  const mover = ev => { vistaHoja.style.height = altoDeHoja(h0 + ev.clientY - y0) + 'px'; };
  const fin = () => {
    asa.classList.remove('activa');
    asa.removeEventListener('pointermove', mover);
    asa.removeEventListener('pointerup', fin);
    asa.removeEventListener('pointercancel', fin);
    Pref.poner('altoHoja', vistaHoja.offsetHeight / alto);
    if (L && L.actual >= 0) colocar(L.F[L.actual], true);
  };
  asa.addEventListener('pointermove', mover);
  asa.addEventListener('pointerup', fin);
  asa.addEventListener('pointercancel', fin);
});

let tMedida = 0;
addEventListener('resize', () => {
  clearTimeout(tMedida);
  tMedida = setTimeout(() => { if (L) aplicarHoja(); }, 120);
});

// ---------------------------- El indice ----------------------------
// Cada entrada: t (titulo), nivel, n y hasta (primera y ultima frase de la
// seccion), ini (ms), pi y pf (primera y ultima pagina). Lo arma el computador
// (con los capitulos que MinerU dejo como encabezado); a un paquete de antes
// se le arma aqui con sus titulos, con la misma regla.
function indiceDeBloques(bloques, F) {
  const numeracion = t => {
    const m = /^\s*(\d+(?:\.\d+)*)\.?\)?\s+\S/.exec(t), numeros = m ? m[1].split('.') : [];
    return numeros.length && !(numeros.length === 1 && +numeros[0] >= 1900) ? numeros : [];
  };
  const titulos = [];
  for (const b of bloques) {
    if (b.tipo !== 'titulo') continue;
    const primera = (b.frases || []).find(f => f.n != null);
    if (primera) titulos.push({t: b.frases.map(f => f.texto).join(' ').trim(), n: primera.n});
  }
  // Con titulos numerados, uno sin numero que empieza en minuscula es un pedazo de figura.
  const numerado = titulos.some(x => numeracion(x.t).length);
  const filas = [];
  let ultimo = 0;
  for (const {t: original, n} of titulos) {
    const numeros = numeracion(original);
    if (numerado && !numeros.length && /^\p{Ll}/u.test(original)) continue;
    const t = original === original.toLowerCase() ? original.charAt(0).toUpperCase() + original.slice(1) : original;
    let nivel;
    if (numeros.length) nivel = ultimo = numeros.length;
    else nivel = ultimo ? ultimo + 1 : 1;
    filas.push({t, nivel, n});
  }
  if (!filas.length || !F.length) return [];
  const base = Math.min(...filas.map(f => f.nivel));
  for (const f of filas) f.nivel = Math.min(f.nivel - base + 1, 4);
  filas.forEach((f, k) => {
    const sig = filas.slice(k + 1).find(g => g.nivel <= f.nivel);
    f.hasta = Math.max(f.n, sig ? sig.n - 1 : F.length - 1);
    const pags = F.slice(f.n, f.hasta + 1).map(x => x.pag).filter(Boolean);
    f.ini = F[f.n].ini;
    f.pi = pags.length ? Math.min(...pags) : 0;
    f.pf = pags.length ? Math.max(...pags) : 0;
  });
  return filas;
}

const rango = s => !s.pi ? '' : s.pi === s.pf ? `p. ${s.pi}` : `pp. ${s.pi}-${s.pf}`;

function seccionDe(i) {
  let r = -1;
  if (!L) return r;
  for (let k = 0; k < L.indice.length && L.indice[k].n <= i; k++) if (L.indice[k].hasta >= i) r = k;
  return r;
}

let vigiaMinis = null;

async function urlMini(n) {
  if (!L.urlsMini.has(n)) {
    L.urlsMini.set(n, '');
    try {
      const blob = await BD.obtener('archivos', L.id + '/mpag/' + n);
      if (blob && L) L.urlsMini.set(n, URL.createObjectURL(blob));
    } catch (e) { /* sin miniatura */ }
  }
  // Un paquete de antes no trae miniaturas: se usa la pagina entera.
  return L ? (L.urlsMini.get(n) || urlPagina(n)) : '';
}

function pintarIndice() {
  const lista = $('titulos');
  if (!L.indice.length) {
    const li = document.createElement('li');
    li.className = 'vacio';
    li.textContent = 'Este documento no trae títulos: usa las páginas de abajo.';
    lista.replaceChildren(li);
  } else {
    lista.replaceChildren(...L.indice.map((s, k) => {
      const li = document.createElement('li'), nombre = document.createElement('span'), donde = document.createElement('span');
      li.dataset.k = k;
      li.dataset.nivel = s.nivel;
      li.tabIndex = 0;
      li.setAttribute('role', 'button');
      nombre.className = 'nombre';
      nombre.textContent = s.t;
      donde.className = 'donde';
      donde.textContent = rango(s);
      li.append(nombre, donde);
      return li;
    }));
  }
  const tira = $('tira');
  if (vigiaMinis) vigiaMinis.disconnect();
  const id = L.id;
  // Las miniaturas se cargan cuando entran a la vista de la tira.
  vigiaMinis = 'IntersectionObserver' in window ? new IntersectionObserver(entradas => {
    for (const e of entradas) {
      if (!e.isIntersecting) continue;
      vigiaMinis.unobserve(e.target);
      const im = e.target.querySelector('img');
      urlMini(+e.target.dataset.p).then(u => { if (u && L && L.id === id) im.src = u; });
    }
  }, {root: tira, rootMargin: '0px 200px'}) : null;
  tira.replaceChildren(...Object.keys(L.paginas).map(Number).sort((a, b) => a - b).map(n => {
    const b = document.createElement('button'), im = document.createElement('img');
    b.type = 'button';
    b.className = 'mini-pag';
    b.dataset.p = n;
    b.setAttribute('aria-label', 'Ir a la página ' + n);
    im.alt = '';
    b.append(im, String(n));
    if (vigiaMinis) vigiaMinis.observe(b);
    else urlMini(n).then(u => { if (u && L && L.id === id) im.src = u; });
    return b;
  }));
  L.seccion = -2;               // que marcarIndice repinte todo
}

function marcarIndice(llevar) {
  if (!L) return;
  const i = L.actual, k = i < 0 ? -1 : seccionDe(i), pag = i < 0 ? 0 : L.F[i].pag;
  for (const b of $('tira').children) b.classList.toggle('esta', +b.dataset.p === pag);
  if (k !== L.seccion) {
    L.seccion = k;
    for (const li of $('titulos').querySelectorAll('li[data-k]')) {
      const s = L.indice[li.dataset.k];
      li.classList.toggle('aqui', +li.dataset.k === k);
      li.classList.toggle('dentro', i >= 0 && s.n <= i && i <= s.hasta);
    }
    const s = L.indice[k];
    for (const b of $('tira').children) b.classList.toggle('seccion', !!s && +b.dataset.p >= s.pi && +b.dataset.p <= s.pf);
    $('paginas-nota').textContent = s ? rango(s) : `${$('tira').children.length} en total`;
    llevar = true;
  }
  if (llevar) {
    const lista = $('titulos'), li = lista.querySelector('li.aqui');
    if (li) lista.scrollTop = li.offsetTop - lista.offsetTop - lista.clientHeight / 3;
    const tira = $('tira'), b = tira.querySelector('.mini-pag.esta');
    if (b) tira.scrollLeft = b.offsetLeft - tira.offsetLeft - tira.clientWidth / 2 + b.offsetWidth / 2;
  }
}

function abrirIndice() {
  if (!L) return;
  pintarIndice();
  abrirHoja('h-indice');
  requestAnimationFrame(() => marcarIndice(true));
}

function irDesdeIndice(k) {
  if (!L || !L.F[k]) return;
  cerrarHojas();
  soltarTexto(false);
  soltarHoja(false);
  irAFrase(k);
  reproducir();
}

$('b-indice').addEventListener('click', abrirIndice);
$('titulos').addEventListener('click', e => {
  const li = e.target.closest('li[data-k]');
  if (li && L) irDesdeIndice(L.indice[li.dataset.k].n);
});
$('titulos').addEventListener('keydown', e => {
  const li = e.target.closest('li[data-k]');
  if (li && L && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); irDesdeIndice(L.indice[li.dataset.k].n); }
});
$('tira').addEventListener('click', e => {
  const b = e.target.closest('.mini-pag');
  if (!b || !L) return;
  const k = L.F.findIndex(f => f.pag === +b.dataset.p);
  if (k >= 0) irDesdeIndice(k);
});

// ---------------------------- El audio ----------------------------
function reproducir() {
  if (!L) return;
  if (!L.urlAudio && !L.porServicio) {
    aviso('Un momento, todavía estoy abriendo el audio.');
    return;
  }
  sesionDeAudio();
  if (!L.armado || audio.error) {
    // En iOS 26, en la app de la pantalla de inicio, a veces no suena si la
    // fuente no se pone justo antes de play(): por eso se pone aqui, al tocar.
    armar(ahora());
  } else if (audio.ended || ahora() >= duracion() - 0.3) {
    audio.currentTime = 0;
  }
  audio.defaultPlaybackRate = velocidad;
  audio.playbackRate = velocidad;
  const p = audio.play();
  if (p && p.then) p.then(vigilarArranque, falloPlay);
}

function fuenteDelAudio() {
  return L.porServicio ? 'medio/' + encodeURIComponent(L.id) + '/audio.mp3' : L.urlAudio;
}

function armar(pos) {
  audio.src = fuenteDelAudio();
  L.armado = true;
  L.saltoPendiente = pos;
  try { audio.currentTime = pos; } catch (e) { /* se pone al cargar */ }
}

audio.addEventListener('loadedmetadata', () => {
  if (!L) return;
  if (L.saltoPendiente != null) {
    if (Math.abs(audio.currentTime - L.saltoPendiente) > 0.3) audio.currentTime = L.saltoPendiente;
    L.saltoPendiente = null;
  }
  audio.playbackRate = velocidad;
  barra.max = Math.max(1, Math.ceil(duracion()));
  posicionMedios();
});

function pausar() {
  audio.pause();
}

function alternar() {
  if (!L) return;
  if (!audio.paused && L.armado) pausar();
  else reproducir();
}

function irA(seg) {
  if (!L) return;
  seg = clamp(seg, 0, Math.max(0, duracion() - 0.25));
  L.pos = seg;
  if (L.armado) {
    if (audio.readyState > 0 && L.saltoPendiente == null) audio.currentTime = seg;
    else L.saltoPendiente = seg;
  }
  seguir(true);
  posicionMedios();
}

function irAFrase(k) {
  if (!L || !L.F[k]) return;
  irA(L.F[k].ini / 1000 + 0.01);
  marcar(k);
}

const saltar = d => irA(ahora() + d);

// Si dice que suena pero el tiempo no avanza, se vuelve a poner la fuente
// una vez (falla conocida de iOS 26 al volver a abrir la app).
function vigilarArranque() {
  if (!L) return;
  clearTimeout(L.vigia);
  const t0 = audio.currentTime, id = L.id;
  L.vigia = setTimeout(() => {
    if (!L || L.id !== id || audio.paused || audio.seeking) return;
    if (audio.currentTime - t0 < 0.3) {
      if (L.intentos < 1) {
        L.intentos++;
        const pos = ahora();
        if (L.blobAudio && !L.porServicio) {
          URL.revokeObjectURL(L.urlAudio);
          L.urlAudio = URL.createObjectURL(L.blobAudio);
        }
        armar(pos);
        const p = audio.play();
        if (p && p.then) p.then(vigilarArranque, falloPlay);
      } else {
        avisoAudio('No suena. Cierra Audiolector del todo (desliza hacia arriba) y vuelve a abrirlo.');
      }
    } else {
      L.intentos = 0;
    }
  }, 2600);
}

function falloPlay(err) {
  if (!L) return;
  if (err && err.name === 'NotAllowedError') avisoAudio('Toca ▶ para seguir.');
  else if (err && err.name === 'AbortError') { /* se cambio la fuente: nada */ }
  else probarServicio();
}

// Si el audio guardado no se deja leer directamente, se pide por la app
// misma (el service worker lo saca de lo guardado, por pedazos).
function probarServicio() {
  if (!L) return;
  if (!L.porServicio && navigator.serviceWorker && navigator.serviceWorker.controller) {
    L.porServicio = true;
    armar(ahora());
    const p = audio.play();
    if (p && p.then) p.then(vigilarArranque, err => {
      if (err && err.name === 'NotAllowedError') avisoAudio('Toca ▶ para seguir.');
      else avisoAudio('No pude reproducir el audio de esta lectura. Quítala y vuelve a agregarla desde Google Drive.');
    });
    return;
  }
  avisoAudio('No pude reproducir el audio de esta lectura. Quítala y vuelve a agregarla desde Google Drive.');
}

audio.addEventListener('error', () => {
  if (L && L.armado && audio.getAttribute('src')) probarServicio();
});

function avisoAudio(texto) {
  const a = $('aviso-audio');
  a.textContent = texto;
  a.hidden = !texto;
}

let bucle = 0;
function bucleAudio() {
  bucle = 0;
  seguir();
  if (!audio.paused && !document.hidden) bucle = requestAnimationFrame(bucleAudio);
}

function seguir(forzar) {
  if (!L) return;
  const t = L.arrastrando ? +barra.value : ahora();
  marcar(cualSuena(t * 1000));
  quizaSoltar(Date.now());
  pintarTiempo(t, forzar);
}

function pintarTiempo(t, forzar) {
  const s = Math.floor(t);
  if (!forzar && s === L.segundo) return;
  L.segundo = s;
  const dur = duracion();
  if (!L.arrastrando) barra.value = String(Math.min(t, dur));
  barra.style.setProperty('--hecho', clamp(t / (dur || 1) * 100, 0, 100) + '%');
  $('t-va').textContent = reloj(t);
  $('t-falta').textContent = '−' + reloj(Math.max(0, dur - t));
}

barra.addEventListener('input', () => {
  if (!L) return;
  L.arrastrando = true;
  const t = +barra.value;
  pintarTiempo(t, true);
  marcar(cualSuena(t * 1000));
});
barra.addEventListener('change', () => {
  if (!L) return;
  L.arrastrando = false;
  irA(+barra.value);
  guardarPosicion();
});

function ui() {
  const sonando = !!L && L.armado && !audio.paused;
  document.body.classList.toggle('sonando', sonando);
  $('b-play').setAttribute('aria-label', sonando ? 'Pausar' : 'Reproducir');
  if ('mediaSession' in navigator) {
    try { navigator.mediaSession.playbackState = sonando ? 'playing' : 'paused'; } catch (e) { /* nada */ }
  }
}

audio.addEventListener('play', () => {
  ui();
  Despierta.actualizar();
  if (!bucle) bucle = requestAnimationFrame(bucleAudio);
});
audio.addEventListener('playing', () => {
  sesionDeAudio();
  Despierta.actualizar();
  avisoAudio('');
  posicionMedios();
});
audio.addEventListener('pause', () => {
  ui();
  Despierta.soltar();
  seguir(true);
  guardarPosicion();
  posicionMedios();
});
audio.addEventListener('timeupdate', () => {
  if (!L) return;
  seguir();
  if (Date.now() - L.guardadoEn > 5000) guardarPosicion();
});
audio.addEventListener('seeked', () => { seguir(true); posicionMedios(); });
audio.addEventListener('ratechange', posicionMedios);
audio.addEventListener('ended', () => {
  if (!L) return;
  L.ficha.terminada = true;
  ui();
  Despierta.soltar();
  Sueno.limpiar(false);
  guardarPosicion();
});

function guardarPosicion() {
  if (!L) return;
  L.guardadoEn = Date.now();
  const f = L.ficha, t = ahora(), dur = duracion();
  f.posicion = Math.round(t * 10) / 10;
  f.escuchada = Date.now();
  if (audio.ended || (dur && t >= dur - 1.5)) f.terminada = true;
  else if (t > 1) f.terminada = false;
  BD.ficha(f).catch(() => {});
}

// --------------------- Pantalla de bloqueo y audifonos ---------------------
function metadatos() {
  if (!('mediaSession' in navigator) || !L) return;
  const ms = navigator.mediaSession;
  try {
    ms.metadata = new MediaMetadata({
      title: L.ficha.titulo,
      artist: 'Audiolector' + (L.ficha.voz ? ' · voz ' + nombreVoz(L.ficha.voz) : ''),
      album: L.ficha.tramo || '',
      artwork: [
        {src: 'iconos/icono-512.png', sizes: '512x512', type: 'image/png'},
        {src: 'iconos/icono-192.png', sizes: '192x192', type: 'image/png'},
      ],
    });
  } catch (e) { /* sin metadatos */ }
  const manejar = {
    play: () => reproducir(),
    pause: () => pausar(),
    stop: () => pausar(),
    seekbackward: d => saltar(-((d && d.seekOffset) || SALTO)),
    seekforward: d => saltar((d && d.seekOffset) || SALTO),
    seekto: d => { if (d && d.seekTime != null) irA(d.seekTime); },
    // Sin estos, la pantalla de bloqueo muestra los botones de 15 segundos.
    previoustrack: null,
    nexttrack: null,
  };
  for (const [accion, f] of Object.entries(manejar)) {
    try { ms.setActionHandler(accion, f); } catch (e) { /* esa accion no existe aqui */ }
  }
}

function posicionMedios() {
  if (!L || !('mediaSession' in navigator) || !navigator.mediaSession.setPositionState) return;
  const dur = duracion();
  if (!isFinite(dur) || dur <= 0) return;
  try {
    navigator.mediaSession.setPositionState({duration: dur, playbackRate: audio.playbackRate || 1,
                                              position: clamp(ahora(), 0, dur)});
  } catch (e) { /* nada */ }
}

// --------------------- Pantalla encendida (Screen Wake Lock) ---------------------
const Despierta = (() => {
  let candado = null;
  const soportado = () => !!(navigator && navigator.wakeLock && typeof navigator.wakeLock.request === 'function');

  async function pedir() {
    if (!soportado() || candado || document.hidden || !L || audio.paused) return;
    if (!Pref.leer('mantenerEncendida', true)) return;
    try {
      candado = await navigator.wakeLock.request('screen');
      candado.addEventListener('release', () => { candado = null; });
    } catch (e) { candado = null; }
  }

  function soltar() {
    if (!candado) return;
    const c = candado;
    candado = null;
    try { c.release().catch(() => {}); } catch (e) { /* nada */ }
  }

  function actualizar() {
    if (L && !audio.paused && !document.hidden && Pref.leer('mantenerEncendida', true)) pedir();
    else soltar();
  }

  return {soportado, actualizar, soltar};
})();

// --------------------- Temporizador de apagado (Sleep Timer) ---------------------
const Sueno = (() => {
  let modo = '0';              // '0' | '10' | '15' | '30' | '45' | 'seccion'
  let venceEn = 0;
  let hastaFrase = -1;
  let relojId = 0;
  let apagando = false;

  function pintar() {
    const meta = $('mandos-meta'), badge = $('badge-sueno'), est = $('sueno-estado');
    for (const b of document.querySelectorAll('#sueno-fichas .ficha[data-sueno]')) {
      const activo = b.dataset.sueno === modo;
      b.classList.toggle('elegida', activo);
      b.setAttribute('aria-pressed', String(activo));
    }
    if (modo === '0') {
      if (meta) meta.hidden = true;
      if (est) est.textContent = 'Apagado';
      return;
    }
    let etiqueta = '';
    if (modo === 'seccion') {
      etiqueta = 'Fin de sección';
      if (est) est.textContent = 'Pausa al terminar esta sección';
    } else {
      const seg = Math.max(0, Math.ceil((venceEn - Date.now()) / 1000));
      etiqueta = reloj(seg);
      if (est) est.textContent = 'Quedan ' + etiqueta;
    }
    if (badge) badge.textContent = '☾ ' + etiqueta;
    if (meta) meta.hidden = false;
  }

  function disparar() {
    if (apagando) return;
    apagando = true;
    clearInterval(relojId);
    relojId = 0;
    const pasos = 10, vol0 = audio.volume;
    let n = 0;
    const bajar = setInterval(() => {
      n++;
      try { audio.volume = Math.max(0.05, vol0 * (1 - n / pasos)); } catch (e) { /* iOS volumen solo lectura */ }
      if (n >= pasos) {
        clearInterval(bajar);
        pausar();
        try { audio.volume = vol0; } catch (e) { /* nada */ }
        guardarPosicion();
        modo = '0';
        venceEn = 0;
        hastaFrase = -1;
        apagando = false;
        pintar();
        aviso('Temporizador terminado: lectura pausada.');
      }
    }, 220);
  }

  function poner(valor) {
    clearInterval(relojId);
    relojId = 0;
    apagando = false;
    venceEn = 0;
    hastaFrase = -1;
    const v = String(valor || '0');
    if (v === '0') {
      modo = '0';
      pintar();
      return;
    }
    if (v === 'seccion') {
      const k = L && L.actual >= 0 ? seccionDe(L.actual) : -1;
      if (!L || k < 0 || !L.indice[k]) {
        aviso('Esta lectura no tiene secciones marcadas.');
        modo = '0';
        pintar();
        return;
      }
      modo = 'seccion';
      hastaFrase = L.indice[k].hasta;
      vibrar(10);
      pintar();
      aviso('Se pausará al terminar «' + L.indice[k].t.slice(0, 42) + '».');
      return;
    }
    const mins = Number(v);
    if (!isFinite(mins) || mins <= 0) { modo = '0'; pintar(); return; }
    modo = String(mins);
    venceEn = Date.now() + mins * 60000;
    vibrar(10);
    pintar();
    relojId = setInterval(() => {
      if (Date.now() >= venceEn) disparar();
      else pintar();
    }, 1000);
    aviso(`Temporizador: ${mins} min.`, 2200);
  }

  function alCambiarFrase(i) {
    if (modo === 'seccion' && hastaFrase >= 0 && i > hastaFrase && !audio.paused) disparar();
  }

  function limpiar(conAviso = false) {
    clearInterval(relojId);
    relojId = 0;
    apagando = false;
    modo = '0';
    venceEn = 0;
    hastaFrase = -1;
    pintar();
    if (conAviso) aviso('Temporizador apagado.', 1800);
  }

  return {poner, limpiar, alCambiarFrase, pintar, get modo() { return modo; }};
})();

// ---------------------------- Botones ----------------------------
$('b-play').addEventListener('click', () => { vibrar(10); alternar(); });
$('b-atras').addEventListener('click', () => { vibrar(8); saltar(-SALTO); });
$('b-adelante').addEventListener('click', () => { vibrar(8); saltar(SALTO); });
if ($('badge-sueno')) $('badge-sueno').addEventListener('click', () => abrirHoja('h-ajustes'));
if ($('b-tema')) $('b-tema').addEventListener('click', () => Tema.alternar());
if ($('vista-selector')) {
  $('vista-selector').addEventListener('click', e => {
    const b = e.target.closest('button[data-vista]');
    if (!b) return;
    ponerVista(b.dataset.vista, {guardar: true, avisar: false});
    vibrar(8);
  });
}
if ($('tema-selector')) {
  $('tema-selector').addEventListener('click', e => {
    const b = e.target.closest('button[data-tema]');
    if (!b) return;
    Tema.aplicar(b.dataset.tema, true);
    vibrar(8);
  });
}
if ($('sueno-fichas')) {
  $('sueno-fichas').addEventListener('click', e => {
    const b = e.target.closest('button[data-sueno]');
    if (!b) return;
    Sueno.poner(b.dataset.sueno);
  });
}

function pintarVelocidad() {
  $('b-velocidad').textContent = conComa(velocidad) + '×';
  $('b-velocidad').setAttribute('aria-label', 'Velocidad: ' + conComa(velocidad));
  const caja = $('velocidades');
  caja.replaceChildren(...VELOCIDADES.map(v => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'ficha' + (v === velocidad ? ' elegida' : '');
    b.textContent = conComa(v) + '×';
    b.setAttribute('aria-pressed', String(v === velocidad));
    b.addEventListener('click', () => {
      velocidad = v;
      Pref.poner('velocidad', v);
      audio.defaultPlaybackRate = v;
      audio.playbackRate = v;
      vibrar(8);
      pintarVelocidad();
      setTimeout(cerrarHojas, 160);
    });
    return b;
  }));
}
$('b-velocidad').addEventListener('click', () => abrirHoja('h-velocidad'));

$('b-ajustes').addEventListener('click', () => { Sueno.pintar(); abrirHoja('h-ajustes'); });
$('b-letra-menos').addEventListener('click', () => { letra = Math.max(0, letra - 1); Pref.poner('letra', letra); aplicarLetra(); });
$('b-letra-mas').addEventListener('click', () => { letra = Math.min(LETRAS.length - 1, letra + 1); Pref.poner('letra', letra); aplicarLetra(); });
if ($('c-despierta')) {
  if (!Despierta.soportado()) {
    const f = $('fila-despierta');
    if (f) f.hidden = true;
  } else {
    $('c-despierta').checked = Pref.leer('mantenerEncendida', true);
    $('c-despierta').addEventListener('change', e => {
      Pref.poner('mantenerEncendida', e.target.checked);
      Despierta.actualizar();
    });
  }
}
$('c-saltos').checked = Pref.leer('verSaltos', true);
document.body.classList.toggle('limpio', !$('c-saltos').checked);
$('c-saltos').addEventListener('change', e => {
  Pref.poner('verSaltos', e.target.checked);
  document.body.classList.toggle('limpio', !e.target.checked);
});

$('b-acerca').addEventListener('click', () => abrirHoja('h-acerca'));
$('b-cita').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText($('cita').textContent.trim());
    $('b-cita').textContent = 'Cita copiada';
  } catch (e) {
    $('b-cita').textContent = 'No se pudo copiar';
  }
  setTimeout(() => { $('b-cita').textContent = 'Copiar cita'; }, 2200);
});

// Atajos de teclado (iPad con teclado, tableta Android o computador).
document.addEventListener('keydown', e => {
  if (!L || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return;
  if (e.code === 'Space' && !/BUTTON|SUMMARY/.test(e.target.tagName)) {
    e.preventDefault();
    alternar();
  } else if (e.key === 'ArrowLeft') {
    e.preventDefault();
    saltar(-SALTO);
  } else if (e.key === 'ArrowRight') {
    e.preventDefault();
    saltar(SALTO);
  } else if (e.key === '[' || e.key === ']') {
    const idx = VELOCIDADES.indexOf(velocidad);
    const sig = clamp((idx < 0 ? 1 : idx) + (e.key === ']' ? 1 : -1), 0, VELOCIDADES.length - 1);
    velocidad = VELOCIDADES[sig];
    Pref.poner('velocidad', velocidad);
    audio.defaultPlaybackRate = velocidad;
    audio.playbackRate = velocidad;
    pintarVelocidad();
    aviso('Velocidad: ' + conComa(velocidad) + '×', 1400);
  }
});

// Al volver a la app (pantalla desbloqueada, otra app), se pone al dia.
document.addEventListener('visibilitychange', () => {
  if (document.hidden) { Despierta.soltar(); guardarPosicion(); guardarNotasAhora(); return; }
  if (!L) return;
  sesionDeAudio();
  Despierta.actualizar();
  ui();
  seguir(true);
  if (!audio.paused && !bucle) bucle = requestAnimationFrame(bucleAudio);
});
addEventListener('pagehide', () => { Despierta.soltar(); guardarPosicion(); guardarNotasAhora(); });

// ----------------------------------------------------------------------
//  Arranque, instalación en Android/iOS, Share Target y File Handlers
// ----------------------------------------------------------------------
function enIOS() {
  return /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
}
function enIPad() {
  return /iPad/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
}
function enAndroid() {
  return /Android/i.test(navigator.userAgent);
}
const instalada = () => navigator.standalone === true || matchMedia('(display-mode: standalone)').matches;

const subDisp = $('sub-dispositivo');
if (subDisp) {
  subDisp.textContent = enIPad() ? 'Audiolector en este iPad'
    : enIOS() ? 'Audiolector en este iPhone' : 'Audiolector en este celular';
}

$('instalar').hidden = !(enIOS() && !instalada());

// Instalación nativa de PWA en Android / Chrome (beforeinstallprompt).
let avisoInstalarAndroid = null;
addEventListener('beforeinstallprompt', e => {
  e.preventDefault();
  avisoInstalarAndroid = e;
  if (!enIOS() && !instalada() && !Pref.leer('ocultoInstalarAndroid', false) && $('instalar-android')) {
    $('instalar-android').hidden = false;
  }
});
if ($('b-instalar-android')) {
  $('b-instalar-android').addEventListener('click', async () => {
    if (!avisoInstalarAndroid) return;
    try {
      await avisoInstalarAndroid.prompt();
      await avisoInstalarAndroid.userChoice;
    } catch (e) { /* cancelado */ }
    avisoInstalarAndroid = null;
    $('instalar-android').hidden = true;
  });
}
if ($('b-cerrar-instalar-android')) {
  $('b-cerrar-instalar-android').addEventListener('click', () => {
    Pref.poner('ocultoInstalarAndroid', true);
    $('instalar-android').hidden = true;
  });
}
addEventListener('appinstalled', () => {
  avisoInstalarAndroid = null;
  if ($('instalar-android')) $('instalar-android').hidden = true;
  aviso('Audiolector quedó instalado en este dispositivo.');
});

// Recibe archivos compartidos hacia Audiolector en Android (share_target -> sw.js -> ?compartido=1).
async function consumirCompartido() {
  if (!('caches' in window)) return false;
  try {
    const c = await caches.open(CACHE_COMPARTIDO);
    const req = new Request('./_compartido');
    const res = await c.match(req);
    if (!res) return false;
    await c.delete(req);
    const blob = await res.blob();
    const nombre = decodeURIComponent(res.headers.get('X-Nombre-Archivo') || 'lectura.zip');
    const archivo = new File([blob], nombre, {type: blob.type || 'application/octet-stream'});
    await agregar(archivo);
    return true;
  } catch (e) { return false; }
}

// Apertura directa desde Archivos / Drive con "Abrir con Audiolector" (file_handlers).
if ('launchQueue' in window && window.launchQueue && typeof window.launchQueue.setConsumer === 'function') {
  window.launchQueue.setConsumer(async params => {
    if (!params || !Array.isArray(params.files) || !params.files.length) return;
    for (const handle of params.files) {
      try {
        const archivo = await handle.getFile();
        if (archivo) await agregar(archivo);
      } catch (e) { /* archivo no disponible */ }
    }
  });
}

Tema.iniciar();
$('version').textContent = `Audiolector para el celular, versión ${VERSION}`;
pintarVelocidad();
pintarZoom();
pintarControlesVista();
aplicarLetra();
Sueno.pintar();

(async () => {
  const params = new URLSearchParams(location.search);
  const compartido = params.get('compartido') === '1';
  const accion = params.get('accion') || '';
  if (compartido || accion) {
    params.delete('compartido');
    params.delete('accion');
    const qs = params.toString();
    history.replaceState(null, '', location.pathname + (qs ? '?' + qs : '') + location.hash);
  }
  await pintarBiblioteca();
  if (compartido) await consumirCompartido();
  else if (accion === 'continuar' && todasLasLecturas.length) {
    const sig = todasLasLecturas.find(f => !f.terminada) || todasLasLecturas[0];
    if (sig) abrirLectura(sig.id);
  } else if (accion === 'agregar') {
    const b = $('b-agregar');
    if (b) b.scrollIntoView({block: 'center', behavior: 'smooth'});
    aviso('Toca «Agregar lectura» para elegir el archivo.');
  }
})();
if (history.state && history.state.lector) history.replaceState(null, '');

async function buscarActualizacionManual() {
  const btn = $('b-buscar-actualizacion');
  if (!('serviceWorker' in navigator)) {
    aviso('Este navegador no admite actualizaciones automáticas.');
    return;
  }
  if (btn) { btn.disabled = true; btn.textContent = 'Buscando…'; }
  try {
    const reg = await navigator.serviceWorker.getRegistration();
    if (!reg) {
      aviso('Abre la app con internet para activar las actualizaciones.');
      return;
    }
    await reg.update();
    if (reg.waiting) {
      aviso('Actualizando… tus lecturas se conservan.');
      location.reload();
      return;
    }
    if (reg.installing) {
      const nuevo = reg.installing;
      aviso('Descargando versión nueva… tus lecturas se conservan.', 4000);
      nuevo.addEventListener('statechange', () => {
        if (nuevo.state === 'activated' || (nuevo.state === 'installed' && navigator.serviceWorker.controller)) {
          location.reload();
        }
      });
      return;
    }
    aviso(`Ya tienes la última versión (${VERSION}).`);
  } catch (e) {
    aviso('No pude comprobar actualizaciones. Revisa tu conexión a internet.');
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = 'Buscar actualización'; }
  }
}

if ($('b-buscar-actualizacion')) $('b-buscar-actualizacion').addEventListener('click', buscarActualizacionManual);
if ($('b-exportar-respaldo')) $('b-exportar-respaldo').addEventListener('click', exportarRespaldo);
if ($('b-restaurar-respaldo') && $('elegir-respaldo')) {
  $('b-restaurar-respaldo').addEventListener('click', () => $('elegir-respaldo').click());
  $('elegir-respaldo').addEventListener('change', async e => {
    const archivo = e.target.files && e.target.files[0];
    e.target.value = '';
    if (!archivo) return;
    cerrarHojas();
    try {
      const d = JSON.parse((await archivo.text()).replace(/^\uFEFF/, ''));
      await restaurarRespaldo(d);
    } catch (err) {
      aviso('No pude leer ese archivo de respaldo.');
    }
  });
}
if ($('b-actualizar-app')) {
  $('b-actualizar-app').addEventListener('click', () => location.reload());
}

if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' ||
                                     location.hostname === '127.0.0.1')) {
  navigator.serviceWorker.register('sw.js').catch(() => { /* sin uso sin conexion */ });
  // Cuando llega una version nueva de la app, nunca interrumpe una importacion,
  // una nota abierta ni el audio sonando; las lecturas en IndexedDB se conservan siempre.
  const habia = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (!habia) return;
    actualizacionPendiente = true;
    const ocupado = importando || (L && !audio.paused) || !!document.querySelector('.hojita:not([hidden])');
    if (!ocupado) location.reload();
    else mostrarAvisoActualizacion();
  });
}

// Para las pruebas automaticas.
window.Audiolector = {
  get lectura() { return L; },
  get vista() { return vistaLector; },
  audio, cualSuena, irA, irAFrase, BD, abrirIndice, indiceDeBloques, unirNotas, aMarkdown,
  Tema, Sueno, Despierta, exportarRespaldo, restaurarRespaldo, ponerVista, seleccionarFrasesPdf,
};
