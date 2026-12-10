// Prueba de las notas del visor (resaltar, subrayar, anotar) con el servidor.
//
// Copia una lectura a una carpeta temporal, arranca servidor.py ahi (otro
// puerto y otra clave que los de Samuel), abre el visor en Chrome sin ventana y
// revisa: la barrita al seleccionar, resaltar, subrayar, la nota escrita, que
// quede en notas.json y notas.md, que vuelva al recargar (tambien si el texto se
// corrio), la lista del panel, borrar, por donde va (avance.json), que sin
// servidor quede pendiente y se mande despues, y que el servidor no atienda
// pedidos sin la clave, con otro nombre de anfitrion o fuera de la carpeta.
//
//     node pruebas\prueba_notas.mjs CARPETA_DE_FOTOS salidas\LECTURA
//
// Variables: CHROME y AUDIOLECTOR_PYTHON.

import {spawn, spawnSync} from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const AQUI = path.dirname(fileURLToPath(import.meta.url));
const RAIZ = path.resolve(AQUI, '..');
const CHROME = process.env.CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const PYTHON = process.env.AUDIOLECTOR_PYTHON || 'C:\\Herramientas\\audiolector\\.venv\\Scripts\\python.exe';
const [fotos, origen] = process.argv.slice(2);
if (!fotos || !origen) { console.log('Uso: node pruebas\\prueba_notas.mjs CARPETA_DE_FOTOS salidas\\LECTURA'); process.exit(2); }
fs.mkdirSync(fotos, {recursive: true});
const espera = ms => new Promise(r => setTimeout(r, ms));
let malas = 0;
function revisar(cond, que) { if (cond) console.log('  bien ', que); else { malas++; console.log('  MAL  ', que); } }

// ---- la lectura copiada y el servidor
const TEMPORAL = fs.mkdtempSync(path.join(os.tmpdir(), 'audiolector_notas_'));
const SALIDAS = path.join(TEMPORAL, 'salidas'), NOMBRE = path.basename(path.resolve(origen));
const CARPETA = path.join(SALIDAS, NOMBRE);
fs.cpSync(path.resolve(origen), CARPETA, {recursive: true});
for (const f of ['notas.json', 'notas.md', 'avance.json']) fs.rmSync(path.join(CARPETA, f), {force: true});
const PUERTO = 47390 + Math.floor(Math.random() * 40);
const entorno = {...process.env, LOCALAPPDATA: TEMPORAL};
let servidor = null;
function arrancar() {
  servidor = spawn(PYTHON, [path.join(RAIZ, 'servidor.py'), '--salidas', SALIDAS, '--puerto', String(PUERTO)],
                   {env: entorno, stdio: 'ignore', windowsHide: true});
}
function pedir(ruta, {metodo = 'GET', host = `127.0.0.1:${PUERTO}`, tipo, cuerpo} = {}) {
  return new Promise(ok => {
    const r = http.request({host: '127.0.0.1', port: PUERTO, path: ruta, method: metodo,
                            headers: {Host: host, ...(tipo ? {'Content-Type': tipo} : {}),
                                      ...(cuerpo ? {'Content-Length': Buffer.byteLength(cuerpo)} : {})}},
                           res => { res.resume(); res.on('end', () => ok(res.statusCode)); });
    r.on('error', () => ok(0));
    if (cuerpo) r.write(cuerpo);
    r.end();
  });
}
arrancar();
let CLAVE = null;
for (let i = 0; i < 60 && !CLAVE; i++) {
  await espera(200);
  try { CLAVE = JSON.parse(fs.readFileSync(path.join(TEMPORAL, 'Audiolector', 'servidor.json'), 'utf8')).clave; } catch {}
}
for (let i = 0; i < 40 && (await pedir(`/${CLAVE}/vivo`)) !== 200; i++) await espera(150);
const URL_VISOR = `http://127.0.0.1:${PUERTO}/${CLAVE}/l/${encodeURIComponent(NOMBRE)}/visor.html`;
const enDisco = f => { try { return JSON.parse(fs.readFileSync(path.join(CARPETA, f), 'utf8')); } catch { return null; } };

console.log('El servidor');
revisar(await pedir(`/${CLAVE}/vivo`) === 200, 'responde con la clave');
revisar(await pedir('/otra-clave/vivo') === 404, 'sin la clave, no');
revisar(await pedir(`/${CLAVE}/vivo`, {host: 'evil.example:' + PUERTO}) === 404, 'con otro nombre de anfitrión, no');
revisar(await pedir(`/${CLAVE}/l/..%2F..%2Fsalidas/visor.html`) === 404, 'fuera de la carpeta de lecturas, no');
revisar(await pedir(`/${CLAVE}/l/${encodeURIComponent(NOMBRE)}/visor_datos.json`) === 404, 'solo los archivos del visor');
revisar(await pedir(`/${CLAVE}/l/${encodeURIComponent(NOMBRE)}/notas.json`, {metodo: 'PUT', tipo: 'text/plain', cuerpo: '{}'}) === 415,
        'guardar sin JSON, no (una página de otro sitio no puede mandarlo sin permiso)');

