// Prueba de las páginas nítidas del visor: al acercarlas, el servidor las
// dibuja del PDF (pagina-<n>-<ancho>.jpg).
//
// Copia una lectura a una carpeta temporal, le pone a LA COPIA la plantilla de
// ahora, arranca servidor.py ahí (otro puerto y otra clave que los de Samuel),
// abre el visor en Chrome sin ventana y revisa el servidor, el cambio a la
// imagen nítida al 150 % y 300 %, que se suelte al descargar la página, y que
// no se use con un PDF cambiado o sin PDF. No escribe nada en salidas/.
//
//     node pruebas\prueba_nitidez.mjs CARPETA_DE_FOTOS salidas\LECTURA
//
// Variables: CHROME, AUDIOLECTOR_PYTHON (el que corre el servidor) y
// SOLO_ARRANQUE=1 (solo el servidor y que abra donde iba).

import {spawn, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const RAIZ = path.resolve(AQUI, '..');
const CHROME = process.env.CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
// El Python base con el que corre de verdad: no trae PyMuPDF, el servidor suma el entorno solo.
const PYTHON = process.env.AUDIOLECTOR_PYTHON ||
  'C:\\Users\\Usuario\\AppData\\Roaming\\uv\\python\\cpython-3.12-windows-x86_64-none\\python.exe';
const PYTHON_ENTORNO = 'C:\\Herramientas\\audiolector\\.venv\\Scripts\\python.exe';
const ANCHOS = [1500, 2000, 2800, 3600];
const [fotos, origen] = process.argv.slice(2);
const SOLO_ARRANQUE = process.env.SOLO_ARRANQUE === '1';       // solo los puntos 1 y 0
if (!fotos || !origen) { console.log('Uso: node pruebas\\prueba_nitidez.mjs CARPETA_DE_FOTOS salidas\\LECTURA'); process.exit(2); }
fs.mkdirSync(fotos, {recursive: true});
const espera = ms => new Promise(r => setTimeout(r, ms));
const inicio = Date.now();
let malas = 0;
function revisar(cond, que) { if (cond) console.log('  bien ', que); else { malas++; console.log('  MAL  ', que); } }

// ---- la lectura copiada, con la plantilla de ahora
const TEMPORAL = fs.mkdtempSync(path.join(os.tmpdir(), 'audiolector_nitidez_'));
const SALIDAS = path.join(TEMPORAL, 'salidas'), NOMBRE = path.basename(path.resolve(origen));
const CARPETA = path.join(SALIDAS, NOMBRE);
const CORTO = NOMBRE.slice(0, 18).replace(/[^\p{L}\p{N}]+/gu, '_');
const ws_ = {actual: null};
let servidor = null, chrome = null;

async function limpiar() {
  try { ws_.actual?.send(JSON.stringify({id: 999999, method: 'Browser.close'})); } catch {}
  await espera(600);
  try { chrome?.kill(); } catch {}
  await matarServidor();
  try { fs.rmSync(TEMPORAL, {recursive: true, force: true, maxRetries: 20, retryDelay: 250}); }
  catch (e) { console.log('  aviso: no se pudo borrar ' + TEMPORAL + ': ' + e.message); }
}

const puertoLibre = () => new Promise(ok => {
  const s = net.createServer();
  s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => ok(p)); });
});
let PUERTO = 0, CLAVE = null;
function pedir(ruta, {metodo = 'GET'} = {}) {
  return new Promise(ok => {
    const t0 = performance.now();
    const r = http.request({host: '127.0.0.1', port: PUERTO, path: ruta, method: metodo}, res => {
      const trozos = [];
      res.on('data', d => trozos.push(d));
      res.on('end', () => ok({estado: res.statusCode, tipo: res.headers['content-type'] || '',
                              cuerpo: Buffer.concat(trozos), ms: Math.round(performance.now() - t0)}));
    });
    r.on('error', () => ok({estado: 0, tipo: '', cuerpo: Buffer.alloc(0), ms: 0}));
    r.end();
  });
}
async function arrancar() {
  servidor = spawn(PYTHON, [path.join(RAIZ, 'servidor.py'), '--salidas', SALIDAS, '--puerto', String(PUERTO)],
                   {env: {...process.env, LOCALAPPDATA: TEMPORAL}, stdio: 'ignore', windowsHide: true});
  for (let i = 0; i < 80 && !CLAVE; i++) {
    await espera(150);
    try { CLAVE = JSON.parse(fs.readFileSync(path.join(TEMPORAL, 'Audiolector', 'servidor.json'), 'utf8')).clave; } catch {}
  }
  for (let i = 0; i < 80 && (await pedir(`/${CLAVE}/vivo`)).estado !== 200; i++) await espera(150);
}
async function matarServidor() {
  if (!servidor || servidor.exitCode !== null || servidor.signalCode !== null) return;
  const fin = new Promise(r => servidor.once('exit', r));
  servidor.kill();
  await fin;
}
const reiniciar = async () => { await matarServidor(); await arrancar(); };

