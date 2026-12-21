# -*- coding: utf-8 -*-
"""Motores locales en ONNX Runtime para Audiolector (sin PyTorch ni GPU obligatoria).

Reúne tres capacidades 100 % locales tras la primera descarga de pesos:
  1. Análisis visual de diseño de PDF e imágenes (`PP-DocLayoutV3`, Apache-2.0, 130 MB)
     con extracción textual exacta vía PyMuPDF y orden de lectura neuronal en 1 o 2 columnas.
  2. OCR automático por página escaneada (`RapidOCR` PP-OCRv5/v6, Apache-2.0, ~18 MB latino;
     otros alfabetos descargables bajo demanda).
  3. Síntesis de voz (`kokoro-onnx`, MIT / pesos Kokoro-82M Apache-2.0, 353 MB) usando
     `espeak-ng` empaquetado (`espeakng-loader`).

Todos los modelos se guardan en una carpeta escribible de usuario
(`%LOCALAPPDATA%\\Audiolector\\modelos` en la app instalada, o
`C:\\Herramientas\\audiolector\\modelos_onnx` en desarrollo) para que la app
pueda vivir instalada en `Program Files` (solo lectura).
"""
import hashlib
import importlib.util
import json
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

FRECUENCIA = 24000

# Catálogo de modelos ONNX base (~503 MB en total, descarga única).
MODELOS_VOZ = [
    {
        "id": "kokoro_onnx",
        "grupo": "voz",
        "nombre": "Kokoro-82M (voz ONNX)",
        "rel": Path("kokoro") / "kokoro-v1.0.onnx",
        "url": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
        "mb": 325.5,
        "sha256": None,
    },
    {
        "id": "kokoro_voices",
        "grupo": "voz",
        "nombre": "Voces Kokoro-82M",
        "rel": Path("kokoro") / "voices-v1.0.bin",
        "url": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
        "mb": 28.2,
        "sha256": None,
    },
]

MODELOS_PDF = [
    {
        "id": "pp_doc_layoutv3",
        "grupo": "pdf",
        "nombre": "PP-DocLayoutV3 (diseño de páginas)",
        "rel": Path("layout") / "pp_doc_layoutv3.onnx",
        "url": "https://www.modelscope.cn/models/RapidAI/RapidLayout/resolve/v1.2.0/onnx/pp_doc_layout/pp_doc_layoutv3.onnx",
        "mb": 130.5,
        "sha256": None,
    },
    {
        "id": "ocr_det",
        "grupo": "pdf",
        "nombre": "RapidOCR detector de texto",
        "rel": Path("ocr") / "PP-OCRv6_det_small.onnx",
        "url": "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv6/det/PP-OCRv6_det_small.onnx",
        "mb": 9.9,
        "sha256": "090f04abcd9d9a7498bc4ebf677e4cb9bdce1fe4197ddb7e529f1ef44e1ff94f",
    },
    {
        "id": "ocr_cls",
        "grupo": "pdf",
        "nombre": "RapidOCR orientación",
        "rel": Path("ocr") / "ch_ppocr_mobile_v2.0_cls_mobile.onnx",
        "url": "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv4/cls/ch_ppocr_mobile_v2.0_cls_mobile.onnx",
        "mb": 0.6,
        "sha256": "e47acedf663230f8863ff1ab0e64dd2d82b838fceb5957146dab185a89d6215c",
    },
    {
        "id": "ocr_rec_latin",
        "grupo": "pdf",
        "nombre": "RapidOCR reconocimiento latino",
        "rel": Path("ocr") / "latin_PP-OCRv5_rec_mobile.onnx",
        "url": "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv5/rec/latin_PP-OCRv5_rec_mobile.onnx",
        "mb": 7.9,
        "sha256": "b20bd37c168a570f583afbc8cd7925603890efbcdc000a59e22c269d160b5f5a",
    },
]

# Idiomas OCR seleccionables (Latino viene preconfigurado; los demás se bajan bajo demanda en modelos/ocr).
IDIOMAS_OCR = [
    ("latin", "Latino (español, inglés, francés, portugués, italiano, alemán)"),
    ("en", "Inglés (solo ASCII/inglés)"),
    ("eslav", "Cirílico / eslavo oriental"),
    ("cyrillic", "Cirílico general"),
    ("el", "Griego"),
    ("arabic", "Árabe"),
    ("ch", "Chino + inglés"),
    ("korean", "Coreano"),
    ("devanagari", "Devanagari / hindi"),
]