// ---- Chrome
const perfil = path.join(TEMPORAL, 'perfil');
const chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${perfil}`, '--mute-audio',
  '--no-first-run', '--no-default-browser-check', '--disable-extensions', 'about:blank'], {stdio: 'ignore', windowsHide: true});
const puertoCdp = path.join(perfil, 'DevToolsActivePort');
for (let i = 0; i < 100 && !fs.existsSync(puertoCdp); i++) await espera(100);
const [pc, ruta] = fs.readFileSync(puertoCdp, 'utf8').trim().split(/\r?\n/);
const ws = new WebSocket(`ws://127.0.0.1:${pc}${ruta}`);
await new Promise(r => ws.addEventListener('open', r));
let id = 0;
const pend = new Map(), errores = [];
let sesion = null;
ws.addEventListener('message', e => {
  const m = JSON.parse(e.data);
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errores.push(m.params.exceptionDetails.exception?.description || 'error');
});
const cdp = (method, params = {}, s = sesion) => new Promise(r => {
  const i = ++id; pend.set(i, r); ws.send(JSON.stringify({id: i, method, params, sessionId: s || undefined}));
});
const {result: {targetInfos}} = await cdp('Target.getTargets', {}, null);
const {result: {sessionId}} = await cdp('Target.attachToTarget', {targetId: targetInfos.find(t => t.type === 'page').targetId, flatten: true}, null);
sesion = sessionId;
await cdp('Runtime.enable');
await cdp('Page.enable');
await cdp('Emulation.setDeviceMetricsOverride', {width: 1500, height: 900, deviceScaleFactor: 1, mobile: false});
const js = async expr => {
  const r = await cdp('Runtime.evaluate', {expression: expr, awaitPromise: true, returnByValue: true, userGesture: true});
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || expr);
  return r.result?.result?.value;
};
async function abrir() {
  await cdp('Page.navigate', {url: URL_VISOR});
  for (let i = 0; i < 80; i++) {
    await espera(250);
    try { if (await js(`document.readyState === 'complete' && window.conNotas === true`)) break; } catch {}
  }
  await espera(900);
}
async function foto(nombre) {
  const r = await cdp('Page.captureScreenshot', {format: 'png'});
  fs.writeFileSync(path.join(fotos, nombre + '.png'), Buffer.from(r.result.data, 'base64'));
}
// Selecciona de la frase k0 (letra o0) a la k1 (letra o1), como con el raton, y suelta.
const seleccionar = (k0, o0, k1, o1) => js(`(() => {
  const p = (k, o) => { const w = document.createTreeWalker(spanK[k], NodeFilter.SHOW_TEXT); let l = 0;
    while (w.nextNode()) { const t = w.currentNode; if (o <= l + t.length) return [t, o - l]; l += t.length; } };
  const [a, oa] = p(${k0}, ${o0}), [b, ob] = p(${k1}, ${o1});
  const r = document.createRange(); r.setStart(a, oa); r.setEnd(b, ob);
  spanK[${k0}].scrollIntoView({block: 'center'});
  getSelection().removeAllRanges(); getSelection().addRange(r);
  articulo.dispatchEvent(new MouseEvent('mouseup', {bubbles: true}));
  return r.toString(); })()`);

console.log('\nResaltar, subrayar y anotar');
await abrir();
revisar(await js('EN_SERVIDOR && notas.length === 0'), 'abre desde el servidor, sin notas');
const seVe = el => js(`getComputedStyle(${el}).display !== 'none'`);
revisar(!(await seVe('barrita')) && !(await seVe('editor')), 'al abrir no se ve la barrita ni el cuadro');
// Frases largas para probar: la 6 y la 12, y la 20 y 21 juntas.
const ks = await js(`spanK.map((s, k) => [k, s ? s.textContent.length : 0]).filter(([k, n]) => n > 80).map(([k]) => k).slice(3, 8)`);
const [ka, kb, kc] = ks;
const sel1 = await seleccionar(ka, 10, ka, 60);
await espera(200);
revisar(await js('!barrita.hidden') && await seVe('barrita'), 'al seleccionar sale la barrita');
await foto('1_barrita');
// Un clic en otro lado (sin elegir color) la cierra, tambien a la vista.
await js(`(() => { const s = spanK[${ka} + 1] || spanK[${ka}];
  s.dispatchEvent(new MouseEvent('mousedown', {bubbles: true})); getSelection().removeAllRanges();
  articulo.dispatchEvent(new MouseEvent('mouseup', {bubbles: true})); })()`);
