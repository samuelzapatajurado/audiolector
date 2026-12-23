# -*- coding: utf-8 -*-
"""Sirve los visores de Audiolector en este PC y guarda lo que escribe el visor.

Abierto como archivo (file://), el visor no puede escribir en el disco. Abierto
desde aqui (http://127.0.0.1), guarda en la carpeta de cada lectura:

    notas.json   lo resaltado, subrayado y anotado
    notas.md     lo mismo, para leerlo o pegarlo en Obsidian
    avance.json  por donde va (lo muestra Mis lecturas)

Solo responde en 127.0.0.1, a pedidos que traen la clave de este PC (se crea una
vez y se guarda en %LOCALAPPDATA%\\Audiolector\\servidor.json), y solo dentro de
la carpeta de lecturas. No usa internet. Lo arranca la ventana al abrir una
lectura; corre aparte para seguir guardando aunque se cierre la ventana, y se
apaga solo cuando pasan ESPERA segundos sin que ningun visor le hable (el visor
le avisa cada minuto que sigue abierto).

    pythonw servidor.py --salidas CARPETA_DE_LECTURAS

Tambien dibuja una pagina del PDF con mas detalle cuando el visor la acerca
(pagina-31-2000.jpg: la pagina 31 a 2000 pixeles de ancho). Para eso usa PyMuPDF
y Pillow, que se cargan solo al pedir la primera; lo demas es la biblioteca
estandar de Python.
"""
import argparse
import io
import json
import os
import re
import secrets
import sys
import threading
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PUERTO = int(os.environ.get("AUDIOLECTOR_PUERTO") or 47318)
ESPERA = 15 * 60                        # segundos sin pedidos antes de apagarse
LIMITE = 8 * 1024 * 1024                # lo mas que se acepta en un pedido para guardar
CONFIG = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Audiolector" / "servidor.json"
_RE_CARPETA = re.compile(r"[^/\\]+")
_RE_PAGINA = re.compile(r"pagina-(\d{1,5})-(\d{4})\.jpg")
PDF_COPIA = "documento.pdf"             # la copia del PDF que queda en la carpeta de la lectura
ANCHOS = (1500, 2000, 2800, 3600)       # los mismos del visor (NIVELES)
TIPOS = {".html": "text/html; charset=utf-8", ".mp3": "audio/mpeg", ".json": "application/json; charset=utf-8",
         ".md": "text/markdown; charset=utf-8"}


def clave_del_pc(config=CONFIG):
    """La clave que va en cada direccion. Se crea una vez: con la misma clave, un
    visor que quedo abierto vuelve a guardar cuando el servidor arranca de nuevo."""
    try:
        d = json.loads(Path(config).read_text(encoding="utf-8"))
        if isinstance(d.get("clave"), str) and len(d["clave"]) >= 16:
            return d["clave"]
    except (OSError, ValueError, AttributeError):
        pass
    clave = secrets.token_urlsafe(18)
    Path(config).parent.mkdir(parents=True, exist_ok=True)
    Path(config).write_text(json.dumps({"clave": clave}), encoding="utf-8")
    return clave


def escribir(ruta, texto):
    """Escribe de una vez (archivo temporal y reemplazo). OneDrive a veces tiene
    el archivo tomado un instante: se reintenta."""
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(texto, encoding="utf-8")
    for intento in range(8):
        try:
            os.replace(tmp, ruta)
            return
        except PermissionError:
            if intento == 7:
                raise
            time.sleep(0.25)


# ----------------------------------------------------------------------
#  Notas: la misma regla en el visor del PC, en el iPhone y aqui
# ----------------------------------------------------------------------
def unir_notas(a, b):
    """Las notas de a y b juntas, sin repetir: por id, y si el mismo id esta
    en las dos, la editada despues (si empatan, la de a). Las borradas se
    conservan con borrada=True, para que el borrado tambien viaje."""
    juntas = {}
    for lista in (a, b):
        for n in lista or []:
            if not (isinstance(n, dict) and isinstance(n.get("id"), str)):
                continue
            n = {k: v for k, v in n.items() if k != "perdida"}
            antes = juntas.get(n["id"])
            if antes is None or (n.get("editada") or 0) > (antes.get("editada") or 0):
                juntas[n["id"]] = n
    return sorted(juntas.values(), key=lambda n: (n.get("k0") or 0, n.get("o0") or 0))