# Mapeo de las 25 clases de PP-DocLayoutV3 al esquema `_content_list.json` de Audiolector.
PP_MAP: Dict[str, Tuple[str, Optional[int]]] = {
    "text": ("text", None),
    "abstract": ("text", None),
    "doc_title": ("text", 1),
    "paragraph_title": ("text", 2),
    "header": ("header", None),
    "header_image": ("header", None),
    "footer": ("footer", None),
    "footer_image": ("footer", None),
    "number": ("page_number", None),
    "footnote": ("page_footnote", None),
    "vision_footnote": ("page_footnote", None),
    "aside_text": ("aside_text", None),
    "table": ("table", None),
    "image": ("image", None),
    "chart": ("chart", None),
    "figure_title": ("image", None),
    "display_formula": ("equation", None),
    "formula_number": ("equation", None),
    "algorithm": ("code", None),
    "reference": ("text", 2),
    "reference_content": ("ref_text", None),
    "content": ("text", None),
    "seal": ("image", None),
    "vertical_text": ("aside_text", None),
}

_IMAGENES = {".png", ".jpg", ".jpeg"}


def es_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def modelos_dir() -> Path:
    """Carpeta escribible donde se almacenan los modelos ONNX."""
    env = os.environ.get("AUDIOLECTOR_MODELOS_ONNX") or os.environ.get("AUDIOLECTOR_MODELOS")
    if env:
        return Path(env)
    if es_frozen():
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Audiolector" / "modelos"
        return base
    return Path(r"C:\Herramientas\audiolector\modelos_onnx")


@lru_cache(maxsize=1)
def disponible_voz() -> bool:
    """True si `kokoro-onnx` y `onnxruntime` están instalados (sin importarlos en la GUI)."""
    return (
        importlib.util.find_spec("onnxruntime") is not None
        and importlib.util.find_spec("kokoro_onnx") is not None
    )


@lru_cache(maxsize=1)
def disponible_pdf() -> bool:
    """True si `rapid-layout`, `rapidocr` y `onnxruntime` están instalados (sin importarlos en la GUI)."""
    return (
        importlib.util.find_spec("onnxruntime") is not None
        and importlib.util.find_spec("rapid_layout") is not None
        and importlib.util.find_spec("rapidocr") is not None
    )


def mineru_disponible(mineru_dir: Optional[Path] = None) -> bool:
    """True si la app hermana `Destilario` (o `_MinerU`) y su entorno existen en este equipo."""
    if mineru_dir is None:
        aqui = Path(sys.executable).resolve().parent if es_frozen() else Path(__file__).resolve().parent
        env_dir = os.environ.get("AUDIOLECTOR_MINERU")
        if env_dir:
            mineru_dir = Path(env_dir)
        elif (aqui.parent / "Destilario" / "convertir.py").is_file():
            mineru_dir = aqui.parent / "Destilario"
        else:
            mineru_dir = aqui.parent / "_MinerU"
    if not (mineru_dir / "convertir.py").is_file():
        return False
    venv = Path(os.environ.get("MINERU_ENTORNO") or r"C:\Herramientas\mineru4\.venv")
    return (venv / "Scripts" / "mineru.exe").is_file() or (venv / "Scripts" / "python.exe").is_file()


def _archivo_valido(ruta: Path, mb_esperado: float) -> bool:
    if not ruta.is_file():
        return False
    try:
        tam = ruta.stat().st_size
    except OSError:
        return False
    # Acepta cualquier archivo >= 40% del tamaño esperado (evita archivos truncados de 0 bytes).
    return tam >= max(100_000, int(mb_esperado * 1_000_000 * 0.4))


