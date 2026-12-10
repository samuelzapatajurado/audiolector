'use strict';
// Guarda la app en el telefono para que abra sin internet.
//
// Las lecturas no pasan por aqui: viven en IndexedDB. Solo si el audio
// guardado no se deja reproducir directamente, la app lo pide como
// "medio/<id>/audio.mp3" y este archivo se lo entrega por pedazos (como un
// servidor de verdad), sacandolo de lo guardado en el telefono.
//
// Tambien recibe archivos compartidos hacia la app (share_target en Android:
// POST ./compartir) y los deja un instante en una cache aparte para que app.js
// los importe al abrir.
//
// Al cambiar cualquier archivo de la app, subir VERSION: asi el telefono se
// baja la nueva la proxima vez que la abra con internet.
const VERSION = 'audiolector-celular-1.0.0-6';
const CACHE_COMPARTIDO = 'audiolector-compartido';
const APP = ['./', 'index.html', 'estilo.css', 'zip.js', 'app.js', 'manifest.webmanifest',
             'iconos/icono-180.png', 'iconos/icono-192.png', 'iconos/icono-512.png', 'iconos/icono-maskable-512.png',
             'fonts/newsreader-latin.woff2', 'fonts/newsreader-latin-ext.woff2'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(VERSION)
    .then(c => c.addAll(APP.map(u => new Request(u, {cache: 'reload'}))))
    .then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys()
    .then(ks => Promise.all(
      ks.filter(k => k.startsWith('audiolector-') && k !== VERSION && k !== CACHE_COMPARTIDO)
        .map(k => caches.delete(k))
    ))
    .then(() => self.clients.claim()));
});

self.addEventListener('fetch', e => {
  const req = e.request;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  const base = new URL(self.registration.scope).pathname;
  const ruta = url.pathname.startsWith(base) ? url.pathname.slice(base.length) : url.pathname.replace(/^\/+/, '');
  if (req.method === 'POST' && ruta === 'compartir') {
    e.respondWith(recibirCompartido(req));
    return;
  }
  if (req.method !== 'GET') return;
  if (ruta.startsWith('medio/')) {
    e.respondWith(medio(req, decodeURIComponent(ruta.split('/')[1] || '')));
    return;
  }
  e.respondWith(desdeLaCopia(req));
});

async function recibirCompartido(req) {
  try {
    const form = await req.formData();
    let archivo = form.get('archivo');
    if (!(archivo instanceof Blob)) {
      for (const v of form.values()) {
        if (v instanceof Blob) { archivo = v; break; }
      }
    }
    if (archivo instanceof Blob) {
      const c = await caches.open(CACHE_COMPARTIDO);
      const nombre = encodeURIComponent((archivo.name || 'lectura.zip').slice(0, 180));
      const tipo = archivo.type || 'application/octet-stream';
      await c.put(new Request(new URL('./_compartido', self.registration.scope)), new Response(archivo, {
        headers: {'Content-Type': tipo, 'X-Nombre-Archivo': nombre},
      }));
      return Response.redirect(new URL('./?compartido=1', self.registration.scope), 303);
    }
  } catch (err) { /* vuelve a la app sin romper */ }
  return Response.redirect(new URL('./', self.registration.scope), 303);
}

async function desdeLaCopia(req) {
  const c = await caches.open(VERSION);
  let r = await c.match(req, {ignoreSearch: true});
  if (!r && req.mode === 'navigate') r = await c.match('index.html') || await c.match('./');
  if (r) return r;
  try {
    return await fetch(req);
  } catch (err) {
    return new Response('Sin conexión', {status: 503, headers: {'Content-Type': 'text/plain; charset=utf-8'}});
  }
}

function audioGuardado(id) {
  return new Promise((ok, mal) => {
    const p = indexedDB.open('audiolector', 2);       // la misma version que app.js
    // Igual que en app.js: si se abre aqui primero, queda bien armada.
    p.onupgradeneeded = () => {
      const b = p.result;
      if (!b.objectStoreNames.contains('lecturas')) b.createObjectStore('lecturas', {keyPath: 'id'});
      if (!b.objectStoreNames.contains('contenidos')) b.createObjectStore('contenidos', {keyPath: 'id'});
      if (!b.objectStoreNames.contains('archivos')) b.createObjectStore('archivos');
      if (!b.objectStoreNames.contains('notas')) b.createObjectStore('notas', {keyPath: 'id'});
    };
    p.onsuccess = () => {
      const b = p.result;
      const r = b.transaction('archivos').objectStore('archivos').get(id + '/audio');
      r.onsuccess = () => { ok(r.result || null); b.close(); };
      r.onerror = () => { mal(r.error); b.close(); };
    };
    p.onerror = () => mal(p.error);
  });
}

// El audio por pedazos: el reproductor pide "bytes=desde-hasta" para poder saltar.
async function medio(req, id) {
  let blob = null;
  try { blob = await audioGuardado(id); } catch (err) { blob = null; }
  if (!blob) return new Response('', {status: 404});
  const total = blob.size, tipo = blob.type || 'audio/mpeg';
  const rango = req.headers.get('range');
  const m = rango && /bytes=(\d*)-(\d*)/.exec(rango);
  if (!m || (m[1] === '' && m[2] === '')) {
    return new Response(blob, {status: 200, headers: {
      'Content-Type': tipo, 'Content-Length': String(total), 'Accept-Ranges': 'bytes'}});
  }
  let ini, fin;
  if (m[1] === '') {             // los ultimos N bytes
    ini = Math.max(0, total - Number(m[2]));
    fin = total - 1;
  } else {
    ini = Number(m[1]);
    fin = m[2] === '' ? total - 1 : Math.min(Number(m[2]), total - 1);
  }
  if (ini >= total || ini > fin) {
    return new Response('', {status: 416, headers: {'Content-Range': `bytes */${total}`}});
  }
  return new Response(blob.slice(ini, fin + 1, tipo), {status: 206, headers: {
    'Content-Type': tipo, 'Content-Length': String(fin - ini + 1), 'Content-Range': `bytes ${ini}-${fin}/${total}`,
    'Accept-Ranges': 'bytes'}});
}
