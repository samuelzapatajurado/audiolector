// Prueba del indice del visor (visor.html) en Chrome sin ventana.
//
// Abre cada visor en Chrome headless (no aparece nada en la pantalla) y revisa
// el indice: que liste los titulos y las paginas, que un clic en un titulo o en
// una pagina lleve a su frase, que al pasar sobre un titulo se enciendan sus
// paginas, que en pantallas angostas vaya encima y se cierre, y que en el
// celular no se salga de la pantalla. Deja fotos en CARPETA_DE_FOTOS.
//
// Uso, con Node 22 o mas nuevo (trae WebSocket):
//
//     node pruebas\prueba_visor.mjs CARPETA_DE_FOTOS salidas\LECTURA\visor.html ...
//
// Variable: CHROME (ruta de chrome.exe).

import {spawn} from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

const CHROME = process.env.CHROME || 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
const [fotos, ...visores] = process.argv.slice(2);
if (!fotos || !visores.length) {
  console.log('Uso: node pruebas\\prueba_visor.mjs CARPETA_DE_FOTOS VISOR.html ...');
  process.exit(2);
}
fs.mkdirSync(fotos, {recursive: true});
const espera = ms => new Promise(r => setTimeout(r, ms));
let malas = 0;
function revisar(cond, que) {
  if (cond) console.log('  bien ', que);
  else { malas++; console.log('  MAL  ', que); }
}

const perfil = fs.mkdtempSync(path.join(os.tmpdir(), 'audiolector_visor_'));
const puerto = 9300 + Math.floor(Math.random() * 500);
const chrome = spawn(CHROME, ['--headless=new', '--disable-gpu', `--remote-debugging-port=${puerto}`,
  `--user-data-dir=${perfil}`, '--mute-audio', '--no-first-run', 'about:blank'], {stdio: 'ignore', windowsHide: true});

async function pestana() {
  for (let i = 0; i < 60; i++) {
    try {
      const l = await (await fetch(`http://127.0.0.1:${puerto}/json/list`)).json();
      const p = l.find(x => x.type === 'page');
      if (p) return p.webSocketDebuggerUrl;
    } catch {}
    await espera(250);
  }
  throw new Error('Chrome no respondió');
}

const ws = new WebSocket(await pestana());
await new Promise(r => ws.addEventListener('open', r));
let id = 0;
const pend = new Map(), errores = [];
ws.addEventListener('message', e => {
  const m = JSON.parse(e.data);
  if (m.id && pend.has(m.id)) { pend.get(m.id)(m); pend.delete(m.id); }
  if (m.method === 'Runtime.exceptionThrown') errores.push(m.params.exceptionDetails.exception?.description || 'error');
  if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errores.push(m.params.args.map(a => a.value).join(' '));
});
const cdp = (method, params = {}) => new Promise(r => { const i = ++id; pend.set(i, r); ws.send(JSON.stringify({id: i, method, params})); });
const evaluar = async expr => {
  const r = await cdp('Runtime.evaluate', {expression: expr, awaitPromise: true, returnByValue: true});
  if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || expr);
  return r.result?.result?.value;
};
async function vista(ancho, alto, movil = false) {
  await cdp('Emulation.setDeviceMetricsOverride', {width: ancho, height: alto, deviceScaleFactor: 1, mobile: movil});
}
async function foto(nombre) {
  const r = await cdp('Page.captureScreenshot', {format: 'png'});
  fs.writeFileSync(path.join(fotos, nombre + '.png'), Buffer.from(r.result.data, 'base64'));
}
async function abrir(visor) {
  await cdp('Page.navigate', {url: pathToFileURL(path.resolve(visor)).href});
  for (let i = 0; i < 80; i++) {
    await espera(250);
    if (await evaluar(`document.readyState === 'complete' && typeof alSonar === 'function'`)) break;
  }
  await espera(400);
}