await espera(200);
revisar(!(await seVe('barrita')), 'un clic en otro lado cierra la barrita');
await seleccionar(ka, 10, ka, 60);
await espera(200);
await js(`barrita.querySelector('[data-color=verde]').click()`);
await espera(900);
let d = enDisco('notas.json');
revisar(await js(`articulo.querySelectorAll('mark.c-verde').length > 0 && getSelection().isCollapsed`), 'queda resaltado en verde');
revisar(!(await seVe('barrita')), 'al elegir el color la barrita se va');
revisar(d && d.notas.length === 1 && d.notas[0].cita === sel1.replace(/\s+/g, ' ').trim(), 'se guardó en notas.json con la cita');
revisar(fs.existsSync(path.join(CARPETA, 'notas.md')) && fs.readFileSync(path.join(CARPETA, 'notas.md'), 'utf8').includes(d.notas[0].cita),
        'y en notas.md');

await seleccionar(kb, 0, kc, 30);
await espera(200);
await js(`barrita.querySelector('[data-accion=nota]').click()`);
await espera(300);
revisar(await js('!editor.hidden && document.activeElement === textoNota'), 'Nota abre el cuadro para escribir');
await js(`textoNota.value = 'Esto es clave para el examen'; textoNota.dispatchEvent(new Event('input'))`);
await foto('2_nota');
await espera(1500);
d = enDisco('notas.json');
revisar(d && d.notas.length === 2 && d.notas[1].nota === 'Esto es clave para el examen' && d.notas[1].k0 === kb && d.notas[1].k1 === kc,
        'la nota de dos frases quedó guardada con su texto');
revisar(fs.readFileSync(path.join(CARPETA, 'notas.md'), 'utf8').includes('Esto es clave para el examen'), 'notas.md trae la nota');
// Enter guarda y cierra (sin tocar Listo); Mayus+Enter no cierra.
await js(`textoNota.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', shiftKey: true, bubbles: true, cancelable: true}))`);
revisar(await js('!editor.hidden'), 'Mayús+Enter no cierra el cuadro');
await js(`textoNota.value = 'Esto es clave para el examen (repasar)'; textoNota.dispatchEvent(new Event('input'))`);
await js(`textoNota.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, cancelable: true}))`);
await espera(1200);
revisar(await js('editor.hidden') && enDisco('notas.json').notas[1].nota === 'Esto es clave para el examen (repasar)',
        'Enter guarda la nota y cierra el cuadro');
await js(`articulo.querySelector('mark[data-nota="' + notas[0].id + '"]').click()`);
await espera(200);
revisar(await js('!editor.hidden && editando === notas[0]'), 'clic en lo resaltado abre su cuadro');
await js(`editor.querySelector('[data-accion=subrayar]').click()`);
await espera(900);
revisar(await js(`articulo.querySelector('mark[data-nota="' + notas[0].id + '"]').classList.contains('sub')`) &&
        enDisco('notas.json').notas[0].estilo === 'subrayado', 'se cambia a subrayado');
await js(`editor.querySelector('[data-accion=listo]').click()`);

console.log('\nAl volver a abrir');
await abrir();
revisar(await js(`notas.length === 2 && notas.every(x => !x.perdida) && articulo.querySelectorAll('mark.nota').length >= 2`),
        'vuelven las dos marcas');
revisar(await js(`articulo.querySelector('mark.con-nota.fin') !== null`), 'la que tiene nota lleva el lápiz');
await js(`ponerIndice(true); verPestana('notas')`);
await espera(300);
revisar(await js(`listaNotas.querySelectorAll('li[data-nota]').length === 2 && document.getElementById('n-notas').textContent === '2'`),
        'el panel Notas las lista y el botón dice 2');
await js(`listaNotas.querySelectorAll('li[data-nota]')[1].click()`);
await espera(800);
const salto = await js(`({t: audio.currentTime, ini: F[nCercano(notas[1].k0)].ini / 1000, pagina, pag: F[nCercano(notas[1].k0)].pag,
                          marcasPagina: marco.querySelectorAll('.marca-pag').length})`);
revisar(Math.abs(salto.t - salto.ini) < 1 && salto.pagina === salto.pag, 'clic en una nota lleva a su frase y a su página');
revisar(salto.marcasPagina > 0, 'en la página del PDF se ven los renglones marcados');
await foto('3_panel_notas');