def estado_modelos(raiz: Optional[Path] = None) -> Dict[str, Any]:
    """Resumen de qué modelos ONNX están descargados localmente y cuántos MB faltan."""
    base = Path(raiz) if raiz is not None else modelos_dir()
    todos = MODELOS_VOZ + MODELOS_PDF
    listos, faltan = [], []
    mb_total = 0.0
    mb_faltan = 0.0
    for item in todos:
        ruta = base / item["rel"]
        mb_total += item["mb"]
        if _archivo_valido(ruta, item["mb"]):
            listos.append(item["id"])
        else:
            faltan.append({"id": item["id"], "grupo": item["grupo"], "nombre": item["nombre"], "mb": item["mb"]})
            mb_faltan += item["mb"]
    voz_ok = all(_archivo_valido(base / i["rel"], i["mb"]) for i in MODELOS_VOZ)
    pdf_ok = all(_archivo_valido(base / i["rel"], i["mb"]) for i in MODELOS_PDF)
    return {
        "carpeta": str(base),
        "listo": voz_ok and pdf_ok,
        "voz_listo": voz_ok,
        "pdf_listo": pdf_ok,
        "disponible_voz": disponible_voz(),
        "disponible_pdf": disponible_pdf(),
        "mineru_disponible": mineru_disponible(),
        "mb_total": round(mb_total, 1),
        "mb_faltan": round(mb_faltan, 1),
        "faltan": faltan,
        "listos": listos,
    }


def _sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with ruta.open("rb") as f:
        for bloque in iter(lambda: f.read(1024 * 1024), b""):
            h.update(bloque)
    return h.hexdigest().lower()


