# -*- coding: utf-8 -*-
"""Lógica pura (sin Tkinter, PIL ni pywebview) para la interfaz de Audiolector.

Centraliza la configuración, la lectura de la biblioteca en `salidas/`,
la firma rápida de cambios en disco, las etiquetas, el borrado seguro,
el intercambio de notas con el iPhone y el control del servidor local.
"""
import base64
import ctypes
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
AQUI = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent.parent
RECURSOS = Path(getattr(sys, "_MEIPASS", AQUI)) if FROZEN else AQUI
DATOS_USUARIO = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Audiolector"
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))
if str(RECURSOS) not in sys.path:
    sys.path.insert(0, str(RECURSOS))

import audiolector as A  # noqa: E402  (liviano: los motores pesados solo se cargan al leer)

try:
    import motor_onnx as MO  # noqa: E402
except ImportError:
    MO = None

ID_APP = "SamuelZapataJurado.Audiolector"
TITULO = "Audiolector"
_ENTORNO_ONNX = Path(r"C:\Herramientas\audiolector\.venv_onnx")
_ENTORNO_DEF = _ENTORNO_ONNX if (_ENTORNO_ONNX / "Scripts" / "python.exe").is_file() else Path(r"C:\Herramientas\audiolector\.venv")
ENTORNO = Path(os.environ.get("AUDIOLECTOR_ENTORNO") or _ENTORNO_DEF)
REGISTRO = Path(
    os.environ.get("AUDIOLECTOR_LOG")
    or (DATOS_USUARIO / "ventana.log" if FROZEN else r"C:\Herramientas\audiolector\ventana.log")
)
CONFIG = Path(os.environ.get("APPDATA") or Path.home()) / "Audiolector" / "config.json"
PYTHON = Path(os.environ.get("AUDIOLECTOR_PYTHON") or (sys.executable if FROZEN else ENTORNO / "Scripts" / "python.exe"))
SERVIDOR = AQUI / "servidor.py"
ACCESO = AQUI / "crear_acceso.ps1"
ICONO = (RECURSOS / "audiolector.ico") if (RECURSOS / "audiolector.ico").is_file() else (AQUI / "audiolector.ico")
SIN_CONSOLA = 0x08000000


def comando_leer(*args):
    """Orden de subproceso para ejecutar `audiolector.py` (en fuente o en `.exe`)."""
    if FROZEN:
        return [sys.executable, "--worker-leer", *[str(a) for a in args]]
    return [str(PYTHON), "-X", "utf8", str(AQUI / "audiolector.py"), *[str(a) for a in args]]


def comando_servidor(*args):
    """Orden de subproceso para ejecutar `servidor.py` (en fuente o en `.exe`)."""
    if FROZEN:
        return [sys.executable, "--worker-servidor", *[str(a) for a in args]]
    return [sys.executable, str(SERVIDOR), *[str(a) for a in args]]


def leer_licencias_terceros():
    """Lee el archivo local `THIRD_PARTY_LICENSES.md` (100 % sin conexión)."""
    for cand in (RECURSOS / "THIRD_PARTY_LICENSES.md", AQUI / "THIRD_PARTY_LICENSES.md"):
        if cand.is_file():
            try:
                return cand.read_text(encoding="utf-8")
            except OSError:
                pass
    return "Archivo de licencias de terceros no encontrado."

