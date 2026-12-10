# -*- coding: utf-8 -*-
"""
La ventana de Audiolector.

Sigue el diseno del lienzo "Audiolector: rediseno de la ventana"
(https://claude.ai/artifact/WeXP2dSMUYqabtY4LdZKvE), de la misma familia que
la interfaz nueva de MinerU: usa sus piezas (_MinerU/mineru_piezas.py) para
los colores, las letras y los controles, asi las dos apps se ven iguales.

El trabajo pesado (MinerU y la voz) corre en otro proceso,
"audiolector.py --eventos", que va contando por su salida como va. La
ventana abre rapido porque no carga el motor de voz, nunca se congela, y
cancelar es matar ese proceso con todo lo que haya lanzado.

Se abre con el icono que deja "Crear acceso directo.bat" o con
ABRIR_AUDIOLECTOR.bat. Si a ese .bat se le arrastra un documento, la ventana
abre con el ya elegido; con la ventana abierta, tambien se le puede soltar
encima.
"""
import ctypes
import datetime
import json
import os
import queue
import re
import shutil
import site
import subprocess
import sys
import threading
import time
import traceback
import unicodedata
import wave
import winsound
from pathlib import Path

# El pythonw.exe del entorno (lo hace uv) es en realidad un programa de
# consola: abre una ventana negra que queda como segundo icono en la barra de
# tareas. Por eso el icono y el .bat abren la ventana con el pythonw.exe del
# Python base, que no la abre, y aqui se le suman las bibliotecas del entorno.
_ENTORNO_ONNX = Path(r"C:\Herramientas\audiolector\.venv_onnx")
_ENTORNO_DEF = _ENTORNO_ONNX if (_ENTORNO_ONNX / "Scripts" / "python.exe").is_file() else Path(r"C:\Herramientas\audiolector\.venv")
ENTORNO = Path(os.environ.get("AUDIOLECTOR_ENTORNO") or _ENTORNO_DEF)
if Path(sys.prefix).resolve() != ENTORNO.resolve():
    site.addsitedir(str(ENTORNO / "Lib" / "site-packages"))

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

# Arranque rápido hacia la interfaz moderna Edge WebView2 (60 FPS por GPU):
# evita importar tkinter, PIL y mineru_piezas cuando se abre la app normalmente.
# Con "--tk" (o si falta pywebview) cae automáticamente a la ventana Tkinter de abajo.
if (
    __name__ == "__main__"
    and "--tk" not in sys.argv[1:]
    and sys.argv[1:2] not in (["--icono"], ["--iconos-celular"])
):
    try:
        from ui_web.app import main as _main_web  # noqa: E402

        _main_web(sys.argv[1:])
        sys.exit(0)
    except ImportError:
        pass

import tkinter as tk  # noqa: E402
from tkinter import filedialog, messagebox  # noqa: E402

# Con este nombre Windows junta la ventana abierta y el icono anclado en uno
# solo. Tiene que ser el mismo que crear_acceso.ps1 le pone al acceso directo.
ID_APP = "SamuelZapataJurado.Audiolector"

import audiolector as A  # noqa: E402  (liviano: torch y la voz solo los carga el otro proceso)

sys.path.insert(0, str(A.MINERU))
import mineru_piezas as P  # noqa: E402
from mineru_piezas import S  # noqa: E402
from PIL import Image, ImageDraw, ImageTk  # noqa: E402

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    HAY_DND = True
except Exception:
    HAY_DND = False

TITULO = "Audiolector"
# Con pythonw no hay consola: lo que pasa queda aqui, para poder mirarlo
# cuando algo falle. No se anota el nombre del documento ni nada de su texto.
REGISTRO = Path(r"C:\Herramientas\audiolector\ventana.log")
CONFIG = Path(os.environ.get("APPDATA") or Path.home()) / "Audiolector" / "config.json"
# El motor corre con el python.exe del entorno (no pythonw) para que su salida
# se pueda leer. Va sin consola gracias a SIN_CONSOLA.
PYTHON = Path(os.environ.get("AUDIOLECTOR_PYTHON") or ENTORNO / "Scripts" / "python.exe")
SIN_CONSOLA = 0x08000000

VOCES = {
    "es": [("ef_dora", "Dora (mujer)"), ("em_alex", "Alex (hombre)"), ("em_santa", "Santa (hombre)")],
    "en": [("af_heart", "Heart (mujer)"), ("af_bella", "Bella (mujer)"),
           ("am_michael", "Michael (hombre)"), ("bf_emma", "Emma (mujer, británica)")],
}
NOMBRE_VOZ = {clave: texto.split(" (")[0] for lista in VOCES.values() for clave, texto in lista}
ACENTOS = [("latino", "Latinoamérica"), ("espana", "España")]
CUANTO = [("todo", "Todo el documento"), ("prueba", "Una prueba de 3 minutos")]
POR_DEFECTO = {"voz_es": "ef_dora", "voz_en": "af_heart", "acento": "latino", "cuanto": "todo",
               "ultima_carpeta": "", "tema": "sistema", "carpeta_celular": ""}
# "Predeterminado" es el que sigue al tema que tenga puesto Windows.
TEMAS = [("claro", "Claro"), ("oscuro", "Oscuro"), ("sistema", "Predeterminado")]
TIPOS = [("Documentos", "*.pdf *.docx *.pptx *.xlsx *.png *.jpg *.jpeg"), ("PDF", "*.pdf"),
         ("Todos los archivos", "*.*")]
QUE_SE_SALTA = [
    ("comillas", "Citas", "(Pérez y Gómez, 2020) · [7]"),
    ("nota", "Notas al pie", "Y el número que las llama"),
    ("encabezado", "Encabezados y números de página", "El nombre de la revista, arriba y abajo"),
    ("tabla", "Tablas y figuras", "Se ven en el visor, no se leen"),
    ("persona", "Autores, filiaciones y palabras clave", "Lo que va entre el título y el resumen"),
    ("lista", "Referencias y agradecimientos", "Desde «Referencias» hasta el final"),
]
PASOS = [("convertir", "Convertir el documento con MinerU"), ("voz", "Generar el audio"),
         ("visor", "Armar el visor")]
MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()
MESES_LARGOS = ("enero febrero marzo abril mayo junio julio agosto septiembre octubre "
                "noviembre diciembre").split()
FILTROS = [("todas", "Todas"), ("completas", "Completas"), ("pruebas", "Pruebas")]

# Autoria, con la misma filiacion que MinerU. Si cambia el nombre de la obra,
# la version o la filiacion, se corrige aqui y en ningun otro sitio.
VERSION = "0.1"
AUTOR = "Samuel Zapata Jurado"
AUTOR_FILIACION = ("Psicólogo clínico, Menteconciencia\n"
                   "Docente investigador, UNIMINUTO (Seccional Bello)\n"
                   "Docente e investigador, Universidad EAFIT")
CITA_APA = ("Zapata-Jurado, S. (2026). Audiolector: aplicación de escritorio para escuchar "
            "documentos académicos en voz alta sin salir del computador "
            f"(Versión {VERSION}) [Software de computación]. Medellín, Colombia.")
CREDITO = ("La voz es Kokoro-82M, un modelo abierto de hexgrad (licencia Apache 2.0), y el "
           "documento lo convierte MinerU, de OpenDataLab. Audiolector los une en una ventana: "
           "decide qué se lee y qué se salta, y arma el visor que sigue la voz.")
ACCESO = AQUI / "crear_acceso.ps1"
# Donde esta publicada la app del celular (carpeta celular/). Vacia mientras no lo este.
DIRECCION_CELULAR = "https://audiolector-samuel.netlify.app"


# ----------------------------------------------------------------------
#  Utilidades
# ----------------------------------------------------------------------
def anotar(texto):
    try:
        REGISTRO.parent.mkdir(parents=True, exist_ok=True)
        if REGISTRO.is_file() and REGISTRO.stat().st_size > 500_000:
            REGISTRO.unlink()
        with REGISTRO.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {texto}\n")
    except OSError:
        pass


def cargar_cfg():
    try:
        guardado = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        guardado = {}
    return {k: guardado.get(k, v) for k, v in POR_DEFECTO.items()}


def guardar_cfg(cfg):
    try:
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def tema_efectivo(cfg):
    t = cfg.get("tema", "sistema")
    return t if t in ("claro", "oscuro") else P.tema_de_windows()


def ruta_bonita(ruta):
    """ "Aplicaciones Creadas › Audiolector › salidas", en vez de la ruta entera."""
    ruta = Path(ruta)
    base = AQUI.parent
    try:
        partes = (base.name,) + ruta.relative_to(base).parts
    except ValueError:
        partes = ruta.parts[-3:]
    return " › ".join(partes)


def ya_convertido(ruta):
    ruta = Path(ruta)
    if ruta.is_dir():
        return True
    return any(c.is_dir() and any(c.glob("*_content_list.json"))
               for c in (ruta.with_suffix(""), A.CONVERTIDOS / (ruta.stem.strip() or "documento")))


def contar_paginas(ruta):
    ruta = Path(ruta)
    try:
        if ruta.is_dir():
            bloques = json.loads(next(ruta.glob("*_content_list.json")).read_text(encoding="utf-8"))
            return 1 + max(int(b.get("page_idx") or 0) for b in bloques)
        if ruta.suffix.lower() == ".pdf":
            import pymupdf
            with pymupdf.open(ruta) as doc:
                return doc.page_count
    except Exception:
        pass
    return None


def reloj(segundos):
    """12:34 o 1:02:10."""
    s = max(0, int(segundos))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def duracion_corta(segundos):
    segundos = max(0, int(round(segundos)))
    if segundos < 600:
        return f"{segundos // 60}:{segundos % 60:02d}"
    return f"{round(segundos / 60)} min"


def minutos_texto(segundos):
    n = round(segundos / 60)
    if n < 1:
        return "menos de un minuto"
    return "1 minuto" if n == 1 else f"{n} minutos"


def cuando(iso):
    try:
        d = datetime.datetime.fromisoformat(iso).date()
    except (TypeError, ValueError):
        return ""
    hoy = datetime.date.today()
    if d == hoy:
        return "hoy"
    if d == hoy - datetime.timedelta(days=1):
        return "ayer"
    return f"{d.day} {MESES[d.month - 1]}" + ("" if d.year == hoy.year else f" {d.year}")


def grupo_de_fecha(iso, hoy=None):
    """El rotulo bajo el que va una lectura en Mis lecturas."""
    hoy = hoy or datetime.date.today()
    try:
        d = datetime.datetime.fromisoformat(iso).date()
    except (TypeError, ValueError):
        return "Sin fecha"
    dias = (hoy - d).days
    if dias <= 0:
        return "Hoy"
    if dias == 1:
        return "Ayer"
    if dias < 7:
        return "Últimos 7 días"
    if dias < 30:
        return "Últimos 30 días"
    return f"{MESES_LARGOS[d.month - 1].capitalize()} de {d.year}"


def _plano(texto):
    """Sin tildes, en minuscula y con los + y _ de los nombres de archivo
    vueltos espacios: asi "teoria" encuentra "Teoría" y "rectoral" encuentra
    "Resolución+Rectoral"."""
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[+_\-.]+", " ", t)


def coincide(d, consulta):
    """Si una lectura tiene todas las palabras buscadas, en cualquier orden,
    en su titulo, el nombre del documento, la voz o sus etiquetas."""
    pajar = _plano(" ".join([d.get("titulo") or "", d.get("documento") or "",
                             NOMBRE_VOZ.get(d.get("voz"), d.get("voz") or "")] + list(d.get("etiquetas") or [])))
    return all(p in pajar for p in _plano(consulta).split())


# ----------------------------------------------------------------------
#  Etiquetas
#  Viven en el lectura.json de cada lectura: viajan con ella y se van con
#  ella al borrarla. La lista de todas es la union de las de cada lectura,
#  asi que una etiqueta que ya nadie usa desaparece sola.
# ----------------------------------------------------------------------
LARGO_ETIQUETA = 30


def limpiar_etiqueta(texto):
    return " ".join(str(texto or "").split())[:LARGO_ETIQUETA].strip()


def misma_etiqueta(a, b):
    return _plano(a).strip() == _plano(b).strip()


def tiene_etiqueta(d, etiqueta):
    return any(misma_etiqueta(e, etiqueta) for e in d.get("etiquetas") or [])


def todas_las_etiquetas(lecturas):
    """Sin repetir (sin importar tildes ni mayusculas) y en orden alfabetico."""
    vistas = {}
    for d in lecturas:
        for e in d.get("etiquetas") or []:
            vistas.setdefault(_plano(e).strip(), e)
    return [vistas[k] for k in sorted(vistas)]


def guardar_etiquetas(d, etiquetas):
    """Escribe las etiquetas en el lectura.json de la lectura. Las lecturas de
    antes de ese archivo lo estrenan con lo que se sabia de ellas."""
    archivo = Path(d["carpeta"]) / "lectura.json"
    try:
        datos = json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        datos = {k: d[k] for k in ("titulo", "documento", "voz", "duracion", "tramo", "prueba", "fecha") if k in d}
    datos["etiquetas"] = list(etiquetas)
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    d["etiquetas"] = list(etiquetas)


def megas(n):
    return f"{n / 1_048_576:.0f} MB" if n >= 10 * 1_048_576 else f"{n / 1_048_576:.1f} MB".replace(".", ",")


def buscar_lecturas():
    """Lo que ya se convirtio en audio, en salidas/. Las muestras de pruebas/
    no salen: son de las pruebas, no de Samuel."""
    lecturas = []
    if A.SALIDAS.is_dir():
        for carpeta in A.SALIDAS.iterdir():
            if carpeta.is_dir() and (carpeta / "visor.html").is_file():
                d = leer_lectura(carpeta)
                if d:
                    lecturas.append(d)
    return sorted(lecturas, key=lambda d: d["fecha"], reverse=True)