// Ancho de un JPEG: el del primer marcador SOF.
function anchoJpeg(b) {
  if (b[0] !== 0xff || b[1] !== 0xd8) return 0;
  for (let i = 2; i + 9 < b.length;) {
    if (b[i] !== 0xff) { i++; continue; }
    const m = b[i + 1];
    if (m >= 0xc0 && m <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(m)) return b.readUInt16BE(i + 7);
    if (m === 0xff) { i++; continue; }
    i += 2 + b.readUInt16BE(i + 2);
  }
  return 0;
}

// Un PDF del mismo número de páginas y tamaño que el original, con otro contenido.
function otroPdf(original, destino, modo) {
  const codigo = `
import sys, pymupdf
o = pymupdf.open(sys.argv[1]); n = pymupdf.open(); modo = sys.argv[3]
for i in range(len(o)):
    r = o[i].rect
    q = n.new_page(width=r.width, height=r.height)
    if modo == 'bloques':
        for k in range(4):
            y = r.height * (0.08 + 0.23 * k)
            x = r.width * (0.1 if k % 2 == 0 else 0.45)
            q.draw_rect(pymupdf.Rect(x, y, x + r.width * 0.45, y + r.height * 0.13), color=(0, 0, 0), fill=(0.15, 0.15, 0.15))
        q.insert_text((r.width * 0.1, r.height * 0.96), 'Otro documento, página %d' % (i + 1), fontsize=18)
    elif i < 40:
        q.show_pdf_page(q.rect, o, (i + 1) % len(o), keep_proportion=False)
n.save(sys.argv[2])
`;
  const r = spawnSync(PYTHON_ENTORNO, ['-X', 'utf8', '-c', codigo, original, destino, modo], {encoding: 'utf8'});
  if (r.status !== 0) throw new Error('No se pudo crear el PDF de prueba: ' + r.stderr);
}