VOCES = {
    "es": [("ef_dora", "Dora (mujer)"), ("em_alex", "Alex (hombre)"), ("em_santa", "Santa (hombre)")],
    "en": [
        ("af_heart", "Heart (mujer)"),
        ("af_bella", "Bella (mujer)"),
        ("am_michael", "Michael (hombre)"),
        ("bf_emma", "Emma (mujer, británica)"),
    ],
}
NOMBRE_VOZ = {clave: texto.split(" (")[0] for lista in VOCES.values() for clave, texto in lista}
ACENTOS = [("latino", "Latinoamérica"), ("espana", "España")]
CUANTO = [("todo", "Todo el documento"), ("prueba", "Una prueba de 3 minutos")]
POR_DEFECTO = {
    "voz_es": "ef_dora",
    "voz_en": "af_heart",
    "acento": "latino",
    "cuanto": "todo",
    "ultima_carpeta": "",
    "tema": "sistema",
    "carpeta_celular": "",
    "motor_pdf": "auto",
    "idioma_ocr": "latin",
}
MOTORES_PDF = [
    ("auto", "Integrado (ONNX, rápido)"),
    ("mineru", "MinerU (GPU, máxima precisión)"),
]
IDIOMAS_OCR = list(MO.IDIOMAS_OCR) if MO is not None else [
    ("latin", "Latino (español, inglés, francés, portugués, italiano, alemán)"),
]
TEMAS = [("claro", "Claro"), ("oscuro", "Oscuro"), ("sistema", "Predeterminado")]
QUE_SE_SALTA = [
    ("comillas", "Citas", "(Pérez y Gómez, 2020) · [7]"),
    ("nota", "Notas al pie", "Y el número que las llama"),
    ("encabezado", "Encabezados y números de página", "El nombre de la revista, arriba y abajo"),
    ("tabla", "Tablas y figuras", "Se ven en el visor, no se leen"),
    ("persona", "Autores, filiaciones y palabras clave", "Lo que va entre el título y el resumen"),
    ("lista", "Referencias y agradecimientos", "Desde «Referencias» hasta el final"),
]
PASOS = [
    ("convertir", "Analizar el documento"),
    ("voz", "Generar el audio"),
    ("visor", "Armar el visor"),
]
MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()
MESES_LARGOS = (
    "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre"
).split()
FILTROS = [("todas", "Todas"), ("completas", "Completas"), ("pruebas", "Pruebas")]

VERSION = "1.0.1"
LICENCIA = "GNU AGPL-3.0"
AUTOR = "Samuel Zapata Jurado"
AUTOR_FILIACION = (
    "Docente investigador — Programa de Psicología (Grupo GIPSS)\n"
    "Corporación Universitaria Minuto de Dios – UNIMINUTO"
)
CITA_APA = (
    "Zapata-Jurado, S. (2026). Audiolector: aplicación de escritorio para escuchar "
    "documentos académicos en voz alta con IA 100 % local "
    f"(Versión {VERSION}) [Software de computación]. "
    "Corporación Universitaria Minuto de Dios – UNIMINUTO."
)
CREDITO = (
    "Software libre bajo licencia GNU AGPL-3.0. Usa modelos abiertos locales en ONNX Runtime: "
    "Kokoro-82M (Apache 2.0) para síntesis de voz, PP-DocLayoutV3 y RapidOCR (Apache 2.0) "
    "para análisis visual y OCR de documentos, y espeak-ng (GPL-3.0) para fonetización. "
    "Compatible opcionalmente con MinerU."
)
DIRECCION_CELULAR = "https://audiolector-samuel.netlify.app"
LARGO_ETIQUETA = 30
GOOGLE_RAICES = ("mi unidad", "my drive", "unidades compartidas", "shared drives")


# ----------------------------------------------------------------------
#  Proceso, registro y configuración
# ----------------------------------------------------------------------
def preparar_proceso():
    """En pythonw stdout/stderr son None: los redirige a devnull."""
    for nombre in ("stdout", "stderr"):
        if getattr(sys, nombre) is None:
            setattr(sys, nombre, open(os.devnull, "w", encoding="utf-8"))


def anotar(texto, registro=None):
    ruta = Path(registro) if registro is not None else REGISTRO
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        if ruta.is_file() and ruta.stat().st_size > 500_000:
            ruta.unlink()
        with ruta.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {texto}\n")
    except OSError:
        pass


def cargar_cfg(ruta=None):
    archivo = Path(ruta) if ruta is not None else CONFIG
    try:
        guardado = json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        guardado = {}
    return {k: guardado.get(k, v) for k, v in POR_DEFECTO.items()}


def guardar_cfg(cfg, ruta=None):
    archivo = Path(ruta) if ruta is not None else CONFIG
    try:
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


def tema_de_windows():
    """El tema que Windows tiene puesto para las aplicaciones ('claro' u 'oscuro')."""
    if sys.platform != "win32":
        return "claro"
    try:
        import winreg

        ruta = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, ruta) as k:
            return "claro" if winreg.QueryValueEx(k, "AppsUseLightTheme")[0] else "oscuro"
    except Exception:
        return "claro"


def tema_efectivo(cfg):
    t = (cfg or {}).get("tema", "sistema")
    return t if t in ("claro", "oscuro") else tema_de_windows()