await cdp('Runtime.enable');
await cdp('Page.enable');
for (const visor of visores) {
  const nombre = path.basename(path.dirname(path.resolve(visor)));
  console.log(nombre);
  errores.length = 0;
  await evaluar(`try { localStorage.removeItem('audiolector-indice') } catch (e) {}`).catch(() => {});

  // ---- pantalla ancha: el indice es una columna y abre solo
  await vista(1500, 900);
  await abrir(visor);
  const base = await evaluar(`({titulos: I.length, filas: document.querySelectorAll('#titulos li[data-k]').length,
    paginas: Object.keys(P).length, minis: document.querySelectorAll('.mini').length,
    abierto: document.body.classList.contains('con-indice'),
    rangos: I.every(s => s.pi <= s.pf && s.n <= s.hasta && s.hasta < F.length),
    niveles: [...new Set(I.map(s => s.nivel))].sort().join(',')})`);
  revisar(base.filas === base.titulos, `el índice lista los ${base.titulos} títulos (niveles ${base.niveles || 'ninguno'})`);
  revisar(base.minis === base.paginas && base.paginas > 0, `la tira tiene las ${base.paginas} páginas`);
  revisar(base.abierto, 'en pantalla ancha el índice abre solo');
  revisar(base.rangos, 'cada sección empieza antes de donde termina, en páginas y en frases');
  const caben = await evaluar(`(() => { const n = document.getElementById('indice').getBoundingClientRect(),
      t = document.getElementById('tira').getBoundingClientRect();
    return n.bottom <= innerHeight + 1 && t.bottom <= n.bottom + 1 && t.height > 60; })()`);
  revisar(caben, 'el índice y la tira de páginas caben en la pantalla');

  if (base.titulos) {
    const k = Math.floor(base.titulos / 2);
    const ir = await evaluar(`(() => { document.querySelector('#titulos li[data-k="${k}"]').click();
      const s = I[${k}], aqui = document.querySelector('#titulos li.aqui');
      return {aqui: aqui && +aqui.dataset.k, suena: document.getElementById('f' + F[s.n].n).classList.contains('suena'),
              pie: document.getElementById('pie').textContent.includes(s.t), pagina: pagina === F[s.n].pag}; })()`);
    revisar(ir.suena && ir.pagina, 'un clic en un título lleva a su primera frase y a su página');
    revisar(ir.aqui !== null, 'el índice marca la sección que suena');
    revisar(ir.pie, 'debajo de la página se nombra la sección');
    await espera(600);
    await foto(nombre + '_ancho');
    const mira = await evaluar(`(() => { const li = document.querySelector('#titulos li[data-k="0"]');
      li.dispatchEvent(new MouseEvent('mouseover', {bubbles: true}));
      const s = I[0], esperadas = Object.keys(P).filter(n => +n >= s.pi && +n <= s.pf).length,
            encendidas = document.querySelectorAll('.mini.seccion').length;
      document.getElementById('titulos').dispatchEvent(new MouseEvent('mouseleave'));
      return esperadas === encendidas && encendidas > 0; })()`);
    revisar(mira, 'al pasar sobre un título se encienden sus páginas');
  }
  const paginas = await evaluar(`Object.keys(P).map(Number).sort((a, b) => a - b)`);
  const destino = paginas[Math.floor(paginas.length * 2 / 3)];
  const mini = await evaluar(`(() => { document.querySelector('.mini[data-p="${destino}"]').click();
    return {pagina: actual >= 0 && F[actual].pag, esta: document.querySelector('.mini.esta')?.dataset.p}; })()`);
  revisar(mini.pagina === destino && +mini.esta === destino, `un clic en la página ${destino} lleva a ella`);

  // ---- acercar la pagina a la columna, y que siga la frase
  const ESPERA_IMG = `new Promise(r => img.complete && img.naturalWidth ? r() : img.addEventListener('load', r, {once: true}))`;
  const zoom = await evaluar(`(async () => {
    const k = F.findIndex((f, j) => j > F.length / 3 && f.caja && P[f.pag] && COLUMNAS[j] && COLUMNAS[j][1] - COLUMNAS[j][0] < 600);
    if (k < 0) return {nada: true};
    if (modoPagina === 'columna') document.getElementById('acercar').click();
    marcar(k); await ${ESPERA_IMG}; await new Promise(r => setTimeout(r, 2000));   // que acabe el desplazamiento suave
    const antes = marco.offsetWidth;
    document.getElementById('acercar').click();
    await new Promise(r => setTimeout(r, 500));
    const cerca = marco.offsetWidth, ve = renglonALaVista(), dice = document.getElementById('acercar').textContent;
    const rr = (renglones.find(d => d.style.display !== 'none') || caja).getBoundingClientRect(), hh = hoja.getBoundingClientRect();
    const diag = JSON.stringify({r: [rr.left, rr.top, rr.right, rr.bottom].map(Math.round), h: [hh.left, hh.top, hh.right, hh.bottom].map(Math.round),
      st: hoja.scrollTop, sl: hoja.scrollLeft, alto: marco.offsetHeight, col: COLUMNAS[k], lin: F[k].lin, caja: F[k].caja});
    marcar(k + 3); await new Promise(r => setTimeout(r, 2000));
    const sigue = F[k + 3].pag !== pagina || !F[k + 3].caja || renglonALaVista();
    document.getElementById('acercar').click();
    await new Promise(r => setTimeout(r, 300));
    return {antes, cerca, ve, dice, sigue, vuelve: marco.offsetWidth === antes, hoja: hoja.clientWidth, diag}; })()`);
  if (zoom.nada) console.log('  (sin páginas de dos columnas: no se prueba el zoom)');
  else {
    revisar(zoom.cerca > zoom.antes * 1.3 && zoom.dice === 'Página entera', `"Ajustar a la columna" agranda la página (${zoom.antes} a ${zoom.cerca} px)`);
    revisar(zoom.ve && zoom.sigue, 'acercada, la frase que suena queda a la vista y la sigue' + (zoom.ve && zoom.sigue ? '' : ' ' + zoom.diag + ' sigue=' + zoom.sigue));
    revisar(zoom.vuelve, '"Página entera" la devuelve a su tamaño');
  }

  // ---- zoom a gusto: - y +, porcentaje, teclado y Ctrl con la rueda
  const gusto = await evaluar(`(async () => {
    const $ = x => document.getElementById(x), pausa = ms => new Promise(r => setTimeout(r, ms)), dice = () => parseInt($('zoom-valor').textContent);
    const k = F.findIndex((f, j) => j > F.length / 3 && f.caja && P[f.pag] && F[j + 3] && F[j + 3].caja);
    soltarTodo(); marcar(k); ponerZoom(1); await pausa(300);
    const r = {}, w0 = marco.offsetWidth;
    $('zoom-mas').click(); $('zoom-mas').click(); await pausa(300);
    r.mas = dice() === 125 && Math.abs(marco.offsetWidth / w0 - 1.25) < 0.01 && renglonALaVista();
    marcar(k + 3); await pausa(800);
    r.sigue = dice() === 125 && renglonALaVista();
    const doc = document.querySelector('.pag-hoja[data-p="' + F[k].pag + '"]');
    r.cajas = Math.abs(doc.offsetHeight / doc.offsetWidth - pags.get(F[k].pag).alto / pags.get(F[k].pag).ancho) < 0.01;
    // con el raton: el punto bajo el cursor no se mueve
    mirarAparte('hoja'); hoja.scrollTop = Math.min(hoja.scrollTop, hoja.scrollHeight - hoja.clientHeight - 600);
    const h = hoja.getBoundingClientRect(), x = h.left + h.width * .6, y = h.top + h.height * .4;
    const bajo = () => { const el = document.elementsFromPoint(x, y).find(e => e.classList.contains('pag-hoja')); if (!el) return null;
      const q = el.getBoundingClientRect(); return [+el.dataset.p, (x - q.left) / q.width, (y - q.top) / q.height]; };
    let a = bajo(); if (!a) { hoja.scrollTop += 60; a = bajo(); }
    const ev = new WheelEvent('wheel', {deltaY: -100, ctrlKey: true, bubbles: true, cancelable: true, clientX: x, clientY: y});
    hoja.dispatchEvent(ev); const b = bajo();
    r.rueda = ev.defaultPrevented && dice() > 125 && a[0] === b[0] && Math.abs(a[1] - b[1]) < .01 && Math.abs(a[2] - b[2]) < .01;
    r.quieta = !!libreHoja; soltarHoja(true); await pausa(400);
    const tecla = t => document.body.dispatchEvent(new KeyboardEvent('keydown', {key: t, bubbles: true}));
    tecla('0'); r.cero = dice() === 100 && marco.offsetWidth === w0;
    tecla('-'); r.menos = dice() === 90 && marco.offsetWidth < w0;
    for (let i = 0; i < 20; i++) $('zoom-menos').click();
    r.minimo = dice() === 50 && $('zoom-menos').disabled;
    for (let i = 0; i < 20; i++) $('zoom-mas').click();
    r.maximo = dice() === 300 && $('zoom-mas').disabled;
    ponerZoom(1.5); aplicarVista('pdf'); await pausa(500);
    const anc = hoja.clientWidth; ponerZoom(1); await pausa(200);
    r.ensancha = anc > hoja.clientWidth * 1.15;
    ponerZoom(1.5); aplicarVista('ambos'); await pausa(500);
    ponerIndice(false); await pausa(200); const sin = marco.offsetWidth; ponerIndice(true); await pausa(200);
    r.indice = sin > marco.offsetWidth && Math.abs(marco.offsetWidth / hoja.clientWidth - 1.5) < .02;
    return r; })()`);
  const DICE = {mas: '+ agranda la página a 125 % con la frase a la vista', sigue: 'con zoom, la página sigue la voz',
    cajas: 'la página conserva su proporción', rueda: 'Ctrl y la rueda acercan sin mover lo que está bajo el cursor',
    quieta: 'el zoom no hace volver a la voz si miras otra parte', cero: 'la tecla 0 vuelve al 100 %', menos: 'la tecla - aleja',
    minimo: 'se detiene en 50 %', maximo: 'se detiene en 300 %', ensancha: 'en Solo PDF el panel crece con la página',
    indice: 'abrir o cerrar el índice conserva el zoom'};
  for (const c in DICE) revisar(gusto[c], DICE[c]);
  await abrir(visor);
  revisar(await evaluar(`document.getElementById('zoom-valor').textContent === '150 %' && Math.abs(marco.offsetWidth / hoja.clientWidth - 1.5) < .02`),
          'el zoom se recuerda al volver a abrir');
  await evaluar(`ponerZoom(1)`);

  // ---- mirar a otro lado: el texto y la pagina se quedan quietos, con boton para volver
  const libre = await evaluar(`(async () => {
    const k = Math.floor(F.length / 2);
    soltarTodo(); marcar(k); await new Promise(r => setTimeout(r, 800));
    const art = document.querySelector('article');
    scrollTo({top: 0, behavior: 'instant'});
    art.dispatchEvent(new WheelEvent('wheel', {deltaY: -120, bubbles: true}));
    const boton = !document.getElementById('volver-frase').hidden, y = scrollY;
    marcar(k + 2); await new Promise(r => setTimeout(r, 700));
    // (unos pocos pixeles los puede mover el cambio de pagina; lo que no debe es ir a la frase)
    const quieto = Math.abs(scrollY - y) < 60 && !fraseALaVista(), movida = y + ' a ' + scrollY;
    const b = document.getElementById('volver-frase'), visible = b.getBoundingClientRect().bottom <= innerHeight && b.getBoundingClientRect().top > 0;
    b.click(); await new Promise(r => setTimeout(r, 2000));
    const vuelve = b.hidden && fraseALaVista();
    const rf = document.getElementById('f' + F[actual].n).getBoundingClientRect();
    const diag = JSON.stringify({oculto: b.hidden, top: Math.round(rf.top), bottom: Math.round(rf.bottom), alto: innerHeight, y: scrollY});
    // la pagina: desplazamiento continuo entre paginas y "Seguir la voz"
    const p0 = pagina, otra = F.findIndex(f => f.pag && f.pag !== p0 && P[f.pag]);
    const pOtraEl = otra >= 0 ? document.querySelector('#marco .pag-hoja[data-p="' + F[otra].pag + '"]') : null;
    if (modoPagina !== 'columna') document.getElementById('acercar').click();   // que la pagina tenga para donde moverse
    hoja.dispatchEvent(new WheelEvent('wheel', {deltaY: 120, bubbles: true}));
    const p0El = document.querySelector('#marco .pag-hoja[data-p="' + p0 + '"]');
    hoja.scrollTop = p0El ? p0El.offsetTop : 0;
    await new Promise(r => setTimeout(r, 200));
    const botonHoja = !document.getElementById('seguir-voz').hidden;
    const scrollAntes = hoja.scrollTop;
    if (otra >= 0) { marcar(otra); await new Promise(r => setTimeout(r, 300)); }
    const sigueEn = pagina === p0 && Math.abs(hoja.scrollTop - scrollAntes) < 5;
    // Tambien se puede bajar a mano hasta otra pagina y ver su imagen cargada
    const scrollCont = (otra < 0 || !!pOtraEl) && document.querySelectorAll('#marco .pag-hoja').length === Object.keys(P).length;
    document.getElementById('seguir-voz').click(); await new Promise(r => setTimeout(r, 500));
    const paso = (otra < 0 ? pagina === p0 : pagina === F[otra].pag) && document.getElementById('seguir-voz').hidden && renglonALaVista();
    // si la frase vuelve a verse, sigue la voz sola
    mirarAparte('texto'); libreTexto = Date.now() - 2000; revisado = 0;
    document.getElementById('f' + F[actual].n).scrollIntoView({block: 'center', behavior: 'instant'});
    quizaSoltar();
    const sola = !libreTexto && document.getElementById('volver-frase').hidden;
    document.getElementById('acercar').click();
    return {boton, quieto, movida, visible, vuelve, botonHoja, sigueEn, scrollCont, paso, sola, diag}; })()`);
  revisar(libre.boton && libre.visible, 'al mover el texto aparece "Volver a la frase" a la vista');
  revisar(libre.quieto, 'mientras tanto el texto no salta a la frase que suena' + (libre.quieto ? '' : ' (' + libre.movida + ')'));
  revisar(libre.vuelve, '"Volver a la frase" lleva a la frase que suena y se esconde' + (libre.vuelve ? '' : ' ' + libre.diag));
  revisar(libre.botonHoja && libre.sigueEn && libre.scrollCont, 'al mover la página en scroll continuo aparece "Seguir la voz" y la página se queda');
  revisar(libre.paso, '"Seguir la voz" pasa a la página que suena');
  revisar(libre.sola, 'si la frase vuelve a quedar a la vista, sigue la voz sola');
  await foto(nombre + '_zoom');

  // ---- vistas del lector: Solo PDF, Solo texto y Ambos
  await evaluar(`document.querySelector('#vista-modo [data-vista=pdf]').click()`);
  await espera(400);
  const soloPdf = await evaluar(`(() => ({
    clase: document.body.classList.contains('solo-pdf'),
    textoOculto: getComputedStyle(document.querySelector('article')).display === 'none',
    anchoHoja: Math.round(document.getElementById('hoja').getBoundingClientRect().width),
    ve: renglonALaVista(),
  }))()`);
  revisar(soloPdf.clase && soloPdf.textoOculto && soloPdf.anchoHoja > 600 && soloPdf.ve,
          `Solo PDF oculta el texto y ensancha el PDF (${soloPdf.anchoHoja} px)`);
  await foto(nombre + '_solo_pdf');
  await evaluar(`document.querySelector('#vista-modo [data-vista=texto]').click()`);
  await espera(300);
  const soloTexto = await evaluar(`document.body.classList.contains('sin-pagina') && getComputedStyle(document.querySelector('aside')).display === 'none'`);
  revisar(soloTexto, 'Solo texto oculta el PDF');
  await evaluar(`document.querySelector('#vista-modo [data-vista=ambos]').click()`);
  await espera(300);
  revisar(await evaluar(`!document.body.classList.contains('solo-pdf') && !document.body.classList.contains('sin-pagina')`),
          'Ambos vuelve a mostrar PDF y texto');

  // ---- por donde iba: se guarda, al volver a abrir sigue ahi, y se puede empezar de cero
  const METADATOS = `new Promise(r => audio.readyState ? r() : audio.addEventListener('loadedmetadata', r, {once: true}))`;
  const puesto = await evaluar(`(async () => { await ${METADATOS};
    audio.currentTime = Math.min(120, audio.duration / 2);
    await new Promise(r => setTimeout(r, 400));
    guardarPosicion();
    return audio.currentTime; })()`);
  await abrir(visor);
  const sigue = await evaluar(`(async () => { await ${METADATOS}; await new Promise(r => setTimeout(r, 400));
    return {aviso: !document.getElementById('seguir').hidden, t: audio.currentTime,
            marcada: actual === cualSuena(${puesto} * 1000) && actual >= 0,
            dice: document.getElementById('seguir-donde').textContent}; })()`);
  revisar(sigue.aviso && Math.abs(sigue.t - puesto) < 1 && sigue.marcada,
          `al volver a abrir sigue donde iba (${sigue.dice}) y marca esa frase`);
  await foto(nombre + '_sigue');
  const cero = await evaluar(`(async () => { document.getElementById('desde-cero').click();
    await new Promise(r => setTimeout(r, 400));
    return {t: audio.currentTime, aviso: !document.getElementById('seguir').hidden, guardado: localStorage.getItem(CLAVE)}; })()`);
  revisar(cero.t < 1 && !cero.aviso && cero.guardado === null, '"Empezar desde el principio" vuelve a 0:00 y lo olvida');

  // ---- pantalla mediana: el indice va encima, cerrado al abrir
  await vista(1100, 800);
  await abrir(visor);
  const medio = await evaluar(`(() => { const cerrado = !document.body.classList.contains('con-indice');
    document.getElementById('abrir-indice').click();
    const n = document.getElementById('indice'), r = n.getBoundingClientRect();
    return {cerrado, encima: getComputedStyle(n).position === 'fixed' && r.width > 200 && r.bottom <= innerHeight + 1}; })()`);
  revisar(medio.cerrado, 'en pantalla mediana el índice empieza cerrado');
  revisar(medio.encima, 'el botón Índice lo abre encima del texto');
  await foto(nombre + '_medio');
  const esc = await evaluar(`(() => { document.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}));
    return !document.body.classList.contains('con-indice'); })()`);
  revisar(esc, 'Esc lo cierra');

  // ---- celular
  await vista(390, 844, true);
  await abrir(visor);
  const movil = await evaluar(`(() => { document.getElementById('abrir-indice').click();
    const r = document.getElementById('indice').getBoundingClientRect();
    return r.right <= innerWidth + 1 && document.scrollingElement.scrollWidth <= innerWidth + 1; })()`);
  revisar(movil, 'en el celular el índice cabe y la página no se corre de lado');
  await foto(nombre + '_celular');
  revisar(!errores.length, 'sin errores de la página' + (errores.length ? ': ' + errores.slice(0, 3).join(' | ') : ''));
}
ws.close();
chrome.kill();
console.log(malas ? `${malas} revisiones salieron mal` : 'Todo bien');
process.exit(malas ? 1 : 0);