async function probar() {
  fs.cpSync(path.resolve(origen), CARPETA, {recursive: true});
  for (const f of ['notas.json', 'notas.md', 'avance.json', 'documento.pdf']) fs.rmSync(path.join(CARPETA, f), {force: true});
  const act = spawnSync(PYTHON_ENTORNO, ['-X', 'utf8', 'audiolector.py', CARPETA, '--actualizar-visor'],
                        {cwd: RAIZ, encoding: 'utf8'});
  console.log('Plantilla de la copia: ' + (act.stdout || '').trim() + (act.status ? ' ' + act.stderr : ''));
  if (act.status !== 0) throw new Error('--actualizar-visor falló');
  const rutaDatos = path.join(CARPETA, 'visor_datos.json');
  const datosOriginales = fs.readFileSync(rutaDatos, 'utf8');
  const PDF = JSON.parse(datosOriginales).pdf;
  if (!PDF || !fs.existsSync(PDF)) throw new Error('La lectura no tiene a la mano su PDF: ' + PDF);
  const sinPyMuPDF = spawnSync(PYTHON, ['-c', 'import pymupdf'], {encoding: 'utf8'}).status !== 0;
  console.log(`El Python del servidor ${sinPyMuPDF ? 'no trae' : 'SÍ trae'} PyMuPDF por sí solo`);

  PUERTO = await puertoLibre();
  if (PUERTO === 47318) PUERTO = await puertoLibre();
  await arrancar();
  const base = () => `/${CLAVE}/l/${encodeURIComponent(NOMBRE)}`;

  console.log('\n1. El servidor');
  const p1 = await pedir(`${base()}/pagina-1-2000.jpg`);
  const p2 = await pedir(`${base()}/pagina-1-2000.jpg`);
  revisar(p1.estado === 200 && p1.tipo === 'image/jpeg' && anchoJpeg(p1.cuerpo) === 2000,
          `pagina-1-2000.jpg: ${p1.estado} ${p1.tipo}, ancho ${anchoJpeg(p1.cuerpo)}`);
  console.log(`  tiempos: primera vez ${p1.ms} ms (carga PyMuPDF), segunda ${p2.ms} ms (en memoria)`);
  for (const w of ANCHOS) {
    const r = await pedir(`${base()}/pagina-2-${w}.jpg`);
    revisar(r.estado === 200 && r.tipo === 'image/jpeg' && anchoJpeg(r.cuerpo) === w,
            `pagina-2-${w}.jpg: ${r.estado}, ancho ${anchoJpeg(r.cuerpo)}, ${r.ms} ms, ${Math.round(r.cuerpo.length / 1024)} KB`);
  }
  let r = await pedir(`${base()}/pagina-1-1600.jpg`);
  revisar(r.estado === 400, `ancho fuera de la lista: ${r.estado} (400)`);
  r = await pedir(`${base()}/pagina-99999-2000.jpg`);
  revisar(r.estado === 500, `página 99999: ${r.estado} (500)`);
  r = await pedir(`/otra-clave/l/${encodeURIComponent(NOMBRE)}/pagina-1-2000.jpg`);
  revisar(r.estado === 404, `sin la clave: ${r.estado} (404)`);
  fs.copyFileSync(PDF, path.join(CARPETA, 'documento.pdf'));      // que exista, para que el 404 diga algo
  for (const f of ['documento.pdf', 'visor_datos.json']) {
    r = await pedir(`${base()}/${f}`);
    revisar(r.estado === 404 && fs.existsSync(path.join(CARPETA, f)), `${f} pedido directo: ${r.estado} (404)`);
  }
  fs.rmSync(path.join(CARPETA, 'documento.pdf'));
  r = await pedir(`/${CLAVE}/vivo`);
  revisar(r.estado === 200, `después de esos errores /vivo responde ${r.estado} (200)`);

  // ---- Chrome
  const perfil = path.join(TEMPORAL, 'perfil');
  chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${perfil}`, '--mute-audio',
    '--no-first-run', '--no-default-browser-check', '--disable-extensions', 'about:blank'], {stdio: 'ignore', windowsHide: true});
  const puertoCdp = path.join(perfil, 'DevToolsActivePort');
  for (let i = 0; i < 100 && !(fs.existsSync(puertoCdp) && fs.readFileSync(puertoCdp, 'utf8').includes('\n')); i++) await espera(100);
  const [pc, ruta] = fs.readFileSync(puertoCdp, 'utf8').trim().split(/\r?\n/);
  const ws = new WebSocket(`ws://127.0.0.1:${pc}${ruta}`);
  await new Promise(ok => ws.addEventListener('open', ok));
  ws_.actual = ws;
  let id = 0, sesion = null;
  const pend = new Map(), errores = [];
  ws.addEventListener('message', e => {
    const m = JSON.parse(e.data);
    if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
    if (m.method === 'Runtime.exceptionThrown') errores.push(m.params.exceptionDetails.exception?.description || 'error');
  });
  const cdp = (method, params = {}, s = sesion) => new Promise(ok => {
    const i = ++id; pend.set(i, ok); ws.send(JSON.stringify({id: i, method, params, sessionId: s || undefined}));
  });
  const {result: {targetInfos}} = await cdp('Target.getTargets', {}, null);
  const {result: {sessionId}} = await cdp('Target.attachToTarget',
    {targetId: targetInfos.find(t => t.type === 'page').targetId, flatten: true}, null);
  sesion = sessionId;
  await cdp('Runtime.enable');
  await cdp('Page.enable');
  await cdp('Emulation.setDeviceMetricsOverride', {width: 1064, height: 520, deviceScaleFactor: 1.75, mobile: false});
  // Los pedidos de páginas nítidas quedan retenidos hasta __soltar(), para ver el antes.
  await cdp('Page.addScriptToEvaluateOnNewDocument', {source: `(() => {
    const real = window.fetch.bind(window), cola = [];
    window.__retener = true; window.__pend = 0; window.__pedidos = []; window.__decode = [];
    const decode = HTMLImageElement.prototype.decode;
    HTMLImageElement.prototype.decode = function () {
      return decode.call(this).catch(e => {
        window.__decode.push(this.naturalWidth + 'x' + this.naturalHeight + ' ' + (this.isConnected ? 'la de la página' : 'la nueva') + ': ' + e.message);
        throw e;
      });
    };
    // Qué dio cada comparación de mismaPagina, y si alguna de las dos imágenes salió lisa (sin dibujar).
    window.__parecido = [];
    addEventListener('load', () => {
      const real = window.parecido, liso = g => g.every(v => v === g[0]);
      window.parecido = (a, b) => {
        const r = real(a, b);
        window.__parecido.push(+r.toFixed(3) + (liso(a) ? ' (la puesta salió lisa)' : '') + (liso(b) ? ' (la nueva salió lisa)' : ''));
        return r;
      };
    });
    window.__soltar = () => { window.__retener = false; cola.splice(0).forEach(f => f()); };
    window.fetch = async (u, o) => {
      if (!String(u).startsWith('pagina-')) return real(u, o);
      window.__pend++;
      try {
        if (window.__retener) await new Promise(ok => cola.push(ok));
        const r = await real(u, o);
        window.__pedidos.push([String(u), r.status]);
        return r;
      } finally { window.__pend--; }
    };
  })()`});
  const js = async expr => {
    const x = await cdp('Runtime.evaluate', {expression: expr, awaitPromise: true, returnByValue: true, userGesture: true});
    if (x.result?.exceptionDetails) throw new Error(x.result.exceptionDetails.exception?.description || expr);
    return x.result?.result?.value;
  };
  const URL_VISOR = () => `http://127.0.0.1:${PUERTO}${base()}/visor.html`;
  async function cargada() {
    for (let i = 0; i < 100; i++) {
      await espera(150);
      try { if (await js(`document.readyState === 'complete' && window.conNotas === true`)) return; } catch {}
    }
    throw new Error('El visor no terminó de cargar. ' + errores.slice(-2).join(' | '));
  }
  // Carga el visor con la vista y el zoom guardados que se digan.
  let abierto = false;
  async function recargar(vista, zoom) {
    if (!abierto) { await cdp('Page.navigate', {url: URL_VISOR()}); await cargada(); abierto = true; }
    await js(`localStorage.setItem('audiolector-vista', '${vista}');
      localStorage.setItem('audiolector-pagina', '${zoom === 1 ? 'entera' : 'manual'}');
      localStorage.setItem('audiolector-zoom', '${zoom}'); window.conNotas = false`);
    await cdp('Page.reload');
  }
  // Abre en Solo PDF con ese zoom, con los botones; la vista guardada se revisa en el punto 0.
  async function abrir(zoom) {
    await recargar('ambos', 1);
    await cargada();
    await js(`(async () => {
      document.querySelector('button[data-vista=pdf]').click();
      await new Promise(ok => requestAnimationFrame(() => requestAnimationFrame(ok)));
      ponerZoom(${zoom});
    })()`);
    await espera(500);
  }
  // Hasta que no haya pedidos en camino durante un rato.
  async function quieto() {
    let seguidas = 0;
    for (let i = 0; i < 150 && seguidas < 6; i++) {
      await espera(100);
      seguidas = (await js('window.__pend')) === 0 ? seguidas + 1 : 0;
    }
  }
  async function irAPagina(n) {
    await js(`hoja.scrollTop = pags.get(${n}).el.offsetTop + 40`);
    await espera(700);
  }
  const vistas = () => js(`paginasALaVista().map(n => { const p = pags.get(n); return {n,
      natural: p.img.naturalWidth, w: p.el.offsetWidth, h: p.el.offsetHeight, iw: p.img.offsetWidth, ih: p.img.offsetHeight,
      pide: p.el.offsetWidth * devicePixelRatio, nitida: String(p.nitida || 0), url: p.url || null}; })`);
  const alcanza = v => ANCHOS.includes(v.natural) && v.natural >= Math.min(v.pide * 0.92, 3600);
  const resumen = l => l.map(v => `p.${v.n}: ${v.natural} px para ${Math.round(v.pide)}`).join(', ');
  async function foto(nombre) {
    const x = await cdp('Page.captureScreenshot', {format: 'png'});
    const destino = path.join(fotos, `${CORTO}_${nombre}.png`);
    fs.writeFileSync(destino, Buffer.from(x.result.data, 'base64'));
    console.log('  foto: ' + destino);
  }

  console.log('\n0. Reabrir con la vista que quedó guardada');
  const erroresDeArranque = [];
  for (const [vista, rotulo] of [['pdf', 'Solo PDF'], ['texto', 'Solo texto']]) {
    const antes = errores.length;
    await recargar(vista, 1);
    let listo = false;
    for (let i = 0; i < 100 && !listo && errores.length === antes; i++) {
      await espera(150);
      try { listo = await js(`document.readyState === 'complete' && window.conNotas === true`); } catch {}
    }
    const nuevos = errores.splice(antes);
    erroresDeArranque.push(...nuevos);
    revisar(listo && !nuevos.length, `con ${rotulo} guardado, el visor arranca entero`
            + (nuevos.length ? ': ' + nuevos[0].split('\n').slice(0, 2).join(' ').replace(/http:\S+visor\.html/g, 'visor.html') : ''));
  }

  // Sigue donde iba: por donde va queda en avance.json y el visor abre ahí, con la frase a la vista.
  await js(`localStorage.setItem('audiolector-vista', 'pdf'); localStorage.setItem('audiolector-pagina', 'entera'); localStorage.setItem('audiolector-zoom', '1')`);
  const DONDE = await js(`F[Math.floor(F.length * 0.3)].ini / 1000 + 1`);
  for (const [vista, rotulo, zoom] of [['pdf', 'Solo PDF', 1], ['pdf', 'Solo PDF al 150 %', 1.5], ['ambos', 'Ambos', 1], ['texto', 'Solo texto', 1]]) {
    await cdp('Page.navigate', {url: 'about:blank'});
    fs.writeFileSync(path.join(CARPETA, 'avance.json'), JSON.stringify({t: DONDE, duracion: 0, terminada: false, cuando: Date.now() + 1e6}));
    await cdp('Page.navigate', {url: URL_VISOR()});
    let e = null;
    for (let i = 0; i < 60 && !e?.aLaVista; i++) {
      await espera(200);
      try {
        e = await js(`(() => {
          const f = actual >= 0 && F[actual], cont = vistaActual === 'texto' ? null : hoja.getBoundingClientRect();
          const r = f && (cont ? caja : document.getElementById('f' + f.n)).getBoundingClientRect();
          return {vista: vistaActual, zoom: zoomVisto, t: audio.currentTime, bien: !!f && f.ini / 1000 <= ${DONDE} && Math.abs(audio.currentTime - ${DONDE}) < 0.5,
                  aLaVista: !!r && r.height > 0 && r.bottom > (cont ? cont.top : 0) && r.top < (cont ? cont.bottom : innerHeight)};
        })()`);
      } catch {}
    }
    revisar(e?.vista === vista && e.bien && e.aLaVista, `con ${rotulo}, abre donde iba (${Math.round(DONDE)} s) y se ve la frase: ${JSON.stringify(e)}`);
    // Lo que queda guardado para la vuelta siguiente.
    await js(`localStorage.setItem('audiolector-vista', '${vista === 'pdf' && zoom === 1 ? 'pdf' : vista === 'pdf' ? 'ambos' : 'texto'}');
      localStorage.setItem('audiolector-pagina', '${vista === 'pdf' && zoom === 1 ? 'manual' : 'entera'}');
      localStorage.setItem('audiolector-zoom', '${vista === 'pdf' && zoom === 1 ? 1.5 : 1}')`);
  }
  errores.splice(0).forEach(x => erroresDeArranque.push(x));
  await cdp('Page.navigate', {url: 'about:blank'});
  fs.rmSync(path.join(CARPETA, 'avance.json'), {force: true});
  abierto = false;

  if (SOLO_ARRANQUE) return;

  console.log('\n2. Solo PDF, al acercar');
  await reiniciar();
  await abrir(1);
  const total = await js('pagNums.length');
  const PRUEBA = await js(`pagNums[${Math.max(0, Math.min(7, total - 4))}]`), LEJOS = await js('pagNums[pagNums.length - 1]');
  console.log(`  ${total} páginas; se prueba la ${PRUEBA}`);
  for (const zoom of [1.5, 3]) {
    await abrir(zoom);
    await irAPagina(PRUEBA);
    const antes = await vistas(), sAntes = await js('hoja.scrollTop');
    revisar(await js(`vistaActual === 'pdf' && zoomVisto === ${zoom}`) && antes.length > 0 && antes.every(v => v.natural === 1000),
            `${zoom * 100} %: antes de llegar la nítida, ${resumen(antes)}`);
    if (zoom === 1.5) await foto('150_antes');
    await js('__soltar()');
    await quieto();
    const luego = await vistas(), sLuego = await js('hoja.scrollTop');
    revisar(luego.length > 0 && luego.every(alcanza), `${zoom * 100} %: después, ${resumen(luego)}`);
    const igual = antes.length === luego.length && antes.every((a, i) =>
      ['n', 'w', 'h', 'iw', 'ih'].every(k => a[k] === luego[i][k]));
    revisar(igual, `${zoom * 100} %: la página mide lo mismo (${antes[0]?.w}x${antes[0]?.h} y ${luego[0]?.w}x${luego[0]?.h})`);
    revisar(sAntes > 0 && sAntes === sLuego, `${zoom * 100} %: hoja.scrollTop no cambia (${sAntes} y ${sLuego})`);
    if (zoom === 1.5) await foto('150_despues');
    else await foto('300_despues');
  }
  // Si no llegó, se dice qué pasó, y si era solo demora (3 s más) o un movimiento la arregla.
  const porQue = async l => {
    if (l.length && l.every(alcanza)) return '';
    let t = '\n          nitida: ' + l.map(v => v.nitida).join(', ') + '; pedidos: ' + JSON.stringify(await js('__pedidos'))
      + '\n          decode() rechazados: ' + JSON.stringify(await js('__decode'))
      + '\n          comparaciones de mismaPagina: ' + JSON.stringify(await js('__parecido'));
    await espera(3000);
    t += '\n          3 s después: ' + resumen(await vistas());
    await js(`hoja.dispatchEvent(new Event('scroll'))`);
    await espera(500);
    await quieto();
    await espera(1000);
    return t + '\n          tras mover la página: ' + resumen(await vistas());
  };
  // Acercar más mientras la nítida anterior todavía viene en camino.
  await abrir(1.5);
  await irAPagina(PRUEBA);
  await js('ponerZoom(3)');
  await espera(500);
  await js('__soltar()');
  await quieto();
  let v = await vistas();
  revisar(v.length > 0 && v.every(alcanza), `acercar de 150 % a 300 % con la nítida en camino: ${resumen(v)}${await porQue(v)}`);
  // Y de 150 % a 300 % con la de 150 % ya puesta.
  await abrir(1.5);
  await irAPagina(PRUEBA);
  await js('__soltar()');
  await quieto();
  await js('ponerZoom(3)');
  await espera(500);
  await quieto();
  v = await vistas();
  revisar(v.length > 0 && v.every(alcanza), `acercar de 150 % a 300 % con la nítida ya puesta: ${resumen(v)}${await porQue(v)}`);

  console.log('\n3. Descargar al alejarse y volver');
  await abrir(1.5);
  await js('__soltar()');
  await irAPagina(PRUEBA);
  await quieto();
  const estado = () => js(`(() => { const p = pags.get(${PRUEBA}); return {src: p.img.getAttribute('src'), url: p.url || null,
      nitida: String(p.nitida || 0), natural: p.img.naturalWidth, actual: pagina}; })()`);
  const e1 = await estado();
  revisar(e1.actual !== PRUEBA && !!e1.url && e1.src === e1.url && ANCHOS.includes(e1.natural),
          `antes de alejarse la ${PRUEBA} tiene su nítida (${e1.natural} px)`);
  await irAPagina(LEJOS);
  await quieto();
  const e2 = await estado();
  revisar(!e2.src && e2.url === null && e2.nitida === '0',
          `al alejarse queda sin src, url ${e2.url} y nitida ${e2.nitida}`);
  revisar(await js(`fetch(${JSON.stringify(e1.url)}).then(() => false, () => true)`), 'la dirección blob anterior quedó revocada');
  await irAPagina(PRUEBA);
  await quieto();
  const e3 = await estado();
  revisar(!!e3.url && e3.url !== e1.url && e3.src === e3.url && ANCHOS.includes(e3.natural),
          `al volver se afina de nuevo (${e3.natural} px)`);

  // La misma comparación del visor, página por página, sin pasar por el desplazamiento.
  const barrido = () => js(`(async () => {
    const malas = [], iguales = [], real = parecido;
    let cuanto = null, minimo = 1;
    window.parecido = (a, b) => (cuanto = real(a, b));
    for (const n of pagNums.slice(0, 30)) {
      const r = await fetch('pagina-' + n + '-2800.jpg');
      if (!r.ok) { malas.push(n + ' (HTTP ' + r.status + ')'); continue; }
      const nueva = new Image(), url = URL.createObjectURL(await r.blob());
      nueva.src = url;
      await nueva.decode();
      cuanto = null;
      if (await mismaPagina(n, nueva)) { iguales.push(n); minimo = Math.min(minimo, cuanto); }
      else malas.push(n + (cuanto === null ? ' (otra proporción)' : ' (parecido ' + cuanto.toFixed(3) + ')'));
      URL.revokeObjectURL(url);
    }
    window.parecido = real;
    return {iguales, distintas: malas, minimo};
  })()`);
  await js('__soltar()');
  const bien = await barrido();
  revisar(!bien.distintas.length, `con su PDF, mismaPagina acepta las primeras ${bien.iguales.length + bien.distintas.length} páginas (parecido mínimo ${bien.minimo.toFixed(3)})`
          + (bien.distintas.length ? '; rechaza: ' + bien.distintas.join(', ') : ''));

  console.log('\n4. PDF cambiado');
  for (const [modo, nombre] of [['bloques', 'otro documento (bloques)'], ['corrido', 'páginas corridas una']]) {
    otroPdf(PDF, path.join(CARPETA, 'documento.pdf'), modo);
    await reiniciar();
    await abrir(1.5);
    await irAPagina(PRUEBA);
    await js('__soltar()');
    await quieto();
    v = await vistas();
    const pedidos = await js('__pedidos');
    revisar(pedidos.length > 0 && pedidos.every(p => p[1] === 200), `${nombre}: el servidor las dibuja (${pedidos.length} pedidos en 200)`);
    revisar(v.length > 0 && v.every(x => x.natural === 1000 && x.url === null),
            `${nombre}: el visor conserva la de 1000 px (${resumen(v)})`);
    const b = await barrido();
    revisar(!b.iguales.length, `${nombre}: mismaPagina rechaza las ${b.iguales.length + b.distintas.length} primeras`
            + (b.iguales.length ? `; acepta por error ${b.iguales.length}: ${b.iguales.join(', ')}` : ''));
    await foto('cambiado_' + modo);
  }

  console.log('\n5. Sin PDF');
  fs.rmSync(path.join(CARPETA, 'documento.pdf'), {force: true});
  const datos = JSON.parse(datosOriginales);
  datos.pdf = path.join(TEMPORAL, 'no_existe.pdf');
  fs.writeFileSync(rutaDatos, JSON.stringify(datos));
  await reiniciar();
  r = await pedir(`${base()}/pagina-${PRUEBA}-2000.jpg`);
  revisar(r.estado === 404, `el servidor responde ${r.estado} (404)`);
  const erroresAntes = errores.length;
  await abrir(1.5);
  await irAPagina(PRUEBA);
  await js('__soltar()');
  await quieto();
  v = await vistas();
  const pedidos = await js('__pedidos');
  revisar(pedidos.length > 0 && pedidos.every(p => p[1] === 404) && await js('sinNitidas === true'),
          `el visor pide, recibe 404 y no insiste (${pedidos.length} pedido(s))`);
  revisar(v.length > 0 && v.every(x => x.natural === 1000), `conserva la de 1000 px (${resumen(v)})`);
  revisar(errores.length === erroresAntes, 'sin errores de JavaScript sin PDF');

  console.log('\n6. Errores');
  revisar(!errores.length, 'sin excepciones en los puntos 2 a 5' + (errores.length ? ': ' + errores.slice(0, 3).join(' | ') : ''));
  revisar(!erroresDeArranque.length, `sin excepciones al arrancar (punto 0): ${erroresDeArranque.length}`);
}

try { await probar(); }
catch (e) { malas++; console.log('  MAL   la prueba se interrumpió: ' + (e.stack || e)); }
finally { await limpiar(); }
console.log(`${malas ? malas + ' revisiones salieron mal' : 'Todo bien'} (${Math.round((Date.now() - inicio) / 1000)} s)`);
process.exit(malas ? 1 : 0);