def _descargar_archivo(
    url: str,
    destino: Path,
    nombre: str,
    sha_esperado: Optional[str] = None,
    avisar: Callable[[str], None] = lambda *_: None,
    progreso: Optional[Callable[[str, int, int], None]] = None,
    cancelar: Optional[Callable[[], bool]] = None,
) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(f".{destino.name}.{os.getpid()}.tmp")
    req = urllib.request.Request(url, headers={"User-Agent": "Audiolector/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            leido = 0
            ultimo_t = 0.0
            with tmp.open("wb") as f:
                while True:
                    if cancelar and cancelar():
                        raise RuntimeError("Descarga cancelada.")
                    bloque = resp.read(256 * 1024)
                    if not bloque:
                        break
                    f.write(bloque)
                    leido += len(bloque)
                    ahora = time.monotonic()
                    if progreso and (ahora - ultimo_t >= 0.15 or (total and leido >= total)):
                        ultimo_t = ahora
                        progreso(nombre, leido, total)
        if sha_esperado:
            got = _sha256(tmp)
            if got != sha_esperado.lower():
                raise RuntimeError(f"Integridad SHA-256 inválida al descargar {nombre}.")
        os.replace(tmp, destino)
        return destino
    except urllib.error.URLError as e:
        tmp.unlink(missing_ok=True)
        raise ConnectionError(
            f"No pude descargar «{nombre}» (se requiere internet solo la primera vez): {e.reason}"
        ) from None
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def asegurar_modelos(
    items: List[Dict[str, Any]],
    raiz: Optional[Path] = None,
    avisar: Callable[[str], None] = lambda *_: None,
    progreso: Optional[Callable[[str, float], None]] = None,
    cancelar: Optional[Callable[[], bool]] = None,
) -> Dict[str, Path]:
    """Garantiza que los modelos de `items` estén en disco; descarga solo los faltantes."""
    base = Path(raiz) if raiz is not None else modelos_dir()
    faltantes = [it for it in items if not _archivo_valido(base / it["rel"], it["mb"])]
    total_mb = sum(it["mb"] for it in faltantes) or 1.0
    acum_mb = 0.0
    for it in faltantes:
        dst = base / it["rel"]
        avisar(f"Descargando {it['nombre']} ({it['mb']:.0f} MB, solo la primera vez)...")

        def _cb(nombre, leido, total, _acum=acum_mb, _mb=it["mb"]):
            if progreso:
                frac = (leido / total) if total > 0 else min(0.99, (leido / 1_000_000) / max(0.1, _mb))
                global_frac = min(1.0, (_acum + frac * _mb) / total_mb)
                progreso(nombre, global_frac)

        _descargar_archivo(
            it["url"],
            dst,
            it["nombre"],
            sha_esperado=it.get("sha256"),
            avisar=avisar,
            progreso=_cb,
            cancelar=cancelar,
        )
        acum_mb += it["mb"]
        if progreso:
            progreso(it["nombre"], min(1.0, acum_mb / total_mb))
    return {it["id"]: base / it["rel"] for it in items}


def descargar_todos_modelos(
    raiz: Optional[Path] = None,
    avisar: Callable[[str], None] = lambda *_: None,
    progreso: Optional[Callable[[str, float], None]] = None,
    cancelar: Optional[Callable[[], bool]] = None,
) -> Dict[str, Any]:
    """Descarga todos los modelos base (voz + diseño PDF + OCR latino)."""
    asegurar_modelos(MODELOS_VOZ + MODELOS_PDF, raiz=raiz, avisar=avisar, progreso=progreso, cancelar=cancelar)
    return estado_modelos(raiz=raiz)


# ----------------------------------------------------------------------
#  Síntesis de voz con kokoro-onnx (ONNX Runtime, sin PyTorch)
# ----------------------------------------------------------------------
def _config_espeak():
    """Configura `espeak-ng` empaquetado (compatible con modo normal y PyInstaller)."""
    import espeakng_loader
    from kokoro_onnx.config import EspeakConfig

    lib_path = espeakng_loader.get_library_path()
    data_path = espeakng_loader.get_data_path()
    return EspeakConfig(lib_path=lib_path, data_path=data_path)


def _crear_kokoro(avisar: Callable[[str], None], raiz: Optional[Path] = None):
    rutas = asegurar_modelos(MODELOS_VOZ, raiz=raiz, avisar=avisar)
    import onnxruntime as rt
    from kokoro_onnx import Kokoro

    opts = rt.SessionOptions()
    opts.intra_op_num_threads = min(12, max(2, os.cpu_count() or 4))
    opts.graph_optimization_level = rt.GraphOptimizationLevel.ORT_ENABLE_ALL
    sess = rt.InferenceSession(
        str(rutas["kokoro_onnx"]),
        sess_options=opts,
        providers=["CPUExecutionProvider"],
    )
    return Kokoro.from_session(sess, str(rutas["kokoro_voices"]), espeak_config=_config_espeak())


def _lang_kokoro(idioma: str, voz: str, acento: str) -> str:
    if idioma == "es":
        return "es-419" if acento == "latino" else "es"
    if voz.startswith("b"):
        return "en-gb"
    return "en-us"


def sintetizar_onnx(
    piezas: List[Dict[str, Any]],
    idioma: str,
    voz: str,
    acento: str,
    velocidad: float,
    tope: float,
    trozos_fn: Callable[[str], List[str]],
    problema_cls: type = RuntimeError,
    avisar: Callable[[str], None] = print,
    progreso: Optional[Callable[[float], None]] = None,
    raiz_modelos: Optional[Path] = None,
):
    """Sintetiza `piezas` con `kokoro-onnx` y anota `ini`/`fin` en milisegundos."""
    import numpy as np

    avisar("Cargando el motor de voz (ONNX)...")
    try:
        kokoro = _crear_kokoro(avisar, raiz=raiz_modelos)
    except ConnectionError as e:
        raise problema_cls(str(e)) from None

    lang = _lang_kokoro(idioma, voz, acento)
    audio, largo, usadas = [], 0, []
    letras = sum(len(f["voz"]) for p in piezas if p["tipo"] != "omitido" for f in p["frases"]) or 1
    dichas = 0
    t0 = time.time()

    def callar(segundos: float) -> None:
        nonlocal largo
        audio.append(np.zeros(int(FRECUENCIA * segundos), dtype=np.float32))
        largo += len(audio[-1])

    for n, p in enumerate(piezas):
        usadas.append(p)
        if p["tipo"] == "omitido":
            continue
        if p["tipo"] == "titulo" and audio:
            callar(0.35)
        for f in p["frases"]:
            if not f["voz"]:
                continue
            ondas = []
            for parte in ([f["voz"]] if idioma == "en" else trozos_fn(f["voz"])):
                if not parte.strip():
                    continue
                samples, _sr = kokoro.create(
                    parte,
                    voice=voz,
                    speed=float(velocidad),
                    lang=lang,
                    trim=True,
                )
                if samples is not None and len(samples) > 0:
                    ondas.append(np.asarray(samples, dtype=np.float32))
            if not ondas:
                continue
            onda = np.concatenate(ondas)
            f["ini"] = round(largo * 1000 / FRECUENCIA)
            audio.append(onda)
            largo += len(onda)
            f["fin"] = round(largo * 1000 / FRECUENCIA)
            callar(0.2)
            dichas += len(f["voz"])
            if progreso:
                progreso(min(1.0, largo / FRECUENCIA / tope if tope else dichas / letras))
        callar(0.6 if p["tipo"] == "titulo" else 0.4)
        if tope and largo / FRECUENCIA >= tope:
            for q in piezas[n + 1:]:
                if q["tipo"] != "omitido":
                    break
                usadas.append(q)
            break
    if not audio:
        raise problema_cls("No quedó nada que leer en ese tramo.")
    return np.concatenate(audio), usadas, time.time() - t0


# ----------------------------------------------------------------------
#  Análisis visual de PDF / imágenes / DOCX con PP-DocLayoutV3 + RapidOCR
# ----------------------------------------------------------------------
def _unir_lineas(lineas: List[str]) -> str:
    """Une líneas en un párrafo limpiando guiones normales y blandos de fin de renglón."""
    out = ""
    for ln in lineas:
        s = re.sub(r"\s+", " ", ln or "").strip()
        if not s:
            continue
        if not out:
            out = s
        elif out[-1] in ("-", "\u00ad") and len(out) >= 2 and out[-2].isalpha() and s[0].islower():
            out = out[:-1] + s
        else:
            out = out + " " + s
    return out


def _extraer_texto_en_caja(page, rect_pt, words_pag=None) -> str:
    """Extrae palabras cuyo centro cae dentro de `rect_pt`, ordenadas por renglón."""
    x0, y0, x1, y1 = rect_pt.x0 - 2, rect_pt.y0 - 2, rect_pt.x1 + 2, rect_pt.y1 + 2
    if words_pag is None:
        words_pag = page.get_text("words")
    picked = []
    for w in words_pag:
        cx = 0.5 * (w[0] + w[2])
        cy = 0.5 * (w[1] + w[3])
        if x0 <= cx <= x1 and y0 <= cy <= y1:
            picked.append(w)
    if not picked:
        return ""
    picked.sort(key=lambda w: (round(w[1] / 4.0), w[0]))
    lineas: List[str] = []
    cur_y: Optional[float] = None
    cur_line: List[Tuple[float, str]] = []
    for w in picked:
        cy = 0.5 * (w[1] + w[3])
        lh = max(4.0, w[3] - w[1])
        if cur_y is None or abs(cy - cur_y) <= lh * 0.6:
            cur_line.append((w[0], w[4]))
            cur_y = cy if cur_y is None else 0.7 * cur_y + 0.3 * cy
        else:
            cur_line.sort(key=lambda t: t[0])
            lineas.append(" ".join(t[1] for t in cur_line))
            cur_line = [(w[0], w[4])]
            cur_y = cy
    if cur_line:
        cur_line.sort(key=lambda t: t[0])
        lineas.append(" ".join(t[1] for t in cur_line))
    return _unir_lineas(lineas)


def _crear_ocr(idioma_ocr: str, rutas_base: Dict[str, Path], raiz: Path):
    """Crea un motor RapidOCR guardado exclusivamente en `raiz / 'ocr'`."""
    from rapidocr import LangRec, ModelType as OcrModelType, OCRVersion, RapidOCR

    ocr_dir = raiz / "ocr"
    ocr_dir.mkdir(parents=True, exist_ok=True)
    params: Dict[str, Any] = {
        "Det.model_path": str(rutas_base["ocr_det"]),
        "Cls.model_path": str(rutas_base["ocr_cls"]),
        "Det.model_root_dir": str(ocr_dir),
        "Cls.model_root_dir": str(ocr_dir),
        "Rec.model_root_dir": str(ocr_dir),
    }
    clave = (idioma_ocr or "latin").strip().lower()
    if clave == "latin":
        params["Rec.model_path"] = str(rutas_base["ocr_rec_latin"])
        params["Rec.lang_type"] = LangRec.LATIN
        params["Rec.ocr_version"] = OCRVersion.PPOCRV5
        params["Rec.model_type"] = OcrModelType.MOBILE
    else:
        mapa_lang = {
            "en": (LangRec.EN, OCRVersion.PPOCRV5, OcrModelType.MOBILE),
            "eslav": (LangRec.ESLAV, OCRVersion.PPOCRV5, OcrModelType.MOBILE),
            "cyrillic": (LangRec.CYRILLIC, OCRVersion.PPOCRV5, OcrModelType.MOBILE),
            "el": (LangRec.EL, OCRVersion.PPOCRV5, OcrModelType.MOBILE),
            "arabic": (LangRec.ARABIC, OCRVersion.PPOCRV5, OcrModelType.MOBILE),
            "ch": (LangRec.CH, OCRVersion.PPOCRV5, OcrModelType.MOBILE),
            "korean": (LangRec.KOREAN, OCRVersion.PPOCRV5, OcrModelType.MOBILE),
            "devanagari": (LangRec.DEVANAGARI, OCRVersion.PPOCRV5, OcrModelType.MOBILE),
        }
        lt, ver, mt = mapa_lang.get(clave, (LangRec.LATIN, OCRVersion.PPOCRV5, OcrModelType.MOBILE))
        params["Rec.lang_type"] = lt
        params["Rec.ocr_version"] = ver
        params["Rec.model_type"] = mt
    return RapidOCR(params=params)


def _convertir_docx_a_bloques(doc_path: Path) -> List[Dict[str, Any]]:
    """Convierte un `.docx` limpio al esquema `_content_list.json` sin MinerU."""
    try:
        import docx
    except ImportError as e:
        raise RuntimeError(
            "Para convertir archivos Word (.docx) sin MinerU falta el paquete `python-docx`."
        ) from e
    d = docx.Document(str(doc_path))
    bloques: List[Dict[str, Any]] = []
    for p in d.paragraphs:
        txt = (p.text or "").strip()
        if not txt:
            continue
        estilo = (p.style.name or "").lower() if p.style else ""
        b: Dict[str, Any] = {"type": "text", "text": txt, "page_idx": 0}
        if "title" in estilo or "título" in estilo:
            b["text_level"] = 1
        elif "heading" in estilo or "encabezado" in estilo:
            m = re.search(r"(\d+)", estilo)
            b["text_level"] = int(m.group(1)) if m else 2
        bloques.append(b)
    return bloques


def _bloques_a_markdown(bloques: List[Dict[str, Any]]) -> str:
    lineas = []
    for b in bloques:
        if b.get("type") != "text":
            continue
        txt = (b.get("text") or "").strip()
        if not txt:
            continue
        lv = b.get("text_level")
        if isinstance(lv, int) and 1 <= lv <= 6:
            lineas.append(f"{'#' * lv} {txt}")
        else:
            lineas.append(txt)
    return "\n\n".join(lineas) + ("\n" if lineas else "")


def convertir_con_onnx(
    entrada: Path,
    destino: Path,
    nombre: str,
    avisar: Callable[[str], None] = print,
    eventos: Callable[..., None] = lambda *_, **__: None,
    idioma_ocr: str = "latin",
    problema_cls: type = RuntimeError,
    raiz_modelos: Optional[Path] = None,
) -> Tuple[Path, Optional[Path], str]:
    """Convierte un PDF, imagen o DOCX usando el motor integrado ONNX.

    Devuelve `(carpeta_convertida, ruta_pdf_o_None, nombre_motor)`.
    """
    entrada = Path(entrada).resolve()
    ext = entrada.suffix.lower()
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)

    final = destino / nombre
    n = 2
    while final.exists() and any(final.iterdir()):
        final = destino / f"{nombre}_{n}"
        n += 1
    final.mkdir(parents=True, exist_ok=True)

    if ext == ".docx":
        try:
            bloques = _convertir_docx_a_bloques(entrada)
        except Exception as e:
            raise problema_cls(str(e)) from None
        (final / f"{nombre}_content_list.json").write_text(
            json.dumps(bloques, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        (final / f"{nombre}.md").write_text(_bloques_a_markdown(bloques), encoding="utf-8")
        return final, None, "onnx-docx"

    if ext not in (".pdf", *_IMAGENES):
        raise problema_cls(
            f"El motor integrado ONNX lee PDF, imágenes y Word (.docx). "
            f"Para archivos {ext} instala o activa MinerU en Ajustes."
        )

    base = Path(raiz_modelos) if raiz_modelos is not None else modelos_dir()
    try:
        rutas = asegurar_modelos(MODELOS_PDF, raiz=base, avisar=avisar)
    except ConnectionError as e:
        raise problema_cls(str(e)) from None

    import numpy as np
    import pymupdf
    from PIL import Image
    from rapid_layout import ModelType as LayoutModelType, RapidLayout, RapidLayoutInput

    avisar("Cargando analizador visual de páginas (PP-DocLayoutV3 ONNX)...")
    layout_eng = RapidLayout(
        cfg=RapidLayoutInput(
            model_type=LayoutModelType.PP_DOC_LAYOUTV3,
            model_dir_or_path=str(rutas["pp_doc_layoutv3"]),
        )
    )
    ocr_eng = None

    pdf_para_visor: Optional[Path] = None
    pdf_a_abrir = entrada
    if ext in _IMAGENES:
        # Envuelve la imagen en un PDF de 1 página para que el visor funcione igual.
        pdf_para_visor = final / f"{nombre}_origin.pdf"
        with Image.open(entrada) as im:
            im_rgb = im.convert("RGB")
            iw, ih = im_rgb.size
            out_doc = pymupdf.open()
            pg = out_doc.new_page(width=iw * 0.75, height=ih * 0.75)
            pg.insert_image(pg.rect, filename=str(entrada))
            out_doc.save(str(pdf_para_visor))
            out_doc.close()
        pdf_a_abrir = pdf_para_visor
    else:
        pdf_para_visor = entrada

    bloques: List[Dict[str, Any]] = []
    ocr_paginas = 0
    with pymupdf.open(str(pdf_a_abrir)) as doc:
        total = len(doc)
        if total == 0:
            raise problema_cls("El PDF no tiene páginas.")
        for pno in range(total):
            page = doc[pno]
            pw, ph = float(page.rect.width) or 1.0, float(page.rect.height) or 1.0
            words_pag = page.get_text("words")
            es_escaneada = len(words_pag) < 15 and (
                len(page.get_images()) > 0 or (len(words_pag) == 0 and len(page.get_drawings()) > 20)
            )
            dpi = 175 if es_escaneada else 130
            pix = page.get_pixmap(dpi=dpi)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            sx, sy = pw / pix.width, ph / pix.height

            res = layout_eng(img)
            if es_escaneada:
                ocr_paginas += 1
                if ocr_eng is None:
                    avisar(f"Página {pno + 1} escaneada: activando OCR ({idioma_ocr})...")
                    ocr_eng = _crear_ocr(idioma_ocr, rutas, base)

            boxes = res.boxes if res.boxes is not None else []
            names = res.class_names or []
            for idx, box in enumerate(boxes):
                cn = names[idx] if idx < len(names) else "text"
                tipo, level = PP_MAP.get(cn, ("text", None))
                bx0, by0, bx1, by1 = [float(v) for v in box]
                rect_pt = pymupdf.Rect(bx0 * sx, by0 * sy, bx1 * sx, by1 * sy)
                bbox_norm = [
                    max(0, min(1000, int(round(rect_pt.x0 / pw * 1000)))),
                    max(0, min(1000, int(round(rect_pt.y0 / ph * 1000)))),
                    max(0, min(1000, int(round(rect_pt.x1 / pw * 1000)))),
                    max(0, min(1000, int(round(rect_pt.y1 / ph * 1000)))),
                ]
                texto = ""
                if tipo == "text":
                    if not es_escaneada:
                        texto = _extraer_texto_en_caja(page, rect_pt, words_pag)
                    elif ocr_eng is not None:
                        crop = img.crop((
                            max(0, int(bx0) - 2),
                            max(0, int(by0) - 2),
                            min(img.width, int(bx1) + 2),
                            min(img.height, int(by1) + 2),
                        ))
                        if crop.width >= 4 and crop.height >= 4:
                            ores = ocr_eng(np.array(crop))
                            txts = getattr(ores, "txts", None) or []
                            texto = _unir_lineas(list(txts))
                b: Dict[str, Any] = {"type": tipo, "page_idx": pno, "bbox": bbox_norm}
                if tipo == "text":
                    b["text"] = texto
                    if level is not None:
                        b["text_level"] = level
                bloques.append(b)

            eventos(
                "paso",
                paso="convertir",
                estado="empieza",
                detalle=f"Página {pno + 1} de {total}" + (" (OCR)" if es_escaneada else ""),
            )
            if total > 1 and ((pno + 1) % 5 == 0 or pno + 1 == total):
                avisar(f"Analizadas {pno + 1} de {total} páginas...")

    (final / f"{nombre}_content_list.json").write_text(
        json.dumps(bloques, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (final / f"{nombre}.md").write_text(_bloques_a_markdown(bloques), encoding="utf-8")
    etiqueta_motor = "onnx-ocr" if ocr_paginas else "onnx"
    return final, pdf_para_visor, etiqueta_motor