console.log('\nSi el texto se corrió (lectura rehecha)');
const corrida = enDisco('notas.json');
corrida.notas[0].k0 += 2; corrida.notas[0].k1 += 2;
corrida.notas[1].color = 'rosa'; corrida.notas[1].estilo = 'resaltado';
fs.writeFileSync(path.join(CARPETA, 'notas.json'), JSON.stringify(corrida));
await abrir();
revisar(await js(`!notas[0].perdida && notas[0].k0 === ${ka}`), 'la encuentra por la cita y la vuelve a poner donde iba');
revisar(await js(`notas[1].color === 'rojo' && articulo.querySelector('mark.c-rojo') !== null`), 'una marca vieja en rosa sale en rojo');

console.log('\nBorrar y por dónde va');
await js(`articulo.querySelector('mark[data-nota="' + notas[1].id + '"]').click()`);
await js(`editor.querySelector('[data-accion=borrar]').click()`);
await espera(900);
d = enDisco('notas.json');
revisar(d.notas.filter(x => !x.borrada).length === 1 && (await js(`articulo.querySelectorAll('mark[data-nota="' + notas[1].id + '"]').length`)) === 0,
        'borrar la quita del texto y del archivo');
await js(`(async () => { await new Promise(r => audio.readyState ? r() : audio.addEventListener('loadedmetadata', r, {once: true}));
  audio.currentTime = 200; await new Promise(r => setTimeout(r, 300)); guardarPosicion(); })()`);
await espera(700);
const av = enDisco('avance.json');
revisar(av && Math.abs(av.t - 200) < 1 && av.terminada === false, 'por dónde va queda en avance.json');

console.log('\nSin servidor');
servidor.kill();
await espera(700);
await seleccionar(kb, 5, kb, 40);
await js(`barrita.querySelector('[data-color=azul]').click()`);
await espera(1500);
revisar(await js(`estadoEl.classList.contains('mal') && !!localStorage.getItem(PENDIENTES)`), 'avisa que no se guardó y lo deja pendiente');
await foto('4_sin_servidor');
arrancar();
for (let i = 0; i < 40 && (await pedir(`/${CLAVE}/vivo`)) !== 200; i++) await espera(150);
await js('enviarNotas()');
await espera(900);
d = enDisco('notas.json');
revisar(d.notas.filter(x => !x.borrada).length === 2 && !(await js('localStorage.getItem(PENDIENTES)')),
        'al volver el servidor (misma clave), se guarda lo pendiente');

console.log('\nSubrayar directo sobre el PDF sin duplicados');
const fPdf = await js(`(() => {
  const usadas = new Set();
  for (const x of vivas()) for (let k = x.k0; k <= x.k1; k++) usadas.add(k);
  return F.findIndex((f, n) => f.lin && f.lin.length && !usadas.has(kDeN(n)));
})()`);
await js(`abrirSelPdf(${fPdf}, ${fPdf})`);
await espera(200);
revisar(await js(`!barrita.hidden && marco.querySelectorAll('.sel-pag').length > 0`),
        'seleccionar una frase directo en el PDF muestra la capa azul y la barrita');
await js(`barrita.querySelector('[data-accion=subrayar]').click()`);
await espera(900);
const subPdf = await js(`(() => {
  const v = vivas(), ult = v[v.length - 1];
  return {total: v.length, estilo: ult && ult.estilo,
          enPdf: marco.querySelectorAll('.marca-pag.c-sub[data-nota="' + ult.id + '"]').length,
          enTexto: articulo.querySelectorAll('mark.nota.sub[data-nota="' + ult.id + '"]').length,
          id: ult && ult.id};
})()`);
revisar(subPdf.total === 3 && subPdf.estilo === 'subrayado' && subPdf.enPdf > 0 && subPdf.enTexto > 0,
        'subrayar desde el PDF guarda una sola nota y la pinta en PDF y texto');
await js(`abrirSelPdf(${fPdf}, ${fPdf})`);
await espera(200);
revisar(await js(`!editor.hidden && editando && editando.id === ${JSON.stringify(subPdf.id)} && vivas().length === 3`),
        'volver a tocar una frase ya marcada en el PDF abre su editor sin duplicarla');
await js(`editor.querySelector('[data-accion=borrar]').click()`);
await espera(900);
revisar(await js(`vivas().length === 2`), 'borrar esa nota de prueba deja las 2 anteriores');

revisar(!errores.length, 'sin errores de la página' + (errores.length ? ': ' + errores.slice(0, 3).join(' | ') : ''));
ws.close();
chrome.kill();
servidor.kill();
console.log(malas ? `${malas} revisiones salieron mal` : 'Todo bien');
process.exit(malas ? 1 : 0);