def leer_lectura(carpeta):
    """Los datos de una lectura: de su lectura.json, o del informe si es de
    antes de que existiera ese archivo."""
    try:
        d = json.loads((carpeta / "lectura.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        d = None
    if d is None:
        try:
            informe = (carpeta / "informe.md").read_text(encoding="utf-8")
        except OSError:
            return None

        def campo(nombre):
            for linea in informe.splitlines():
                if linea.startswith(f"| {nombre} |"):
                    return linea.split("|")[2].strip().strip("`")
            return ""

        primera = informe.splitlines()[0] if informe else ""
        reloj = campo("Duración del audio").split(":")
        tramo = campo("Tramo leído")
        d = {"titulo": A.titulo_bonito(primera.replace("# Informe de lectura:", "")),
             "documento": campo("Documento"), "voz": campo("Voz").split("`")[0].split()[0] if campo("Voz") else "",
             "duracion": int(reloj[0]) * 60 + int(reloj[1]) if len(reloj) == 2 and all(x.isdigit() for x in reloj) else 0,
             "tramo": tramo, "prueba": "minutos" in tramo or "desde" in tramo,
             "fecha": datetime.datetime.fromtimestamp((carpeta / "visor.html").stat().st_mtime).isoformat()}
    mp3s = sorted(carpeta.glob("*.mp3"))
    d.update(carpeta=carpeta, visor=carpeta / "visor.html", mp3=mp3s[0] if mp3s else None,
             peso=sum(f.stat().st_size for f in carpeta.iterdir() if f.is_file()),
             avance=avance_de(carpeta), notas=cuantas_notas(carpeta))
    return d


# ----------------------------------------------------------------------
#  El visor abierto desde Audiolector (servidor.py): asi guarda las notas y
#  por donde va en la carpeta de cada lectura.
# ----------------------------------------------------------------------
SERVIDOR = AQUI / "servidor.py"


def avance_de(carpeta):
    """Por donde va la lectura, segun lo que guardo el visor: {"t", "duracion", "terminada"}."""
    try:
        d = json.loads((Path(carpeta) / "avance.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("t"), (int, float)) else {}
    except (OSError, ValueError):
        return {}


def cuantas_notas(carpeta):
    try:
        d = json.loads((Path(carpeta) / "notas.json").read_text(encoding="utf-8"))
        return sum(1 for n in d.get("notas") or [] if isinstance(n, dict) and not n.get("borrada"))
    except (OSError, ValueError, AttributeError):
        return 0


def intercambiar_notas(destino):
    """Las notas entre el PC y el iPhone, por la carpeta de los paquetes (en Google Drive u OneDrive).

    Del iPhone: cada "... (notas del iPhone).json" se junta con las notas de su
    lectura (se reconoce por el id de adentro, no por el nombre). Juntar dos
    veces lo mismo no cambia nada, asi que los archivos se dejan donde estan.
    Al iPhone: junto a cada paquete, "... (notas del PC).json" con las del PC.
    Devuelve (notas nuevas juntadas, archivos del PC escritos)."""
    import servidor as SV
    por_id = {}
    try:
        for c in A.SALIDAS.iterdir():
            if (c / "visor.html").is_file():
                por_id[A.id_de_lectura(c)] = c
    except OSError:
        return 0, 0
    juntadas = escritas = 0
    for f in sorted(Path(destino).glob("*.json")):
        if not any(m in f.name for m in A.NOTAS_DEL_CELULAR):
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict) or d.get("formato") != A.NOTAS_FORMATO or not isinstance(d.get("notas"), list):
            continue
        c = por_id.get(d.get("id"))
        if c is not None:
            juntadas += SV.juntar_notas(c, d["notas"])
    for c in por_id.values():
        try:
            if A.notas_para_el_celular(c, destino):
                escritas += 1
        except OSError:
            pass
    return juntadas, escritas


def _sin_proxy():
    import urllib.request
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))      # 127.0.0.1 nunca por un proxy


def direccion_del_servidor():
    import servidor as SV
    return f"http://127.0.0.1:{SV.PUERTO}/{SV.clave_del_pc()}"


def servidor_vivo(base):
    """True si en base responde un servidor de Audiolector de esta misma carpeta de lecturas."""
    try:
        with _sin_proxy().open(base + "/vivo", timeout=0.6) as r:
            d = json.loads(r.read().decode("utf-8"))
        return bool(d.get("audiolector")) and Path(d.get("salidas", "")).resolve() == A.SALIDAS.resolve()
    except (OSError, ValueError):
        return False


def asegurar_servidor():
    """La direccion del servidor, arrancandolo si no esta; None si no se pudo."""
    base = direccion_del_servidor()
    if servidor_vivo(base):
        return base
    try:
        # Aparte y sin ventana: sigue guardando aunque se cierre Audiolector.
        subprocess.Popen([sys.executable, str(SERVIDOR), "--salidas", str(A.SALIDAS)],
                         creationflags=0x00000008 | 0x00000200 | SIN_CONSOLA,      # DETACHED, NEW_PROCESS_GROUP
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         close_fds=True, cwd=str(AQUI))
    except OSError as e:
        anotar(f"no arrancó el servidor de lecturas: {e}")
        return None
    limite = time.time() + 6
    while time.time() < limite:
        if servidor_vivo(base):
            return base
        time.sleep(0.15)
    anotar("el servidor de lecturas no respondió")
    return None


def direccion_de_lectura(base, carpeta):
    import urllib.parse
    return f"{base}/l/{urllib.parse.quote(Path(carpeta).name)}/visor.html"


def dentro_de(ruta, base):
    """Si ruta es una carpeta que esta directamente dentro de base."""
    try:
        return Path(ruta).resolve().parent == Path(base).resolve()
    except OSError:
        return False


def conversion_de(d):
    """La carpeta de MinerU de la que salio una lectura. Las de antes del
    2026-10-15 no la anotaban: se busca por nombre en visor_datos.json."""
    if d.get("conversion"):
        return Path(d["conversion"]).resolve()
    try:
        datos = json.loads((Path(d["carpeta"]) / "visor_datos.json").read_text(encoding="utf-8"))
        nombre = datos["datos"]["carpeta"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return (A.CONVERTIDOS / nombre).resolve() if nombre else None


def peso_de(carpeta):
    try:
        return sum(f.stat().st_size for f in Path(carpeta).rglob("*") if f.is_file())
    except OSError:
        return 0


def que_borrar(d, lecturas):
    """Lo que se borra con una lectura: (carpetas, nota sobre la conversion).

    Solo se borra lo que hizo Audiolector: la carpeta de la lectura dentro de
    salidas/ y su conversion dentro de convertidos/, si ninguna otra lectura
    la usa. Nunca el documento original ni una conversion que estuviera al
    lado del PDF. Las muestras de pruebas/ no se borran (devuelve None).
    """
    carpeta = Path(d["carpeta"])
    if not dentro_de(carpeta, A.SALIDAS):
        return None
    carpetas = [carpeta.resolve()]
    conv = conversion_de(d)
    nota = ""
    if conv and conv.is_dir() and dentro_de(conv, A.CONVERTIDOS):
        if any(o is not d and conversion_de(o) == conv for o in lecturas):
            nota = "La conversión de MinerU se queda, porque la usa otra de tus lecturas."
        else:
            carpetas.append(conv)
    return carpetas, nota


def borrar_carpeta(carpeta):
    """Borra una carpeta entera, tambien los archivos de solo lectura.
    Devuelve el error, o None si quedo borrada."""
    def quitar_solo_lectura(funcion, ruta, _exc):
        os.chmod(ruta, 0o666)
        funcion(ruta)
    try:
        shutil.rmtree(carpeta, onexc=quitar_solo_lectura)
        return None
    except OSError as e:
        return e


def matar(proceso):
    """Mata el motor y todo lo que haya lanzado (MinerU incluido)."""
    if proceso and proceso.poll() is None:
        subprocess.run(["taskkill", "/PID", str(proceso.pid), "/T", "/F"], capture_output=True,
                       creationflags=SIN_CONSOLA)


def mostrar_en_carpeta(archivo):
    if archivo and Path(archivo).exists():
        subprocess.Popen(["explorer", "/select,", str(archivo)])


GOOGLE_RAICES = ("mi unidad", "my drive", "unidades compartidas", "shared drives")


def _etiqueta_de_unidad(ruta):
    """El nombre del disco de la ruta ("Google Drive" en la unidad de Google)."""
    try:
        import ctypes
        nombre = ctypes.create_unicode_buffer(261)
        if ctypes.windll.kernel32.GetVolumeInformationW(Path(ruta).anchor, nombre, 261,
                                                        None, None, None, None, 0):
            return nombre.value
    except (OSError, AttributeError, ValueError):
        pass
    return ""


def _parte_google(ruta):
    """Donde empieza "Mi unidad" (o "My Drive") en una ruta de Google Drive, o None."""
    for i, p in enumerate(ruta.parts):
        if p.lower() in GOOGLE_RAICES:
            return i
    return None


def nube_de(ruta):
    """ "Google Drive" u "OneDrive" si la carpeta esta en una de las dos (solo
    esas llegan al iPhone); None si no."""
    ruta = Path(ruta)
    if _parte_google(ruta) is not None or _etiqueta_de_unidad(ruta).lower() == "google drive":
        return "Google Drive"
    for clave in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        raiz = os.environ.get(clave)
        if raiz:
            try:
                ruta.resolve().relative_to(Path(raiz).resolve())
                return "OneDrive"
            except (ValueError, OSError):
                pass
    if any(p.lower().startswith("onedrive") for p in ruta.parts):
        return "OneDrive"
    return None


def ruta_corta(ruta):
    """La carpeta como se ve en el iPhone: "Google Drive › Mi unidad › Audiolector
    iPhone" u "OneDrive - Universidad EAFIT › Audiolector iPhone"."""
    ruta = Path(ruta)
    i = _parte_google(ruta)
    if i is not None:
        return " › ".join(("Google Drive",) + ruta.parts[i:])
    for i, p in enumerate(ruta.parts):
        if p.lower().startswith("onedrive"):
            return " › ".join(ruta.parts[i:])
    return ruta_bonita(ruta)


# ----------------------------------------------------------------------
#  Iconos propios, dibujados como los de mineru_piezas: a cuatro veces su
#  tamano y reducidos, para que salgan suaves a cualquier escala.
# ----------------------------------------------------------------------
_mis_iconos = {}


def _reducir(im, n):
    return im.convert("RGBa").resize((n, n), Image.LANCZOS).convert("RGBA")


def icono(nombre, px=18, color=None, relleno=None):
    color = color or P.GRIS
    n = S(px)
    clave = (nombre, n, color, relleno, P.TEMA)
    if clave in _mis_iconos:
        return _mis_iconos[clave]
    ss = 4
    base = {"doc": 40.0, "hoja": 30.0}.get(nombre, 18.0)
    k = n * ss / base
    im = Image.new("RGBA", (n * ss, n * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    g = max(1, round(1.4 * k))

    def c(x0, y0, x1, y1):
        return (x0 * k, y0 * k, x1 * k, y1 * k)

    def raya(pts, col=None, grueso=1.4):
        p = [(x * k, y * k) for x, y in pts]
        w = max(1, round(grueso * k))
        d.line(p, fill=col or color, width=w, joint="curve")
        r = w / 2
        for x, y in (p[0], p[-1]):
            d.ellipse((x - r, y - r, x + r, y + r), fill=col or color)

    def ondas(xs, col, grueso):
        for x, y0, y1 in xs:
            raya([(x, y0), (x, y1)], col, grueso)

    if nombre == "onda":
        ondas(((4.5, 7.2, 10.8), (7.5, 4.2, 13.8), (10.5, 5.6, 12.4), (13.5, 7.6, 10.4)), color, 1.7)
    elif nombre == "doc":
        if relleno:
            d.polygon([(x * k, y * k) for x, y in ((10, 4), (24, 4), (32, 12), (32, 36), (10, 36))], fill=relleno)
        raya([(10, 4), (24, 4), (32, 12), (32, 36), (10, 36), (10, 4)], color, 1.8)
        raya([(24, 4), (24, 12), (32, 12)], color, 1.8)
        ondas(((16, 22, 26), (19.5, 19, 29), (23, 21, 27), (26.5, 22.5, 25.5)), P.ACENTO_T, 2.0)
    elif nombre == "hoja":
        if relleno:
            d.polygon([(x * k, y * k) for x, y in ((5, 1.5), (18, 1.5), (25, 8.5), (25, 28.5), (5, 28.5))],
                      fill=relleno)
        raya([(5, 1.5), (18, 1.5), (25, 8.5), (25, 28.5), (5, 28.5), (5, 1.5)], color, 1.6)
        raya([(18, 1.5), (18, 8.5), (25, 8.5)], color, 1.6)
        ondas(((10, 17, 20), (13, 14.5, 22.5), (16, 16, 21), (19, 17.2, 19.8)), color, 1.7)
    elif nombre == "comillas":
        for cx in (5.4, 12):
            d.ellipse(c(cx - 2.3, 8.4, cx + 2.3, 13), fill=color)
            raya([(cx - 1.9, 10), (cx + 0.2, 5)], color, 1.6)
    elif nombre == "nota":
        raya([(3, 3.6), (4.6, 2.6), (4.6, 8.6)])
        raya([(2, 12.5), (16, 12.5)])
        raya([(2, 15.5), (11, 15.5)])
    elif nombre == "encabezado":
        d.rounded_rectangle(c(2.5, 2.5, 15.5, 15.5), radius=1.6 * k, outline=color, width=g)
        d.line(c(2.5, 6, 15.5, 6), fill=color, width=g)
        d.line(c(2.5, 12, 15.5, 12), fill=color, width=g)
    elif nombre == "tabla":
        d.rounded_rectangle(c(2.5, 3.5, 15.5, 14.5), radius=1.6 * k, outline=color, width=g)
        d.line(c(2.5, 7.5, 15.5, 7.5), fill=color, width=g)
        d.line(c(7, 7.5, 7, 14.5), fill=color, width=g)
    elif nombre == "persona":
        d.ellipse(c(6, 3, 12, 9), outline=color, width=g)
        d.arc(c(3, 11.5, 15, 21), 180, 360, fill=color, width=g)
    elif nombre == "lista":
        for y in (4.5, 9, 13.5):
            raya([(6.5, y), (15.5, y)])
            d.ellipse(c(2, y - 1, 4, y + 1), fill=color)
    elif nombre == "reloj":
        d.ellipse(c(2, 2, 16, 16), outline=color, width=g)
        raya([(9, 5), (9, 9.2), (11.6, 10.8)])
    elif nombre == "altavoz":
        raya([(2.5, 7), (5.5, 7), (9, 4), (9, 14), (5.5, 11), (2.5, 11), (2.5, 7)])
        d.arc(c(6.5, 5.2, 13, 12.8), -50, 50, fill=color, width=g)
        d.arc(c(5, 2.6, 16.2, 15.4), -50, 50, fill=color, width=g)
    elif nombre == "visor":
        d.rounded_rectangle(c(2, 3, 16, 15), radius=1.8 * k, outline=color, width=g)
        d.line(c(2, 6.4, 16, 6.4), fill=color, width=g)
        raya([(5, 9.4), (10, 9.4)])
        raya([(5, 12), (13, 12)])
    elif nombre == "musica":
        raya([(6.6, 13), (6.6, 4.2), (15, 2.4), (15, 11.2)])
        d.ellipse(c(2.8, 11.2, 6.6, 14.8), outline=color, width=g)
        d.ellipse(c(11.2, 9.4, 15, 13), outline=color, width=g)
    elif nombre == "visto":
        raya([(3.5, 9.4), (7.2, 13.1), (14.8, 5.4)], color, 1.9)
    elif nombre == "papelera":
        raya([(2.5, 4.6), (15.5, 4.6)])
        raya([(7, 4.6), (7, 2.6), (11, 2.6), (11, 4.6)])
        raya([(4.2, 4.6), (5.2, 15.4), (12.8, 15.4), (13.8, 4.6)])
        raya([(7.6, 7.6), (7.8, 12.4)])
        raya([(10.4, 7.6), (10.2, 12.4)])
    elif nombre == "etiqueta":
        raya([(2.6, 2.6), (9.4, 2.6), (15.6, 8.8), (8.8, 15.6), (2.6, 9.4), (2.6, 2.6)])
        d.ellipse(c(5, 5, 7.4, 7.4), fill=color)
    elif nombre == "lupa":
        d.ellipse(c(2.5, 2.5, 12.5, 12.5), outline=color, width=g)
        raya([(11.2, 11.2), (15.5, 15.5)], color, 1.7)
    elif nombre == "celular":
        d.rounded_rectangle(c(4.6, 1.6, 13.4, 16.4), radius=2.2 * k, outline=color, width=g)
        raya([(7.7, 13.6), (10.3, 13.6)])
    elif nombre == "lapiz":
        raya([(3, 15), (3.4, 11.8), (12, 3.2), (14.8, 6), (6.2, 14.6), (3, 15)])
        raya([(10.2, 5), (13, 7.8)])

    img = ImageTk.PhotoImage(_reducir(im, n))
    _mis_iconos[clave] = img
    return img


# El color del icono es el acento terracota de la interfaz (--acento del modo
# claro en ui_web/assets/styles.css). Si cambia el acento, cambiarlo aqui tambien
# y volver a generar el .ico con "ventana.py --icono".
COLOR_ICONO = "#B4532A"


def dibujo_de_la_app(px, redondo=True):
    """El icono de la app: un cuadro terracota con ondas de sonido. Sin redondo,
    el cuadro llena la imagen (el iPhone le pone las esquinas)."""
    ss = 4
    n = px * ss
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, n - 1, n - 1), radius=n * 0.24 if redondo else 0, fill=COLOR_ICONO)
    k = n / 16
    w = max(1, round(1.6 * k))
    # Cada onda es una barra de puntas redondas, de una sola pieza (una raya con
    # dos circulos dejaba una muesca visible en los tamanos grandes).
    for x, y0, y1 in ((4.5, 6.5, 9.5), (7, 4.5, 11.5), (9.5, 6, 10), (12, 7.2, 8.8)):
        d.rounded_rectangle((x * k - w / 2, y0 * k - w / 2, x * k + w / 2, y1 * k + w / 2), radius=w / 2,
                            fill="#FFFFFF")
    return _reducir(im, px)


def icono_de_la_app(px):
    return ImageTk.PhotoImage(dibujo_de_la_app(px))


def guardar_icono(ruta):
    """El .ico del acceso directo, con cada tamano dibujado aparte para que
    el pequeno de la barra de tareas no salga borroso."""
    tamanos = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    imagenes = [dibujo_de_la_app(t) for t in tamanos]
    imagenes[-1].save(ruta, format="ICO", sizes=[(t, t) for t in tamanos], append_images=imagenes[:-1])


def guardar_iconos_del_celular(carpeta):
    """Los iconos de la app del celular (celular/iconos): el del iPhone sin
    esquinas, porque el telefono se las pone, y el "maskable" de Android, que
    tambien llena el cuadro (las ondas quedan dentro del circulo central)."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    for nombre, px, redondo in (("icono-180.png", 180, False), ("icono-192.png", 192, True),
                                ("icono-512.png", 512, True), ("icono-maskable-512.png", 512, False)):
        dibujo_de_la_app(px, redondo).save(carpeta / nombre, optimize=True)


# ----------------------------------------------------------------------
#  Piezas que no estan en mineru_piezas
# ----------------------------------------------------------------------
def tarjeta(padre, borde=None, fondo=None):
    """Caja con borde fino, como las de MinerU. Devuelve (fuera, dentro)."""
    fuera = tk.Frame(padre, bg=borde or P.LINEA)
    dentro = tk.Frame(fuera, bg=fondo or P.SUP)
    dentro.pack(fill="both", expand=True, padx=P.LINEA_PX, pady=P.LINEA_PX)
    return fuera, dentro


class Zona(tk.Canvas):
    """El recuadro punteado donde se elige o se suelta el documento."""

    def __init__(self, padre, alto, titulo, texto):
        super().__init__(padre, bg=padre.cget("bg"), highlightthickness=0, bd=0, height=S(alto))
        self.titulo = titulo
        self.texto = texto
        self.botones = []
        self._img = None
        self._pend = None
        self.bind("<Configure>", self._programar)

    def _programar(self, _=None):
        if self._pend:
            self.after_cancel(self._pend)
        self._pend = self.after(40, self.pintar)

    def pintar(self):
        self._pend = None
        if not self.winfo_exists():
            return
        W, H = self.winfo_width(), self.winfo_height()
        if W < 80:
            return
        self.delete("all")
        self._img = P.punteado(W, H, S(10), color=P.PUNTEADO, grosor=2)
        self.create_image(0, 0, anchor="nw", image=self._img)
        cx, y = W // 2, S(20)
        self.create_image(cx, y, anchor="n", image=icono("doc", 40))
        y += S(48)
        t = self.create_text(cx, y, anchor="n", text=self.titulo, font=P.fuente(16, True), fill=P.TINTA,
                             width=W - S(60), justify="center")
        y = self.bbox(t)[3] + S(4)
        t = self.create_text(cx, y, anchor="n", text=self.texto, font=P.fuente(14), fill=P.GRIS,
                             width=min(W - S(60), S(430)), justify="center")
        y = self.bbox(t)[3] + S(14)
        hueco = S(16)
        total = sum(b.winfo_reqwidth() for b in self.botones) + hueco * (len(self.botones) - 1)
        x = cx - total // 2
        for b in self.botones:
            self.create_window(x, y, anchor="nw", window=b)
            x += b.winfo_reqwidth() + hueco


class Avance(tk.Canvas):
    """Barra de avance fina con las puntas redondas."""

    def __init__(self, padre, alto=6, color=None):
        super().__init__(padre, bg=padre.cget("bg"), height=S(alto), highlightthickness=0, bd=0)
        self.alto = S(alto)
        self.color = color
        self.parte = 0.0
        self.bind("<Configure>", lambda e: self.pintar())

    def poner(self, parte):
        self.parte = max(0.0, min(1.0, parte))
        self.pintar()

    def pintar(self):
        self.delete("all")
        w, h = self.winfo_width(), self.alto
        if w < 4:
            return
        r = h / 2
        self.create_line(r, r, w - r, r, width=h, capstyle="round", fill=P.PISTA)
        if self.parte > 0:
            self.create_line(r, r, max(r + 0.5, r + (w - h) * self.parte), r, width=h, capstyle="round",
                             fill=self.color or P.ACENTO)


class Buscador(tk.Canvas):
    """Campo de busqueda de esquinas redondas, con lupa, texto de ayuda y una
    equis para borrar. Avisa con comando(texto) un momento despues de que se
    deja de escribir, para no rehacer la lista con cada letra."""

    def __init__(self, padre, comando, ayuda="Buscar", valor="", alto=36, icono_n="lupa"):
        super().__init__(padre, bg=padre.cget("bg"), highlightthickness=0, bd=0, height=S(alto))
        self.comando = comando
        self.icono_n = icono_n
        self.alto = S(alto)
        self._pend = None
        self.var = tk.StringVar(value=valor)
        self.entrada = tk.Entry(self, textvariable=self.var, font=P.fuente(14), bg=P.SUP, fg=P.TINTA,
                                insertbackground=P.TINTA, relief="flat", bd=0, highlightthickness=0)
        self.ayuda = tk.Label(self, text=ayuda, font=P.fuente(14), fg=P.GRIS, bg=P.SUP, anchor="w", cursor="xterm")
        self.equis = tk.Label(self, image=P.icono("equis", 14), bg=P.SUP, bd=0, cursor="hand2")
        self.ayuda.bind("<Button-1>", lambda e: self.entrada.focus_set())
        self.equis.bind("<Button-1>", lambda e: self.borrar())
        self.bind("<Button-1>", lambda e: self.entrada.focus_set())
        self.entrada.bind("<FocusIn>", lambda e: self.pintar())
        self.entrada.bind("<FocusOut>", lambda e: self.pintar())
        self.entrada.bind("<Escape>", lambda e: self.borrar())
        self.var.trace_add("write", self._escrito)
        self.bind("<Configure>", lambda e: self.pintar())

    def texto(self):
        return self.var.get()

    def borrar(self):
        self.var.set("")
        self.entrada.focus_set()

    def enfocar(self):
        self.entrada.focus_set()
        self.entrada.select_range(0, "end")

    def _escrito(self, *_):
        self._mostrar_ayuda()
        if self._pend:
            self.after_cancel(self._pend)
        self._pend = self.after(150, self._avisar)

    def _avisar(self):
        self._pend = None
        if self.winfo_exists():         # el cuadro pudo cerrarse mientras tanto
            self.comando(self.var.get())

    def _mostrar_ayuda(self):
        hay = bool(self.var.get())
        if hay:
            self.ayuda.place_forget()
            self.equis.place(x=self.winfo_width() - S(14), y=self.alto // 2, anchor="e")
        else:
            self.equis.place_forget()
            self.ayuda.place(x=S(38), y=self.alto // 2, anchor="w")
            self.ayuda.lift()

    def pintar(self):
        w = self.winfo_width()
        if w < 60:
            return
        self.delete("all")
        enfocado = self.focus_get() is self.entrada
        borde = P.ACENTO if enfocado else P.BORDE
        self.create_image(0, 0, anchor="nw", image=P.redondo(w, self.alto, S(8), P.SUP, borde,
                                                             2 * P.LINEA_PX if enfocado else None))
        self.create_image(S(14), self.alto // 2, anchor="w", image=icono(self.icono_n, 16))
        self.entrada.place(x=S(38), y=self.alto // 2, anchor="w", width=w - S(38) - S(36))
        self._mostrar_ayuda()


def chips(padre, items, ancho, tam=12, alto=24, hueco=6):
    """Etiquetas de esquinas redondas en renglones que no pasan de ancho.
    items: (texto, comando o None, activa). La activa va en azul lleno."""
    caja = tk.Frame(padre, bg=padre.cget("bg"))
    renglon, usado = None, 0
    for texto, comando, activa in items:
        f = P.fuente(tam, activa)
        w = f.measure(texto) + S(20)
        if renglon is None or usado + w > ancho:
            primero = renglon is None
            renglon = tk.Frame(caja, bg=caja.cget("bg"))
            renglon.pack(anchor="w", pady=(0 if primero else S(hueco), 0))
            usado = 0
        c = tk.Canvas(renglon, bg=caja.cget("bg"), highlightthickness=0, bd=0, width=w, height=S(alto),
                      cursor="hand2" if comando else "")
        c.create_image(0, 0, anchor="nw", image=P.redondo(w, S(alto), S(alto) // 2, P.ACENTO if activa else P.SELEC))
        c.create_text(w // 2, S(alto) // 2, text=texto, font=f, fill="#FFFFFF" if activa else P.ACENTO_T)
        if comando:
            c.bind("<Button-1>", lambda e, k=comando: k())
        c.pack(side="left", padx=(0, S(hueco)))
        usado += w + S(hueco)
    return caja


class BotonIcono(tk.Canvas):
    """Boton cuadrado con solo un icono de los de esta ventana (P.Boton solo
    sabe los de MinerU). Al pasar por encima se le pone fondo, y el icono
    toma el color de aviso si se le da uno. Con ayuda, muestra ese texto en
    un globito si el raton se queda encima."""

    def __init__(self, padre, nombre, comando, lado=34, color_encima=None, ayuda=None):
        super().__init__(padre, bg=padre.cget("bg"), highlightthickness=0, bd=0, width=S(lado),
                         height=S(lado), cursor="hand2")
        self.nombre = nombre
        self.comando = comando
        self.lado = S(lado)
        self.color_encima = color_encima
        self.ayuda = ayuda
        self._encima = False
        self._globo = None
        self._pend = None
        self.bind("<Enter>", lambda e: self._sobre(True))
        self.bind("<Leave>", lambda e: self._sobre(False))
        self.bind("<ButtonPress-1>", lambda e: self._quitar_globo())
        self.bind("<ButtonRelease-1>", lambda e: self._encima and self.comando())
        self._pintar()

    def _sobre(self, si):
        self._encima = si
        self._pintar()
        if self.ayuda and si and self._pend is None:
            self._pend = self.after(450, self._mostrar_globo)
        elif not si:
            self._quitar_globo()

    def _mostrar_globo(self):
        self._pend = None
        if not (self._encima and self.winfo_exists()) or self._globo is not None:
            return
        g = self._globo = tk.Toplevel(self)
        g.overrideredirect(True)
        tk.Label(g, text=self.ayuda, font=P.fuente(13), fg=P.FONDO, bg=P.TINTA, padx=S(8), pady=S(3)).pack()
        g.update_idletasks()
        x = self.winfo_rootx() + (self.winfo_width() - g.winfo_reqwidth()) // 2
        g.geometry(f"+{max(0, x)}+{self.winfo_rooty() + self.winfo_height() + S(4)}")

    def _quitar_globo(self):
        if self._pend is not None:
            self.after_cancel(self._pend)
            self._pend = None
        if self._globo is not None:
            try:
                self._globo.destroy()
            except tk.TclError:
                pass
            self._globo = None

    def _pintar(self):
        self.delete("all")
        if self._encima:
            self.create_image(0, 0, anchor="nw", image=P.redondo(self.lado, self.lado, S(6), P.ENCIMA))
        color = self.color_encima if (self._encima and self.color_encima) else P.GRIS
        self.create_image(self.lado // 2, self.lado // 2, image=icono(self.nombre, 18, color))


# ----------------------------------------------------------------------
#  La ventana
# ----------------------------------------------------------------------
class App:
    def __init__(self, root, entrada=None, abrir_al_terminar=True):
        self.root = root
        self.abrir_al_terminar = abrir_al_terminar
        self.forzar_conversion = False      # las pruebas lo encienden: convierte aunque ya exista
        self.cfg = cargar_cfg()
        self.cola = queue.Queue()
        self.estado = "vacio"               # vacio, elegido, trabajando, listo, problema
        self.entrada = None
        self.paginas = None
        self.convertido = False
        self.pasos = {}
        self.plan = None
        self.avance = 0.0
        self._inicio_avance = None
        self.datos = None
        self.problema = None
        self.proceso = None
        self.cancelado = False
        self.registro = []
        self.v_registro = None
        self.lecturas = []
        self.busqueda = ""
        self.filtro = "todas"
        self.etiqueta = None                # la etiqueta por la que se filtra, si hay una
        self._lec_ancho = 0
        self._giro = 0
        self._dialogo = None
        self._paquete = None                # la lectura que se esta preparando para el iPhone
        self._notas_cel = False             # juntando las notas del iPhone (otro hilo)
        self._refs = {}
        self.pestana = "leer"

        root.configure(bg=P.FONDO)
        root.report_callback_exception = self._error_tk
        self._construir()
        self.pintar()
        root.protocol("WM_DELETE_WINDOW", self.cerrar)
        root.bind_all("<MouseWheel>", self._rueda)
        root.bind("<Control-f>", self._ctrl_f)
        root.bind("<Control-F>", self._ctrl_f)
        # Al volver del navegador, Mis lecturas se pone al dia (por donde va, notas).
        self._firma_lecturas = None
        self._mirado_en = 0.0
        root.bind("<FocusIn>", self._al_volver, add="+")
        if HAY_DND:
            root.drop_target_register(DND_FILES)
            root.dnd_bind("<<Drop>>", lambda e: self._soltar(root.tk.splitlist(e.data)))
        if entrada:
            self.elegir(entrada)
        root.after(100, self._atender)

    # ------------------------------------------------------------------
    #  Armazon
    # ------------------------------------------------------------------
    def _construir(self):
        r = self.root
        self.pestanas = P.Pestanas(r, [("leer", "Leer"), ("lecturas", "Mis lecturas"), ("ajustes", "Ajustes")],
                                   self.ir_a)
        self.pestanas.pack(fill="x")
        self._hacer_pie()
        cuerpo = tk.Frame(r, bg=P.FONDO)
        cuerpo.pack(fill="both", expand=True)
        self.pag = {}
        for clave in ("leer", "lecturas", "ajustes"):
            fr = tk.Frame(cuerpo, bg=P.FONDO)
            fr.place(x=0, y=0, relwidth=1, relheight=1)
            self.pag[clave] = fr
        pg = self.pag["leer"]
        self.lado = tk.Frame(pg, bg=P.PANEL, width=S(292))
        self.lado.pack(side="right", fill="y")
        self.lado.pack_propagate(False)
        P.linea(pg, vertical=True).pack(side="right", fill="y")
        self.mesa = tk.Frame(pg, bg=P.FONDO)
        self.mesa.pack(side="left", fill="both", expand=True)
        self._hacer_lecturas(self.pag["lecturas"])
        self._hacer_ajustes(self.pag["ajustes"])
        self.pag["leer"].lift()

    def reconstruir(self):
        """Rehace toda la ventana con el tema elegido. Lo que se sabe del
        trabajo vive aparte de lo dibujado, asi que no se pierde nada, ni
        siquiera una lectura en curso."""
        P.usar_tema(tema_efectivo(self.cfg))
        for w in self.root.winfo_children():
            w.destroy()
        self.v_registro = None
        self._refs = {}
        self._lec_ancho = 0
        self.root.configure(bg=P.FONDO)
        self._construir()
        self.pintar()
        self.ir_a(self.pestana)
        P.barra_de_titulo(self.root, P.TEMA == "oscuro")

    def _hacer_pie(self):
        pie = tk.Frame(self.root, bg=P.SUP)
        pie.pack(side="bottom", fill="x")
        P.linea(pie).pack(fill="x")
        dentro = tk.Frame(pie, bg=P.SUP, height=S(60))
        dentro.pack(fill="x", padx=S(20))
        dentro.pack_propagate(False)
        self.pie_botones = tk.Frame(dentro, bg=P.SUP)
        self.pie_botones.pack(side="right")
        self.pie_icono = tk.Label(dentro, bg=P.SUP, bd=0)
        izq = tk.Frame(dentro, bg=P.SUP)
        izq.pack(side="left", fill="both", expand=True)
        self.pie_izq = izq
        col = tk.Frame(izq, bg=P.SUP)
        col.place(relx=0, rely=0.5, anchor="w", relwidth=1)
        self.pie_fila = tk.Frame(col, bg=P.SUP)
        self.pie_fila.pack(fill="x")
        self.pie_titulo = tk.Label(self.pie_fila, font=P.fuente(14, True), fg=P.TINTA, bg=P.SUP, anchor="w")
        self.pie_detalle = tk.Label(self.pie_fila, font=P.fuente(14), fg=P.GRIS, bg=P.SUP, anchor="w")
        self.pie_sub = tk.Label(col, font=P.fuente(13), fg=P.GRIS, bg=P.SUP, anchor="w")
        self.pie_barra = Avance(col, alto=4)

    def _poner_pie(self, titulo="", detalle="", sub="", icono_pie=None, avance=None, botones=()):
        self.pie_icono.pack_forget()
        if icono_pie is not None:
            self.pie_icono.configure(image=icono_pie)
            self.pie_icono.pack(side="left", padx=(0, S(12)), before=self.pie_izq)
        self.pie_titulo.pack_forget()
        self.pie_detalle.pack_forget()
        if titulo:
            self.pie_titulo.configure(text=titulo)
            self.pie_titulo.pack(side="left")
        if detalle:
            self.pie_detalle.configure(text=detalle, fg=P.GRIS)
            self.pie_detalle.pack(side="left", padx=(S(10) if titulo else 0, 0))
        self.pie_sub.pack_forget()
        if sub:
            self.pie_sub.configure(text=sub)
            self.pie_sub.pack(fill="x", pady=(S(2), 0))
        self.pie_barra.pack_forget()
        if avance is not None:
            self.pie_barra.pack(fill="x", pady=(S(7), 0))
            self.pie_barra.poner(avance)
        for w in self.pie_botones.winfo_children():
            w.destroy()
        for b in botones:
            texto, comando, estilo = b[:3]
            icono_n = b[3] if len(b) > 3 else None
            activo = b[4] if len(b) > 4 else True
            grande = estilo in ("primario", "secundario")
            P.Boton(self.pie_botones, texto, comando, estilo=estilo, icono_n=icono_n,
                    alto=40 if grande else 34, tam=15 if grande else 14, activo=activo).pack(
                side="left", padx=(S(10), 0))

    # ------------------------------------------------------------------
    #  Pestanas
    # ------------------------------------------------------------------
    def ir_a(self, clave):
        self.pestana = clave
        self.pestanas.poner(clave)
        self.pag[clave].lift()
        if clave == "lecturas":
            self.refrescar_lecturas()
            self.intercambiar_notas()
        elif clave == "ajustes":
            self._pie_ajustes()
        else:
            self._pie_leer()

    def _rueda(self, e):
        lienzo = {"lecturas": self.lec_lienzo, "ajustes": self.aj_lienzo}.get(self.pestana)
        if lienzo is None:
            return
        caja = lienzo.bbox("all")
        if caja and caja[3] > lienzo.winfo_height():
            lienzo.yview_scroll(int(-e.delta / 120), "units")

    # ------------------------------------------------------------------
    #  Pestana Leer
    # ------------------------------------------------------------------
    def pintar(self):
        for caja in (self.mesa, self.lado):
            for w in caja.winfo_children():
                w.destroy()
        self._refs = {}
        cont = tk.Frame(self.mesa, bg=P.FONDO)
        cont.pack(fill="both", expand=True, padx=S(24), pady=S(20))
        getattr(self, "_leer_" + self.estado)(cont)
        if self.pestana == "leer":
            self._pie_leer()

    def _tarjeta_titulada(self, padre, titulo, accion=None, arriba=0):
        fuera, caja = tarjeta(padre)
        fuera.pack(fill="x", pady=(arriba, 0))
        cab = tk.Frame(caja, bg=P.SUP)
        cab.pack(fill="x", padx=S(20), pady=(S(14), S(8)))
        tk.Label(cab, text=titulo, font=P.fuente(17, True), fg=P.TINTA, bg=P.SUP).pack(side="left")
        if accion:
            P.Boton(cab, accion[0], accion[1], estilo="enlace", alto=28).pack(side="right")
        return caja

    def _tarjeta_voz(self, cont):
        caja = self._tarjeta_titulada(cont, "Voz", arriba=S(16))
        rejilla = tk.Frame(caja, bg=P.SUP)
        rejilla.pack(fill="x", padx=S(20))
        rejilla.columnconfigure(0, minsize=S(112))

        def fila(i, rotulo, control):
            tk.Label(rejilla, text=rotulo, font=P.fuente(14), fg=P.TINTA2, bg=P.SUP).grid(
                row=i, column=0, sticky="w", pady=S(4), padx=(0, S(16)))
            control.grid(row=i, column=1, sticky="w", pady=S(4))

        def con_muestra(idioma):
            # La voz y, al lado, Oir: una muestra corta para elegirla de oido.
            marco = tk.Frame(rejilla, bg=P.SUP)
            d = P.Desplegable(marco, VOCES[idioma], self.cfg["voz_" + idioma],
                              lambda v: self._poner("voz_" + idioma, v))
            d.configure(width=S(260))
            d.pack(side="left")
            b = P.Boton(marco, "Oír", None, estilo="fantasma", icono_n="play", alto=32)
            b.comando = lambda: self.oir_voz(idioma, b)
            b.pack(side="left", padx=(S(8), 0))
            self.b_oir[idioma] = b
            return marco

        self._callar()
        self.b_oir = {}
        fila(0, "En español", con_muestra("es"))
        fila(1, "En inglés", con_muestra("en"))
        fila(2, "Acento", P.Segmentado(rejilla, ACENTOS, lambda v: self._poner("acento", v), self.cfg["acento"]))
        fila(3, "Cuánto leer", P.Segmentado(rejilla, CUANTO, self._poner_cuanto, self.cfg["cuanto"]))
        tk.Label(caja, text="El idioma se detecta solo y se usa la voz que le corresponde.",
                 font=P.fuente(13), fg=P.GRIS, bg=P.SUP).pack(anchor="w", padx=S(20), pady=(S(8), S(16)))

    def _poner(self, clave, valor):
        self.cfg[clave] = valor
        guardar_cfg(self.cfg)
        if clave in ("voz_es", "voz_en", "acento"):
            self._callar()

    # Las muestras de voz (muestras_voz/, las graba el motor la primera vez).
    def oir_voz(self, idioma, boton):
        """Oir la voz elegida para ese idioma (en espanol, con el acento elegido).
        Otro clic la detiene. Si la muestra no esta, el motor la graba antes."""
        if self._sonando and self._sonando[0] is boton:
            self._callar()
            return
        self._callar()
        voz, acento = self.cfg["voz_" + idioma], self.cfg["acento"]
        ruta = A.archivo_de_muestra(voz, acento)
        if ruta.is_file():
            self._sonar(ruta, boton)
            return
        boton.poner("Preparando la muestra...", activo=False, icono_n="espera")

        def trabajo():
            try:
                r = subprocess.run([str(PYTHON), "-X", "utf8", str(AQUI / "audiolector.py"), str(A.MUESTRAS),
                                    "--muestras-voz", f"{voz}:{acento}"], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", creationflags=SIN_CONSOLA, timeout=600)
                error = "" if r.returncode == 0 else (r.stderr or r.stdout)[-600:]
            except (OSError, subprocess.SubprocessError) as e:
                error = str(e)
            self.cola.put({"t": "muestra", "ruta": str(ruta), "boton": boton, "error": error})
        threading.Thread(target=trabajo, daemon=True).start()

    def _al_muestra(self, evento):
        boton, ruta = evento["boton"], Path(evento["ruta"])
        if not boton.winfo_exists():
            return
        boton.poner("Oír", activo=True, icono_n="play")
        if ruta.is_file():
            self._sonar(ruta, boton)
        else:
            anotar("no se grabó la muestra de voz:\n" + evento.get("error", ""))
            messagebox.showwarning(TITULO, parent=self.root, message=(
                "No pude preparar la muestra de esa voz. Si es la primera vez que la usas, el motor necesita "
                "internet para bajarla (medio mega)."))

    def _sonar(self, ruta, boton):
        try:
            with wave.open(str(ruta)) as w:
                ms = int(w.getnframes() / w.getframerate() * 1000)
            winsound.PlaySound(str(ruta), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except (OSError, RuntimeError, wave.Error) as e:
            anotar(f"no sonó la muestra: {e}")
            return
        boton.poner("Detener", icono_n="equis")
        self._sonando = (boton, self.root.after(ms + 300, self._callar))

    def _callar(self):
        if not getattr(self, "_sonando", None):
            self._sonando = None
            return
        boton, pendiente = self._sonando
        self._sonando = None
        try:
            self.root.after_cancel(pendiente)
        except (tk.TclError, ValueError):
            pass
        try:
            winsound.PlaySound(None, 0)
        except RuntimeError:
            pass
        if boton.winfo_exists():
            boton.poner("Oír", icono_n="play")

    def _poner_cuanto(self, valor):
        self._poner("cuanto", valor)
        self._pie_leer()

    def _lado_titulo(self, titulo, sub):
        tk.Label(self.lado, text=titulo, font=P.fuente(15, True), fg=P.TINTA, bg=P.PANEL).pack(
            anchor="w", padx=S(20), pady=(S(20), S(2)))
        tk.Label(self.lado, text=sub, font=P.fuente(13), fg=P.GRIS, bg=P.PANEL, wraplength=S(250),
                 justify="left").pack(anchor="w", padx=S(20), pady=(0, S(14)))

    def _lado_info(self):
        self._lado_titulo("Lo que no se lee", "Se lo salta solo. En el visor queda tachado, para que veas qué fue.")
        for nombre, titulo, detalle in QUE_SE_SALTA:
            fila = tk.Frame(self.lado, bg=P.PANEL)
            fila.pack(fill="x", padx=S(20), pady=(0, S(12)))
            tk.Label(fila, image=icono(nombre, 18), bg=P.PANEL, bd=0).pack(side="left", anchor="n", pady=(S(2), 0))
            col = tk.Frame(fila, bg=P.PANEL)
            col.pack(side="left", fill="x", expand=True, padx=(S(10), 0))
            tk.Label(col, text=titulo, font=P.fuente(14), fg=P.TINTA, bg=P.PANEL, anchor="w", justify="left",
                     wraplength=S(220)).pack(anchor="w")
            tk.Label(col, text=detalle, font=P.fuente(13), fg=P.GRIS, bg=P.PANEL, anchor="w", justify="left",
                     wraplength=S(220)).pack(anchor="w")

    def _lado_cuentas(self, titulo, sub, saltos, informe=None):
        self._lado_titulo(titulo, sub)
        numeros = [("Citas", saltos.get("citas", 0)), ("Notas al pie", saltos.get("notas", 0)),
                   ("Encabezados y números de página", saltos.get("encabezados", 0)),
                   ("Tablas y figuras", saltos.get("tablas", 0))]
        sies = [("Autores, filiaciones y palabras clave", saltos.get("portada", 0)),
                ("Referencias y agradecimientos", saltos.get("referencias", 0) + saltos.get("agradecimientos", 0))]
        for texto, n in numeros + sies:
            fila = tk.Frame(self.lado, bg=P.PANEL)
            fila.pack(fill="x", padx=S(20), pady=(0, S(10)))
            tk.Label(fila, text=texto, font=P.fuente(14), fg=P.TINTA, bg=P.PANEL, anchor="w", justify="left",
                     wraplength=S(224)).pack(side="left")
            if (texto, n) in numeros:
                tk.Label(fila, text=str(n), font=P.fuente(14, True), fg=P.TINTA, bg=P.PANEL).pack(side="right")
            elif n:
                tk.Label(fila, image=icono("visto", 16, P.VERDE), bg=P.PANEL, bd=0).pack(side="right")
            else:
                tk.Label(fila, text="no había", font=P.fuente(13), fg=P.GRIS, bg=P.PANEL).pack(side="right")
        if informe:
            P.Boton(self.lado, "Ver el informe completo", lambda: self._abrir(informe), estilo="enlace",
                    alto=30).pack(anchor="w", padx=S(20), pady=(S(4), 0))

    def _fila_documento(self, caja):
        fila = tk.Frame(caja, bg=P.SUP)
        fila.pack(fill="x", padx=S(20), pady=(0, S(4)))
        ficha = tk.Canvas(fila, width=S(44), height=S(52), bg=P.SUP, highlightthickness=0, bd=0)
        ficha.create_image(0, 0, anchor="nw", image=P.redondo(S(44), S(52), S(6), P.SELEC))
        ficha.create_image(S(22), S(26), image=icono("hoja", 30, P.ACENTO_T, relleno=P.SUP))
        ficha.pack(side="left")
        col = tk.Frame(fila, bg=P.SUP)
        col.pack(side="left", fill="x", expand=True, padx=(S(14), 0))
        nombre = self.entrada.name
        tk.Label(col, text=P.recortar_medio(nombre, P.fuente(15), S(420)), font=P.fuente(15), fg=P.TINTA,
                 bg=P.SUP, anchor="w").pack(anchor="w")
        if self.entrada.is_dir():
            detalle = "Carpeta ya convertida por MinerU"
            if self.paginas:
                detalle += f" · {self.paginas} páginas"
        else:
            tipo = self.entrada.suffix.lower().lstrip(".").upper()
            detalle = f"{tipo} de {self.paginas} páginas" if self.paginas else tipo
        tk.Label(col, text=detalle, font=P.fuente(14), fg=P.GRIS, bg=P.SUP, anchor="w").pack(anchor="w")

    def _nota(self, caja, icono_img, texto, fondo=None, tinta=None, arriba=12, abajo=18):
        nota = tk.Frame(caja, bg=fondo or P.PANEL)
        nota.pack(fill="x", padx=S(20), pady=(S(arriba), S(abajo)))
        tk.Label(nota, image=icono_img, bg=nota.cget("bg"), bd=0).pack(side="left", anchor="n",
                                                                        padx=(S(12), S(10)), pady=S(10))
        tk.Label(nota, text=texto, font=P.fuente(14), fg=tinta or P.TINTA2, bg=nota.cget("bg"), justify="left",
                 anchor="w", wraplength=S(470)).pack(side="left", fill="x", expand=True, pady=S(10), padx=(0, S(12)))
        return nota

    # --- estados ---
    def _leer_vacio(self, cont):
        caja = self._tarjeta_titulada(cont, "Documento")
        texto = "Un PDF, un Word o un PowerPoint."
        if HAY_DND:
            texto += " Puedes arrastrarlo hasta aquí."
        zona = Zona(caja, 196, "Elige el documento que quieres oír", texto)
        zona.botones = [
            P.Boton(zona, "Elegir documento...", self.elegir_documento, estilo="primario", alto=40, tam=15),
            P.Boton(zona, "Usar una carpeta ya convertida", self.elegir_carpeta, estilo="enlace", alto=40),
        ]
        zona.pack(fill="x", padx=S(20), pady=(S(2), S(20)))
        self._tarjeta_voz(cont)
        self._lado_info()

    def _leer_elegido(self, cont):
        caja = self._tarjeta_titulada(cont, "Documento", accion=("Cambiar", self.elegir_documento))
        self._fila_documento(caja)
        if self.convertido:
            self._nota(caja, P.icono("ok", 18), "Ya está convertido con MinerU: empieza de una vez.")
        else:
            self._nota(caja, icono("reloj", 18), "Primero lo convierto con MinerU: de 1 a 3 minutos, con la "
                                                  "tarjeta gráfica. La próxima vez ya no hará falta.")
        self._tarjeta_voz(cont)
        self._lado_info()

    def _leer_trabajando(self, cont):
        fuera, caja = tarjeta(cont)
        fuera.pack(fill="x")
        cab = tk.Frame(caja, bg=P.SUP)
        cab.pack(fill="x", padx=S(20), pady=(S(16), S(14)))
        tk.Label(cab, text="Preparando tu lectura", font=P.fuente(17, True), fg=P.TINTA, bg=P.SUP).pack(anchor="w")
        tk.Label(cab, text=P.recortar_medio(self.entrada.name, P.fuente(14), S(520)), font=P.fuente(14),
                 fg=P.GRIS, bg=P.SUP).pack(anchor="w")
        lista = tk.Frame(caja, bg=P.SUP)
        lista.pack(fill="x", padx=S(20), pady=(0, S(18)))
        self._refs["pasos"] = {}
        for clave, titulo in PASOS:
            fila = tk.Frame(lista, bg=P.SUP)
            fila.pack(fill="x", pady=(0, S(14)))
            ic = tk.Label(fila, bg=P.SUP, bd=0)
            ic.pack(side="left", anchor="n", pady=(S(1), 0))
            col = tk.Frame(fila, bg=P.SUP)
            col.pack(side="left", fill="x", expand=True, padx=(S(12), 0))
            t = tk.Label(col, text=titulo, bg=P.SUP, anchor="w")
            t.pack(anchor="w")
            barra = Avance(col, alto=6) if clave == "voz" else None
            det = tk.Label(col, bg=P.SUP, anchor="w", font=P.fuente(14))
            det.pack(anchor="w")
            self._refs["pasos"][clave] = (ic, t, barra, det)
        fuera, caja = tarjeta(cont)
        fuera.pack(fill="x", pady=(S(16), 0))
        fila = tk.Frame(caja, bg=P.SUP)
        fila.pack(fill="x", padx=S(20), pady=S(14))
        tk.Label(fila, image=icono("altavoz", 20), bg=P.SUP, bd=0).pack(side="left")
        self._refs["plan"] = tk.Label(fila, font=P.fuente(14), fg=P.TINTA2, bg=P.SUP, anchor="w", justify="left",
                                      wraplength=S(500))
        self._refs["plan"].pack(side="left", fill="x", expand=True, padx=(S(12), 0))
        if self.plan and self.plan.get("saltos"):
            self._lado_cuentas("Lo que se va a saltar", "En este documento.", self.plan["saltos"])
        else:
            self._lado_info()
        self._actualizar_trabajo()

    def _leer_listo(self, cont):
        d = self.datos
        fuera, caja = tarjeta(cont)
        fuera.pack(fill="x")
        cab = tk.Frame(caja, bg=P.SUP)
        cab.pack(fill="x", padx=S(20), pady=(S(16), S(10)))
        tk.Label(cab, image=P.icono("ok", 22), bg=P.SUP, bd=0).pack(side="left")
        tk.Label(cab, text="Listo para oír", font=P.fuente(17, True), fg=P.TINTA, bg=P.SUP).pack(
            side="left", padx=(S(10), 0))
        tk.Label(caja, text=d.get("titulo_bonito") or d.get("titulo", ""), font=P.lectura(20, True), fg=P.TINTA,
                 bg=P.SUP, justify="left", anchor="w", wraplength=S(560)).pack(anchor="w", padx=S(20))
        voz = NOMBRE_VOZ.get(d.get("voz"), d.get("voz", ""))
        idioma = "en español" if d.get("idioma") == "es" else "en inglés"
        meta = f"{duracion_corta(d['duracion'])} de audio · lo lee {voz}, {idioma}"
        if d.get("prueba"):
            meta += " · prueba"
        tk.Label(caja, text=meta, font=P.fuente(14), fg=P.GRIS, bg=P.SUP).pack(anchor="w", padx=S(20), pady=(S(4), 0))
        fuera2, archivos = tarjeta(caja, borde=P.LINEA2)
        fuera2.pack(fill="x", padx=S(20), pady=(S(14), 0))

        def archivo(nombre_icono, titulo, detalle, accion, comando, linea=True):
            fila = tk.Frame(archivos, bg=P.SUP)
            fila.pack(fill="x", padx=S(12), pady=S(9))
            tk.Label(fila, image=icono(nombre_icono, 20), bg=P.SUP, bd=0).pack(side="left")
            P.Boton(fila, accion, comando, estilo="enlace", alto=30).pack(side="right")
            col = tk.Frame(fila, bg=P.SUP)
            col.pack(side="left", fill="x", expand=True, padx=(S(12), S(12)))
            tk.Label(col, text=titulo, font=P.fuente(14), fg=P.TINTA, bg=P.SUP, anchor="w").pack(anchor="w")
            tk.Label(col, text=detalle, font=P.fuente(13), fg=P.GRIS, bg=P.SUP, anchor="w").pack(anchor="w")
            if linea:
                P.linea(archivos, P.LINEA2).pack(fill="x")

        archivo("visor", "Visor", "La página del PDF y el texto, con la frase que suena resaltada",
                "Abrir", self.abrir_visor)
        mp3 = d["mp3"]
        peso = megas(mp3.stat().st_size) if mp3.exists() else ""
        archivo("musica", P.recortar_medio(mp3.name, P.fuente(14), S(380)),
                f"Solo el audio · {peso}", "Mostrar en la carpeta", lambda: mostrar_en_carpeta(mp3))
        archivo("celular", "En el iPhone", "El audio, las páginas y el texto en un solo archivo, en tu " + self._nube(),
                "Guardar para el iPhone",
                lambda: self.llevar_al_celular({"carpeta": d["salida"], "titulo": d.get("titulo_bonito") or
                                                d.get("titulo", "")}), linea=False)
        tk.Frame(caja, bg=P.SUP, height=S(18)).pack()
        self._lado_cuentas("Lo que se saltó", "En el visor queda tachado.", d.get("saltos") or {}, d.get("informe"))

    def _leer_problema(self, cont):
        caja = self._tarjeta_titulada(cont, "Documento", accion=("Cambiar", self.elegir_documento))
        self._fila_documento(caja)
        tk.Frame(caja, bg=P.SUP, height=S(14)).pack()
        tipo, texto = self.problema
        if tipo == "falla":
            titulo, resto = "Algo falló por dentro", texto
        else:
            titulo, _, resto = texto.partition(". ")
            titulo = titulo.rstrip(".")
        fuera, aviso = tarjeta(cont, borde=P.AVISO_B, fondo=P.AVISO_F)
        fuera.pack(fill="x", pady=(S(16), 0))
        fila = tk.Frame(aviso, bg=P.AVISO_F)
        fila.pack(fill="x", padx=S(20), pady=S(16))
        tk.Label(fila, image=P.icono("aviso", 22), bg=P.AVISO_F, bd=0).pack(side="left", anchor="n")
        col = tk.Frame(fila, bg=P.AVISO_F)
        col.pack(side="left", fill="x", expand=True, padx=(S(12), 0))
        tk.Label(col, text=titulo, font=P.fuente(16, True), fg=P.AVISO_T, bg=P.AVISO_F, anchor="w", justify="left",
                 wraplength=S(500)).pack(anchor="w")
        if resto:
            tk.Label(col, text=resto, font=P.fuente(14), fg=P.AVISO_T, bg=P.AVISO_F, anchor="w", justify="left",
                     wraplength=S(500)).pack(anchor="w", pady=(S(4), 0))
        tk.Label(col, text="El detalle quedó en el registro, por si hay que revisarlo.", font=P.fuente(13),
                 fg=P.AVISO_T, bg=P.AVISO_F, anchor="w").pack(anchor="w", pady=(S(6), 0))
        self._lado_info()

    # --- pie de la pestana Leer ---
    def _paso_activo(self):
        for clave, _ in reversed(PASOS):
            if self.pasos.get(clave, ("",))[0] == "empieza":
                return clave
        return None

    def _avance_total(self):
        convertir = self.pasos.get("convertir", ("",))[0]
        con_conversion = convertir in ("empieza", "listo")
        ini, fin = (0.15, 0.95) if con_conversion else (0.0, 0.95)
        activo = self._paso_activo()
        if activo == "convertir":
            return 0.04
        if activo == "voz":
            return ini + (fin - ini) * self.avance
        if activo == "visor" or self.pasos.get("visor", ("",))[0] == "listo":
            return 0.97
        return ini if self.pasos.get("voz") else 0.0

    def _pie_leer(self):
        if self.pestana != "leer":
            return
        e = self.estado
        leer = ("Leer en voz alta", self.empezar, "primario", "play")
        if e == "vacio":
            self._poner_pie(detalle="Elige un documento para empezar.", botones=[leer + (False,)])
        elif e == "elegido":
            prueba = self.cfg["cuanto"] == "prueba"
            minutos = (0 if self.convertido else 2) + (1 if prueba else (self.paginas or 10) * 0.8)
            minutos = max(1, round(minutos))
            unos = "1 minuto" if minutos == 1 else f"{minutos} minutos"
            texto = (f"Una prueba: lista en unos {unos}." if prueba
                     else f"Todo el documento: unos {unos} de trabajo.")
            self._poner_pie(detalle=texto, botones=[leer])
        elif e == "trabajando":
            activo = self._paso_activo()
            nombres = {"convertir": "Convirtiendo con MinerU", "voz": "Generando el audio",
                       "visor": "Armando el visor"}
            numero = [c for c, _ in PASOS].index(activo) + 1 if activo else 1
            titulo = "Cancelando..." if self.cancelado else nombres.get(activo, "Empezando...")
            self._poner_pie(titulo=titulo, detalle=f"Paso {numero} de 3", avance=self._avance_total(),
                            botones=[("Ver registro", self.ver_registro, "fantasma"),
                                     ("Cancelar", self.cancelar, "secundario", None, not self.cancelado)])
        elif e == "listo":
            sub = (f"En {ruta_bonita(self.datos['salida'].parent)}. También está en Mis lecturas."
                   if self._paquete is None else "Preparando el paquete para el iPhone...")
            self._poner_pie(titulo="Guardado", icono_pie=P.icono("ok", 22), sub=sub,
                            botones=[("Leer otro documento", self.otro, "secundario"),
                                     ("Escuchar", self.abrir_visor, "primario", "play")])
        elif e == "problema":
            self._poner_pie(detalle="No se pudo leer este documento.",
                            botones=[("Ver registro", self.ver_registro, "fantasma"),
                                     ("Elegir otro documento", self.elegir_documento, "primario")])

    def _actualizar_trabajo(self):
        """Pone al dia los pasos sin rehacer la pagina (llega un aviso por segundo)."""
        refs = self._refs.get("pasos")
        if not refs:
            return
        activo = self._paso_activo()
        for clave, _ in PASOS:
            ic, t, barra, det = refs[clave]
            estado, detalle = (self.pasos.get(clave) or ("cola", ""))[:2]
            if estado in ("listo", "omitido"):
                ic.configure(image=P.icono("ok", 22))
                t.configure(font=P.fuente(15), fg=P.TINTA)
                det.configure(text=detalle or "Listo", fg=P.GRIS)
            elif estado == "empieza":
                ic.configure(image=P.icono("girando", 22, giro=self._giro))
                t.configure(font=P.fuente(15, True), fg=P.TINTA)
                if clave == "voz":
                    det.configure(text=self._texto_avance(), fg=P.ACENTO_T)
                else:
                    det.configure(text=detalle or "Un momento...", fg=P.ACENTO_T)
            else:
                ic.configure(image=P.icono("espera", 22))
                t.configure(font=P.fuente(15), fg=P.TINTA2)
                det.configure(text="En cola", fg=P.GRIS)
            if barra is not None:
                if clave == activo:
                    barra.pack(fill="x", pady=(S(6), S(4)), before=det)
                    barra.poner(self.avance)
                else:
                    barra.pack_forget()
        plan = self._refs.get("plan")
        if plan is not None:
            if self.plan:
                voz = NOMBRE_VOZ.get(self.plan.get("voz"), self.plan.get("voz", ""))
                idioma = "español" if self.plan.get("idioma") == "es" else "inglés"
                cuanto = ("Será una prueba de unos " + minutos_texto(self.plan["segundos"])
                          if self.cfg["cuanto"] == "prueba"
                          else "Saldrán unos " + minutos_texto(self.plan["segundos"]) + " de audio")
                plan.configure(text=f"Está en {idioma}: lo lee {voz}. {cuanto}.")
            else:
                plan.configure(text="Revisando el documento...")

    def _texto_avance(self):
        if self.avance <= 0:
            return "Cargando la voz..."
        texto = f"{int(self.avance * 100)} %"
        if self._inicio_avance and 0.03 < self.avance < 1:
            t0, p0 = self._inicio_avance
            hecho = self.avance - p0
            if hecho > 0.01 and time.time() - t0 > 4:
                falta = (time.time() - t0) / hecho * (1 - self.avance)
                texto += " · faltan unos " + minutos_texto(falta) if falta >= 50 else " · falta menos de un minuto"
        return texto

    def _girar(self):
        if self.estado != "trabajando":
            return
        self._giro = (self._giro + 30) % 360
        activo = self._paso_activo()
        refs = self._refs.get("pasos")
        if refs and activo:
            refs[activo][0].configure(image=P.icono("girando", 22, giro=self._giro))
        self.root.after(90, self._girar)

    # ------------------------------------------------------------------
    #  Elegir
    # ------------------------------------------------------------------
    def elegir_documento(self):
        if self.estado == "trabajando":
            return
        ruta = filedialog.askopenfilename(parent=self.root, title="Elegir el documento que quieres oír",
                                          filetypes=TIPOS, initialdir=self.cfg.get("ultima_carpeta") or None)
        if ruta:
            self.elegir(ruta)

    def elegir_carpeta(self):
        if self.estado == "trabajando":
            return
        ruta = filedialog.askdirectory(parent=self.root, title="Elegir la carpeta de un documento ya convertido",
                                       initialdir=self.cfg.get("ultima_carpeta") or None)
        if ruta:
            self.elegir(ruta)

    def _soltar(self, rutas):
        if rutas and self.estado != "trabajando":
            self.ir_a("leer")
            self.elegir(rutas[0])

    def elegir(self, ruta):
        ruta = Path(str(ruta).strip().strip('"'))
        if ruta.is_dir():
            if not any(ruta.glob("*_content_list.json")):
                messagebox.showwarning("Esa carpeta no sirve", parent=self.root, message=(
                    "Esa carpeta no es de un documento convertido por MinerU.\n\n"
                    "Si lo que tienes es el PDF, usa «Elegir documento...» y yo lo convierto."))
                return False
        elif not (ruta.is_file() and ruta.suffix.lower() in A.DOCUMENTOS):
            messagebox.showwarning("Ese archivo no sirve", parent=self.root, message=(
                "Sirven PDF, Word, PowerPoint, Excel e imágenes, o la carpeta de un documento "
                "ya convertido por MinerU."))
            return False
        self.entrada = ruta
        self.paginas = contar_paginas(ruta)
        self.convertido = ya_convertido(ruta) and not self.forzar_conversion
        self.cfg["ultima_carpeta"] = str(ruta.parent)
        guardar_cfg(self.cfg)
        self.estado = "elegido"
        self.pintar()
        return True

    def otro(self):
        self.estado = "vacio"
        self.entrada = None
        self.pintar()

    # ------------------------------------------------------------------
    #  Trabajar
    # ------------------------------------------------------------------
    def empezar(self):
        if self.estado != "elegido" or self.proceso:
            return
        orden = [str(PYTHON), "-X", "utf8", str(AQUI / "audiolector.py"), str(self.entrada), "--eventos",
                 "--voz-es", self.cfg["voz_es"], "--voz-en", self.cfg["voz_en"], "--acento", self.cfg["acento"]]
        if self.cfg["cuanto"] == "prueba":
            orden += ["--minutos", "3"]
        if self.forzar_conversion:
            orden.append("--sin-reusar")
        self.pasos, self.plan, self.datos, self.problema = {}, None, None, None
        self.avance, self._inicio_avance, self.cancelado = 0.0, None, False
        self.registro = []
        try:
            self.proceso = subprocess.Popen(orden, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                            stdin=subprocess.DEVNULL, cwd=str(AQUI), text=True,
                                            encoding="utf-8", errors="replace", creationflags=SIN_CONSOLA)
        except OSError as e:
            self.problema = ("falla", f"No pude arrancar el motor de voz ({e}).")
            self.estado = "problema"
            self.pintar()
            return
        tipo = "carpeta" if self.entrada.is_dir() else self.entrada.suffix.lower()
        anotar(f"empieza: {tipo}, {self.cfg['voz_es']}/{self.cfg['voz_en']}, {self.cfg['acento']}, "
               f"{self.cfg['cuanto']}")
        self.estado = "trabajando"
        self.pintar()
        self._girar()
        threading.Thread(target=self._escuchar, args=(self.proceso,), daemon=True).start()

    def _escuchar(self, proceso):
        for linea in proceso.stdout:
            linea = linea.rstrip("\r\n")
            evento = None
            if linea.startswith("{"):
                try:
                    evento = json.loads(linea)
                except ValueError:
                    evento = None
            if not (isinstance(evento, dict) and "t" in evento):
                evento = {"t": "texto", "v": linea}
            self.cola.put(evento)
        self.cola.put({"t": "fin", "codigo": proceso.wait(), "proceso": proceso})

    def _atender(self):
        try:
            for _ in range(200):
                evento = self.cola.get_nowait()
                getattr(self, "_al_" + evento["t"], self._al_desconocido)(evento)
        except queue.Empty:
            pass
        self.root.after(100, self._atender)

    def _al_desconocido(self, evento):
        self._al_texto({"v": json.dumps(evento, ensure_ascii=False, default=str)})

    def _al_texto(self, evento):
        linea = str(evento.get("v", ""))
        if not linea.strip():
            return
        self.registro.append(linea)
        if self.v_registro is not None:
            try:
                self.v_registro.configure(state="normal")
                self.v_registro.insert("end", linea + "\n")
                self.v_registro.see("end")
                self.v_registro.configure(state="disabled")
            except tk.TclError:
                self.v_registro = None

    def _al_paso(self, evento):
        self.pasos[evento["paso"]] = (evento["estado"], evento.get("detalle", ""))
        if self.estado == "trabajando":
            self._actualizar_trabajo()
            self._pie_leer()

    def _al_plan(self, evento):
        self.plan = evento
        if self.estado == "trabajando":
            self.pintar()

    def _al_avance(self, evento):
        self.avance = float(evento.get("v", 0))
        if self._inicio_avance is None:
            self._inicio_avance = (time.time(), self.avance)
        if self.estado == "trabajando":
            self._actualizar_trabajo()
            self.pie_barra.poner(self._avance_total())

    def _al_listo(self, evento):
        datos = dict(evento)
        for clave in ("visor", "mp3", "informe", "salida"):
            if datos.get(clave):
                datos[clave] = Path(datos[clave])
        self.datos = datos
        self.estado = "listo"
        anotar(f"listo: {datos.get('duracion', 0):.0f} s de audio en {datos.get('tardo', 0):.0f} s")
        self.pintar()
        if self.abrir_al_terminar:
            self.abrir_visor()

    def _al_problema(self, evento):
        self.problema = ("aviso", str(evento.get("v", "")))
        self.estado = "problema"
        anotar("problema: " + self.problema[1])
        self.pintar()

    def _al_falla(self, evento):
        traza = str(evento.get("v", ""))
        self._al_texto({"v": traza})
        self.problema = ("falla", traza.strip().splitlines()[-1] if traza.strip() else "Error sin detalle.")
        self.estado = "problema"
        anotar("falla:\n" + traza)
        self.pintar()

    def _al_fin(self, evento):
        if evento.get("proceso") is not self.proceso:
            return
        self.proceso = None
        if self.estado != "trabajando":
            return
        if self.cancelado:
            self.estado = "elegido"
            self.pintar()
            if self.pestana == "leer":
                self._poner_pie(detalle="Cancelado. Puedes volver a empezar cuando quieras.",
                                botones=[("Leer en voz alta", self.empezar, "primario", "play")])
            return
        codigo = evento.get("codigo")
        self.problema = ("falla", f"El motor se cerró sin terminar (código {codigo}).")
        self.estado = "problema"
        anotar(f"el motor se cerró sin terminar: código {codigo}")
        self.pintar()

    def cancelar(self):
        if self.estado != "trabajando" or self.cancelado:
            return
        self.cancelado = True
        anotar("cancelado")
        self._pie_leer()
        matar(self.proceso)

    # ------------------------------------------------------------------
    #  Al terminar
    # ------------------------------------------------------------------
    def _abrir(self, ruta):
        try:
            os.startfile(str(ruta))     # noqa: S606
        except OSError as e:
            messagebox.showwarning(TITULO, f"No pude abrir {Path(ruta).name}: {e}", parent=self.root)

    def abrir_visor(self):
        if self.datos and self.datos.get("visor"):
            self.abrir_lectura(self.datos["visor"])

    def abrir_lectura(self, visor):
        """Abre el visor desde el servidor de Audiolector, para que pueda guardar
        notas y por donde va. Si no se puede (o la lectura esta fuera de la
        carpeta de lecturas), se abre como archivo."""
        visor = Path(visor)
        if visor.parent.resolve().parent == A.SALIDAS.resolve():
            self.root.configure(cursor="watch")
            self.root.update_idletasks()
            try:
                base = asegurar_servidor()
            finally:
                self.root.configure(cursor="")
            if base:
                import webbrowser
                if webbrowser.open(direccion_de_lectura(base, visor.parent)):
                    return
        self._abrir(visor)

    def _firma(self):
        firma = []
        for d in self.lecturas:
            for nombre in ("avance.json", "notas.json", "lectura.json"):
                try:
                    firma.append((str(d["carpeta"]), nombre, (Path(d["carpeta"]) / nombre).stat().st_mtime))
                except OSError:
                    pass
        return firma

    def _al_volver(self, _=None):
        if self.pestana != "lecturas" or self._dialogo is not None or time.time() - self._mirado_en < 2:
            return
        self._mirado_en = time.time()
        self.intercambiar_notas()
        firma = self._firma()
        if self._firma_lecturas is not None and firma != self._firma_lecturas:
            arriba = self.lec_lienzo.yview()[0]
            self.refrescar_lecturas()
            self.root.after_idle(lambda: self.lec_lienzo.yview_moveto(arriba))
        self._firma_lecturas = self._firma()

    def ver_registro(self):
        if self.v_registro is not None:
            try:
                self.v_registro.winfo_toplevel().lift()
                return
            except tk.TclError:
                self.v_registro = None
        v = tk.Toplevel(self.root)
        v.title("Registro de Audiolector")
        v.configure(bg=P.FONDO)
        v.geometry(f"{S(760)}x{S(440)}")
        P.barra_de_titulo(v, P.TEMA == "oscuro")
        abajo = tk.Frame(v, bg=P.FONDO)
        abajo.pack(side="bottom", fill="x", padx=S(16), pady=S(12))
        marco = tk.Frame(v, bg=P.FONDO)
        marco.pack(fill="both", expand=True, padx=S(16), pady=(S(16), 0))
        texto = tk.Text(marco, font=P.mono(12), bg=P.SUP, fg=P.TINTA2, relief="flat", wrap="word",
                        padx=S(10), pady=S(8), highlightthickness=0, bd=0)
        barra = P.Barra(marco, texto.yview)
        barra.pack(side="right", fill="y", padx=(S(4), 0))
        texto.pack(side="left", fill="both", expand=True)
        texto.configure(yscrollcommand=barra.set)
        texto.insert("end", "\n".join(self.registro) + ("\n" if self.registro else ""))
        texto.see("end")
        texto.configure(state="disabled")

        def copiar():
            v.clipboard_clear()
            v.clipboard_append("\n".join(self.registro))

        P.Boton(abajo, "Copiar todo", copiar, estilo="secundario", icono_n="copiar").pack(side="right")
        tk.Label(abajo, text=f"También queda en {REGISTRO}", font=P.fuente(13), fg=P.GRIS, bg=P.FONDO).pack(
            side="left")
        self.v_registro = texto
        v.protocol("WM_DELETE_WINDOW", lambda: (setattr(self, "v_registro", None), v.destroy()))

    # ------------------------------------------------------------------
    #  Pestana Mis lecturas
    # ------------------------------------------------------------------
    def _hacer_lecturas(self, pg):
        cab = tk.Frame(pg, bg=P.FONDO)
        cab.pack(fill="x", padx=S(24), pady=(S(20), S(12)))
        tk.Label(cab, text="Mis lecturas", font=P.fuente(18, True), fg=P.TINTA, bg=P.FONDO).pack(anchor="w")
        tk.Label(cab, text="Todo lo que has convertido en audio, lo más nuevo arriba.", font=P.fuente(14),
                 fg=P.GRIS, bg=P.FONDO).pack(anchor="w")
        # Buscar y filtrar. Se esconde mientras no haya lecturas.
        self.lec_barra = tk.Frame(pg, bg=P.FONDO)
        self.lec_filtro = P.Segmentado(self.lec_barra, FILTROS, self._filtrar, self.filtro)
        self.lec_filtro.pack(side="right")
        self.buscador = Buscador(self.lec_barra, self._buscar, valor=self.busqueda,
                                 ayuda="Buscar por título, documento, voz o etiqueta  (Ctrl+F)")
        self.buscador.configure(width=S(420))
        self.buscador.pack(side="left", fill="x", expand=True, padx=(0, S(24)))
        # Filtrar por etiqueta. Solo aparece si alguna lectura tiene etiquetas.
        self.lec_etq = tk.Frame(pg, bg=P.FONDO)
        marco = self.lec_marco = tk.Frame(pg, bg=P.FONDO)
        marco.pack(fill="both", expand=True, padx=(S(24), S(8)), pady=(0, S(16)))
        self.lec_lienzo = tk.Canvas(marco, bg=P.FONDO, highlightthickness=0, bd=0, yscrollincrement=S(30))
        barra = P.Barra(marco, self.lec_lienzo.yview)
        barra.pack(side="right", fill="y", padx=(S(6), 0))
        self.lec_lienzo.pack(side="left", fill="both", expand=True)
        self.lec_lienzo.configure(yscrollcommand=barra.set)
        self.lec_lista = tk.Frame(self.lec_lienzo, bg=P.FONDO)
        self._lec_ventana = self.lec_lienzo.create_window(0, 0, anchor="nw", window=self.lec_lista)
        self.lec_lista.bind("<Configure>", lambda e: self.lec_lienzo.configure(
            scrollregion=self.lec_lienzo.bbox("all")))
        self.lec_lienzo.bind("<Configure>", self._ancho_lecturas)

    def _ancho_lecturas(self, e):
        self.lec_lienzo.itemconfigure(self._lec_ventana, width=e.width)
        if abs(e.width - self._lec_ancho) > S(30):
            self._lec_ancho = e.width
            if self.pestana == "lecturas":
                self.refrescar_lecturas(releer=False)

    def _visibles(self):
        quedan = [d for d in self.lecturas if coincide(d, self.busqueda)]
        if self.filtro == "pruebas":
            quedan = [d for d in quedan if d.get("prueba")]
        elif self.filtro == "completas":
            quedan = [d for d in quedan if not d.get("prueba")]
        if self.etiqueta:
            quedan = [d for d in quedan if tiene_etiqueta(d, self.etiqueta)]
        return quedan

    def _poner_etiqueta(self, etiqueta):
        """Filtra por esa etiqueta; si ya era la elegida, quita el filtro."""
        self.etiqueta = None if (self.etiqueta and misma_etiqueta(self.etiqueta, etiqueta)) else etiqueta
        self.refrescar_lecturas(releer=False)

    def _barra_etiquetas(self):
        for w in self.lec_etq.winfo_children():
            w.destroy()
        todas = todas_las_etiquetas(self.lecturas)
        if self.etiqueta and not any(misma_etiqueta(e, self.etiqueta) for e in todas):
            self.etiqueta = None            # se la quitaron a la ultima lectura que la tenia
        if not todas:
            self.lec_etq.pack_forget()
            return
        self.lec_etq.pack(fill="x", padx=(S(24), S(30)), pady=(0, S(14)), before=self.lec_marco)
        tk.Label(self.lec_etq, text="Etiquetas", font=P.fuente(13), fg=P.GRIS, bg=P.FONDO).pack(
            side="left", anchor="n", padx=(0, S(12)), pady=(S(2), 0))
        ancho = max(S(200), (self._lec_ancho or S(900)) - S(110))
        chips(self.lec_etq, [(e, lambda e=e: self._poner_etiqueta(e),
                              bool(self.etiqueta) and misma_etiqueta(e, self.etiqueta)) for e in todas],
              ancho).pack(side="left", fill="x")

    def _buscar(self, texto):
        self.busqueda = texto.strip()
        self.refrescar_lecturas(releer=False)

    def _filtrar(self, clave):
        self.filtro = clave
        self.refrescar_lecturas(releer=False)

    def _ctrl_f(self, _=None):
        self.ir_a("lecturas")
        if self.lecturas:
            self.buscador.enfocar()
        return "break"

    def refrescar_lecturas(self, releer=True):
        if releer:
            self.lecturas = buscar_lecturas()
            self._firma_lecturas = self._firma()
        for w in self.lec_lista.winfo_children():
            w.destroy()
        self.lec_lienzo.yview_moveto(0)
        if self.lecturas:
            self.lec_barra.pack(fill="x", padx=(S(24), S(30)), pady=(0, S(14)), before=self.lec_marco)
        else:
            self.lec_barra.pack_forget()
        self._barra_etiquetas()
        visibles = self._visibles()
        if self.lecturas and not visibles:
            caja = tk.Frame(self.lec_lista, bg=P.FONDO)
            caja.pack(pady=S(50))
            tk.Label(caja, image=icono("lupa", 34, P.GRIS), bg=P.FONDO, bd=0).pack()
            partes = []
            if self.busqueda:
                partes.append(f"con «{self.busqueda}»")
            if self.etiqueta:
                partes.append(f"con la etiqueta «{self.etiqueta}»")
            if self.filtro != "todas":
                partes.append("entre las " + dict(FILTROS)[self.filtro].lower())
            que = " ".join(partes) or "aquí"
            tk.Label(caja, text=f"No hay lecturas {que}", font=P.fuente(17, True), fg=P.TINTA,
                     bg=P.FONDO, wraplength=max(S(300), (self._lec_ancho or S(900)) - S(80))).pack(
                pady=(S(10), S(4)))
            tk.Label(caja, text="Busca otra palabra o quita los filtros.", font=P.fuente(14),
                     fg=P.GRIS, bg=P.FONDO).pack()
            P.Boton(caja, "Ver todas", self._ver_todas, estilo="secundario", alto=36).pack(pady=(S(16), 0))
        elif not self.lecturas:
            caja = tk.Frame(self.lec_lista, bg=P.FONDO)
            caja.pack(pady=S(60))
            tk.Label(caja, image=icono("onda", 36, P.GRIS), bg=P.FONDO, bd=0).pack()
            tk.Label(caja, text="Todavía no has convertido nada en audio", font=P.fuente(17, True),
                     fg=P.TINTA, bg=P.FONDO).pack(pady=(S(10), S(4)))
            tk.Label(caja, text="Lo que conviertas en la pestaña Leer queda aquí, para volver a oírlo.",
                     font=P.fuente(14), fg=P.GRIS, bg=P.FONDO).pack()
            P.Boton(caja, "Leer un documento", lambda: self.ir_a("leer"), estilo="primario", alto=40,
                    tam=15).pack(pady=(S(16), 0))
        else:
            # Por fecha: con muchas lecturas, los rotulos dejan ver donde
            # empieza cada tramo sin tener que leer cada fila.
            ancho = max(S(240), (self._lec_ancho or S(900)) - S(406))
            grupos = {}
            for d in visibles:
                grupos.setdefault(grupo_de_fecha(d.get("fecha")), []).append(d)
            for n, (rotulo, lista) in enumerate(grupos.items()):
                tk.Label(self.lec_lista, text=rotulo.upper(), font=P.fuente(12, True), fg=P.GRIS,
                         bg=P.FONDO).pack(anchor="w", pady=(S(18) if n else 0, S(6)))
                fuera, caja = tarjeta(self.lec_lista)
                fuera.pack(fill="x")
                for i, d in enumerate(lista):
                    if i:
                        P.linea(caja, P.LINEA2).pack(fill="x")
                    self._fila_lectura(caja, d, ancho)
        if self.pestana == "lecturas":
            self._pie_lecturas()

    def borrar_lectura(self, d):
        """Siempre pregunta antes. La lectura se borra del disco de una vez
        (sin papelera), con su conversion de MinerU."""
        titulo = d.get("titulo") or d.get("documento") or Path(d["carpeta"]).name
        if self.estado == "trabajando":
            messagebox.showinfo(TITULO, "Espera a que termine la lectura en curso para borrar.", parent=self.root)
            return
        plan = que_borrar(d, self.lecturas)
        if plan is None:
            # No deberia pasar: la lista solo trae lo que hay en salidas/.
            messagebox.showinfo(TITULO, parent=self.root, message=(
                "Esta lectura no está en la carpeta de Audiolector, así que no se borra desde aquí."))
            return
        carpetas, nota = plan
        lineas = [f"La carpeta de la lectura, con el audio, el visor y el informe ({megas(peso_de(carpetas[0]))})."]
        if len(carpetas) > 1:
            lineas.append(f"La conversión de MinerU ({megas(peso_de(carpetas[1]))}). Si vuelves a leer este "
                          "documento, se convierte otra vez.")
        elif nota:
            lineas.append(nota)
        if d.get("notas"):
            lineas.append(f"Tus {d['notas']} notas de esta lectura." if d["notas"] > 1
                          else "Tu nota de esta lectura.")
        lineas.append("Tu documento original no se toca.")
        if not self._confirmar("¿Borrar esta lectura?", titulo, lineas, "Borrar para siempre", peligro=True,
                               aviso="Se borra del computador de una vez, sin pasar por la papelera."):
            return
        fallas = [(c, e) for c in carpetas for e in [borrar_carpeta(c)] if e]
        anotar("lectura borrada: " + ", ".join(c.name for c in carpetas)
               + ("" if not fallas else f" (fallas: {fallas})"))
        if self.datos and Path(self.datos.get("salida", "")).resolve() == carpetas[0]:
            # La pantalla de "Guardado" de Leer mostraba justo esta lectura.
            self.datos = None
            self.estado = "elegido" if self.entrada else "vacio"
        if self.entrada:
            self.convertido = ya_convertido(self.entrada)
        self.pintar()
        self.refrescar_lecturas()
        if fallas:
            messagebox.showwarning(TITULO, parent=self.root, message=(
                "No se pudo borrar todo. Puede que algún archivo siga abierto, por ejemplo el visor en el "
                "navegador o el audio en un reproductor. Ciérralo y vuelve a intentarlo.\n\n"
                + "\n".join(f"{c.name}: {e}" for c, e in fallas)))

    def _confirmar(self, pregunta, titulo, lineas, accion, peligro=False, aviso="", otro="Cancelar", icono_cab=None):
        """Cuadro propio para confirmar, con el aspecto de la ventana. Devuelve
        True solo si se pulsa el boton de la accion: Enter y Esc cancelan (el
        boton "otro"). icono_cab va junto a la pregunta."""
        v = tk.Toplevel(self.root)
        self._dialogo = v
        v.title(TITULO)
        v.configure(bg=P.SUP)
        v.resizable(False, False)
        v.transient(self.root)
        P.barra_de_titulo(v, P.TEMA == "oscuro")
        respuesta = {"si": False}

        def cerrar(si=False):
            respuesta["si"] = si
            v.grab_release()
            v.destroy()

        caja = tk.Frame(v, bg=P.SUP)
        caja.pack(fill="both", expand=True, padx=S(26), pady=(S(22), S(18)))
        cab = tk.Frame(caja, bg=P.SUP)
        cab.pack(fill="x")
        if peligro or icono_cab is not None:
            tk.Label(cab, image=icono("papelera", 22, P.ROJO_T) if peligro else icono_cab, bg=P.SUP, bd=0).pack(
                side="left", padx=(0, S(10)))
        tk.Label(cab, text=pregunta, font=P.fuente(17, True), fg=P.TINTA, bg=P.SUP).pack(side="left")
        ancho = S(440)
        tk.Label(caja, text=titulo, font=P.fuente(15, True), fg=P.TINTA2, bg=P.SUP, wraplength=ancho,
                 justify="left", anchor="w").pack(anchor="w", pady=(S(12), S(10)))
        if aviso:
            tk.Label(caja, text=aviso, font=P.fuente(14), fg=P.ROJO_T, bg=P.SUP, wraplength=ancho,
                     justify="left", anchor="w").pack(anchor="w", pady=(0, S(6)))
        for linea in lineas:
            fila = tk.Frame(caja, bg=P.SUP)
            fila.pack(fill="x", pady=S(3))
            tk.Label(fila, text="•", font=P.fuente(14), fg=P.GRIS, bg=P.SUP).pack(side="left", anchor="n",
                                                                                padx=(0, S(8)))
            tk.Label(fila, text=linea, font=P.fuente(14), fg=P.TINTA2, bg=P.SUP, wraplength=ancho - S(20),
                     justify="left", anchor="w").pack(side="left", fill="x")
        abajo = tk.Frame(v, bg=P.PANEL)
        abajo.pack(fill="x", side="bottom")
        P.linea(abajo).pack(fill="x")
        botones = tk.Frame(abajo, bg=P.PANEL)
        botones.pack(fill="x", padx=S(20), pady=S(14))
        P.Boton(botones, accion, lambda: cerrar(True), estilo="secundario", alto=38, tam=15,
                tinta=P.ROJO_T if peligro else None).pack(side="right")
        cancelar = P.Boton(botones, otro, cerrar, estilo="secundario", alto=38, tam=15)
        cancelar.pack(side="right", padx=(0, S(10)))
        v.bind("<Escape>", lambda e: cerrar())
        v.bind("<Return>", lambda e: cerrar())
        v.protocol("WM_DELETE_WINDOW", cerrar)
        v.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - v.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - v.winfo_reqheight()) // 3
        v.geometry(f"+{max(0, x)}+{max(0, y)}")
        v.grab_set()
        v.focus_set()
        self.root.wait_window(v)
        self._dialogo = None
        return respuesta["si"]

    def editar_etiquetas(self, d):
        """Cuadro para ponerle o quitarle etiquetas a una lectura. Cada clic se
        guarda de una vez. Escribir filtra las que ya hay; Enter marca la que
        coincide o crea una nueva."""
        v = tk.Toplevel(self.root)
        self._dialogo = v
        v.title("Etiquetas")
        v.configure(bg=P.SUP)
        v.resizable(False, False)
        v.transient(self.root)
        P.barra_de_titulo(v, P.TEMA == "oscuro")
        ancho = S(440)
        MAX_FILAS = 9
        filtro = {"texto": ""}

        caja = tk.Frame(v, bg=P.SUP)
        caja.pack(fill="both", expand=True, padx=S(26), pady=(S(22), S(16)))
        tk.Label(caja, text="Etiquetas", font=P.fuente(17, True), fg=P.TINTA, bg=P.SUP).pack(anchor="w")
        tk.Label(caja, text=d.get("titulo") or d.get("documento") or "", font=P.fuente(14), fg=P.GRIS,
                 bg=P.SUP, wraplength=ancho, justify="left", anchor="w").pack(anchor="w", pady=(S(4), S(14)))

        def guardar(etiquetas):
            try:
                guardar_etiquetas(d, etiquetas)
            except OSError as e:
                messagebox.showwarning(TITULO, f"No pude guardar las etiquetas: {e}", parent=v)

        def alternar(e):
            actuales = list(d.get("etiquetas") or [])
            if tiene_etiqueta(d, e):
                actuales = [x for x in actuales if not misma_etiqueta(x, e)]
            else:
                actuales.append(e)
            guardar(actuales)
            pintar()

        def agregar(_=None):
            nueva = limpiar_etiqueta(campo.texto())
            if nueva:
                # Si ya existe (aunque se escriba distinto), se usa la que hay.
                nombre = next((x for x in todas_las_etiquetas(self.lecturas) if misma_etiqueta(x, nueva)), nueva)
                if not tiene_etiqueta(d, nombre):
                    guardar(list(d.get("etiquetas") or []) + [nombre])
                campo.var.set("")
                pintar()
            return "break"

        campo = Buscador(caja, lambda t: (filtro.update(texto=t), pintar()),
                         ayuda="Busca una o escribe una nueva y pulsa Enter", icono_n="etiqueta")
        campo.configure(width=ancho)
        campo.pack(fill="x")
        campo.entrada.bind("<Return>", agregar)
        v.campo = campo                 # para las pruebas
        lista = tk.Frame(caja, bg=P.SUP)
        lista.pack(fill="x", pady=(S(12), 0))

        def fila_casilla(texto, marcada, cuantas, comando):
            fila = tk.Frame(lista, bg=P.SUP, cursor="hand2")
            fila.pack(fill="x", pady=S(1))
            partes = [tk.Label(fila, image=P.icono("casilla_1" if marcada else "casilla_0", 18), bg=P.SUP, bd=0),
                      tk.Label(fila, text=texto, font=P.fuente(14, marcada), fg=P.TINTA, bg=P.SUP, anchor="w")]
            partes[0].pack(side="left", padx=(S(2), S(10)), pady=S(5))
            partes[1].pack(side="left")
            if cuantas:
                partes.append(tk.Label(fila, text=cuantas, font=P.fuente(13), fg=P.GRIS, bg=P.SUP))
                partes[2].pack(side="right")
            for w in [fila] + partes:
                w.bind("<Button-1>", lambda e: comando())

        def pintar():
            for w in lista.winfo_children():
                w.destroy()
            buscado = _plano(filtro["texto"]).strip()
            todas = todas_las_etiquetas(self.lecturas)
            cuentas = {_plano(e).strip(): sum(tiene_etiqueta(o, e) for o in self.lecturas) for e in todas}
            opciones = [e for e in todas if buscado in _plano(e)]
            nueva = limpiar_etiqueta(filtro["texto"])
            if nueva and not any(misma_etiqueta(e, nueva) for e in todas):
                fila = tk.Frame(lista, bg=P.SUP, cursor="hand2")
                fila.pack(fill="x", pady=(0, S(4)))
                partes = [tk.Label(fila, image=P.icono("mas", 16, P.ACENTO_T), bg=P.SUP, bd=0),
                          tk.Label(fila, text=f"Crear «{nueva}»", font=P.fuente(14, True), fg=P.ACENTO_T,
                                   bg=P.SUP)]
                partes[0].pack(side="left", padx=(S(3), S(11)), pady=S(5))
                partes[1].pack(side="left")
                for w in [fila] + partes:
                    w.bind("<Button-1>", agregar)
            if not todas and not nueva:
                tk.Label(lista, text="Todavía no tienes etiquetas. Pueden ser el proyecto (Beca, Tesis), el "
                                     "curso, el tema o algo como «Por escuchar».", font=P.fuente(13), fg=P.GRIS,
                         bg=P.SUP, wraplength=ancho, justify="left", anchor="w").pack(anchor="w")
            for e in opciones[:MAX_FILAS]:
                n = cuentas.get(_plano(e).strip(), 0)
                fila_casilla(e, tiene_etiqueta(d, e), f"{n} lectura" + ("" if n == 1 else "s"),
                             lambda e=e: alternar(e))
            if len(opciones) > MAX_FILAS:
                tk.Label(lista, text=f"Y {len(opciones) - MAX_FILAS} más: escribe para encontrarlas.",
                         font=P.fuente(13), fg=P.GRIS, bg=P.SUP).pack(anchor="w", pady=(S(4), 0))

        def cerrar(_=None):
            v.grab_release()
            v.destroy()

        abajo = tk.Frame(v, bg=P.PANEL)
        abajo.pack(fill="x", side="bottom")
        P.linea(abajo).pack(fill="x")
        botones = tk.Frame(abajo, bg=P.PANEL)
        botones.pack(fill="x", padx=S(20), pady=S(14))
        P.Boton(botones, "Listo", cerrar, estilo="primario", alto=38, tam=15).pack(side="right")
        tk.Label(botones, text="Se guarda al momento.", font=P.fuente(13), fg=P.GRIS, bg=P.PANEL).pack(side="left")
        v.bind("<Escape>", cerrar)
        v.protocol("WM_DELETE_WINDOW", cerrar)
        pintar()
        v.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - v.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - v.winfo_reqheight()) // 4
        v.geometry(f"+{max(0, x)}+{max(0, y)}")
        v.grab_set()
        campo.entrada.focus_set()
        self.root.wait_window(v)
        self._dialogo = None
        self.refrescar_lecturas(releer=False)

    def cambiar_nombre(self, d):
        """Cuadro para ponerle otro nombre a una lectura. Enter guarda, Esc
        cancela. Ofrece el nombre del archivo y, si ya se renombro, el que se
        saco del documento."""
        v = tk.Toplevel(self.root)
        self._dialogo = v
        v.title("Cambiar el nombre")
        v.configure(bg=P.SUP)
        v.resizable(False, False)
        v.transient(self.root)
        P.barra_de_titulo(v, P.TEMA == "oscuro")
        ancho = S(480)
        actual = d.get("titulo") or d.get("documento") or ""

        caja = tk.Frame(v, bg=P.SUP)
        caja.pack(fill="both", expand=True, padx=S(26), pady=(S(22), S(16)))
        tk.Label(caja, text="Cambiar el nombre", font=P.fuente(17, True), fg=P.TINTA, bg=P.SUP).pack(anchor="w")
        tk.Label(caja, text="Así se verá en Mis lecturas, en el visor y en el iPhone.", font=P.fuente(14),
                 fg=P.GRIS, bg=P.SUP, wraplength=ancho, justify="left", anchor="w").pack(anchor="w",
                                                                                      pady=(S(4), S(14)))
        campo = Buscador(caja, lambda t: None, ayuda="Escribe el nombre", valor=actual, icono_n="lapiz")
        campo.configure(width=ancho)
        campo.pack(fill="x")
        campo.entrada.configure(validate="key",
                                validatecommand=(v.register(lambda t: len(t) <= A.LARGO_NOMBRE), "%P"))
        v.campo = campo                 # para las pruebas

        def sugerencia(rotulo, texto):
            fila = tk.Frame(caja, bg=P.SUP, cursor="hand2")
            fila.pack(fill="x", pady=(S(8), 0))
            partes = [tk.Label(fila, text=rotulo, font=P.fuente(13), fg=P.GRIS, bg=P.SUP),
                      tk.Label(fila, text=P.recortar(texto, P.fuente(13, True), ancho - S(140)),
                               font=P.fuente(13, True), fg=P.ACENTO_T, bg=P.SUP)]
            for w in partes:
                w.pack(side="left")
            for w in [fila] + partes:
                w.bind("<Button-1>", lambda e: (campo.var.set(texto), campo.enfocar()))

        archivo = re.sub(r"\.(pdf|docx?|pptx?|xlsx?|md)$", "", (d.get("documento") or "").replace("+", " "),
                         flags=re.I).strip()
        if archivo and archivo != actual:
            sugerencia("Usar el del archivo: ", archivo)
        if d.get("titulo_original") and d["titulo_original"] != actual:
            sugerencia("Volver al original: ", d["titulo_original"])
        hecho = {"si": False}

        def guardar(_=None):
            try:
                d["titulo"] = A.renombrar(d["carpeta"], campo.texto(), respaldo={
                    k: d[k] for k in ("titulo", "documento", "voz", "duracion", "tramo", "prueba", "fecha",
                                      "etiquetas") if k in d})
            except OSError as e:
                messagebox.showwarning(TITULO, f"No pude cambiar el nombre: {e}", parent=v)
                return "break"
            hecho["si"] = True
            cerrar()
            return "break"

        def cerrar(_=None):
            v.grab_release()
            v.destroy()

        abajo = tk.Frame(v, bg=P.PANEL)
        abajo.pack(fill="x", side="bottom")
        P.linea(abajo).pack(fill="x")
        botones = tk.Frame(abajo, bg=P.PANEL)
        botones.pack(fill="x", padx=S(20), pady=S(14))
        P.Boton(botones, "Guardar", guardar, estilo="primario", alto=38, tam=15).pack(side="right")
        P.Boton(botones, "Cancelar", cerrar, estilo="secundario", alto=38, tam=15).pack(side="right",
                                                                                         padx=(0, S(10)))
        campo.entrada.bind("<Return>", guardar)
        campo.entrada.bind("<Escape>", cerrar)
        v.bind("<Escape>", cerrar)
        v.protocol("WM_DELETE_WINDOW", cerrar)
        v.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - v.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - v.winfo_reqheight()) // 3
        v.geometry(f"+{max(0, x)}+{max(0, y)}")
        v.grab_set()
        campo.enfocar()
        self.root.wait_window(v)
        self._dialogo = None
        if hecho["si"]:
            self.refrescar_lecturas()

    def _ver_todas(self):
        self.filtro = "todas"
        self.etiqueta = None
        self.lec_filtro.poner("todas")
        self.busqueda = ""
        self.buscador.var.set("")
        self.refrescar_lecturas(releer=False)

    def _fila_lectura(self, caja, d, ancho):
        fila = tk.Frame(caja, bg=P.SUP)
        fila.pack(fill="x", padx=S(16), pady=S(12))
        ficha = tk.Canvas(fila, width=S(40), height=S(40), bg=P.SUP, highlightthickness=0, bd=0)
        ficha.create_image(0, 0, anchor="nw", image=P.redondo(S(40), S(40), S(8), P.SELEC))
        ficha.create_image(S(20), S(20), image=icono("onda", 20, P.ACENTO_T))
        ficha.pack(side="left")
        carpeta = P.Boton(fila, "", lambda: mostrar_en_carpeta(d.get("mp3") or d["visor"]), estilo="fantasma",
                          icono_n="carpeta", alto=34)
        BotonIcono(fila, "papelera", lambda: self.borrar_lectura(d), color_encima=P.ROJO_T).pack(side="right")
        carpeta.pack(side="right", padx=(0, S(2)))
        BotonIcono(fila, "etiqueta", lambda: self.editar_etiquetas(d), color_encima=P.ACENTO_T).pack(
            side="right", padx=(0, S(2)))
        BotonIcono(fila, "celular", lambda: self.llevar_al_celular(d), color_encima=P.ACENTO_T,
                   ayuda="Llevar al iPhone").pack(side="right", padx=(0, S(2)))
        P.Boton(fila, "Escuchar", lambda: self.abrir_lectura(d["visor"]), estilo="secundario", icono_n="play",
                alto=34).pack(side="right", padx=(0, S(6)))
        col = tk.Frame(fila, bg=P.SUP)
        col.pack(side="left", fill="x", expand=True, padx=(S(14), S(12)))
        arriba = tk.Frame(col, bg=P.SUP)
        arriba.pack(anchor="w")
        f = P.fuente(15, True)
        reserva = (S(70) if d.get("prueba") else 0) + S(30)
        nombre = tk.Label(arriba, text=P.recortar(d.get("titulo") or d.get("documento", ""), f, ancho - reserva),
                          font=f, fg=P.TINTA, bg=P.SUP)
        nombre.pack(side="left")
        nombre.bind("<Double-Button-1>", lambda e: self.cambiar_nombre(d))
        if d.get("prueba"):
            tk.Label(arriba, text="Prueba", font=P.fuente(12), fg=P.TINTA2, bg=P.ENCIMA, padx=S(6)).pack(
                side="left", padx=(S(8), 0))
        # El lapiz sale al pasar el raton por la fila (despues de "Prueba", para no correr nada).
        lapiz = BotonIcono(arriba, "lapiz", lambda: self.cambiar_nombre(d), lado=26, color_encima=P.ACENTO_T,
                           ayuda="Cambiar el nombre")
        fila.lapiz = lapiz              # para las pruebas

        def mostrar_lapiz(si):
            if si:
                lapiz.pack(side="left", padx=(S(4), 0))
                return
            x, y = fila.winfo_pointerxy()
            dentro = (fila.winfo_rootx() <= x < fila.winfo_rootx() + fila.winfo_width()
                      and fila.winfo_rooty() <= y < fila.winfo_rooty() + fila.winfo_height())
            if not dentro:
                lapiz.pack_forget()
        fila.bind("<Enter>", lambda e: mostrar_lapiz(True), add="+")
        fila.bind("<Leave>", lambda e: mostrar_lapiz(False), add="+")
        av = d.get("avance") or {}
        va = "terminada" if av.get("terminada") else (
            f"vas en {reloj(av['t'])}" if (av.get("t") or 0) > 5 else "")
        notas = f"{d['notas']} nota" + ("" if d["notas"] == 1 else "s") if d.get("notas") else ""
        partes = [duracion_corta(d.get("duracion", 0)), va, notas, NOMBRE_VOZ.get(d.get("voz"), d.get("voz", "")),
                  cuando(d.get("fecha")), (d.get("documento") or "").replace("+", " ")]
        meta = " · ".join(p for p in partes if p)
        tk.Label(col, text=P.recortar(meta, P.fuente(13), ancho), font=P.fuente(13), fg=P.GRIS, bg=P.SUP,
                 anchor="w").pack(anchor="w")
        if d.get("etiquetas"):
            chips(col, [(e, lambda e=e: self._poner_etiqueta(e),
                         bool(self.etiqueta) and misma_etiqueta(e, self.etiqueta)) for e in d["etiquetas"]],
                  ancho, tam=12, alto=22).pack(anchor="w", pady=(S(6), 0))

    def _pie_lecturas(self):
        n = len(self.lecturas)
        peso = sum(d.get("peso", 0) for d in self.lecturas)
        cuenta = "Ninguna lectura todavía" if not n else (
            f"{n} lectura" + ("" if n == 1 else "s") + f" · {megas(peso)}")
        visibles = len(self._visibles())
        if n and visibles != n:
            cuenta = f"{visibles} de {n} lecturas"
        detalle = f"{cuenta} · se guardan en {ruta_bonita(A.SALIDAS)}"
        if self._paquete is not None:
            detalle = P.recortar(f"Preparando para el iPhone: {self._paquete.get('titulo') or 'la lectura'}...",
                                 P.fuente(14), S(560))
        self._poner_pie(detalle=detalle, botones=[("Abrir la carpeta", self._abrir_salidas, "secundario", "carpeta")])

    def _abrir_salidas(self):
        A.SALIDAS.mkdir(parents=True, exist_ok=True)
        self._abrir(A.SALIDAS)

    # ------------------------------------------------------------------
    #  Pestana Ajustes
    # ------------------------------------------------------------------
    def _hacer_ajustes(self, pg):
        self.aj_lienzo = tk.Canvas(pg, bg=P.FONDO, highlightthickness=0, bd=0, yscrollincrement=S(30))
        barra = P.Barra(pg, self.aj_lienzo.yview)
        barra.pack(side="right", fill="y", padx=(0, S(8)), pady=S(16))
        self.aj_lienzo.pack(side="left", fill="both", expand=True)
        self.aj_lienzo.configure(yscrollcommand=barra.set)
        cont = tk.Frame(self.aj_lienzo, bg=P.FONDO)
        ventana = self.aj_lienzo.create_window(0, 0, anchor="nw", window=cont)
        textos = []

        def titulo(texto, primero=False):
            tk.Label(cont, text=texto, font=P.fuente(17, True), fg=P.TINTA, bg=P.FONDO).pack(
                anchor="w", pady=(0 if primero else S(26), S(10)))

        def seccion(caja, arriba=14, abajo=14):
            sec = tk.Frame(caja, bg=P.SUP)
            sec.pack(fill="x", padx=S(20), pady=(S(arriba), S(abajo)))
            return sec

        def texto(padre, t, tam=13, color=None, fuerte=False):
            l = tk.Label(padre, text=t, font=P.fuente(tam, fuerte), fg=color or P.GRIS, bg=padre.cget("bg"),
                         anchor="w", justify="left")
            textos.append(l)
            return l

        # ---------------- Apariencia ----------------
        titulo("Apariencia", primero=True)
        fuera, caja = tarjeta(cont)
        fuera.pack(fill="x")
        sec = seccion(caja, 16, 16)
        tk.Label(sec, text="Tema", font=P.fuente(14), fg=P.TINTA2, bg=P.SUP).pack(anchor="w")
        P.Segmentado(sec, TEMAS, self.cambiar_tema, self.cfg.get("tema", "sistema")).pack(
            anchor="w", pady=(S(8), 0))
        texto(sec, "Predeterminado sigue el tema que tenga puesto Windows.").pack(anchor="w", pady=(S(10), 0))

        # ---------------- Icono ----------------
        titulo("Icono para la barra de tareas")
        fuera, caja = tarjeta(cont)
        fuera.pack(fill="x")
        sec = seccion(caja, 16, 16)
        texto(sec, "Pone el icono de Audiolector en el escritorio y en el menú Inicio. Para tenerlo en la "
                   "barra de tareas: ábrelo desde ese icono, haz clic derecho sobre él en la barra y elige "
                   "«Anclar a la barra de tareas».", tam=14, color=P.TINTA2).pack(anchor="w")
        fila = tk.Frame(sec, bg=P.SUP)
        fila.pack(fill="x", pady=(S(12), 0))
        P.Boton(fila, "Crear el icono", self.crear_acceso, estilo="secundario").pack(side="left")
        self.l_acceso = tk.Label(fila, font=P.fuente(13), fg=P.GRIS, bg=P.SUP, anchor="w")
        self.l_acceso.pack(side="left", padx=(S(12), 0))

        # ---------------- Celular ----------------
        titulo("En el iPhone")
        fuera, caja = tarjeta(cont)
        fuera.pack(fill="x")
        sec = seccion(caja, 16, 14)
        texto(sec, "Cada lectura puede ir al iPhone en un solo archivo, con el audio, las páginas y el texto. "
                   f"Se guarda en una carpeta de tu {self._nube()} y en el iPhone lo abre la app Audiolector, que lo "
                   "guarda en el teléfono y lo lee sin internet, con la frase que suena resaltada. Se prepara "
                   "con el botón del celular de cada lectura, en Mis lecturas.", tam=14, color=P.TINTA2).pack(
            anchor="w")
        self.b_celular = P.Boton(sec, "Elegir carpeta...", self.elegir_carpeta_celular, estilo="secundario",
                                 icono_n="carpeta")
        self.b_celular.pack(anchor="w", pady=(S(12), 0))
        self.l_celular = texto(sec, "")
        self.l_celular.pack(anchor="w", pady=(S(6), 0))
        P.linea(caja, P.LINEA2).pack(fill="x")
        sec = seccion(caja)
        tk.Label(sec, text="Instalar la app en el iPhone", font=P.fuente(14, True), fg=P.TINTA, bg=P.SUP).pack(
            anchor="w")
        if DIRECCION_CELULAR:
            texto(sec, f"1. En el iPhone, abre Safari y entra a {DIRECCION_CELULAR}\n"
                       "2. Toca Compartir y luego «Agregar a pantalla de inicio».\n"
                       "3. Abre Audiolector desde ese icono, toca «Agregar lectura» y elige el paquete en "
                       f"Archivos › {self._nube()}.", tam=14, color=P.TINTA2).pack(anchor="w", pady=(S(6), S(12)))
            self.b_direccion = P.Boton(sec, "Copiar la dirección", self.copiar_direccion, icono_n="copiar")
            self.b_direccion.pack(anchor="w")
        else:
            texto(sec, "La app todavía no está publicada en internet. Cuando lo esté, aquí saldrán su dirección "
                       "y los pasos para instalarla.").pack(anchor="w", pady=(S(6), 0))
        self._pintar_celular()

        # ---------------- Autor ----------------
        titulo("Autor y cómo citar")
        fuera, caja = tarjeta(cont)
        fuera.pack(fill="x")
        sec = seccion(caja, 16, 14)
        tk.Label(sec, text=AUTOR, font=P.fuente(16, True), fg=P.TINTA, bg=P.SUP).pack(anchor="w")
        texto(sec, AUTOR_FILIACION).pack(anchor="w", pady=(S(4), 0))
        P.linea(caja, P.LINEA2).pack(fill="x")
        sec = seccion(caja)
        texto(sec, "Si usas esta aplicación en un trabajo, puedes citarla así:").pack(anchor="w")
        texto(sec, CITA_APA, tam=14, color=P.TINTA).pack(anchor="w", pady=(S(8), S(12)))
        self.b_cita = P.Boton(sec, "Copiar cita", self.copiar_cita, icono_n="copiar")
        self.b_cita.pack(anchor="w")
        P.linea(caja, P.LINEA2).pack(fill="x")
        sec = seccion(caja)
        texto(sec, CREDITO).pack(anchor="w")

        def acomodar(_=None):
            w = self.aj_lienzo.winfo_width()
            if w < 80:
                return
            ancho = min(S(720), w - 2 * S(24))
            self.aj_lienzo.coords(ventana, max(S(24), (w - ancho) // 2), S(22))
            self.aj_lienzo.itemconfigure(ventana, width=ancho)
            for t in textos:
                t.configure(wraplength=ancho - S(40) - 2 * P.LINEA_PX)

        def region(_=None):
            self.aj_lienzo.configure(scrollregion=(0, 0, 1, cont.winfo_reqheight() + S(48)))

        self.aj_lienzo.bind("<Configure>", acomodar)
        cont.bind("<Configure>", region)

    def _pie_ajustes(self):
        self._poner_pie(detalle=f"Audiolector {VERSION} · todo se procesa en este computador.",
                        botones=[("Ver registro", self.ver_registro, "fantasma")])

    def cambiar_tema(self, clave):
        self._poner("tema", clave)
        self.reconstruir()

    def copiar_cita(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(CITA_APA)
        self.b_cita.poner(texto="Cita copiada")
        self.root.after(2000, lambda: self.b_cita.winfo_exists() and self.b_cita.poner(texto="Copiar cita"))

    def copiar_direccion(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(DIRECCION_CELULAR)
        self.b_direccion.poner(texto="Dirección copiada")
        self.root.after(2000, lambda: self.b_direccion.winfo_exists() and
                        self.b_direccion.poner(texto="Copiar la dirección"))

    # ------------------------------------------------------------------
    #  Llevar una lectura al iPhone
    # ------------------------------------------------------------------
    def _nube(self):
        """En que nube estan los paquetes del iPhone, para los textos. Sin
        carpeta elegida todavia, Google Drive, que es donde van desde el 2026-11-08."""
        carpeta = self.cfg.get("carpeta_celular")
        return (nube_de(carpeta) if carpeta else None) or "Google Drive"

    def _pintar_celular(self):
        try:
            carpeta = self.cfg.get("carpeta_celular")
            if carpeta:
                self.l_celular.configure(text="Se guardan en " + ruta_corta(carpeta) + ".")
                self.b_celular.poner(texto="Cambiar carpeta...")
            else:
                self.l_celular.configure(text="Todavía no hay carpeta: se pide la primera vez que lleves una "
                                              "lectura al iPhone.")
        except (AttributeError, tk.TclError):
            pass            # Ajustes todavia no esta armada

    def elegir_carpeta_celular(self):
        """Pide la carpeta de Google Drive (u OneDrive) para los paquetes y la
        recuerda. Avisa si no esta en ninguna de las dos, porque el iPhone no la veria."""
        mi_unidad = next((str(Path(f"{u}:\\") / r) for u in "GHIJKLMNOPQRSTUVWXYZ" for r in ("Mi unidad", "My Drive")
                          if (Path(f"{u}:\\") / r).is_dir()), None)
        inicial = self.cfg.get("carpeta_celular") or mi_unidad or os.environ.get("OneDrive") or str(Path.home())
        ruta = filedialog.askdirectory(parent=self.root, initialdir=inicial if Path(inicial).is_dir() else None,
                                       title="Elige (o crea) una carpeta de Google Drive para las lecturas del iPhone")
        if not ruta:
            return None
        ruta = Path(ruta)
        if not nube_de(ruta) and not messagebox.askyesno(TITULO, parent=self.root, message=(
                "Esa carpeta no está en Google Drive ni en OneDrive, así que el iPhone no la va a ver.\n\n"
                "¿Usarla de todos modos?")):
            return None
        self.cfg["carpeta_celular"] = str(ruta)
        guardar_cfg(self.cfg)
        self._pintar_celular()
        return ruta

    def llevar_al_celular(self, d):
        """Guarda el paquete de una lectura (un .zip con el audio, las paginas
        y el texto) en la carpeta de la nube elegida, para abrirlo en el
        iPhone con la app de la carpeta celular/. Se arma en otro hilo: con
        un audio largo tarda unos segundos y la ventana no se congela."""
        if self._paquete is not None:
            messagebox.showinfo(TITULO, "Espera a que termine la lectura que estoy preparando para el iPhone.",
                                parent=self.root)
            return
        carpeta = self.cfg.get("carpeta_celular")
        if not (carpeta and Path(carpeta).is_dir()):
            carpeta = self.elegir_carpeta_celular()
            if not carpeta:
                return
        origen, destino = Path(d["carpeta"]), Path(carpeta)
        self._paquete = d
        anotar("paquete para el iPhone: empieza")
        self._refrescar_pie()

        def sin_nombres(texto):
            # El registro no guarda el nombre del documento (ver anotar).
            for ruta in (origen, destino):
                texto = texto.replace(str(ruta), "<carpeta>")
            return texto.replace(origen.name, "<lectura>")

        def trabajo():
            try:
                self.cola.put({"t": "paquete", "ok": True, "ruta": str(A.armar_paquete(origen, destino))})
            except A.Problema as e:
                self.cola.put({"t": "paquete", "ok": False, "v": str(e), "registro": sin_nombres(str(e))})
            except Exception as e:
                self.cola.put({"t": "paquete", "ok": False, "v": f"Algo falló por dentro ({type(e).__name__}).",
                               "registro": sin_nombres(traceback.format_exc())})

        threading.Thread(target=trabajo, daemon=True).start()

    def intercambiar_notas(self):
        """Junta las notas que el iPhone dejo en la carpeta de los paquetes y deja
        alli las del PC de cada lectura que ya tiene su paquete. En otro hilo:
        Google Drive u OneDrive pueden tardar en bajar un archivo que solo estaba en la nube."""
        carpeta = self.cfg.get("carpeta_celular")
        if self._notas_cel or not (carpeta and Path(carpeta).is_dir()):
            return
        self._notas_cel = True

        def trabajo():
            try:
                juntadas, escritas = intercambiar_notas(Path(carpeta))
                self.cola.put({"t": "notas_cel", "juntadas": juntadas, "escritas": escritas})
            except Exception:
                self.cola.put({"t": "notas_cel", "juntadas": 0, "escritas": 0,
                               "registro": traceback.format_exc().replace(str(carpeta), "<carpeta>")})

        threading.Thread(target=trabajo, daemon=True).start()

    def _al_notas_cel(self, evento):
        self._notas_cel = False
        if evento.get("registro"):
            anotar("notas del iPhone: falló\n" + evento["registro"])
            return
        if evento["juntadas"] or evento["escritas"]:
            anotar(f"notas del iPhone: {evento['juntadas']} juntadas; {evento['escritas']} archivos del PC al día")
        if evento["juntadas"] and self.pestana == "lecturas":
            arriba = self.lec_lienzo.yview()[0]
            self.refrescar_lecturas()
            self.root.after_idle(lambda: self.lec_lienzo.yview_moveto(arriba))
            self._firma_lecturas = self._firma()

    def _refrescar_pie(self):
        if self.pestana == "lecturas":
            self._pie_lecturas()
        elif self.pestana == "leer":
            self._pie_leer()

    def _al_paquete(self, evento):
        d, self._paquete = self._paquete or {}, None
        self._refrescar_pie()
        titulo = d.get("titulo") or d.get("documento") or ""
        if not evento.get("ok"):
            anotar("paquete para el iPhone: falló\n" + evento.get("registro", ""))
            self.registro.append("Paquete para el iPhone:\n" + evento.get("registro", ""))
            # Fuera de _atender: un cuadro abierto ahi frenaria los avisos de una lectura en curso.
            self.root.after(30, lambda: messagebox.showwarning(TITULO, parent=self.root, message=(
                "No pude preparar la lectura para el iPhone.\n\n" + evento.get("v", ""))))
            return
        ruta = Path(evento["ruta"])
        peso = megas(ruta.stat().st_size) if ruta.is_file() else ""
        anotar(f"paquete para el iPhone: listo, {peso}")
        nube = nube_de(ruta.parent) or self._nube()
        lineas = [f"Quedó en {ruta_corta(ruta.parent)}, en un solo archivo de {peso}.",
                  f"{nube} lo sube solo. Cuando termine, en el iPhone abre Audiolector, toca «Agregar lectura» "
                  f"y búscalo en Archivos › {nube}."]
        if not DIRECCION_CELULAR:
            lineas.append("La app del iPhone todavía no está publicada: mira Ajustes › En el iPhone.")

        def avisar():
            if self._confirmar("Listo para el iPhone", titulo, lineas, "Mostrar en la carpeta", otro="Listo",
                               icono_cab=icono("celular", 22, P.ACENTO_T)):
                mostrar_en_carpeta(ruta)

        self.root.after(30, avisar)

    def crear_acceso(self):
        """Corre crear_acceso.ps1 en otro hilo: tarda unos segundos y la
        ventana no se debe congelar."""
        self.l_acceso.configure(text="Creando...", fg=P.GRIS)

        def trabajo():
            try:
                r = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ACCESO),
                     "-Callado"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    creationflags=SIN_CONSOLA, timeout=120)
                ok, salida = r.returncode == 0, (r.stdout + r.stderr).strip()
            except (OSError, subprocess.SubprocessError) as e:
                ok, salida = False, str(e)
            self.cola.put({"t": "acceso", "ok": ok, "salida": salida})

        threading.Thread(target=trabajo, daemon=True).start()

    def _al_acceso(self, evento):
        anotar("crear el icono: " + ("listo" if evento["ok"] else "falló") + "\n" + evento["salida"])
        self.registro.append("Crear el icono:\n" + evento["salida"])
        try:
            if evento["ok"]:
                self.l_acceso.configure(text="Listo: ya está en el escritorio y en el menú Inicio.", fg=P.VERDE)
            else:
                self.l_acceso.configure(text="No se pudo. Mira «Ver registro».", fg=P.ROJO_T)
        except tk.TclError:
            pass        # se cambio el tema mientras tanto

    # ------------------------------------------------------------------
    #  Cerrar y errores
    # ------------------------------------------------------------------
    def cerrar(self):
        self._callar()
        if self.estado == "trabajando":
            if not messagebox.askyesno("¿Cerrar?", parent=self.root, message=(
                    "Todavía estoy trabajando. Si cierras ahora, se pierde lo que va.\n\n"
                    "¿Cerrar de todos modos?")):
                return
            anotar("cerrada a medio trabajo")
            matar(self.proceso)
            self.root.destroy()
            os._exit(0)
        self.root.destroy()

    def _error_tk(self, exc, val, tb):
        detalle = "".join(traceback.format_exception(exc, val, tb))
        anotar("error de la ventana:\n" + detalle)
        self.registro.append("Error interno de la ventana:\n" + detalle)


# ----------------------------------------------------------------------
#  Arranque
# ----------------------------------------------------------------------
def preparar_proceso():
    """Lo que hay que arreglar antes de abrir la ventana cuando no hay consola."""
    # pythonw no tiene salida, y hay bibliotecas que escriben en ella sin mirar.
    for nombre in ("stdout", "stderr"):
        if getattr(sys, nombre) is None:
            setattr(sys, nombre, open(os.devnull, "w", encoding="utf-8"))


def crear(entrada=None, abrir_al_terminar=True, tema=None):
    """Arma la ventana y la devuelve sin ponerla a correr (lo usan las pruebas)."""
    P.activar_nitidez()
    P.cargar_fuentes_propias(A.MINERU / "fuentes")
    P.usar_tema(tema or tema_efectivo(cargar_cfg()))
    root = TkinterDnD.Tk() if HAY_DND else tk.Tk()
    root.withdraw()
    P.fijar_escala(root)
    P.preparar_fuentes(root)
    root.title(TITULO)
    root._iconos = [icono_de_la_app(S(32)), icono_de_la_app(S(16))]
    root.iconphoto(True, *root._iconos)
    ancho = min(S(960), root.winfo_screenwidth() - S(40))
    alto = min(S(690), root.winfo_screenheight() - S(90))
    x = max(0, (root.winfo_screenwidth() - ancho) // 2)
    y = max(0, (root.winfo_screenheight() - alto) // 2 - S(20))
    root.geometry(f"{ancho}x{alto}+{x}+{y}")
    root.minsize(min(S(860), ancho), min(S(600), alto))
    app = App(root, entrada, abrir_al_terminar)
    P.barra_de_titulo(root, P.TEMA == "oscuro")
    root.deiconify()
    P.barra_de_titulo(root, P.TEMA == "oscuro")
    return root, app


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--icono"]:
        # Lo usa crear_acceso.ps1 cuando falta el .ico.
        guardar_icono(argv[1] if len(argv) > 1 else AQUI / "audiolector.ico")
        return
    if argv[:1] == ["--iconos-celular"]:
        guardar_iconos_del_celular(AQUI / "celular" / "iconos")
        return
    preparar_proceso()
    from ui_web.instancia_unica import (
        CandadoInstanciaUnica,
        enfocar_ventana_existente,
        limpiar_ventana_activa,
        registrar_ventana_activa,
    )
    candado = CandadoInstanciaUnica()
    if not candado.adquirir():
        enfocar_ventana_existente()
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ID_APP)
    except (AttributeError, OSError):
        pass
    try:
        posicionales = [a for a in argv if a and not a.startswith("-")]
        root, _ = crear(posicionales[0] if posicionales else None)
        try:
            root.update_idletasks()
            registrar_ventana_activa(ctypes.windll.user32.GetParent(root.winfo_id()))
        except Exception:
            pass
        # Que salga al frente aunque se haya abierto desde un .bat.
        root.lift()
        root.focus_force()
        root.mainloop()
    except Exception:
        detalle = traceback.format_exc()
        anotar("no abrió:\n" + detalle)
        try:
            messagebox.showerror(TITULO, "Audiolector no pudo abrir.\n\n" + detalle[-900:])
        except Exception:
            pass
    finally:
        limpiar_ventana_activa()
        candado.liberar()


if __name__ == "__main__":
    main()
