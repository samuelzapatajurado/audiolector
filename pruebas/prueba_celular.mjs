// Prueba de la app del celular (carpeta celular/) en Chrome sin ventana.
//
// Arma los paquetes de las dos muestras de esta carpeta con audiolector.py,
// sirve la app en localhost, abre Chrome en modo headless (no aparece nada en
// la pantalla) con la vista de un iPhone y la maneja por el protocolo de
// DevTools: agrega las lecturas, reproduce (sin sonido), revisa que el
// resaltado caiga en la frase que suena, en el texto y en la pagina, apaga el
// servidor y comprueba que todo siga funcionando sin conexion.
//
// Uso, con Node 22 o mas nuevo (trae WebSocket):
//
//     node pruebas\prueba_celular.mjs CARPETA_DE_FOTOS
//
// Variables: CHROME (ruta de chrome.exe) y AUDIOLECTOR_PYTHON (el Python del motor).

import {spawn, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const RAIZ = path.resolve(AQUI, '..');
const APP = path.join(RAIZ, 'celular');
const CHROME = process.env.CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const PYTHON = process.env.AUDIOLECTOR_PYTHON || 'C:\\Herramientas\\audiolector\\.venv\\Scripts\\python.exe';
const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) ' +
               'Version/18.5 Mobile/15E148 Safari/604.1';
const FOTOS = path.resolve(process.argv[2] || path.join(os.tmpdir(), 'audiolector_fotos_celular'));
const TEMPORAL = fs.mkdtempSync(path.join(os.tmpdir(), 'audiolector_celular_'));
const espera = ms => new Promise(r => setTimeout(r, ms));
let malas = 0;

function decir(...a) { console.log(...a); }
function revisar(cond, que) {
  if (cond) decir('  bien ', que);
  else { malas++; decir('  MAL  ', que); }
}

// ------------------------------------------------------------ paquetes
function paquete(muestra) {
  const destino = path.join(TEMPORAL, 'paquetes');
  const r = spawnSync(PYTHON, ['-X', 'utf8', path.join(RAIZ, 'audiolector.py'), path.resolve(AQUI, muestra),
                               '--paquete', destino], {encoding: 'utf8', windowsHide: true});
  if (r.status !== 0) throw new Error(`No se armó el paquete de ${muestra}: ${r.stderr || r.stdout}`);
  return r.stdout.trim().split(/\r?\n/).pop();
}

// Una copia del paquete comprimido de nuevo (como si alguien lo volviera a
// zipear), para probar que la app tambien lo abre.
function recomprimido(origen) {
  const destino = path.join(TEMPORAL, 'recomprimido.zip');
  const codigo = 'import sys, zipfile\n' +
    'with zipfile.ZipFile(sys.argv[1]) as a, zipfile.ZipFile(sys.argv[2], "w", zipfile.ZIP_DEFLATED) as b:\n' +
    '    for i in a.infolist(): b.writestr(i.filename, a.read(i.filename))\n';
  const r = spawnSync(PYTHON, ['-c', codigo, origen, destino], {encoding: 'utf8', windowsHide: true});
  if (r.status !== 0) throw new Error('No se recomprimió: ' + r.stderr);
  return destino;
}

// ------------------------------------------------------------ servidor
const TIPOS = {'.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8',
               '.css': 'text/css; charset=utf-8', '.webmanifest': 'application/manifest+json',
               '.png': 'image/png', '.json': 'application/json', '.svg': 'image/svg+xml',
               '.woff2': 'font/woff2'};
const pedidos = [];
const conexiones = new Set();
const servidor = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://localhost');
  pedidos.push(url.pathname);
  let ruta = decodeURIComponent(url.pathname);
  if (ruta.endsWith('/')) ruta += 'index.html';
  const archivo = path.join(APP, ruta);
  if (!archivo.startsWith(APP) || !fs.existsSync(archivo) || fs.statSync(archivo).isDirectory()) {
    res.writeHead(404); res.end('no'); return;
  }
  res.writeHead(200, {'Content-Type': TIPOS[path.extname(archivo)] || 'application/octet-stream',
                      'Cache-Control': 'no-cache'});
  fs.createReadStream(archivo).pipe(res);
});
servidor.on('connection', s => { conexiones.add(s); s.on('close', () => conexiones.delete(s)); });

function apagarServidor() {
  return new Promise(ok => { servidor.close(() => ok()); for (const s of conexiones) s.destroy(); });
}

// ------------------------------------------------------------ DevTools
class CDP {
  constructor(url) {
    this.ws = new WebSocket(url);
    this.n = 0;
    this.pend = new Map();
    this.oyentes = [];
  }
  abrir() {
    return new Promise((ok, mal) => {
      this.ws.onopen = () => ok();
      this.ws.onerror = e => mal(e);
      this.ws.onmessage = m => {
        const d = JSON.parse(m.data);
        if (d.id && this.pend.has(d.id)) {
          const {ok: bien, mal: falla} = this.pend.get(d.id);
          this.pend.delete(d.id);
          if (d.error) falla(new Error(`${d.error.message} ${d.error.data || ''}`)); else bien(d.result);
        } else if (d.method) for (const f of this.oyentes) f(d);
      };
    });
  }
  send(method, params = {}, sessionId) {
    const id = ++this.n;
    this.ws.send(JSON.stringify({id, method, params, sessionId}));
    return new Promise((ok, mal) => this.pend.set(id, {ok, mal}));
  }
}

async function abrirChrome() {
  const perfil = path.join(TEMPORAL, 'perfil');
  const chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${perfil}`,
    '--mute-audio', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
    '--disable-background-networking', '--disable-sync', '--disable-component-update', 'about:blank'],
  {stdio: 'ignore', windowsHide: true});
  const archivo = path.join(perfil, 'DevToolsActivePort');
  for (let i = 0; i < 100 && !fs.existsSync(archivo); i++) await espera(100);
  const [puerto, ruta] = fs.readFileSync(archivo, 'utf8').trim().split(/\r?\n/);
  const cdp = new CDP(`ws://127.0.0.1:${puerto}${ruta}`);
  await cdp.abrir();
  return {chrome, cdp};
}