# ----------------------------------------------------------------------
#  Formateo, rutas, páginas y texto
# ----------------------------------------------------------------------
def ruta_bonita(ruta):
    """"Aplicaciones Creadas › Audiolector › salidas", en vez de la ruta entera."""
    ruta = Path(ruta)
    base = AQUI.parent
    try:
        partes = (base.name,) + ruta.relative_to(base).parts
    except ValueError:
        partes = ruta.parts[-3:]
    return " › ".join(partes)


def ya_convertido(ruta, convertidos=None):
    ruta = Path(ruta)
    if ruta.is_dir():
        return True
    base_conv = Path(convertidos) if convertidos is not None else A.CONVERTIDOS
    return any(
        c.is_dir() and any(c.glob("*_content_list.json"))
        for c in (ruta.with_suffix(""), base_conv / (ruta.stem.strip() or "documento"))
    )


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


def cuando(iso, hoy=None):
    try:
        d = datetime.datetime.fromisoformat(iso).date()
    except (TypeError, ValueError):
        return ""
    hoy = hoy or datetime.date.today()
    if d == hoy:
        return "hoy"
    if d == hoy - datetime.timedelta(days=1):
        return "ayer"
    return f"{d.day} {MESES[d.month - 1]}" + ("" if d.year == hoy.year else f" {d.year}")


def grupo_de_fecha(iso, hoy=None):
    """El rótulo bajo el que va una lectura en Mis lecturas."""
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
    """Sin tildes, en minúscula y con +, _, -, . convertidos en espacios."""
    t = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[+_\-.]+", " ", t)


def coincide(d, consulta):
    """True si la lectura contiene todas las palabras buscadas, en cualquier orden."""
    pajar = _plano(
        " ".join(
            [
                d.get("titulo") or "",
                d.get("documento") or "",
                NOMBRE_VOZ.get(d.get("voz"), d.get("voz") or ""),
            ]
            + list(d.get("etiquetas") or [])
        )
    )
    return all(p in pajar for p in _plano(consulta).split())


def megas(n):
    return f"{n / 1_048_576:.0f} MB" if n >= 10 * 1_048_576 else f"{n / 1_048_576:.1f} MB".replace(".", ",")


# ----------------------------------------------------------------------
#  Etiquetas
# ----------------------------------------------------------------------
def limpiar_etiqueta(texto):
    return " ".join(str(texto or "").split())[:LARGO_ETIQUETA].strip()


def misma_etiqueta(a, b):
    return _plano(a).strip() == _plano(b).strip()


def tiene_etiqueta(d, etiqueta):
    return any(misma_etiqueta(e, etiqueta) for e in d.get("etiquetas") or [])


def todas_las_etiquetas(lecturas):
    """Sin repetir (sin importar tildes ni mayúsculas) y en orden alfabético."""
    vistas = {}
    for d in lecturas:
        for e in d.get("etiquetas") or []:
            vistas.setdefault(_plano(e).strip(), e)
    return [vistas[k] for k in sorted(vistas)]


def guardar_etiquetas(d, etiquetas):
    """Escribe las etiquetas en el lectura.json de la lectura."""
    archivo = Path(d["carpeta"]) / "lectura.json"
    try:
        datos = json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        datos = {
            k: d[k]
            for k in ("titulo", "documento", "voz", "duracion", "tramo", "prueba", "fecha")
            if k in d
        }
    limpias = []
    for e in etiquetas:
        limpia = limpiar_etiqueta(e)
        if limpia and not any(misma_etiqueta(x, limpia) for x in limpias):
            limpias.append(limpia)
    datos["etiquetas"] = limpias
    A._escribir_atomico(archivo, json.dumps(datos, ensure_ascii=False, indent=1))
    d["etiquetas"] = list(limpias)
    return list(limpias)


# ----------------------------------------------------------------------
#  Biblioteca de lecturas + firma rápida de cambios
# ----------------------------------------------------------------------
def avance_de(carpeta):
    """Por dónde va la lectura según avance.json: {"t", "duracion", "terminada"}."""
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


def firma_salidas(salidas=None):
    """Huella ligera de la carpeta de lecturas (os.scandir + mtime/size).

    Permite detectar en ~2 ms si cambió algún archivo relevante sin re-leer JSONs.
    """
    raiz = Path(salidas) if salidas is not None else A.SALIDAS
    if not raiz.is_dir():
        return ()
    huella = []
    try:
        with os.scandir(raiz) as entradas:
            for entrada in entradas:
                if not entrada.is_dir():
                    continue
                ruta = entrada.path
                try:
                    st_visor = os.stat(os.path.join(ruta, "visor.html"))
                except OSError:
                    continue
                partes = [entrada.name, st_visor.st_mtime_ns]
                for nombre in ("lectura.json", "avance.json", "notas.json", "portada.jpg"):
                    try:
                        st = os.stat(os.path.join(ruta, nombre))
                        partes.append((st.st_mtime_ns, st.st_size))
                    except OSError:
                        partes.append(None)
                huella.append(tuple(partes))
    except OSError:
        return ()
    huella.sort()
    return tuple(huella)