def leer_notas(carpeta):
    """(notas, lo demas de notas.json) de una lectura; ([], {}) si no hay."""
    try:
        d = json.loads((Path(carpeta) / "notas.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return [], {}
    if not isinstance(d, dict) or not isinstance(d.get("notas"), list):
        return [], {}
    return d["notas"], d


def guardar_notas(carpeta, notas, rehacer_md=False):
    """Escribe notas.json. rehacer_md: notas.md quedo atrasado (llegaron notas
    de otro lado); el visor lo rehace la proxima vez que se abra."""
    guardado = {"version": 1, "guardado": int(time.time() * 1000), "notas": notas}
    if rehacer_md:
        guardado["rehacer_md"] = True
    escribir(Path(carpeta) / "notas.json", json.dumps(guardado, ensure_ascii=False, indent=1))
    return guardado


def juntar_notas(carpeta, nuevas):
    """Junta nuevas con las de la carpeta. Devuelve cuantas vivas no estaban;
    si nada cambia, no escribe (Mis lecturas se refresca cuando notas.json cambia)."""
    viejas, d = leer_notas(carpeta)
    juntas = unir_notas(viejas, nuevas)
    if juntas == unir_notas(viejas, []):
        return 0
    antes = {n.get("id") for n in viejas if isinstance(n, dict) and not n.get("borrada")}
    guardar_notas(carpeta, juntas, rehacer_md=True)
    return sum(1 for n in juntas if not n.get("borrada") and n["id"] not in antes)


# ----------------------------------------------------------------------
#  Paginas nitidas, dibujadas del PDF al acercarlas
# ----------------------------------------------------------------------
def pdf_de(carpeta):
    """El PDF de una lectura: su copia o, si no la tiene, el original. None si ya no esta."""
    carpeta = Path(carpeta)
    if (carpeta / PDF_COPIA).is_file():
        return carpeta / PDF_COPIA
    try:
        pdf = json.loads((carpeta / "visor_datos.json").read_text(encoding="utf-8")).get("pdf")
        return Path(pdf) if pdf and Path(pdf).is_file() else None
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def _librerias():
    """PyMuPDF y Pillow. En desarrollo este proceso corre con el Python base y
    hay que sumarle el entorno del motor, igual que hace ventana.py."""
    try:
        import pymupdf
        from PIL import Image
    except ImportError:
        import site
        base = Path(r"C:\Herramientas\audiolector")
        for entorno in (os.environ.get("AUDIOLECTOR_ENTORNO"), base / ".venv_onnx", base / ".venv"):
            if entorno and (Path(entorno) / "Lib" / "site-packages").is_dir():
                site.addsitedir(str(Path(entorno) / "Lib" / "site-packages"))
                break
        import pymupdf
        from PIL import Image
    return pymupdf, Image


class Paginas:
    """Dibuja paginas de una en una (PyMuPDF no admite varios hilos) y recuerda las ultimas."""

    def __init__(self, cuantas=16):
        self.cuantas, self.hechas, self.turno = cuantas, OrderedDict(), threading.Lock()

    def pedir(self, carpeta, n, ancho):
        """El JPEG de la pagina n, o None si la lectura ya no tiene su PDF."""
        with self.turno:
            clave = (str(carpeta), n, ancho)
            if clave in self.hechas:
                self.hechas.move_to_end(clave)
                return self.hechas[clave]
            pdf = pdf_de(carpeta)
            if pdf is None:
                return None
            pymupdf, Image = _librerias()
            # Se abre y se cierra cada vez: abierto, Windows no dejaria mover ni borrar el PDF.
            with pymupdf.open(str(pdf)) as doc:
                if not 1 <= n <= len(doc):
                    raise ValueError(f"no hay página {n}")
                pag = doc[n - 1]
                z = ancho / pag.rect.width
                pix = pag.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
                imagen = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            salida = io.BytesIO()
            imagen.save(salida, "JPEG", quality=85)
            self.hechas[clave] = salida.getvalue()
            while len(self.hechas) > self.cuantas:
                self.hechas.popitem(last=False)
            return self.hechas[clave]


class Servidor(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, salidas, clave, puerto=PUERTO):
        super().__init__(("127.0.0.1", puerto), Manejador)
        self.salidas = Path(salidas).resolve()
        self.clave = clave
        self.ultimo = time.time()
        self.paginas = Paginas()


class Manejador(BaseHTTPRequestHandler):
    server_version = "Audiolector"
    sys_version = ""

    def log_message(self, *a):          # con pythonw no hay donde escribir
        pass

    # --------------------------------------------------------------- ayudas
    def _responder(self, codigo, cuerpo=b"", tipo="application/json; charset=utf-8", extra=None):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(cuerpo)

    def _json(self, codigo, datos):
        self._responder(codigo, json.dumps(datos, ensure_ascii=False).encode("utf-8"))

    def _destino(self):
        """(carpeta, archivo) de una direccion /<clave>/l/<carpeta>/<archivo>, o
        ("vivo", None); None si no es valida. Solo carpetas que estan
        directamente dentro de la de lecturas, y solo los archivos de una lectura."""
        anfitrion = (self.headers.get("Host") or "").lower()
        if anfitrion not in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"):
            return None                 # otro nombre apuntando aqui (rebinding de DNS): no
        from urllib.parse import unquote, urlsplit
        partes = [unquote(p) for p in urlsplit(self.path).path.split("/") if p]
        if not partes or not secrets.compare_digest(partes[0], self.server.clave):
            return None
        if partes[1:] == ["vivo"]:
            return "vivo", None
        if len(partes) != 4 or partes[1] != "l" or not _RE_CARPETA.fullmatch(partes[2]) or partes[2] in (".", ".."):
            return None
        carpeta = (self.server.salidas / partes[2]).resolve()
        if carpeta.parent != self.server.salidas or not (carpeta / "visor.html").is_file():
            return None
        archivo = partes[3]
        if archivo not in ("visor.html", "notas.json", "avance.json", "notas.md") and not _RE_PAGINA.fullmatch(archivo) and not (
                archivo.lower().endswith(".mp3") and (carpeta / archivo).is_file() and "/" not in archivo):
            return None
        return carpeta, archivo

    # --------------------------------------------------------------- pedidos
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        self.server.ultimo = time.time()
        destino = self._destino()
        if destino is None:
            return self._responder(404, b"{}")
        carpeta, archivo = destino
        if carpeta == "vivo":
            return self._json(200, {"audiolector": True, "salidas": str(self.server.salidas)})
        pagina = _RE_PAGINA.fullmatch(archivo)
        if pagina:
            return self._enviar_pagina(carpeta, int(pagina.group(1)), int(pagina.group(2)))
        ruta = carpeta / archivo
        if not ruta.is_file():
            return self._json(200, {}) if archivo.endswith(".json") else self._responder(404, b"{}")
        tipo = TIPOS.get(ruta.suffix.lower(), "application/octet-stream")
        if ruta.suffix.lower() != ".mp3":
            return self._responder(200, ruta.read_bytes(), tipo)
        self._enviar_audio(ruta, tipo)

    def _enviar_pagina(self, carpeta, n, ancho):
        """404: esta lectura no tiene PDF. 500: esa pagina no se pudo dibujar."""
        if ancho not in ANCHOS:
            return self._responder(400, b"{}")
        try:
            jpg = self.server.paginas.pedir(carpeta, n, ancho)
        except Exception as e:          # un PDF dañado no puede tumbar el guardado de notas
            return self._json(500, {"error": str(e)})
        if jpg is None:
            return self._responder(404, b"{}")
        try:
            self._responder(200, jpg, "image/jpeg")
        except (ConnectionError, OSError):
            pass                        # el visor ya paso a otra pagina

    def _enviar_audio(self, ruta, tipo):
        """El audio por pedazos: sin "Range", el navegador no deja saltar."""
        total = ruta.stat().st_size
        rango = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range") or "")
        if rango and (rango.group(1) or rango.group(2)):
            if rango.group(1):
                ini = int(rango.group(1))
                fin = min(int(rango.group(2)), total - 1) if rango.group(2) else total - 1
            else:
                ini, fin = max(0, total - int(rango.group(2))), total - 1
            if ini > fin or ini >= total:
                return self._responder(416, b"", tipo, {"Content-Range": f"bytes */{total}"})
            codigo, cabeceras = 206, {"Content-Range": f"bytes {ini}-{fin}/{total}"}
        else:
            ini, fin, codigo, cabeceras = 0, total - 1, 200, {}
        largo = fin - ini + 1
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(largo))
        self.send_header("Accept-Ranges", "bytes")
        for k, v in cabeceras.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command == "HEAD":
            return
        try:
            with ruta.open("rb") as f:
                f.seek(ini)
                quedan = largo
                while quedan > 0:
                    trozo = f.read(min(256 * 1024, quedan))
                    if not trozo:
                        break
                    self.wfile.write(trozo)
                    quedan -= len(trozo)
        except (ConnectionError, OSError):
            pass                        # el navegador corto (salto a otro punto)

    def do_PUT(self):
        self.server.ultimo = time.time()
        destino = self._destino()
        if destino is None or destino[0] == "vivo" or destino[1] not in ("notas.json", "avance.json"):
            return self._responder(404, b"{}")
        # Solo el visor de esta misma direccion: una pagina de otro sitio no puede mandar JSON aqui sin preguntar.
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._responder(415, b"{}")
        try:
            largo = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            largo = -1
        if not 0 < largo <= LIMITE:
            return self._responder(413, b"{}")
        try:
            datos = json.loads(self.rfile.read(largo).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return self._responder(400, b"{}")
        if not isinstance(datos, dict):
            return self._responder(400, b"{}")
        carpeta, archivo = destino
        try:
            if archivo == "notas.json":
                notas = datos.get("notas")
                if not isinstance(notas, list):
                    return self._responder(400, b"{}")
                md = datos.get("md")
                # Se junta con lo del disco: si mientras el visor estaba abierto llegaron
                # notas del iPhone, no se pierden. Si hay alguna que el visor no tenia,
                # su notas.md no las trae y se rehace la proxima vez que se abra.
                viejas, _ = leer_notas(carpeta)
                juntas = unir_notas(notas, viejas)
                suyas = {n.get("id") for n in notas if isinstance(n, dict)}
                faltan = any(n["id"] not in suyas for n in juntas)
                guardado = guardar_notas(carpeta, juntas, rehacer_md=faltan)
                if isinstance(md, str) and md.strip():
                    escribir(carpeta / "notas.md", md)
                elif (carpeta / "notas.md").is_file():
                    (carpeta / "notas.md").unlink()
                return self._json(200, {"guardado": guardado["guardado"], "faltan": faltan})
            avance = {k: datos[k] for k in ("t", "duracion", "terminada", "cuando") if k in datos}
            if not isinstance(avance.get("t"), (int, float)):
                return self._responder(400, b"{}")
            escribir(carpeta / "avance.json", json.dumps(avance))
            return self._json(200, {"ok": True})
        except OSError as e:
            return self._json(500, {"error": str(e)})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--salidas", required=True, help="la carpeta de las lecturas (salidas/)")
    ap.add_argument("--puerto", type=int, default=PUERTO)
    ap.add_argument("--espera", type=int, default=ESPERA, help="segundos sin pedidos antes de apagarse")
    a = ap.parse_args(argv)
    for nombre in ("stdout", "stderr"):         # pythonw no tiene salida
        if getattr(sys, nombre) is None:
            setattr(sys, nombre, open(os.devnull, "w", encoding="utf-8"))
    try:
        s = Servidor(a.salidas, clave_del_pc(), a.puerto)
    except OSError:
        return 1                                # ya hay uno corriendo en ese puerto
    hilo = threading.Thread(target=s.serve_forever, daemon=True)
    hilo.start()
    while time.time() - s.ultimo < a.espera:
        time.sleep(5)
    s.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