// ------------------------------------------------------------ la prueba
async function main() {
  fs.mkdirSync(FOTOS, {recursive: true});
  // La muestra en ingles, copiada con una nota hecha en el PC (notas.json): el paquete la lleva.
  const COPIA = path.join(TEMPORAL, 'muestras', 'articulo_ambientes_virtuales');
  fs.cpSync(path.join(AQUI, 'articulo_ambientes_virtuales'), COPIA, {recursive: true});
  const piezas = JSON.parse(fs.readFileSync(path.join(COPIA, 'visor_datos.json'), 'utf8')).piezas;
  const frasesK = piezas.filter(p => p.tipo !== 'omitido').flatMap(p => p.frases.map(f => f.texto));
  const NOTA_PC = {id: 'notapc1', k0: 1, o0: 0, k1: 1, o1: 14, cita: frasesK[1].slice(0, 14).trim(), color: 'verde',
                   estilo: 'resaltado', nota: 'del PC', creada: 1, editada: 1};
  fs.writeFileSync(path.join(COPIA, 'notas.json'), JSON.stringify({version: 1, guardado: 1, notas: [NOTA_PC]}));
  // Y una etiqueta puesta en el PC: el paquete tambien la lleva.
  const lecturaJson = path.join(COPIA, 'lectura.json');
  fs.writeFileSync(lecturaJson, JSON.stringify(Object.assign(JSON.parse(fs.readFileSync(lecturaJson, 'utf8')),
                                                             {etiquetas: ['Del PC']})));
  const ingles = paquete(COPIA);
  const espanol = paquete('resolucion_1784_anexo_2');
  decir('paquetes:', path.basename(ingles), '|', path.basename(espanol));

  await new Promise(ok => servidor.listen(0, '127.0.0.1', ok));
  const BASE = `http://localhost:${servidor.address().port}/`;
  const {chrome, cdp} = await abrirChrome();
  const {targetInfos} = await cdp.send('Target.getTargets');
  const pagina = targetInfos.find(t => t.type === 'page');
  const {sessionId} = await cdp.send('Target.attachToTarget', {targetId: pagina.targetId, flatten: true});
  const P = (m, p) => cdp.send(m, p, sessionId);

  const errores = [], urls = [];
  cdp.oyentes.push(d => {
    if (d.sessionId !== sessionId) return;
    if (d.method === 'Runtime.exceptionThrown') errores.push(d.params.exceptionDetails.exception?.description ||
                                                             d.params.exceptionDetails.text);
    if (d.method === 'Runtime.consoleAPICalled' && d.params.type === 'error') {
      errores.push(d.params.args.map(a => a.value ?? a.description).join(' '));
    }
    if (d.method === 'Log.entryAdded' && d.params.entry.level === 'error') errores.push(d.params.entry.text);
    if (d.method === 'Network.requestWillBeSent') urls.push(d.params.request.url);
  });
  await P('Runtime.enable');
  await P('Log.enable');
  await P('Network.enable');
  await P('Page.enable');
  await P('Emulation.setDeviceMetricsOverride', {width: 390, height: 844, deviceScaleFactor: 3, mobile: true});
  await P('Emulation.setTouchEmulationEnabled', {enabled: true, maxTouchPoints: 5});
  await P('Emulation.setUserAgentOverride', {userAgent: IPHONE, platform: 'iPhone'});
  await P('Emulation.setEmulatedMedia', {features: [{name: 'prefers-color-scheme', value: 'light'}]});

  async function js(expr, gesto = false) {
    const r = await P('Runtime.evaluate', {expression: expr, awaitPromise: true, returnByValue: true, userGesture: gesto});
    if (r.exceptionDetails) throw new Error('JS: ' + (r.exceptionDetails.exception?.description || r.exceptionDetails.text));
    return r.result.value;
  }
  async function hasta(expr, ms = 15000, que = expr) {
    const fin = Date.now() + ms;
    while (Date.now() < fin) {
      try { if (await js(expr)) return true; } catch (e) { /* todavia cargando */ }
      await espera(200);
    }
    throw new Error('No pasó a tiempo: ' + que);
  }
  async function ir(url) {
    await P('Page.navigate', {url});
    await hasta('document.readyState === "complete" && !!window.Audiolector', 20000, 'carga de ' + url);
  }
  async function foto(nombre) {
    await espera(450);
    const r = await P('Page.captureScreenshot', {format: 'png'});
    fs.writeFileSync(path.join(FOTOS, nombre), Buffer.from(r.data, 'base64'));
    decir('  foto:', nombre);
  }
  async function elegir(ruta) {
    const {root} = await P('DOM.getDocument', {depth: 1});
    const {nodeId} = await P('DOM.querySelector', {nodeId: root.nodeId, selector: '#elegir'});
    await P('DOM.setFileInputFiles', {files: [ruta], nodeId});
  }
  const cuantas = () => js('document.querySelectorAll("#lista .tarjeta").length');
  const toast = () => js('document.getElementById("toast").textContent');

  // El estado del resaltado: que frase suena, cual esta marcada y donde.
  const ESTADO = `(() => {
    const A = window.Audiolector, L = A.lectura, a = A.audio;
    const k = A.cualSuena((L.armado ? a.currentTime : L.pos) * 1000);
    const f = L.F[k] || {};
    const marcada = document.querySelector('.f.suena');
    const vis = el => { const r = el.getBoundingClientRect(); return {top: r.top, bottom: r.bottom, left: r.left, right: r.right}; };
    const hoja = vis(document.getElementById('hoja')), caja = vis(document.getElementById('texto-caja'));
    const renglones = [...document.querySelectorAll('#marco .renglon')].filter(d => d.style.display !== 'none');
    const r0 = renglones[0] ? vis(renglones[0]) : null;
    const s = marcada ? vis(marcada) : null;
    return {
      t: L.armado ? a.currentTime : L.pos, paused: a.paused, k, actual: L.actual,
      marcada: marcada ? +marcada.dataset.n : null, pagina: L.pagina, fpag: f.pag,
      lineas: (f.lin || []).length, renglones: renglones.length,
      bienPuestos: renglones.every((d, i) => f.lin && Math.abs(parseFloat(d.style.left) - f.lin[i][0] / 10) < 0.01 &&
                                             Math.abs(parseFloat(d.style.top) - f.lin[i][1] / 10) < 0.01),
      renglonVisible: !!r0 && r0.top >= hoja.top - 1 && r0.bottom <= hoja.bottom + 1 && r0.left >= hoja.left - 1 && r0.right <= hoja.right + 1,
      textoVisible: !!s && s.top >= caja.top - 1 && s.top <= caja.bottom,
      zoom: document.getElementById('marco').offsetWidth / document.getElementById('hoja').clientWidth,
    };
  })()`;

  decir('\n1. Abre y queda guardada para usarse sin conexión');
  await ir(BASE);
  await hasta('navigator.serviceWorker.ready.then(() => true)', 15000, 'service worker');
  await ir(BASE);             // la segunda vez ya la controla el service worker
  revisar(await js('!!navigator.serviceWorker.controller'), 'el service worker controla la página');
  revisar(await js('caches.keys().then(k => k.some(x => x.startsWith("audiolector-")))'), 'la app quedó en la caché');
  revisar(await js('!document.getElementById("vacia").hidden'), 'sin lecturas: se ven los pasos');
  revisar(await js('!document.getElementById("instalar").hidden'), 'en Safari del iPhone: aviso de cómo instalarla');
  await foto('1_vacia.png');

  decir('\n2. Agregar lecturas desde el selector de archivos');
  await elegir(ingles);
  await hasta('document.querySelectorAll("#lista .tarjeta").length === 1', 20000, 'primera lectura');
  await elegir(espanol);
  await hasta('document.querySelectorAll("#lista .tarjeta").length === 2', 20000, 'segunda lectura');
  revisar(await cuantas() === 2, 'dos lecturas en la lista');
  revisar(/Lista para oír/.test(await toast()), 'aviso: lista para oír');
  await hasta('[...document.querySelectorAll(".mini img")].every(i => i.complete && i.naturalWidth > 0)', 5000, 'miniaturas');
  await foto('2_lista.png');

  decir('\n3. Abrir la lectura en inglés y reproducir');
  await js(`[...document.querySelectorAll('.tarjeta')].find(t => /virtual/.test(t.textContent)).querySelector('.abrir').click()`);
  await hasta('document.body.classList.contains("en-lector") && document.querySelectorAll("#texto .f").length > 0');
  await hasta('document.getElementById("pagina").complete && document.getElementById("pagina").naturalWidth > 0', 8000, 'página');
  revisar(await js('navigator.mediaSession.metadata && navigator.mediaSession.metadata.title') ===
          'The use of virtual environments to prevent or treat behavioral addictions: A systematic review',
          'la pantalla de bloqueo tendrá el título');
  await foto('3_lector_detenido.png');
  await js('document.getElementById("b-play").click()', true);
  await hasta('!window.Audiolector.audio.paused && window.Audiolector.audio.currentTime > 3.5', 15000, 'que suene');
  await espera(900);
  let e = await js(ESTADO);
  decir('   ', JSON.stringify(e));
  revisar(e.t > 3, 'el audio avanza');
  revisar(e.actual === e.k && e.marcada === e.k, 'en el texto está marcada la frase que suena');
  revisar(e.pagina === e.fpag && e.renglones === e.lineas && e.bienPuestos, 'en la página, los renglones de esa frase');
  revisar(e.renglonVisible, 'el renglón resaltado se ve en la página');
  revisar(e.textoVisible, 'la frase marcada se ve en el texto');
  revisar(e.zoom > 1.8, `la página se acerca a la columna (x${e.zoom.toFixed(2)})`);
  revisar(await js('document.body.classList.contains("sonando")'), 'el botón muestra pausa');
  await foto('4_lector_sonando.png');

  decir('\n3b. La página agrandada al máximo no tapa los controles');
  await js(`localStorage.setItem('audiolector.altoHoja', '0.97'); window.dispatchEvent(new Event('resize'))`);
  await espera(700);
  const capas = await js(`(() => {
    const t = document.getElementById('texto-caja').getBoundingClientRect(), m = document.getElementById('mandos').getBoundingClientRect();
    const p = document.getElementById('b-play').getBoundingClientRect();
    const arriba = document.elementFromPoint(p.left + p.width / 2, p.top + p.height / 2);
    const alto = s => Math.round(document.querySelector(s).getBoundingClientRect().height);
    return {textoAbajo: t.bottom, mandosArriba: m.top, altoTexto: t.height, playLibre: !!arriba && !!arriba.closest('#b-play'),
            altos: ['.barra', '.cuerpo', '#vista-hoja', '#asa', '.vista-texto', '#mandos'].map(alto).join(' ')};
  })()`);
  decir('   ', JSON.stringify(capas));
  revisar(capas.textoAbajo <= capas.mandosArriba + 1 && capas.altoTexto >= 130 && capas.playLibre,
          'el texto queda arriba de los controles, con alto mínimo, y el botón se puede tocar');
  await foto('4b_pagina_grande.png');
  await js(`localStorage.setItem('audiolector.altoHoja', '0.42'); window.dispatchEvent(new Event('resize'))`);
  await espera(500);

  decir('\n4. Saltar a la página 2 (el párrafo sigue en la otra columna y la otra página)');
  const k2 = await js('window.Audiolector.lectura.F.findIndex(f => f.pag === 2)');
  await js(`window.Audiolector.irAFrase(${k2})`);
  await espera(1600);
  e = await js(ESTADO);
  decir('   ', JSON.stringify(e));
  revisar(e.pagina === 2 && e.fpag === 2, 'muestra la página 2');
  revisar(e.marcada === e.k && e.bienPuestos && e.renglonVisible, 'resalta y se ve el renglón en la página 2');
  await foto('5_pagina_2.png');

  decir('\n4b. El índice: títulos con sus páginas y la tira de páginas');
  await js('document.getElementById("b-indice").click()', true);
  await hasta('document.getElementById("h-indice").classList.contains("visible")');
  await hasta('[...document.querySelectorAll("#tira .mini-pag img")].some(i => i.complete && i.naturalWidth > 0)', 8000,
              'miniaturas de la tira');
  await espera(400);
  const ind = await js(`(() => {
    const L = window.Audiolector.lectura, h = document.getElementById('h-indice').getBoundingClientRect();
    const aqui = document.querySelector('#titulos li.aqui'), esta = document.querySelector('#tira .mini-pag.esta');
    const desdeBloques = window.Audiolector.indiceDeBloques(L.bloques, L.F);
    return {titulos: L.indice.length, filas: document.querySelectorAll('#titulos li[data-k]').length,
            minis: document.querySelectorAll('#tira .mini-pag').length, paginas: Object.keys(L.paginas).length,
            aqui: aqui ? +aqui.dataset.k : null, esperado: (() => { let r = -1; L.indice.forEach((s, k) => {
              if (s.n <= L.actual && L.actual <= s.hasta) r = k; }); return r; })(),
            esta: esta ? +esta.dataset.p : null, pagina: L.pagina, delPaquete: L.indice.every(s => s.pi > 0),
            mismos: desdeBloques.length === L.indice.length, cabe: h.top >= 0 && h.bottom <= innerHeight + 1,
            anchoTira: document.getElementById('tira').scrollWidth > document.getElementById('tira').clientWidth};
  })()`);
  decir('   ', JSON.stringify(ind));
  revisar(ind.titulos >= 1 && ind.filas === ind.titulos && ind.delPaquete, `lista los títulos que trae el paquete (${ind.titulos})`);
  revisar(ind.mismos, 'a un paquete de antes se le arma el mismo número de títulos');
  revisar(ind.minis === ind.paginas, `la tira tiene las ${ind.paginas} páginas`);
  revisar(ind.aqui === ind.esperado && ind.esta === ind.pagina, 'marca la sección y la página que suenan');
  revisar(ind.cabe, 'el panel cabe en la pantalla');
  await foto('5b_indice.png');
  const elegido = await js(`(() => { const L = window.Audiolector.lectura;
    const k = Math.max(0, L.indice.length - 2); document.querySelector('#titulos li[data-k="' + k + '"]').click(); return L.indice[k].n; })()`, true);
  await espera(900);
  const trasTitulo = await js(`({actual: window.Audiolector.lectura.actual, cerrado: !document.getElementById('h-indice').classList.contains('visible')})`);
  revisar(trasTitulo.actual === elegido && trasTitulo.cerrado, 'tocar un título lleva a su primera frase y cierra el índice');
  await js('document.getElementById("b-indice").click()', true);
  await hasta('document.getElementById("h-indice").classList.contains("visible")');
  const pag1 = await js(`(() => { const b = document.querySelector('#tira .mini-pag'); b.click(); return +b.dataset.p; })()`, true);
  await espera(900);
  revisar(await js('window.Audiolector.lectura.F[window.Audiolector.lectura.actual].pag') === pag1,
          `tocar la página ${pag1} de la tira lleva a ella`);

  decir('\n5. Tocar una frase del texto la hace sonar');
  const destino = await js(`(() => { const s = [...document.querySelectorAll('#texto .f[data-n]')][3]; s.click(); return +s.dataset.n; })()`, true);
  await espera(1200);
  e = await js(ESTADO);
  revisar(e.k === destino || e.k === destino + 1, `salta a la frase ${destino} (suena la ${e.k})`);

  decir('\n5b. Notas: resaltar, anotar, la lista, enviar al PC y juntar las del PC');
  await js('window.Audiolector.audio.pause()');
  const idLectura = await js('window.Audiolector.lectura.id');
  const notasBD = () => js(`window.Audiolector.BD.notas(${JSON.stringify(idLectura)})`);
  revisar(await js(`(() => { const m = document.querySelector('mark.nota[data-nota="notapc1"]');
    return !!m && m.classList.contains('c-verde') && m.classList.contains('con-nota'); })()`),
          'la nota hecha en el PC viene en el paquete y se ve en el texto');
  revisar(await js('document.getElementById("n-notas").textContent') === '1', 'el botón de notas cuenta 1');
  // Seleccionar el comienzo de la frase k=3, como con las agarraderas del iPhone.
  await js(`(() => { const s = document.querySelector('#texto .f[data-k="3"]'), t = s.firstChild;
    const r = document.createRange(); r.setStart(t, 0); r.setEnd(t, 12);
    const sel = getSelection(); sel.removeAllRanges(); sel.addRange(r); })()`);
  await hasta('!document.getElementById("barrita").hidden', 3000, 'la barrita al seleccionar');
  const barrita = await js(`(() => { const b = document.getElementById('barrita').getBoundingClientRect(),
    m = document.getElementById('mandos').getBoundingClientRect();
    return {encima: b.bottom <= m.top + 1, dentro: b.left >= 0 && b.right <= innerWidth}; })()`);
  revisar(barrita.encima && barrita.dentro, 'la barrita sale encima de los mandos y cabe en la pantalla');
  await foto('5b_barrita.png');
  await js('document.querySelector("#barrita [data-color=azul]").click()', true);
  await espera(300);
  let nb = await notasBD();
  const nueva = nb.find(n => n.id !== 'notapc1');
  revisar(nb.length === 2 && nueva && nueva.k0 === 3 && nueva.o0 === 0 && nueva.o1 === 12 && nueva.color === 'azul',
          'resaltar en azul la guarda en el teléfono con sus frases y letras');
  revisar(await js(`!!document.querySelector('mark.nota.c-azul') && getSelection().isCollapsed &&
                    document.getElementById('barrita').hidden`), 'queda marcada, sin selección y sin barrita');
  // Tocar la marca abre el editor (y no salta el audio).
  const antesT = await js('window.Audiolector.audio.currentTime');
  await js(`document.querySelector('mark.nota[data-nota="${nueva.id}"]').click()`, true);
  await hasta('!document.getElementById("h-nota").hidden', 3000, 'el editor de la nota');
  revisar(Math.abs(await js('window.Audiolector.audio.currentTime') - antesT) < 0.5, 'tocar una marca no salta el audio');
  await js(`(() => { const t = document.getElementById('texto-nota'); t.value = 'Idea para la clase';
    t.dispatchEvent(new Event('input')); })()`);
  await foto('5b_editor_nota.png');
  await js('document.querySelector("#h-nota [data-accion=listo]").click()', true);
  await espera(400);
  nb = await notasBD();
  revisar(nb.find(n => n.id === nueva.id)?.nota === 'Idea para la clase', 'lo escrito queda guardado');
  revisar(await js(`document.querySelector('mark.nota[data-nota="${nueva.id}"].fin').classList.contains('con-nota')`),
          'la marca muestra que tiene nota');
  // La lista.
  await js('document.getElementById("b-notas").click()', true);
  await hasta('document.getElementById("h-notas").classList.contains("visible")');
  const lista = await js(`[...document.querySelectorAll('#lista-notas li[data-nota]')].map(li => li.textContent)`);
  revisar(lista.length === 2 && /del PC/.test(lista[0]) && /Idea para la clase/.test(lista[1]), 'la lista tiene las dos, en orden');
  await foto('5b_lista_notas.png');
  // Enviar al PC: el menú de compartir del iPhone, fingido.
  await js(`(() => { navigator.canShare = () => true;
    navigator.share = async d => { window.__enviado = {nombre: d.files[0].name, texto: await d.files[0].text()}; }; })()`);
  await js('document.getElementById("b-enviar-notas").click()', true);
  await hasta('!!window.__enviado', 3000, 'compartir');
  const enviado = await js('window.__enviado');
  const ej = JSON.parse(enviado.texto);
  revisar(/ \(notas del iPhone\)\.json$/.test(enviado.nombre) && ej.formato === 'audiolector-notas' && ej.id === idLectura &&
          ej.notas.length === 2 && !ej.notas.some(n => 'perdida' in n), `manda "${enviado.nombre}" con las dos notas`);
  await js('document.querySelector("#h-notas [data-cerrar]").click()', true);
  await espera(300);
  // Borrar una: queda como borrada (para que se borre en el PC).
  await js(`document.querySelector('mark.nota[data-nota="${nueva.id}"]').click()`, true);
  await hasta('!document.getElementById("h-nota").hidden', 3000, 'el editor otra vez');
  await js('document.querySelector("#h-nota [data-accion=borrar]").click()', true);
  await espera(400);
  nb = await notasBD();
  revisar(nb.find(n => n.id === nueva.id)?.borrada === true && !(await js(`!!document.querySelector('mark.nota[data-nota="${nueva.id}"]')`)),
          'borrar la quita del texto y la deja marcada como borrada');
  // Del PC llega "(notas del PC).json" con una nota nueva: se elige con Agregar lectura.
  const deljson = path.join(TEMPORAL, 'Lectura (notas del PC).json');
  fs.writeFileSync(deljson, JSON.stringify({formato: 'audiolector-notas', version: 1, id: idLectura, desde: 'pc',
    notas: [NOTA_PC, {...NOTA_PC, id: 'notapc2', k0: 2, k1: 2, o1: 9, cita: frasesK[2].slice(0, 9).trim(), color: 'rojo',
                       nota: '', editada: 5}]}));
  await elegir(deljson);
  await hasta('/Notas juntadas/.test(document.getElementById("toast").textContent)', 5000, 'juntar las del PC');
  revisar(/1 nueva\./.test(await toast()), `aviso: "${await toast()}"`);
  revisar(await js(`!!document.querySelector('mark.nota.c-rojo[data-nota="notapc2"]')`), 'la nota nueva del PC se ve sin recargar');
  revisar((await notasBD()).length === 3, 'en el teléfono quedan las tres (una borrada)');
  await js('document.getElementById("b-play").click()', true);
  await hasta('!window.Audiolector.audio.paused', 5000, 'que siga sonando');

  decir('\n6. Página entera y pausa');
  await js('document.getElementById("b-zoom").click()', true);
  await espera(700);
  e = await js(ESTADO);
  revisar(Math.abs(e.zoom - 1) < 0.02 && e.renglonVisible, 'página entera, con el renglón a la vista');
  await foto('6_pagina_entera.png');
  await js('document.getElementById("b-zoom").click()', true);
  decir('\n6b. Mover el texto: se queda donde lo dejaste, con "Volver a la frase"');
  await js(`(() => { const c = document.getElementById('texto-caja'), s = document.querySelector('.f.suena');
    c.dispatchEvent(new WheelEvent('wheel', {deltaY: 120, bubbles: true}));
    c.scrollTop = s && s.offsetTop > c.scrollHeight / 2 ? 0 : c.scrollHeight; })()`);
  await espera(3500);
  const quieta = await js(`(() => { const c = document.getElementById('texto-caja');
    return {boton: !document.getElementById('b-seguir-texto').hidden, arriba: c.scrollTop}; })()`);
  revisar(quieta.boton, 'pasados 3,5 s sigue el botón "Volver a la frase" (antes se iba solo a los 9 s)');
  await foto('6b_texto_libre.png');
  await js('document.getElementById("b-seguir-texto").click()', true);
  await espera(900);
  e = await js(ESTADO);
  revisar(await js('document.getElementById("b-seguir-texto").hidden') && e.textoVisible,
          'el botón lleva a la frase que suena y se esconde');
  await js('document.getElementById("b-play").click()', true);
  await espera(400);
  const pausaEn = await js('window.Audiolector.audio.currentTime');
  revisar(await js('window.Audiolector.audio.paused'), 'pausa');

  decir('\n6c. Vistas del lector: Solo PDF, Solo texto y Ambos');
  await js('document.getElementById("b-ver-hoja").click()', true);
  await espera(500);
  const soloPdf = await js(`(() => {
    const c = document.querySelector('.cuerpo').getBoundingClientRect();
    const h = document.getElementById('vista-hoja').getBoundingClientRect();
    const t = document.querySelector('.vista-texto').getBoundingClientRect();
    const a = document.getElementById('asa').getBoundingClientRect();
    const m = document.getElementById('mandos').getBoundingClientRect();
    const p = document.getElementById('b-play').getBoundingClientRect();
    const arriba = document.elementFromPoint(p.left + p.width / 2, p.top + p.height / 2);
    return {
      vista: window.Audiolector.vista,
      clase: document.body.classList.contains('solo-hoja'),
      altoHoja: Math.round(h.height), altoCuerpo: Math.round(c.height),
      textoOculto: t.height === 0, asaOculta: a.height === 0,
      sobreMandos: h.bottom <= m.top + 1, playLibre: !!arriba && !!arriba.closest('#b-play'),
    };
  })()`);
  e = await js(ESTADO);
  decir('   soloPdf:', JSON.stringify(soloPdf));
  revisar(soloPdf.vista === 'hoja' && soloPdf.clase && soloPdf.textoOculto && soloPdf.asaOculta &&
          Math.abs(soloPdf.altoHoja - soloPdf.altoCuerpo) <= 2 && soloPdf.sobreMandos && soloPdf.playLibre && e.renglonVisible,
          'Solo PDF oculta el texto, llena todo el cuerpo sobre los mandos y muestra el renglón');
  await foto('6c_solo_pdf.png');
  // Desplazamiento continuo por todas las paginas del PDF
  const scrollPdf = await js(`(async () => {
    const h = document.getElementById('hoja');
    const p2 = document.querySelector('#marco .pag-hoja[data-p="2"]');
    if (!p2) return {sinP2: true};
    const pAntes = window.Audiolector.lectura.pagina;
    h.dispatchEvent(new WheelEvent('wheel', {deltaY: 300, bubbles: true}));
    h.scrollTop = p2.offsetTop + 40;
    await new Promise(r => setTimeout(r, 450));
    const pagDespues = window.Audiolector.lectura.pagina;
    const badge = document.getElementById('n-pagina').textContent;
    const boton = !document.getElementById('b-seguir-hoja').hidden;
    const p2Cargada = p2.querySelector('img').complete && p2.querySelector('img').naturalWidth > 0;
    document.getElementById('b-seguir-hoja').click();
    await new Promise(r => setTimeout(r, 600));
    const volvio = window.Audiolector.lectura.pagina === pAntes && document.getElementById('b-seguir-hoja').hidden;
    return {pAntes, pagDespues, badge, boton, p2Cargada, volvio, totalPags: document.querySelectorAll('#marco .pag-hoja').length};
  })()`, true);
  decir('   scrollPdf:', JSON.stringify(scrollPdf));
  revisar(!scrollPdf.sinP2 && scrollPdf.totalPags >= 2 && scrollPdf.pagDespues === 2 && scrollPdf.badge === 'p. 2' &&
          scrollPdf.boton && scrollPdf.p2Cargada && scrollPdf.volvio,
          'desplazamiento continuo en PDF: baja a la página 2, la carga, muestra "Seguir la voz" y vuelve');
  // Subrayar / resaltar directo sobre el PDF sin duplicados
  const antesNotas = await js('window.Audiolector.lectura.notas.filter(x => !x.borrada).length');
  await js('window.Audiolector.seleccionarFrasesPdf(4, 4)', true);
  await espera(200);
  await js('document.getElementById("b-sel-sig").click()', true);
  await espera(200);
  const selPdfInfo = await js(`(() => ({
    barra: !document.getElementById('barrita').hidden,
    selBarra: !document.getElementById('sel-pdf-barra').hidden,
    texto: document.getElementById('sel-pdf-info').textContent,
    capas: document.querySelectorAll('#marco .sel-pag').length,
  }))()`);
  revisar(selPdfInfo.barra && selPdfInfo.selBarra && selPdfInfo.texto === '2 frases' && selPdfInfo.capas > 0,
          'seleccionar directo en el PDF muestra 2 frases, capa azul y la barrita');
  await foto('6e_sel_pdf.png');
  await js('document.querySelector("#barrita [data-accion=subrayar]").click()', true);
  await espera(300);
  const trasSubPdf = await js(`(() => {
    const viv = window.Audiolector.lectura.notas.filter(x => !x.borrada);
    const ult = viv[viv.length - 1];
    return {
      vivas: viv.length, estilo: ult && ult.estilo,
      enPdf: document.querySelectorAll('#marco .marca-pag.c-sub').length,
      enTexto: document.querySelectorAll('#texto mark.nota.sub').length,
      limpio: document.getElementById('barrita').hidden && document.getElementById('sel-pdf-barra').hidden &&
              document.querySelectorAll('#marco .sel-pag').length === 0,
    };
  })()`);
  revisar(trasSubPdf.vivas === antesNotas + 1 && trasSubPdf.estilo === 'subrayado' &&
          trasSubPdf.enPdf > 0 && trasSubPdf.enTexto > 0 && trasSubPdf.limpio,
          'subrayar desde el PDF guarda una sola nota y la pinta en PDF y texto');
  // Volver a marcar el mismo rango no crea duplicados: actualiza la existente
  await js('window.Audiolector.seleccionarFrasesPdf(4, 5)', true);
  await espera(150);
  await js('document.querySelector("#barrita [data-color=amarillo]").click()', true);
  await espera(300);
  const sinDup = await js(`(() => {
    const viv = window.Audiolector.lectura.notas.filter(x => !x.borrada);
    const ult = viv[viv.length - 1];
    return {vivas: viv.length, estilo: ult && ult.estilo, color: ult && ult.color, id: ult && ult.id};
  })()`);
  revisar(sinDup.vivas === antesNotas + 1 && sinDup.estilo === 'resaltado' && sinDup.color === 'amarillo',
          'marcar de nuevo el mismo rango en el PDF actualiza la nota sin duplicarla');
  // Limpiar esa nota de prueba para no alterar el conteo de las secciones siguientes
  await js(`(() => {
    const L = window.Audiolector.lectura;
    L.notas = L.notas.filter(n => n.id !== ${JSON.stringify(sinDup.id)});
    return window.Audiolector.BD.ponerNotas(L.id, L.notas.map(({perdida, ...r}) => r), {enviadas: L.enviadas || 0});
  })()`);
  await espera(200);
  await js('document.getElementById("b-ver-hoja").click()', true);
  await espera(500);
  const soloTexto = await js(`(() => {
    const c = document.querySelector('.cuerpo').getBoundingClientRect();
    const h = document.getElementById('vista-hoja').getBoundingClientRect();
    const t = document.querySelector('.vista-texto').getBoundingClientRect();
    return {
      vista: window.Audiolector.vista,
      clase: document.body.classList.contains('sin-hoja'),
      hojaOculta: h.height === 0,
      altoTexto: Math.round(t.height), altoCuerpo: Math.round(c.height),
    };
  })()`);
  e = await js(ESTADO);
  decir('   soloTexto:', JSON.stringify(soloTexto));
  revisar(soloTexto.vista === 'texto' && soloTexto.clase && soloTexto.hojaOculta &&
          Math.abs(soloTexto.altoTexto - soloTexto.altoCuerpo) <= 2 && e.textoVisible,
          'Solo texto oculta el PDF, llena todo el cuerpo y muestra la frase');
  await foto('6d_solo_texto.png');
  await js('document.getElementById("b-ver-hoja").click()', true);
  await espera(500);
  const ambos = await js(`(() => ({
    vista: window.Audiolector.vista,
    altoHoja: Math.round(document.getElementById('vista-hoja').getBoundingClientRect().height),
    altoTexto: Math.round(document.querySelector('.vista-texto').getBoundingClientRect().height),
  }))()`);
  revisar(ambos.vista === 'ambos' && ambos.altoHoja >= 90 && ambos.altoTexto >= 130,
          'tercer toque vuelve a Ambos (PDF y texto)');
  // Selector directo en Ajustes de lectura (Aa).
  await js('document.getElementById("b-ajustes").click()', true);
  await hasta('document.getElementById("h-ajustes").classList.contains("visible")');
  await js('document.querySelector("#vista-selector [data-vista=hoja]").click()', true);
  await espera(300);
  revisar(await js('window.Audiolector.vista === "hoja" && document.body.classList.contains("solo-hoja")'),
          'el selector de Ajustes cambia directo a Solo PDF');
  await js('document.querySelector("#vista-selector [data-vista=ambos]").click()', true);
  await js('document.querySelector("#h-ajustes [data-cerrar]").click()', true);
  await hasta('document.getElementById("h-ajustes").hidden', 3000, 'cerrar ajustes vista');

  decir('\n7. Volver a Mis lecturas: recuerda por dónde iba');
  await js('document.getElementById("b-volver").click()', true);
  await hasta('!document.body.classList.contains("en-lector")');
  await espera(500);
  const textoVa = await js(`[...document.querySelectorAll('.tarjeta')].find(t => /virtual/.test(t.textContent)).querySelector('.va').textContent`);
  revisar(/^Vas en \d+:\d\d de 3:0\d$/.test(textoVa), `la tarjeta dice "${textoVa}" (pausa en ${pausaEn.toFixed(1)} s)`);
  await espera(300);
  revisar(/ · 2 notas$/.test(await js(`[...document.querySelectorAll('.tarjeta')].find(t => /virtual/.test(t.textContent)).querySelector('.meta').textContent`)),
          'la tarjeta dice cuántas notas tiene');
  await foto('7_lista_con_avance.png');

  decir('\n7b. Etiquetas: la del PC llega con el paquete, se pone otra en el celular y se filtra');
  const tarjetaDe = patron => `[...document.querySelectorAll('.tarjeta')].find(t => ${patron}.test(t.textContent))`;
  const etiquetasEn = patron => js(`[...${tarjetaDe(patron)}.querySelectorAll('.etiqueta')].map(e => e.textContent)`);
  const chips = () => js(`[...document.querySelectorAll('#filtro .chip')].map(c => c.textContent + (c.getAttribute('aria-pressed') === 'true' ? '*' : ''))`);
  revisar(JSON.stringify(await etiquetasEn('/virtual/')) === '["Del PC"]', 'la tarjeta muestra la etiqueta que puso el PC');
  revisar(JSON.stringify(await chips()) === '["Todas2*","Del PC1","Sin etiqueta1"]', `la fila para filtrar: ${JSON.stringify(await chips())}`);
  await js(`${tarjetaDe('/virtual/')}.querySelector('.etiquetar').click()`, true);
  await hasta('!document.getElementById("h-etiquetas").hidden');
  await js(`document.getElementById('i-etiqueta').value = '  Clase   3 '; document.getElementById('f-etiqueta').requestSubmit()`, true);
  await hasta(`${tarjetaDe('/virtual/')}.querySelectorAll('.etiqueta').length === 2`, 5000, 'etiqueta nueva');
  revisar(JSON.stringify(await etiquetasEn('/virtual/')) === '["Clase 3","Del PC"]', 'se agrega "Clase 3" (sin espacios de más; en orden alfabético)');
  revisar(await js(`document.querySelectorAll('#etiquetas-todas .chip[aria-pressed="true"]').length`) === 2,
          'en la hoja, las dos salen marcadas');
  await foto('7b_etiquetas_hoja.png');
  // Quitar una tocandola en la hoja, y volverla a poner.
  await js(`[...document.querySelectorAll('#etiquetas-todas .chip')].find(c => c.textContent === 'Del PC').click()`, true);
  await hasta(`${tarjetaDe('/virtual/')}.querySelectorAll('.etiqueta').length === 1`, 5000, 'quitar etiqueta');
  revisar(JSON.stringify(await etiquetasEn('/virtual/')) === '["Clase 3"]', 'tocarla en la hoja la quita');
  await js(`[...document.querySelectorAll('#etiquetas-todas .chip')].find(c => c.textContent === 'Del PC').click()`, true);
  await hasta(`${tarjetaDe('/virtual/')}.querySelectorAll('.etiqueta').length === 2`, 5000, 'volver a poner');
  await js('document.querySelector("#h-etiquetas [data-cerrar]").click()', true);
  await hasta('document.getElementById("h-etiquetas").hidden', 3000, 'cerrar hoja');
  await js(`[...document.querySelectorAll('#filtro .chip')].find(c => c.textContent.startsWith('Clase 3')).click()`, true);
  await hasta('document.querySelectorAll("#lista .tarjeta").length === 1', 3000, 'filtrar');
  revisar(/virtual/.test(await js('document.querySelector("#lista .tarjeta").textContent')), 'el filtro "Clase 3" deja solo esa lectura');
  await foto('7c_filtro_etiqueta.png');
  await P('Page.reload', {ignoreCache: false});
  await hasta('document.readyState === "complete" && !!window.Audiolector && document.querySelectorAll("#filtro .chip").length > 0', 15000, 'recargar');
  revisar(await cuantas() === 1, 'al volver a abrir la app recuerda el filtro');
  await js(`[...document.querySelectorAll('#filtro .chip')].find(c => c.textContent.startsWith('Sin etiqueta')).click()`, true);
  await hasta('document.querySelectorAll("#lista .tarjeta").length === 1 && /1784/.test(document.querySelector("#lista .tarjeta").textContent)', 3000, 'sin etiqueta');
  revisar(true, '"Sin etiqueta" deja la que no tiene ninguna');
  await js(`[...document.querySelectorAll('#filtro .chip')].find(c => c.textContent.startsWith('Todas')).click()`, true);
  await hasta('document.querySelectorAll("#lista .tarjeta").length === 2', 3000, 'todas');

  decir('\n8. La misma lectura, vuelta a comprimir: se reemplaza y conserva el avance');
  await elegir(recomprimido(ingles));
  await hasta('/actualizada/.test(document.getElementById("toast").textContent)', 20000, 'reemplazo');
  revisar(await cuantas() === 2, 'siguen siendo dos lecturas');
  const textoVa2 = await js(`[...document.querySelectorAll('.tarjeta')].find(t => /virtual/.test(t.textContent)).querySelector('.va').textContent`);
  revisar(textoVa2 === textoVa, 'conserva por dónde iba');
  revisar((await notasBD()).length === 3, 'conserva las notas del teléfono');
  const tras8 = await etiquetasEn('/virtual/');
  revisar(JSON.stringify(tras8) === '["Clase 3","Del PC"]',
          `conserva la etiqueta puesta en el celular y la del PC: ${JSON.stringify(tras8)}`);

  decir('\n9. Sin conexión: se apaga el servidor y se vuelve a abrir');
  await apagarServidor();
  const antes = pedidos.length;
  await P('Page.reload', {ignoreCache: false});
  await hasta('document.readyState === "complete" && !!window.Audiolector && document.querySelectorAll("#lista .tarjeta").length === 2',
              20000, 'abrir sin conexión');
  revisar(pedidos.length === antes, 'el servidor no recibió nada (está apagado)');
  revisar(await cuantas() === 2, 'las dos lecturas siguen ahí');
  await js(`[...document.querySelectorAll('.tarjeta')].find(t => /1784/.test(t.textContent)).querySelector('.abrir').click()`);
  await hasta('document.body.classList.contains("en-lector") && document.querySelectorAll("#texto .f").length > 0');
  await js('document.getElementById("b-play").click()', true);
  await hasta('!window.Audiolector.audio.paused && window.Audiolector.audio.currentTime > 2.5', 15000, 'que suene sin conexión');
  await espera(800);
  e = await js(ESTADO);
  decir('   ', JSON.stringify(e));
  revisar(e.marcada === e.k && e.bienPuestos && e.renglonVisible, 'sin conexión: suena y resalta (resolución en español)');
  await foto('8_sin_conexion_espanol.png');

  decir('\n10. Sin conexión, con el audio servido por el service worker (el plan B de iOS)');
  await js('document.getElementById("b-play").click()', true);
  await ir(BASE + '?audio=servicio');
  await hasta('document.querySelectorAll("#lista .tarjeta").length === 2', 10000, 'la lista al volver a abrir');
  await js(`[...document.querySelectorAll('.tarjeta')].find(t => /virtual/.test(t.textContent)).querySelector('.abrir').click()`);
  await hasta('document.body.classList.contains("en-lector") && document.querySelectorAll("#texto .f").length > 0');
  await js('document.getElementById("b-play").click()', true);
  await hasta('!window.Audiolector.audio.paused && window.Audiolector.audio.currentTime > 2', 15000, 'que suene por el service worker');
  revisar(/\/medio\//.test(await js('window.Audiolector.audio.currentSrc')), 'el audio viene de medio/ (service worker)');
  const desde = await js('window.Audiolector.audio.currentTime');
  await js('window.Audiolector.irA(150)');
  await espera(1500);
  const t150 = await js('window.Audiolector.audio.currentTime');
  revisar(t150 > 150 && t150 < 153, `salta dentro del audio servido por pedazos (de ${desde.toFixed(1)} a ${t150.toFixed(1)} s)`);

  decir('\n11. Tema oscuro y apaisado');
  await P('Emulation.setEmulatedMedia', {features: [{name: 'prefers-color-scheme', value: 'dark'}]});
  await foto('9_oscuro.png');
  await P('Emulation.setDeviceMetricsOverride', {width: 844, height: 390, deviceScaleFactor: 3, mobile: true});
  await espera(900);
  e = await js(ESTADO);
  revisar(e.textoVisible && e.renglonVisible, 'acostado: la frase se ve en el texto y en la página');
  await foto('10_apaisado_oscuro.png');
  await P('Emulation.setDeviceMetricsOverride', {width: 390, height: 844, deviceScaleFactor: 3, mobile: true});
  await P('Emulation.setEmulatedMedia', {features: [{name: 'prefers-color-scheme', value: 'light'}]});

  decir('\n11b. Ajustes Liquid Glass: tema manual, temporizador de apagado y atajos');
  await js('document.getElementById("b-ajustes").click()', true);
  await hasta('document.getElementById("h-ajustes").classList.contains("visible")');
  await js('document.querySelector("#tema-selector [data-tema=oscuro]").click()', true);
  revisar(await js('document.documentElement.dataset.tema') === 'oscuro', 'el selector de apariencia aplica tema oscuro manual');
  await js('document.querySelector("#sueno-fichas [data-sueno=\\"15\\"]").click()', true);
  revisar(await js('!document.getElementById("mandos-meta").hidden && /1[45]:\\d\\d/.test(document.getElementById("badge-sueno").textContent)'),
          'el temporizador de apagado muestra la cuenta regresiva en el reproductor');
  await foto('10b_ajustes_oscuro.png');
  await js('document.querySelector("#sueno-fichas [data-sueno=\\"0\\"]").click()', true);
  revisar(await js('document.getElementById("mandos-meta").hidden'), 'apagar el temporizador oculta la insignia');
  await js('document.querySelector("#tema-selector [data-tema=auto]").click()', true);
  revisar(await js('!("tema" in document.documentElement.dataset)'), 'volver a Auto quita el forzado de tema');
  await js('document.querySelector("#h-ajustes [data-cerrar]").click()', true);
  await hasta('document.getElementById("h-ajustes").hidden', 3000, 'cerrar ajustes');
  revisar(await js('document.getElementById("instalar-android").hidden'), 'en iPhone no se duplica el aviso de instalación de Android');
  await js('document.getElementById("b-play").click()', true);

  decir('\n12. Quitar una lectura del celular');
  await js('document.getElementById("b-volver").click()', true);
  await hasta('!document.body.classList.contains("en-lector")');
  await js(`[...document.querySelectorAll('.tarjeta')].find(t => /1784/.test(t.textContent)).querySelector('.quitar').click()`, true);
  await hasta('!document.getElementById("h-confirmar").hidden');
  await foto('11_confirmar_quitar.png');
  await js('document.getElementById("b-quitar").click()', true);
  await hasta('document.querySelectorAll("#lista .tarjeta").length === 1', 8000, 'quitar');
  const quedan = await js(`window.Audiolector.BD.todas().then(t => t.length)`);
  revisar(quedan === 1, 'en lo guardado queda una sola');

  decir('\n12a. Respaldo y restauración: recupera avance y etiquetas al volver a agregar');
  await js(`(() => { navigator.canShare = () => true;
    navigator.share = async d => { window.__respaldo = await d.files[0].text(); }; })()`);
  await js('window.Audiolector.exportarRespaldo()', true);
  await hasta('!!window.__respaldo', 4000, 'exportar respaldo');
  const respTxt = await js('window.__respaldo');
  const respJson = JSON.parse(respTxt);
  revisar(respJson.formato === 'audiolector-respaldo' && respJson.lecturas.length === 1 &&
          respJson.lecturas[0].posicion > 15 && respJson.lecturas[0].etiquetas.includes('Clase 3'),
          'el respaldo guarda avance, etiquetas y notas sin audio');
  // Borrar la lectura, restaurar el respaldo (queda pendiente) y volver a agregar el .zip: debe recuperar avance y etiquetas.
  await js(`document.querySelector('.tarjeta .quitar').click()`, true);
  await hasta('!document.getElementById("h-confirmar").hidden');
  await js('document.getElementById("b-quitar").click()', true);
  await hasta('document.querySelectorAll("#lista .tarjeta").length === 0', 8000, 'vaciar biblioteca');
  const respFile = path.join(TEMPORAL, 'Audiolector respaldo.json');
  fs.writeFileSync(respFile, respTxt);
  await elegir(respFile);
  await hasta('/Respaldo restaurado/.test(document.getElementById("toast").textContent)', 5000, 'restaurar respaldo');
  await elegir(ingles);
  await hasta('document.querySelectorAll("#lista .tarjeta").length === 1', 20000, 'reagregar tras respaldo');
  const trasResp = await js(`window.Audiolector.BD.todas().then(t => ({pos: t[0].posicion, etqs: t[0].etiquetas}))`);
  revisar(trasResp.pos > 15 && trasResp.etqs.includes('Clase 3'),
          `al reagregar la lectura tras un respaldo recupera avance (${trasResp.pos.toFixed(1)} s) y etiquetas`);

  // Con AUDIOLECTOR_PAQUETE_EXTRA, un paquete de verdad (una lectura larga):
  // se agrega, se abre, se salta a la mitad y se revisa el resaltado.
  const extra = process.env.AUDIOLECTOR_PAQUETE_EXTRA;
  if (extra) {
    decir('\n12b. Un paquete largo:', path.basename(extra), Math.round(fs.statSync(extra).size / 1048576), 'MB');
    const t0 = Date.now();
    await elegir(extra);
    await hasta('document.querySelectorAll("#lista .tarjeta").length === 2', 60000, 'agregar el paquete largo');
    decir(`   se guardó en ${((Date.now() - t0) / 1000).toFixed(1)} s`);
    await js(`[...document.querySelectorAll('.tarjeta .abrir')].find(b => !/virtual/.test(b.textContent)).click()`);
    await hasta('document.body.classList.contains("en-lector") && document.querySelectorAll("#texto .f").length > 0');
    await js('document.getElementById("b-play").click()', true);
    await hasta('!window.Audiolector.audio.paused && window.Audiolector.audio.currentTime > 1', 15000, 'que suene');
    await js('window.Audiolector.irA(window.Audiolector.audio.duration * 0.6)');
    await espera(2500);
    e = await js(ESTADO);
    decir('   ', JSON.stringify(e));
    revisar(e.marcada === e.k && e.pagina === e.fpag && e.renglonVisible && e.textoVisible,
            `a la mitad (${Math.round(e.t)} s, página ${e.pagina}): resalta y se ve`);
    await foto('12_paquete_largo.png');
    await js('document.getElementById("b-indice").click()', true);
    await hasta('document.getElementById("h-indice").classList.contains("visible")');
    await espera(600);
    const largo = await js(`(() => { const L = window.Audiolector.lectura, aqui = document.querySelector('#titulos li.aqui');
      return {titulos: L.indice.length, minis: document.querySelectorAll('#tira .mini-pag').length,
              paginas: Object.keys(L.paginas).length, aqui: !!aqui,
              aquiVisible: !!aqui && (() => { const r = aqui.getBoundingClientRect(), c = document.getElementById('titulos').getBoundingClientRect();
                                               return r.top >= c.top - 1 && r.bottom <= c.bottom + 1; })()}; })()`);
    decir('   ', JSON.stringify(largo));
    revisar(largo.titulos > 3 && largo.minis === largo.paginas && largo.aqui && largo.aquiVisible,
            `índice del paquete largo: ${largo.titulos} títulos, ${largo.minis} páginas, la sección actual a la vista`);
    await foto('12b_indice_paquete_largo.png');
    await js('document.querySelector("#h-indice [data-cerrar]").click()', true);
    await espera(300);
    await js('document.getElementById("b-play").click()', true);
    await js('document.getElementById("b-volver").click()', true);
    await hasta('!document.body.classList.contains("en-lector")');
  }

  decir('\n13. Nada salió de localhost');
  const fuera = urls.filter(u => !u.startsWith('http://localhost:') && !u.startsWith('blob:') && !u.startsWith('data:'));
  revisar(!fuera.length, `pedidos fuera de localhost: ${fuera.length ? fuera.join(', ') : 'ninguno'}`);
  revisar(!errores.length, `errores en la consola: ${errores.length ? errores.join(' | ') : 'ninguno'}`);

  await cdp.send('Browser.close').catch(() => {});
  await new Promise(ok => { chrome.once('exit', ok); setTimeout(ok, 4000); });
}

try {
  await main();
} catch (err) {
  malas++;
  decir('MAL:', err.stack || err);
} finally {
  servidor.close();
  for (const s of conexiones) s.destroy();
  try { fs.rmSync(TEMPORAL, {recursive: true, force: true}); } catch (e) { /* Chrome a veces tarda en soltarlo */ }
}
decir(malas ? `\n${malas} cosas mal` : '\nTodo bien');
process.exit(malas ? 1 : 0);
