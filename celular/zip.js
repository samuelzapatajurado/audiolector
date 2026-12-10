'use strict';
// Lector de .zip, lo justo para los paquetes de Audiolector.
//
// El computador los arma sin comprimir (el MP3 y las imagenes ya vienen
// comprimidos), asi que basta con leer el indice del final del archivo y
// cortar cada pedazo con slice(): nada se carga entero en memoria hasta que
// se pide. Para entradas chicas/medianas sin comprimir, pedazoPropio() lee el
// encabezado local y los bytes en una sola lectura del sistema de archivos
// (la mitad de viajes al disco en iOS y Android). Si alguien vuelve a
// comprimir el paquete, se descomprime con DecompressionStream.

const Zip = (() => {
  const FIN = 0x06054b50, CENTRAL = 0x02014b50, LOCAL = 0x04034b50;
  const MAX_CORTE_UNICO = 4 * 1024 * 1024;    // 4 MB: cubre todas las paginas y miniaturas

  async function vista(archivo, desde, hasta) {
    return new DataView(await archivo.slice(desde, hasta).arrayBuffer());
  }

  async function abrir(archivo) {
    const tam = archivo.size;
    if (tam < 22) throw new Error('no-zip');
    // El registro final mide 22 bytes mas un comentario de hasta 64 KB.
    const largo = Math.min(tam, 22 + 65535);
    const cola = await vista(archivo, tam - largo, tam);
    let fin = -1;
    for (let i = largo - 22; i >= 0; i--) {
      if (cola.getUint32(i, true) === FIN) { fin = i; break; }
    }
    if (fin < 0) throw new Error('no-zip');
    const cuantas = cola.getUint16(fin + 10, true);
    const tamIndice = cola.getUint32(fin + 12, true);
    const iniIndice = cola.getUint32(fin + 16, true);
    if (iniIndice + tamIndice > tam) throw new Error('zip-roto');
    const indice = await vista(archivo, iniIndice, iniIndice + tamIndice);
    const nombres = new TextDecoder();
    const entradas = new Map();
    let p = 0;
    for (let k = 0; k < cuantas; k++) {
      if (p + 46 > indice.byteLength || indice.getUint32(p, true) !== CENTRAL) throw new Error('zip-roto');
      const metodo = indice.getUint16(p + 10, true);
      const comprimido = indice.getUint32(p + 20, true);
      const tamano = indice.getUint32(p + 24, true);
      const lNombre = indice.getUint16(p + 28, true);
      const lExtra = indice.getUint16(p + 30, true);
      const lComentario = indice.getUint16(p + 32, true);
      const local = indice.getUint32(p + 42, true);
      const nombre = nombres.decode(new Uint8Array(indice.buffer, indice.byteOffset + p + 46, lNombre));
      entradas.set(nombre, {metodo, comprimido, tamano, local, lNombre});
      p += 46 + lNombre + lExtra + lComentario;
    }

    // El pedazo de un archivo de adentro, como Blob (sin leerlo todavia).
    async function pedazo(nombre) {
      const e = entradas.get(nombre);
      if (!e) return null;
      const cab = await vista(archivo, e.local, e.local + 30);
      if (cab.getUint32(0, true) !== LOCAL) throw new Error('zip-roto');
      const ini = e.local + 30 + cab.getUint16(26, true) + cab.getUint16(28, true);
      const crudo = archivo.slice(ini, ini + e.comprimido);
      if (e.metodo === 0) return crudo;
      if (e.metodo === 8 && typeof DecompressionStream === 'function') {
        const flujo = crudo.stream().pipeThrough(new DecompressionStream('deflate-raw'));
        return new Response(flujo).blob();
      }
      throw new Error('zip-comprimido');
    }

    // Copia propia en Blob (independiente del File temporal). Para paginas sin
    // comprimir hace una sola lectura de encabezado + contenido.
    async function pedazoPropio(nombre, tipo) {
      const e = entradas.get(nombre);
      if (!e) return null;
      if (e.metodo === 0 && e.comprimido <= MAX_CORTE_UNICO) {
        const finEst = Math.min(tam, e.local + 30 + e.lNombre + 256 + e.comprimido);
        const buf = await archivo.slice(e.local, finEst).arrayBuffer();
        if (buf.byteLength < 30) throw new Error('zip-roto');
        const cab = new DataView(buf, 0, 30);
        if (cab.getUint32(0, true) !== LOCAL) throw new Error('zip-roto');
        const ini = 30 + cab.getUint16(26, true) + cab.getUint16(28, true);
        if (ini + e.comprimido <= buf.byteLength) {
          const bytes = new Uint8Array(buf, ini, e.comprimido);
          return {blob: new Blob([bytes], {type: tipo}), bytes: e.comprimido};
        }
      }
      const trozo = await pedazo(nombre);
      if (!trozo) return null;
      const datos = await trozo.arrayBuffer();
      return {blob: new Blob([datos], {type: tipo}), bytes: datos.byteLength};
    }

    return {entradas, pedazo, pedazoPropio};
  }

  return {abrir};
})();
