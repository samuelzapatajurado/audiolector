# -*- coding: utf-8 -*-
"""Transferencia directa de paquetes .zip al celular por Wi-Fi local (con código QR).

Solo usa la biblioteca estándar de Python (100 % offline, sin dependencias
externas ni internet):

- Genera un código QR estándar ISO/IEC 18004 (modo byte, corrección M,
  versiones 1–6, hasta 106 bytes) directamente como SVG vectorial.
- Arranca un servidor HTTP efímero en la red local (0.0.0.0, puerto libre,
  token aleatorio de sesión) que entrega exclusivamente el paquete .zip de la
  lectura elegida en streaming de 1 MB por bloque (con soporte Range).
- Se apaga solo al cerrar el cuadro, al cerrar Audiolector o tras 10 minutos
  sin actividad.
"""

from __future__ import annotations

import html
import os
import re
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote, urlsplit

# ----------------------------------------------------------------------
#  Generador QR estándar ISO/IEC 18004 (Byte mode, EC Level M, V1–V6)
# ----------------------------------------------------------------------
# Tabla de parámetros para Nivel M (15 % de recuperación de errores):
# versión: (capacidad_datos_bytes, bloques, ec_por_bloque, alineación)
_QR_M = {
    1: (16, 1, 10, []),
    2: (28, 1, 16, [6, 18]),
    3: (44, 1, 26, [6, 22]),
    4: (64, 2, 18, [6, 26]),
    5: (86, 2, 24, [6, 30]),
    6: (108, 4, 16, [6, 34]),
}

# Aritmética GF(256) con polinomio primitivo 0x11D
_EXP = [0] * 512
_LOG = [0] * 256
_v = 1
for _i in range(255):
    _EXP[_i] = _v
    _LOG[_v] = _i
    _v <<= 1
    if _v & 0x100:
        _v ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_gen(grado: int) -> list[int]:
    poly = [1]
    for i in range(grado):
        nxt = [0] * (len(poly) + 1)
        g = _EXP[i]
        for j, c in enumerate(poly):
            nxt[j] ^= c
            nxt[j + 1] ^= _gf_mul(c, g)
        poly = nxt
    return poly


def _rs_encode(datos: list[int], n_ec: int) -> list[int]:
    gen = _rs_gen(n_ec)
    res = list(datos) + [0] * n_ec
    for i in range(len(datos)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(datos) :]


def _format_bits(ec_bits: int, mascara: int) -> int:
    """Calcula los 15 bits de formato (BCH(15,5) + máscara 0x5412). Nivel M -> ec_bits=0."""
    dato = (ec_bits << 3) | mascara
    d = dato << 10
    gen = 0x537
    for i in range(4, -1, -1):
        if d & (1 << (i + 10)):
            d ^= gen << i
    return ((dato << 10) | d) ^ 0x5412