def leer_lectura(carpeta):
    """Lee los datos de una lectura desde lectura.json (o informe.md heredado)."""
    carpeta = Path(carpeta)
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
        reloj_p = campo("Duración del audio").split(":")
        tramo = campo("Tramo leído")
        d = {
            "titulo": A.titulo_bonito(primera.replace("# Informe de lectura:", "")),
            "documento": campo("Documento"),
            "voz": campo("Voz").split("`")[0].split()[0] if campo("Voz") else "",
            "duracion": (
                int(reloj_p[0]) * 60 + int(reloj_p[1])
                if len(reloj_p) == 2 and all(x.isdigit() for x in reloj_p)
                else 0
            ),
            "tramo": tramo,
            "prueba": "minutos" in tramo or "desde" in tramo,
            "fecha": datetime.datetime.fromtimestamp((carpeta / "visor.html").stat().st_mtime).isoformat(),
        }
    mp3 = None
    peso = 0
    try:
        mp3s = []
        with os.scandir(carpeta) as it:
            for e in it:
                if e.is_file():
                    try:
                        peso += e.stat().st_size
                    except OSError:
                        pass
                    if e.name.lower().endswith(".mp3"):
                        mp3s.append(Path(e.path))
        if mp3s:
            mp3s.sort()
            mp3 = mp3s[0]
    except OSError:
        pass
    d.update(
        carpeta=carpeta,
        visor=carpeta / "visor.html",
        mp3=mp3,
        peso=peso,
        avance=avance_de(carpeta),
        notas=cuantas_notas(carpeta),
    )
    return d


def buscar_lecturas(salidas=None):
    """Todas las lecturas convertidas en `salidas/`, de la más reciente a la más antigua."""
    raiz = Path(salidas) if salidas is not None else A.SALIDAS
    lecturas = []
    if raiz.is_dir():
        try:
            with os.scandir(raiz) as it:
                for entrada in it:
                    if entrada.is_dir() and os.path.isfile(os.path.join(entrada.path, "visor.html")):
                        d = leer_lectura(Path(entrada.path))
                        if d:
                            lecturas.append(d)
        except OSError:
            pass
    return sorted(lecturas, key=lambda d: d.get("fecha") or "", reverse=True)