def _mascara_fn(m: int):
    return [
        lambda r, c: (r + c) % 2 == 0,
        lambda r, c: r % 2 == 0,
        lambda r, c: c % 3 == 0,
        lambda r, c: (r + c) % 3 == 0,
        lambda r, c: (r // 2 + c // 3) % 2 == 0,
        lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
        lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
        lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
    ][m]


def _penalizacion(mat: list[list[int]]) -> int:
    n = len(mat)
    p = 0
    # Regla 1: corridas >= 5 en filas y columnas
    for r in range(n):
        run = 1
        for c in range(1, n):
            if mat[r][c] == mat[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    p += 3 + (run - 5)
                run = 1
        if run >= 5:
            p += 3 + (run - 5)
    for c in range(n):
        run = 1
        for r in range(1, n):
            if mat[r][c] == mat[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    p += 3 + (run - 5)
                run = 1
        if run >= 5:
            p += 3 + (run - 5)
    # Regla 2: bloques 2x2 iguales
    for r in range(n - 1):
        for c in range(n - 1):
            v = mat[r][c]
            if v == mat[r][c + 1] == mat[r + 1][c] == mat[r + 1][c + 1]:
                p += 3
    # Regla 4: balance de módulos oscuros
    oscuros = sum(sum(fila) for fila in mat)
    pct = (oscuros * 100) / (n * n)
    p += int(abs(pct - 50) // 5) * 10
    return p


def qr_matriz(texto: str) -> list[list[int]]:
    """Devuelve una matriz NxN de 0/1 con el código QR estándar de `texto`."""
    crudo = texto.encode("utf-8")
    ver = None
    for v in sorted(_QR_M):
        cap, _, _, _ = _QR_M[v]
        # Modo byte (4 bits) + largo (8 bits en V1-V9) + datos + terminador (hasta 4 bits)
        if len(crudo) + 2 <= cap:
            ver = v
            break
    if ver is None:
        raise ValueError("URL demasiado larga para QR V1–V6.")

    cap_datos, n_bloques, ec_por_bloque, alins = _QR_M[ver]
    bits: list[int] = []

    def poner(val: int, ancho: int) -> None:
        for i in range(ancho - 1, -1, -1):
            bits.append((val >> i) & 1)

    poner(0b0100, 4)            # Modo Byte
    poner(len(crudo), 8)        # Longitud (8 bits en versiones 1-9)
    for b in crudo:
        poner(b, 8)
    # Terminador y relleno a múltiplo de 8
    poner(0, min(4, cap_datos * 8 - len(bits)))
    while len(bits) % 8:
        bits.append(0)
    codewords = [
        int("".join(str(x) for x in bits[i : i + 8]), 2) for i in range(0, len(bits), 8)
    ]
    relleno = (0xEC, 0x11)
    idx_r = 0
    while len(codewords) < cap_datos:
        codewords.append(relleno[idx_r % 2])
        idx_r += 1

    # Dividir en bloques y calcular Reed-Solomon
    tam_bloque = cap_datos // n_bloques
    bloques_datos = [
        codewords[i * tam_bloque : (i + 1) * tam_bloque] for i in range(n_bloques)
    ]
    bloques_ec = [_rs_encode(b, ec_por_bloque) for b in bloques_datos]

    intercalados: list[int] = []
    for i in range(tam_bloque):
        for b in bloques_datos:
            intercalados.append(b[i])
    for i in range(ec_por_bloque):
        for b in bloques_ec:
            intercalados.append(b[i])

    flujo: list[int] = []
    for cw in intercalados:
        for i in range(7, -1, -1):
            flujo.append((cw >> i) & 1)

    # Construir matriz base + marcas funcionales
    n = 17 + 4 * ver
    base = [[0] * n for _ in range(n)]
    fijo = [[False] * n for _ in range(n)]

    def poner_fijo(r: int, c: int, val: int) -> None:
        if 0 <= r < n and 0 <= c < n:
            base[r][c] = val
            fijo[r][c] = True

    # Patrones de búsqueda (3 esquinas) + separadores
    for r0, c0 in ((0, 0), (0, n - 7), (n - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if 0 <= r < n and 0 <= c < n:
                    dentro = 0 <= dr <= 6 and 0 <= dc <= 6
                    oscuro = dentro and (
                        dr in (0, 6)
                        or dc in (0, 6)
                        or (2 <= dr <= 4 and 2 <= dc <= 4)
                    )
                    poner_fijo(r, c, 1 if oscuro else 0)

    # Patrón de alineación (V2-V6)
    for ar in alins:
        for ac in alins:
            if fijo[ar][ac]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    oscuro = max(abs(dr), abs(dc)) != 1
                    poner_fijo(ar + dr, ac + dc, 1 if oscuro else 0)

    # Líneas de sincronización (timing)
    for i in range(8, n - 8):
        if not fijo[6][i]:
            poner_fijo(6, i, 1 if i % 2 == 0 else 0)
        if not fijo[i][6]:
            poner_fijo(i, 6, 1 if i % 2 == 0 else 0)

    # Módulo oscuro fijo + reservar bits de formato
    poner_fijo(4 * ver + 9, 8, 1)
    for i in range(9):
        if not fijo[8][i]:
            fijo[8][i] = True
        if not fijo[i][8]:
            fijo[i][8] = True
    for i in range(8):
        fijo[8][n - 1 - i] = True
        fijo[n - 1 - i][8] = True

    # Colocar bits de datos en zigzag de derecha a izquierda
    bit_i = 0
    col = n - 1
    subiendo = True
    while col > 0:
        if col == 6:
            col -= 1
        filas = range(n - 1, -1, -1) if subiendo else range(n)
        for r in filas:
            for dc in (0, -1):
                c = col + dc
                if not fijo[r][c]:
                    base[r][c] = flujo[bit_i] if bit_i < len(flujo) else 0
                    bit_i += 1
        subiendo = not subiendo
        col -= 2

    # Probar las 8 máscaras y elegir la de menor penalización
    mejor_mat = None
    mejor_pen = 10**9
    for m in range(8):
        fn = _mascara_fn(m)
        cand = [fila[:] for fila in base]
        for r in range(n):
            for c in range(n):
                if not fijo[r][c] and fn(r, c):
                    cand[r][c] ^= 1
        # Escribir bits de formato (nivel M -> ec_bits = 0)
        fb = _format_bits(0, m)
        coords1 = [
            (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
            (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
        ]
        coords2 = [
            (n - 1, 8), (n - 2, 8), (n - 3, 8), (n - 4, 8), (n - 5, 8), (n - 6, 8), (n - 7, 8),
            (8, n - 8), (8, n - 7), (8, n - 6), (8, n - 5), (8, n - 4), (8, n - 3), (8, n - 2), (8, n - 1),
        ]
        for idx in range(15):
            b = (fb >> (14 - idx)) & 1
            r1, c1 = coords1[idx]
            r2, c2 = coords2[idx]
            cand[r1][c1] = b
            cand[r2][c2] = b
        pen = _penalizacion(cand)
        if pen < mejor_pen:
            mejor_pen = pen
            mejor_mat = cand

    assert mejor_mat is not None
    return mejor_mat


def qr_svg(texto: str, margen: int = 4) -> str:
    """Devuelve un SVG limpio y compacto con el código QR de `texto`."""
    mat = qr_matriz(texto)
    n = len(mat)
    total = n + 2 * margen
    partes = []
    for r, fila in enumerate(mat):
        c = 0
        while c < n:
            if fila[c]:
                c0 = c
                while c < n and fila[c]:
                    c += 1
                partes.append(f"M{c0 + margen} {r + margen}h{c - c0}v1h-{c - c0}z")
            else:
                c += 1
    d = "".join(partes)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {total}" '
        f'shape-rendering="crispEdges" role="img" aria-label="Código QR de descarga local">'
        f'<rect width="{total}" height="{total}" fill="#FFFFFF"/>'
        f'<path d="{d}" fill="#1C1917"/>'
        f"</svg>"
    )


# ----------------------------------------------------------------------
#  Detección de IP LAN privada
# ----------------------------------------------------------------------
def ip_local() -> str:
    """Obtiene la IP IPv4 principal de este computador en la red Wi-Fi / LAN."""
    for destino in ("192.0.2.1", "8.8.8.8", "10.255.255.255"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((destino, 80))
                ip = s.getsockname()[0]
                if ip and not ip.startswith("127."):
                    return ip
        except OSError:
            continue
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip.startswith(("192.168.", "10.")) or re.match(r"^172\.(1[6-9]|2\d|3[01])\.", ip):
                return ip
    except OSError:
        pass
    return "127.0.0.1"


# ----------------------------------------------------------------------
#  Servidor HTTP efímero para bajar un .zip por Wi-Fi local
# ----------------------------------------------------------------------
def _pagina_descarga(titulo: str, nombre_archivo: str, peso_txt: str, token: str, url_app: str) -> bytes:
    t = html.escape(titulo or "Lectura de Audiolector")
    n = html.escape(nombre_archivo)
    p = html.escape(peso_txt)
    enlace_app = ""
    if url_app:
        u = html.escape(url_app)
        enlace_app = f'<p class="pie">¿Aún no tienes la app móvil? Ábrela gratis en <a href="{u}">{u}</a>.</p>'
    doc = f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{t} — Audiolector</title>
<style>
:root {{
  --fondo:#F6F3EC; --sup:rgba(255,253,249,.82); --tinta:#1C1917; --gris:#6E6861;
  --borde:rgba(28,25,23,.10); --acento:#B4532A; --acento2:#9A421E; --panel:#FAF8F3;
}}
@media (prefers-color-scheme:dark) {{
  :root {{
    --fondo:#12110F; --sup:rgba(34,31,27,.84); --tinta:#F3EFE6; --gris:#A39B8F;
    --borde:rgba(255,245,232,.14); --acento:#D97745; --acento2:#E58756; --panel:#1B1916;
  }}
}}
*{{box-sizing:border-box}}
body{{
  margin:0; min-height:100dvh; display:grid; place-items:center;
  padding:20px 16px calc(env(safe-area-inset-bottom) + 24px);
  background:var(--fondo); color:var(--tinta);
  font:16px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
}}
.card{{
  width:100%; max-width:440px; padding:24px 20px; border-radius:26px;
  background:var(--sup); border:1px solid var(--borde);
  box-shadow:0 16px 40px rgba(0,0,0,.14);
  -webkit-backdrop-filter:blur(22px); backdrop-filter:blur(22px);
}}
.etq{{font-size:12px; font-weight:700; letter-spacing:.05em; text-transform:uppercase; color:var(--acento); margin:0 0 6px}}
h1{{font:600 22px/1.25 Georgia,serif; margin:0 0 6px}}
.meta{{color:var(--gris); font-size:14px; margin:0 0 18px}}
.btn{{
  display:flex; align-items:center; justify-content:center; width:100%; min-height:54px;
  padding:14px 18px; border-radius:18px; text-decoration:none; font-weight:700; font-size:17px;
  color:#FFFFFF; background:linear-gradient(180deg, var(--acento), var(--acento2));
  box-shadow:0 6px 20px rgba(180,83,42,.32);
}}
.pasos{{margin:18px 0 0; padding:14px 16px 14px 32px; border-radius:16px; background:var(--panel); border:1px solid var(--borde); font-size:14px; color:var(--gris)}}
.pasos li{{margin:6px 0}}
.pasos b{{color:var(--tinta)}}
.pie{{margin:14px 0 0; text-align:center; font-size:13px; color:var(--gris)}}
.pie a{{color:var(--acento)}}
</style>
</head>
<body>
<main class="card">
  <p class="etq">Audiolector · Wi-Fi local</p>
  <h1>{t}</h1>
  <p class="meta">{n} · {p}</p>
  <a class="btn" href="/{token}/descargar">Descargar lectura ({p})</a>
  <ol class="pasos">
    <li>Toca <b>Descargar lectura</b> (baja directo a la carpeta <b>Descargas</b> de este celular, sin pasar por Drive).</li>
    <li>Cuando termine la descarga, abre tu app <b>Audiolector</b> en la pantalla de inicio, toca <b>+ Agregar lectura</b> y elige este archivo en <b>Recientes</b> o <b>Descargas</b>.</li>
  </ol>
  {enlace_app}
</main>
</body>
</html>"""
    return doc.encode("utf-8")


class _HTTPWifi(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, puerto: int, propietario: "ServidorWifi"):
        super().__init__(("0.0.0.0", puerto), _ManejadorWifi)
        self.propietario = propietario


class _ManejadorWifi(BaseHTTPRequestHandler):
    server_version = "Audiolector-WiFi"
    sys_version = ""

    def log_message(self, *a):
        pass

    def _enviar_bytes(self, codigo: int, datos: bytes, tipo: str = "text/plain; charset=utf-8") -> None:
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(datos)

    def do_HEAD(self) -> None:
        self._manejar(solo_cabecera=True)

    def do_GET(self) -> None:
        self._manejar(solo_cabecera=False)

    def _manejar(self, solo_cabecera: bool) -> None:
        prop: ServidorWifi = self.server.propietario  # type: ignore[attr-defined]
        prop._tocar()
        partes = [p for p in urlsplit(self.path).path.split("/") if p]
        if not partes or not secrets.compare_digest(partes[0], prop.token):
            self._enviar_bytes(404, b"No encontrado")
            return
        if len(partes) == 1:
            pagina = _pagina_descarga(prop.titulo, prop.ruta_zip.name, prop.peso_txt, prop.token, prop.url_app)
            self._enviar_bytes(200, pagina, "text/html; charset=utf-8")
            return
        if len(partes) == 2 and partes[1] == "descargar":
            self._entregar_zip(prop, solo_cabecera)
            return
        self._enviar_bytes(404, b"No encontrado")

    def _entregar_zip(self, prop: "ServidorWifi", solo_cabecera: bool) -> None:
        ruta = prop.ruta_zip
        if not ruta.is_file():
            self._enviar_bytes(404, b"Archivo no disponible")
            return
        total = ruta.stat().st_size
        rango = self.headers.get("Range")
        ini, fin, parcial = 0, total - 1, False
        if rango:
            m = re.match(r"bytes=(\d*)-(\d*)", rango.strip())
            if m and (m.group(1) or m.group(2)):
                parcial = True
                if not m.group(1):
                    ini = max(0, total - int(m.group(2)))
                else:
                    ini = int(m.group(1))
                    if m.group(2):
                        fin = min(total - 1, int(m.group(2)))
                if ini >= total or ini > fin:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{total}")
                    self.end_headers()
                    return

        largo = max(0, fin - ini + 1)
        ascii_name = re.sub(r'[^A-Za-z0-9._() -]+', "_", ruta.name) or "lectura.zip"
        utf8_name = quote(ruta.name)
        self.send_response(206 if parcial else 200)
        self.send_header("Content-Type", "application/zip")
        self.send_header("Content-Length", str(largo))
        self.send_header("Accept-Ranges", "bytes")
        if parcial:
            self.send_header("Content-Range", f"bytes {ini}-{fin}/{total}")
        self.send_header(
            "Content-Disposition",
            f'attachment; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}',
        )
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if solo_cabecera:
            return

        bloque = 1024 * 1024  # 1 MB por bloque para saturar Wi-Fi local
        enviados = 0
        prop._notificar("descargando", 0, largo)
        try:
            with open(ruta, "rb") as f:
                f.seek(ini)
                restante = largo
                while restante > 0 and not prop._detenido.is_set():
                    pedazo = f.read(min(bloque, restante))
                    if not pedazo:
                        break
                    self.wfile.write(pedazo)
                    enviados += len(pedazo)
                    restante -= len(pedazo)
                    prop._tocar()
                    prop._notificar("descargando", enviados, largo)
            if enviados >= largo and not prop._detenido.is_set():
                prop._descargas_ok += 1
                prop._notificar("completado", largo, largo)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass


class ServidorWifi:
    """Servidor efímero para entregar un único paquete .zip por Wi-Fi local."""

    def __init__(
        self,
        ruta_zip: Path,
        titulo: str,
        peso_txt: str,
        url_app: str = "",
        es_temporal: bool = False,
        al_progreso: Optional[Callable[[dict], None]] = None,
        timeout_seg: int = 600,
    ):
        self.ruta_zip = Path(ruta_zip)
        self.titulo = titulo
        self.peso_txt = peso_txt
        self.url_app = url_app
        self.es_temporal = es_temporal
        self._al_progreso = al_progreso
        self._timeout = timeout_seg
        self.token = secrets.token_urlsafe(10)
        self.ip = ip_local()
        self._detenido = threading.Event()
        self._ultimo = time.monotonic()
        self._ultimo_push = 0.0
        self._descargas_ok = 0
        self._srv = _HTTPWifi(0, self)
        self.puerto = self._srv.server_port
        self.url = f"http://{self.ip}:{self.puerto}/{self.token}/"
        self.svg_qr = qr_svg(self.url)
        self._hilo = threading.Thread(target=self._srv.serve_forever, daemon=True, name="wifi-local")
        self._vigia = threading.Thread(target=self._vigilar, daemon=True, name="wifi-vigia")

    def iniciar(self) -> None:
        self._hilo.start()
        self._vigia.start()

    def _tocar(self) -> None:
        self._ultimo = time.monotonic()

    def _notificar(self, estado: str, enviados: int, total: int) -> None:
        if not self._al_progreso:
            return
        ahora = time.monotonic()
        if estado == "descargando" and enviados < total and (ahora - self._ultimo_push) < 0.25:
            return
        self._ultimo_push = ahora
        frac = (enviados / total) if total > 0 else 0.0
        try:
            self._al_progreso(
                {
                    "estado": estado,
                    "enviados": enviados,
                    "total": total,
                    "progreso": min(1.0, max(0.0, frac)),
                    "descargas": self._descargas_ok,
                }
            )
        except Exception:
            pass

    def _vigilar(self) -> None:
        while not self._detenido.wait(5.0):
            if time.monotonic() - self._ultimo >= self._timeout:
                self.detener()
                return

    def detener(self) -> None:
        if self._detenido.is_set():
            return
        self._detenido.set()
        try:
            self._srv.shutdown()
            self._srv.server_close()
        except Exception:
            pass
        if self.es_temporal:
            try:
                self.ruta_zip.unlink(missing_ok=True)
            except OSError:
                pass