def serializar_lectura(d, hoy=None):
    """Convierte el dict interno de una lectura a JSON listo para la interfaz web."""
    carpeta = Path(d["carpeta"])
    av = d.get("avance") or {}
    va = (
        "terminada"
        if av.get("terminada")
        else (f"vas en {reloj(av['t'])}" if (av.get("t") or 0) > 5 else "")
    )
    n_notas = int(d.get("notas") or 0)
    notas_texto = f"{n_notas} nota" + ("" if n_notas == 1 else "s") if n_notas else ""
    voz_clave = d.get("voz") or ""
    voz_nombre = NOMBRE_VOZ.get(voz_clave, voz_clave)
    idioma_raw = str(d.get("idioma") or "").strip().lower()
    if idioma_raw in ("es", "en"):
        idioma_codigo = idioma_raw.upper()
    elif voz_clave.startswith(("ef_", "em_", "es_")):
        idioma_codigo = "ES"
    elif voz_clave.startswith(("af_", "am_", "bf_", "bm_", "en_")):
        idioma_codigo = "EN"
    else:
        idioma_codigo = ""
    dur_total = float(av.get("duracion") or d.get("duracion") or 0)
    if av.get("terminada"):
        progreso = 100
    elif (av.get("t") or 0) > 5 and dur_total > 0:
        progreso = max(1, min(99, round((float(av["t"]) / dur_total) * 100)))
    else:
        progreso = 0
    doc = d.get("documento") or ""
    doc_limpio = doc.replace("+", " ")
    dur_txt = duracion_corta(d.get("duracion", 0))
    cuando_txt = cuando(d.get("fecha"), hoy=hoy)
    meta = " · ".join(p for p in (dur_txt, va, notas_texto, voz_nombre, cuando_txt, doc_limpio) if p)
    archivo_sugerido = re.sub(
        r"\.(pdf|docx?|pptx?|xlsx?|md)$", "", doc_limpio, flags=re.I
    ).strip()
    titulo = d.get("titulo") or doc or carpeta.name
    portada = None
    portada_path = carpeta / "portada.jpg"
    try:
        if portada_path.is_file() and portada_path.stat().st_size <= 250_000:
            portada = "data:image/jpeg;base64," + base64.b64encode(portada_path.read_bytes()).decode("ascii")
    except OSError:
        portada = None
    return {
        "id": carpeta.name,
        "carpeta": str(carpeta),
        "visor": str(d["visor"]),
        "mp3": str(d["mp3"]) if d.get("mp3") else None,
        "portada": portada,
        "titulo": titulo,
        "titulo_original": d.get("titulo_original") or "",
        "documento": doc,
        "documento_limpio": doc_limpio,
        "archivo_sugerido": archivo_sugerido,
        "voz": voz_clave,
        "voz_nombre": voz_nombre,
        "idioma": idioma_codigo,
        "duracion": d.get("duracion", 0),
        "duracion_corta": dur_txt,
        "tramo": d.get("tramo") or "",
        "prueba": bool(d.get("prueba")),
        "fecha": d.get("fecha") or "",
        "cuando": cuando_txt,
        "grupo": grupo_de_fecha(d.get("fecha"), hoy=hoy),
        "peso": int(d.get("peso") or 0),
        "peso_texto": megas(d.get("peso") or 0),
        "etiquetas": list(d.get("etiquetas") or []),
        "avance": av,
        "progreso": progreso,
        "va": va,
        "notas": n_notas,
        "notas_texto": notas_texto,
        "meta": meta,
    }


# ----------------------------------------------------------------------
#  Notas iPhone y servidor local
# ----------------------------------------------------------------------
def intercambiar_notas(destino, salidas=None):
    """Sincroniza notas entre el PC y el iPhone a través de la carpeta de la nube."""
    import servidor as SV

    raiz = Path(salidas) if salidas is not None else A.SALIDAS
    por_id = {}
    try:
        for c in raiz.iterdir():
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
        if (
            not isinstance(d, dict)
            or d.get("formato") != A.NOTAS_FORMATO
            or not isinstance(d.get("notas"), list)
        ):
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

    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def direccion_del_servidor():
    import servidor as SV

    return f"http://127.0.0.1:{SV.PUERTO}/{SV.clave_del_pc()}"


def servidor_vivo(base, salidas=None):
    raiz = Path(salidas) if salidas is not None else A.SALIDAS
    try:
        with _sin_proxy().open(base + "/vivo", timeout=0.6) as r:
            d = json.loads(r.read().decode("utf-8"))
        return bool(d.get("audiolector")) and Path(d.get("salidas", "")).resolve() == raiz.resolve()
    except (OSError, ValueError):
        return False


def asegurar_servidor(salidas=None):
    """Devuelve la dirección del servidor local, arrancándolo si no estaba activo."""
    raiz = Path(salidas) if salidas is not None else A.SALIDAS
    base = direccion_del_servidor()
    if servidor_vivo(base, raiz):
        return base
    try:
        subprocess.Popen(
            comando_servidor("--salidas", str(raiz)),
            creationflags=0x00000008 | 0x00000200 | SIN_CONSOLA,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            cwd=str(AQUI),
        )
    except OSError as e:
        anotar(f"no arrancó el servidor de lecturas: {e}")
        return None
    limite = time.time() + 6
    while time.time() < limite:
        if servidor_vivo(base, raiz):
            return base
        time.sleep(0.15)
    anotar("el servidor de lecturas no respondió")
    return None


def direccion_de_lectura(base, carpeta):
    import urllib.parse

    return f"{base}/l/{urllib.parse.quote(Path(carpeta).name)}/visor.html"


# ----------------------------------------------------------------------
#  Borrado, procesos, sistema y nube
# ----------------------------------------------------------------------
def dentro_de(ruta, base):
    try:
        return Path(ruta).resolve().parent == Path(base).resolve()
    except OSError:
        return False


def conversion_de(d, convertidos=None):
    if d.get("conversion"):
        return Path(d["conversion"]).resolve()
    try:
        datos = json.loads((Path(d["carpeta"]) / "visor_datos.json").read_text(encoding="utf-8"))
        nombre = datos["datos"]["carpeta"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    base_conv = Path(convertidos) if convertidos is not None else A.CONVERTIDOS
    return (base_conv / nombre).resolve() if nombre else None


def peso_de(carpeta):
    try:
        return sum(f.stat().st_size for f in Path(carpeta).rglob("*") if f.is_file())
    except OSError:
        return 0


def que_borrar(d, lecturas, salidas=None, convertidos=None):
    """Carpetas a borrar con una lectura: (carpetas, nota sobre la conversión) o None."""
    raiz_salidas = Path(salidas) if salidas is not None else A.SALIDAS
    raiz_conv = Path(convertidos) if convertidos is not None else A.CONVERTIDOS
    carpeta = Path(d["carpeta"])
    if not dentro_de(carpeta, raiz_salidas):
        return None
    carpetas = [carpeta.resolve()]
    conv = conversion_de(d, convertidos=raiz_conv)
    nota = ""
    if conv and conv.is_dir() and dentro_de(conv, raiz_conv):
        if any(o is not d and conversion_de(o, convertidos=raiz_conv) == conv for o in lecturas):
            nota = "La conversión de MinerU se queda, porque la usa otra de tus lecturas."
        else:
            carpetas.append(conv)
    return carpetas, nota


def borrar_carpeta(carpeta):
    def quitar_solo_lectura(funcion, ruta, _exc):
        os.chmod(ruta, 0o666)
        funcion(ruta)

    try:
        shutil.rmtree(carpeta, onexc=quitar_solo_lectura)
        return None
    except OSError as e:
        return e


def matar(proceso):
    """Mata el motor y todo su árbol de procesos (MinerU incluido)."""
    if proceso and proceso.poll() is None:
        subprocess.run(
            ["taskkill", "/PID", str(proceso.pid), "/T", "/F"],
            capture_output=True,
            creationflags=SIN_CONSOLA,
        )


def mostrar_en_carpeta(archivo):
    if archivo and Path(archivo).exists():
        subprocess.Popen(["explorer", "/select,", str(archivo)])
        return True
    return False


def abrir_en_sistema(ruta):
    os.startfile(str(ruta))  # noqa: S606


def _etiqueta_de_unidad(ruta):
    try:
        nombre = ctypes.create_unicode_buffer(261)
        if ctypes.windll.kernel32.GetVolumeInformationW(
            Path(ruta).anchor, nombre, 261, None, None, None, None, 0
        ):
            return nombre.value
    except (OSError, AttributeError, ValueError):
        pass
    return ""


def _parte_google(ruta):
    for i, p in enumerate(ruta.parts):
        if p.lower() in GOOGLE_RAICES:
            return i
    return None


def nube_de(ruta):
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
    ruta = Path(ruta)
    i = _parte_google(ruta)
    if i is not None:
        return " › ".join(("Google Drive",) + ruta.parts[i:])
    for i, p in enumerate(ruta.parts):
        if p.lower().startswith("onedrive"):
            return " › ".join(ruta.parts[i:])
    return ruta_bonita(ruta)


def copiar_al_portapapeles(texto):
    """Copia texto Unicode al portapapeles de Windows de forma nativa y sin consola."""
    texto = str(texto or "")
    if sys.platform == "win32":
        CF_UNICODETEXT = 13
        GMEM_MOVEABLE = 0x0002
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        kernel32.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
        kernel32.GlobalAlloc.restype = ctypes.c_void_p
        kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalLock.restype = ctypes.c_void_p
        kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
        kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
        user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
        user32.SetClipboardData.restype = ctypes.c_void_p

        datos = texto.encode("utf-16-le") + b"\x00\x00"
        for _ in range(5):
            if user32.OpenClipboard(0):
                break
            time.sleep(0.03)
        else:
            return False
        hmem = None
        try:
            user32.EmptyClipboard()
            hmem = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(datos))
            if not hmem:
                return False
            ptr = kernel32.GlobalLock(hmem)
            if not ptr:
                kernel32.GlobalFree(hmem)
                return False
            try:
                ctypes.memmove(ptr, datos, len(datos))
            finally:
                kernel32.GlobalUnlock(hmem)
            if not user32.SetClipboardData(CF_UNICODETEXT, hmem):
                kernel32.GlobalFree(hmem)
                return False
            hmem = None  # Windows ahora posee la memoria
            return True
        finally:
            user32.CloseClipboard()
    return False
