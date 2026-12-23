#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Lee en voz alta un documento: un PDF, o una carpeta ya convertida por MinerU.

Si le dan un PDF, primero lo convierte con el motor de _MinerU (o reusa la
conversion, si ya existe). Luego parte del _content_list.json que deja el
motor, que ya dice de que tipo es cada bloque (texto, titulo, encabezado,
nota al pie, tabla...). Con eso:

  - No lee lo que estorba al oido: encabezados y pies de pagina, numeros de
    pagina, notas al pie, tablas, figuras, la portada del articulo (autores,
    filiaciones, palabras clave) y todo lo que viene desde "Referencias".
  - Quita las citas del texto: "(Perez y Gomez, 2020)", "[7]" y el ano de
    "Beck (1979)". Un parentesis con ano que no parece cita se deja y se
    anota en el informe.
  - Sintetiza frase por frase con Kokoro (voces abiertas, todo local) y
    guarda en que milisegundo empieza y termina cada una.

Deja cuatro archivos en la carpeta de salida:

    <nombre>.mp3   el audio, para oirlo en cualquier parte
    visor.html     la pagina del PDF y el texto, con la frase que suena
                   resaltada y lo que se salto tachado; se abre con doble clic
    informe.md     que se leyo, que se salto y que quedo en duda
    frases.json    los tiempos de cada frase

Uso:

    python audiolector.py "C:\\ruta\\al\\articulo.pdf"
    python audiolector.py CARPETA --minutos 3 --desde "Introduction"
    python audiolector.py LECTURA --paquete CARPETA_DE_ONEDRIVE

La ultima guarda el paquete de una lectura ya hecha para la app del celular
(carpeta celular/): un solo .zip con el audio, las paginas y el texto.

No toca la carpeta del documento: solo la lee. Para usarlo con ventana,
ABRIR_AUDIOLECTOR.bat (ventana.py).
"""

import argparse
import base64
import hashlib
import html
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.parse
import zipfile
from collections import Counter
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
AQUI = Path(sys.executable).resolve().parent if FROZEN else Path(__file__).resolve().parent
DATOS_USUARIO = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Audiolector"
# Las pruebas los cambian por variables de entorno, para no ensuciar las carpetas de verdad.
_MINERU_DEF = (AQUI.parent / "Destilario") if (AQUI.parent / "Destilario" / "convertir.py").is_file() else (AQUI.parent / "_MinerU")
MINERU = Path(os.environ.get("AUDIOLECTOR_MINERU") or _MINERU_DEF)    # su convertir.py, sin tocarlo
CONVERTIDOS = Path(
    os.environ.get("AUDIOLECTOR_CONVERTIDOS")
    or (DATOS_USUARIO / "convertidos" if FROZEN else AQUI / "convertidos")
)
SALIDAS = Path(
    os.environ.get("AUDIOLECTOR_SALIDAS")
    or (DATOS_USUARIO / "salidas" if FROZEN else AQUI / "salidas")
)       # audios y visores

# Letras por segundo de audio, medidas el 2026-10-12 con ef_dora y af_heart.
# Sirven para decir cuanto audio va a salir antes de generarlo.
LETRAS_POR_SEGUNDO = {"es": 16.1, "en": 13.6}
CALIDADES = {"advanced": "la máxima calidad", "standard": "calidad alta", "basic": "la calidad liviana",
             # nombres de MinerU 3, en lo convertido antes del 2026-12-14
             "hybrid-auto-engine": "la máxima calidad", "vlm-auto-engine": "calidad alta",
             "pipeline": "la calidad liviana", "onnx": "el motor integrado (ONNX)",
             "onnx-ocr": "el motor integrado (ONNX + OCR)", "onnx-docx": "el lector integrado de Word"}

# Lo que MinerU sabe convertir.
DOCUMENTOS = {".pdf", ".docx", ".pptx", ".xlsx", ".png", ".jpg", ".jpeg"}
# Hasta este peso el audio va dentro del visor; por encima, al lado.
AUDIO_ADENTRO = 8 * 1024 * 1024
# MP3 a tasa constante de 48 kbps (con voz a 24 kHz: 0,75 da 48 kbps con
# 98 % de fidelidad hasta 11 kHz frente a 64 kbps, reduciendo 25 % el peso).
MP3_NIVEL = 0.75

# El motor y el modelo viven fuera de OneDrive (en %LOCALAPPDATA% si está instalado).
MODELOS = Path(
    os.environ.get("AUDIOLECTOR_MODELOS")
    or (DATOS_USUARIO / "modelos" if FROZEN else r"C:\Herramientas\audiolector\modelos")
)
REPO = "hexgrad/Kokoro-82M"
FRECUENCIA = 24000

VOCES = {"es": "ef_dora", "en": "af_heart"}
CODIGO = {"es": "e", "en": "a"}

# Bloques que no se leen, y como se les dice en el informe.
NO_SE_LEE = {
    "header": "encabezado de página",
    "footer": "pie de página",
    "page_number": "número de página",
    "aside_text": "texto al margen",
    "page_footnote": "nota al pie",
    "table": "tabla",
    "image": "figura",
    "chart": "gráfico",
    "equation": "ecuación",
    "ref_text": "referencia",
    "code": "código",
}
PORTADA = "bloque de portada (autores, filiaciones, palabras clave)"
REFERENCIAS = "bloque de la lista de referencias"
ADMINISTRATIVO = "bloque de agradecimientos o declaraciones"
INDICE_LIBRO = "bloque del índice impreso"

_MAYUS = "A-ZÁÉÍÓÚÜÑ"
_ANIO = r"(?:1[89]|20)\d{2}[a-z]?"

_RE_ETIQUETA = re.compile(r"<[^>]+>")
_RE_LLAMADA = re.compile(r"<sup>.*?</sup>", re.S)
_RE_FORMULA = re.compile(r"\$([^$\n]{1,200})\$")
_RE_ENLACE = re.compile(r"(?:https?://|www\.)\S+|\bdoi:\s*\S+|\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.I)
_RE_LETRAS_SUELTAS = re.compile(rf"\b(?:[{_MAYUS}] ){{3,}}[{_MAYUS}]\b")

# Donde empieza lo que vale la pena oir, y donde se acaba.
# La numeracion de un titulo: "7.", "6.7." o "2.3.1)". Hasta el 2026-10-16 solo
# se aceptaba un nivel, y "6.7. Referencias bibliográficas" no cortaba.
_NUM = r"(?:\d+(?:\.\d+)*\.?\)?\s*)?"
_RE_ARRANQUE = re.compile(rf"{_NUM}(?:abstract|resumen|summary|introducci[oó]n|introduction|background)\b")
# Lo que puede seguir a "Referencias" o "Bibliografía" sin dejar de ser la lista
# del final. Es una lista cerrada a proposito: "Referencias culturales en la
# adolescencia" no debe cortar la lectura en la mitad de un texto.
_FIN_EXTRA = (r"(?:\s+(?:recomendadas?|complementarias?|citadas|consultadas|b[aá]sicas?|adicionales?|generales?"
              r"|bibliogr[aá]ficas|electr[oó]nicas|web|de (?:p[aá]ginas|sitios) web|en (?:internet|l[ií]nea)))*")
_RE_FIN = re.compile(
    rf"{_NUM}(?:references?|referencias|bibliograf[ií]a|bibliography|webgraf[ií]a|cibergraf[ií]a"
    rf"|literature cited|works cited|obras citadas|lecturas recomendadas|further reading"
    rf"|recommended readings?|suggested readings?){_FIN_EXTRA}\W*$")
# Despues de las referencias de un capitulo puede empezar otro (un libro entero
# en un PDF): "Capítulo 7" o un titulo con un numero mayor que el de las
# referencias ("7. Memoria" despues de "6.7. Referencias") vuelve a leer.
_RE_CAPITULO = re.compile(r"(?:cap[ií]tulo|chapter|parte|part)\s+\w+")
# El indice impreso del libro no se lee: su titulo, las lineas con puntos hasta
# el numero de pagina ("ALGOFOBIA .... 11") y, tras el titulo, los apartados sueltos.
_RE_TITULO_INDICE = re.compile(
    rf"{_NUM}(?:[ií]ndice|contenidos?|tabla de contenidos?|sumario|contents|table of contents)"
    r"(?: del cap[ií]tulo| general)?\W*$")
_RE_LIDER = re.compile(r"(?:\.\s?){3,}\s*\d")
_RE_ENTRADA_INDICE = re.compile(r"\s*(?:\d+(?:\.\d+)*\.?\)?\s+\S|.*\s\d{1,4}\s*$)")
# Lo que empieza asi es la leyenda de una tabla o una figura, no un capitulo.
_RE_LEYENDA = re.compile(r"(?:tabla|table|figur|fig\.?\d|cuadro|gr[aá]fico|chart|box\d)")
_RE_PRIMER_NUMERO = re.compile(r"(\d+)(?:\.\d+)*\.?\)?\s+[^\W\d]")
_RE_ADMIN = re.compile(
    rf"{_NUM}(?:acknowledge?ments?|agradecimientos|funding|financiaci[oó]n|fuentes de financiaci[oó]n"
    r"|declarations? of (?:competing|conflicting) interests?|conflicts? of interests?|conflictos? de inter[eé]s(?:es)?"
    r"|credit authorship contribution statement|authors?['’]? contributions?|contribuci[oó]n de los autores"
    r"|data availability(?: statement)?|disponibilidad de (?:los )?datos|ethic(?:s|al) (?:statement|approval)"
    r"|supplementary (?:material|data|information)s?|appendix [a-z]\. supplementary data)\W*$")

# Citas.
_RE_CORCHETE = re.compile(r"\[\s*\d{1,3}(?:\s*[-,;]\s*\d{1,3})*\s*\]")
_RE_PARENTESIS = re.compile(r"\(([^()]{1,400})\)")
_RE_ANIO = re.compile(rf"(?<!\d){_ANIO}(?!\d)")
_RE_SOLO_ANIO = re.compile(
    rf"\s*{_ANIO}(?:\s*[,/]\s*(?:{_ANIO}|pp?\.\s*\d+(?:\s*-\s*\d+)?|p[aá]rr?\.\s*\d+))*\s*")
_RE_AUTOR_ANIO = re.compile(
    rf"([{_MAYUS}][\w'’\-]+)\]?(?:\s+et\s+al\.?|\s+y\s+cols?\.?)?,?\s+\(?{_ANIO}(?!\d)")
_RE_SIN_FECHA = re.compile(
    rf"[{_MAYUS}][\w'’\-]+(?:\s+et\s+al\.?)?,\s+(?:n\.\s?d\.|s\.\s?f\.|in press|en prensa)")
_MESES = set(
    "january february march april may june july august september october november december "
    "enero febrero marzo abril mayo junio julio agosto septiembre setiembre octubre noviembre diciembre "
    "jan feb mar apr jun jul aug sep sept oct nov dec spring summer autumn fall winter".split())

# Frases.
_RE_CORTE = re.compile(rf"(?<=[.!?…])([\"”’»)\]]*)\s+(?=[\"“‘«(\[¿¡]*[{_MAYUS}\d])")
_RE_NO_CORTA = re.compile(
    r"(?:\b(?:et al|e\.g|i\.e|cf|vs|[Ff]igs?|[Ee]qs?|[Nn]os?|Dra?|Sra?|Prof|pp?|p[aá]gs?|[Aa]rts?|n[uú]m"
    r"|vol|eds?|approx|aprox|Inc|Ltd|St|Mrs?|Ms|cols?|ca|[Tt]abs?)\.|\b[A-ZÁÉÍÓÚÑ]\.)$")
_RE_TERMINA = re.compile(r"[.!?:;…][\"”’»)\]]*$")
_RE_EN_MAYUSCULAS = re.compile(rf"\b[{_MAYUS}]{{2,}}\b(?:[\s.,;:\-]+[{_MAYUS}]+\b)*")

# Como se dicen los signos que la voz no sabe leer.
SIGNOS = {
    "es": {"≤": " menor o igual que ", "≥": " mayor o igual que ", "=": " igual a ", "<": " menor que ",
           ">": " mayor que ", "±": " más o menos ", "×": " por ", "&": " y ", "#": " número de ",
           "≈": " aproximadamente ", "~": " aproximadamente ", "²": " al cuadrado ",
           "α": " alfa ", "β": " beta ", "γ": " gama ", "δ": " delta ", "Δ": " delta ", "η": " eta ",
           "κ": " kappa ", "λ": " lambda ", "μ": " mu ", "ρ": " ro ", "σ": " sigma ", "τ": " tau ",
           "φ": " fi ", "χ": " ji ", "ω": " omega "},
    "en": {"≤": " less than or equal to ", "≥": " greater than or equal to ", "=": " equals ",
           "<": " less than ", ">": " greater than ", "±": " plus or minus ", "×": " times ", "&": " and ",
           "#": " number of ", "≈": " approximately ", "~": " approximately ", "²": " squared ",
           "α": " alpha ", "β": " beta ", "γ": " gamma ", "δ": " delta ", "Δ": " delta ", "η": " eta ",
           "κ": " kappa ", "λ": " lambda ", "μ": " mu ", "ρ": " rho ", "σ": " sigma ", "τ": " tau ",
           "φ": " phi ", "χ": " chi ", "ω": " omega "},
}
_GRIEGAS = tuple((f"\\{nombre}", letra) for nombre, letra in (
    ("alpha", "α"), ("beta", "β"), ("gamma", "γ"), ("delta", "δ"), ("Delta", "Δ"), ("eta", "η"),
    ("kappa", "κ"), ("lambda", "λ"), ("mu", "μ"), ("rho", "ρ"), ("sigma", "σ"), ("tau", "τ"),
    ("phi", "φ"), ("chi", "χ"), ("omega", "ω")))
POR = {"es": " por ", "en": " times "}
ENTRE = {"es": " dividido por ", "en": " divided by "}
DICHO = {
    "es": [(r"\by/o\b", "y o"), (r"\bp\.\s?ej\.", "por ejemplo")],
    "en": [(r"\band/or\b", "and or"), (r"\be\.g\.,?", "for example,"), (r"\bi\.e\.,?", "that is,"),
           (r"\bfórmula\b", "formula")],
}


# ----------------------------------------------------------------------
#  Del bloque al texto
# ----------------------------------------------------------------------
def _formula(m, cuenta):
    """Una formula corta de MinerU ($n = 498$) como texto, si se deja."""
    # El motor separa cada signo con un espacio: "$p < . 0 0 1$", "$\eta ^ { 2 } = . 9 3$".
    t = m.group(1).replace("~", " ")
    t = re.sub(r"\\(?:left|right)\b", "", t)
    for _ in range(4):
        t = re.sub(r"\\(?:mathrm|text|mathbf|mathit|operatorname|hat|bar|tilde)\s*\{\s*([^{}]*?)\s*\}", r"\1", t)
        t = re.sub(r"\{\s*([^{}]*?)\s*\}", r"{\1}", t)
        t = re.sub(r"\{\{([^{}]*)\}\}", r"{\1}", t)
    t = re.sub(r"\^\s*\{?\s*\\circ\s*\}?", "°", t)
    for de, a in ((r"\%", "%"), (r"\times", "×"), (r"\pm", "±"), (r"\leq", "≤"), (r"\le", "≤"),
                  (r"\geq", "≥"), (r"\ge", "≥"), (r"\approx", "≈"), (r"\sim", "≈"), (r"\cdot", "×"),
                  (r"\,", " "), (r"\;", " "), (r"\ ", " "), *_GRIEGAS):
        t = t.replace(de, a)
    t = re.sub(r"\^\s*\{?\s*2\s*\}?", "²", t)
    t = re.sub(r"\s*[_^]\s*\{([^{}]*)\}", r" \1", t).replace("{", "").replace("}", "")
    t = re.sub(r"(?<=[\d.])\s+(?=[\d.])", "", t)
    t = re.sub(r"\s+(?=[²)])|(?<=\()\s+", "", t)
    if "\\" in t:
        cuenta["fórmulas que no se pudieron leer"] += 1
        return " fórmula "
    cuenta["fórmulas leídas"] += 1
    return f" {t} "


def texto_limpio(texto, cuenta=None):
    """El texto de un bloque sin lo que no es texto: etiquetas, llamadas de
    nota, enlaces, escapes de Markdown. Sirve igual para mostrar y para leer."""
    cuenta = cuenta if cuenta is not None else Counter()
    if not isinstance(texto, str):
        return ""
    t = html.unescape(texto)
    cuenta["llamadas de nota"] += len(_RE_LLAMADA.findall(t))
    t = _RE_ETIQUETA.sub("", _RE_LLAMADA.sub("", t))
    t = _RE_FORMULA.sub(lambda m: _formula(m, cuenta), t)
    # Tildes que el PDF trae sueltas, al lado de la letra: "Est´evez", "Núnez ˜".
    t = re.sub(r"[´˜¨ˇ˘˙˚¸]", "", t)
    # La "f" de una ligadura que MinerU perdio: de "fi" y "fl" queda un caracter
    # nulo y la otra letra ("speci\x00ically", "re\x00lects"; 3.750 veces en el
    # Palgrave Handbook, 2026-11-02).
    t = re.sub(r"\x00(?=[il])", "f", t).replace("\x00", "")
    # La llamada de una nota que quedo pegada a la palabra: "variedad85." Solo
    # tras cinco letras en minuscula, para no tocar "B12", "CO2" ni "H1N1".
    t, n = re.subn(r"(?<=[a-záéíóúüñ]{5})\d{1,3}(?=[.,;:)\s]|$)", "", t)
    cuenta["llamadas de nota pegadas a la palabra"] += n
    t = re.sub(r"\\([*_#&%$])", r"\1", t)
    t, n = _RE_ENLACE.subn("", t)
    cuenta["enlaces y correos"] += n
    # Rayas: entre cifras son un rango; en el resto, una pausa.
    t = re.sub(r"(?<=\d)\s*[–—]\s*(?=\d)", "-", t)
    t = re.sub(r"\s*[–—]\s*", ", ", t)
    t = re.sub(r"^\s*[•·▪■◦●○]\s*", "", t)
    t = _RE_LETRAS_SUELTAS.sub(lambda m: m.group(0).replace(" ", ""), t)
    t = re.sub(r"\s+", " ", t).strip()
    return re.sub(r"\s+([,;:]|\.(?!\d))", r"\1", t)


# Lineas editoriales que pueden salir una sola vez al pie y no se leen.
_RE_PIE_EDITORIAL = re.compile(
    r"©|copyright|\bdoi\b|https?:|www\.|\bissn\b|\bisbn\b|e-?mail|@|published|publisher|disclaimer"
    r"|publicad[oa]|received|recibid[oa]|licen[cs]|all rights|derechos reservados|\bvol\.|\bpp\.", re.I)


def _palabras_de_pie(texto):
    return re.sub(r"[^a-záéíóúüñ]+", " ", (texto or "").lower()).split()


def pies_que_se_leen(bloques):
    """Los pies de pagina de MinerU que en realidad son texto.

    MinerU decide que un bloque es pie de pagina por donde esta, no por lo que
    dice: un ejemplo centrado al final de una pagina puede salir como pie (en
    "PENSAMIENTO", p. 16, "Si Pedro come hamburguesa..."). Un pie de verdad se
    repite en muchas paginas (el titulo del libro o de la revista) o es una
    linea editorial. Se leen los que no se parecen a ningun otro encabezado o
    pie, tienen al menos cinco palabras y no son editoriales.
    """
    otros = [set(_palabras_de_pie(b.get("text"))) for b in bloques if b.get("type") in ("footer", "header")]
    leer = set()
    for i, b in enumerate(bloques):
        if b.get("type") != "footer":
            continue
        t = b.get("text") or ""
        palabras = _palabras_de_pie(t)
        if len(palabras) < 5 or _RE_PIE_EDITORIAL.search(t):
            continue
        p = set(palabras)
        if sum(1 for o in otros if o and len(p & o) / len(p | o) >= 0.6) <= 1:   # solo se parece a si mismo
            leer.add(i)
    return leer


def encabezados_que_son_titulos(lista):
    """Los encabezados de pagina de MinerU que son el titulo de un capitulo.

    lista es [(tipo, texto, pagina)] con los encabezados ("header") y los pies
    ("footer") del documento; devuelve las posiciones de los que son titulo. En
    un libro, el nombre del capitulo va solo arriba de su primera pagina, donde
    va tambien el encabezado que se repite, y MinerU lo toma por encabezado (en
    Han 2022, 10 de los 11 capitulos). El encabezado de verdad se repite o es
    editorial; el titulo sale una vez. Se toman los de la pagina 2 en adelante
    (en la primera van los de la revista), de 1 a 10 palabras, sin año, sin
    separadores de colofon ("Pensamiento Herder · Fundada por...") y que no
    sean la leyenda de una tabla.
    """
    otros = [set(_palabras_de_pie(t)) for _, t, _ in lista]
    salida = set()
    for k, (tipo, t, pagina) in enumerate(lista):
        if tipo != "header" or pagina <= 1:
            continue
        palabras = _palabras_de_pie(t)
        if not 1 <= len(palabras) <= 10 or not any(len(w) >= 3 for w in palabras):
            continue
        if _RE_PIE_EDITORIAL.search(t) or _RE_ANIO.search(t) or re.search(r"[·|•]", t):
            continue
        if _RE_LEYENDA.match(re.sub(r"\s+", "", t.lower())):
            continue
        p = set(palabras)
        if sum(1 for o in otros if o and len(p & o) / len(p | o) >= 0.6) <= 1:
            salida.add(k)
    return salida


def _encabezados_titulo(bloques):
    """encabezados_que_son_titulos sobre los bloques de MinerU: sus indices."""
    cuales = [i for i, b in enumerate(bloques) if b.get("type") in ("header", "footer")]
    lista = [(bloques[i]["type"], bloques[i].get("text") or "", _pagina(bloques[i])) for i in cuales]
    return {cuales[k] for k in encabezados_que_son_titulos(lista)}


def _titulo_rescatado(texto):
    """El titulo que venia de un encabezado: MinerU baja las versalitas a minusculas."""
    return texto[:1].upper() + texto[1:] if texto.islower() else texto


def _entrada_de_indice(texto):
    """Si un bloque, despues del titulo "Índice", es una linea del indice impreso."""
    return bool(_RE_LIDER.search(texto) or (
        len(texto) < 250 and _RE_ENTRADA_INDICE.match(texto) and not re.search(r"[a-záéíóúñ]{3}\.\s*$", texto)))


def _orden_de_lectura(bloques, subir):
    """Los indices de los bloques, con los de subir al principio de su pagina.

    MinerU deja los encabezados al final de la pagina; el que es titulo de
    capitulo tiene que sonar antes del primer parrafo.
    """
    orden = [i for i in range(len(bloques)) if i not in subir]
    for i in sorted(subir):
        pagina = _pagina(bloques[i])
        pos = next((k for k, j in enumerate(orden) if _pagina(bloques[j]) >= pagina), len(orden))
        orden.insert(pos, i)
    return orden


def _clave(texto):
    """El titulo en minusculas y sin adornos, para compararlo."""
    return texto_limpio(texto).lower().strip(" .:*#")


def _pagina(b):
    try:
        return int(b["page_idx"]) + 1
    except (KeyError, TypeError, ValueError):
        return 1


def _muestra(b):
    """Unas palabras de un bloque que no se lee, para el informe."""
    partes = [b.get("text")]
    for clave in ("table_caption", "image_caption", "table_footnote", "image_footnote", "list_items"):
        v = b.get(clave)
        partes.extend(v if isinstance(v, list) else [])
    t = texto_limpio(" ".join(p for p in partes if isinstance(p, str)))
    return t[:220] + ("..." if len(t) > 220 else "")


def idioma_de(bloques):
    """Espanol o ingles, contando palabras de las que no faltan nunca."""
    t = " ".join(b.get("text") or "" for b in bloques if b.get("type") == "text")[:40000].lower()
    es = len(re.findall(r"\b(?:el|la|los|las|de|que|en|del|por|para|una?)\b", t))
    en = len(re.findall(r"\b(?:the|of|and|to|in|that|for|with|is|was)\b", t))
    return "es" if es >= en else "en"


def _donde_arranca(bloques):
    """(titulo, primer apartado): lo que hay entre los dos es la portada.

    En un articulo, entre el titulo y el resumen van los autores, las
    filiaciones y las palabras clave. Si en las dos primeras paginas no hay
    resumen ni introduccion (una resolucion, un capitulo), no se salta nada.
    """
    titulo = next((i for i, b in enumerate(bloques)
                   if b.get("type") == "text" and b.get("text_level") == 1), -1)
    for i, b in enumerate(bloques):
        if _pagina(b) > 2:
            break
        if b.get("type") == "text" and i > titulo and _RE_ARRANQUE.match(_clave(b.get("text"))):
            return titulo, i
    return None


def leer_documento(bloques, cuenta):
    """Las piezas del documento en orden de lectura.

    Cada pieza es un titulo, un parrafo o algo que no se lee ("omitido").
    Un parrafo que el motor partio entre dos paginas o dos columnas se vuelve
    a unir: el primero no termina en punto y el segundo empieza en minuscula.
    """
    piezas, abierto = [], None
    arranque = _donde_arranca(bloques)
    cortado = saltando = False
    capitulo_corte = None           # el primer numero del titulo que corto ("6" de "6.7. Referencias")
    capitulo_leido = None           # el primer numero del ultimo titulo numerado que se leyo
    pies_texto = pies_que_se_leen(bloques)
    rescatados = _encabezados_titulo(bloques)
    en_indice = False               # entre el titulo "Índice" y el primer bloque que no es del indice
    # El nivel de un capitulo rescatado: el que MinerU les puso a los titulos que siguen.
    primero = min(rescatados, default=len(bloques))
    niveles = Counter(b["text_level"] for b in bloques[primero:] if isinstance(b.get("text_level"), int))
    nivel_rescatado = niveles.most_common(1)[0][0] if niveles else 1

    def omitir(clase, b):
        piezas.append({"tipo": "omitido", "clase": clase, "texto": _muestra(b), "pagina": _pagina(b)})

    def parrafo(texto, i):
        nonlocal abierto
        if abierto and not _RE_TERMINA.search(abierto["texto"]) and texto[:1].islower():
            abierto["fuentes"].append((len(abierto["texto"]) + 1, i))
            abierto["texto"] += " " + texto
            return
        abierto = {"tipo": "parrafo", "texto": texto, "fuentes": [(0, i)]}
        piezas.append(abierto)

    for i in _orden_de_lectura(bloques, rescatados):
        b = bloques[i]
        tipo = b.get("type")
        if i in pies_texto or i in rescatados:
            tipo = "text"
        if tipo in NO_SE_LEE:
            omitir(NO_SE_LEE[tipo], b)
            continue
        if tipo == "list":
            items = [t for t in (b.get("list_items") or []) if isinstance(t, str) and t.strip()]
            if en_indice and items and all(_entrada_de_indice(texto_limpio(t)) for t in items):
                omitir(INDICE_LIBRO, b)
                continue
            en_indice = False
            if cortado or b.get("sub_type") == "ref_text":
                omitir(REFERENCIAS, b)
            elif saltando:
                omitir(ADMINISTRATIVO, b)
            else:
                for item in b.get("list_items") or []:
                    t = texto_limpio(item, cuenta)
                    if t:
                        abierto = None
                        parrafo(t, i)
                abierto = None
            continue
        if tipo != "text":
            omitir(str(tipo), b)
            continue
        texto = texto_limpio(b.get("text"), cuenta)
        if not texto:
            # Cuando un parrafo sigue en la otra columna o en la otra pagina, MinerU
            # pega todo su texto en el primer bloque y deja este vacio. Su recuadro
            # sirve para encontrar esas frases en el PDF y resaltarlas donde estan.
            if abierto is not None and b.get("bbox") and not (cortado or saltando):
                abierto.setdefault("continuaciones", []).append(i)
            continue
        titulo = (bool(b.get("text_level")) or i in rescatados) and len(texto) < 200
        if titulo:
            clave = _clave(b.get("text"))
            numero = _RE_PRIMER_NUMERO.match(clave)
            numero = int(numero.group(1)) if numero and not _RE_ANIO.search(clave) else None
            if _RE_FIN.fullmatch(clave):
                if not cortado:
                    # "References" sin numero, al final de "1. The Evolution...":
                    # cuenta el capitulo que se venia leyendo, y "2. Defining
                    # Mindfulness" vuelve a leer (2026-11-02, el Palgrave se
                    # quedaba en la pagina 71 de 958).
                    capitulo_corte = numero if numero is not None else capitulo_leido
                cortado = True
            elif cortado and (_RE_CAPITULO.match(clave) or (
                    numero is not None and capitulo_corte is not None and numero > capitulo_corte)):
                cortado = False     # empieza otro capitulo
            saltando = bool(_RE_ADMIN.fullmatch(clave))
            en_indice = bool(_RE_TITULO_INDICE.fullmatch(clave))
        elif en_indice and not _entrada_de_indice(texto):
            en_indice = False
        if cortado:
            omitir(REFERENCIAS, b)
        elif saltando:
            omitir(ADMINISTRATIVO, b)
        elif en_indice or len(_RE_LIDER.findall(b.get("text") or "")) >= 3:
            omitir(INDICE_LIBRO, b)
        elif arranque and arranque[0] < i < arranque[1]:
            omitir(PORTADA, b)
        elif titulo:
            abierto = None
            if numero is not None:
                capitulo_leido = numero
            if i in rescatados:
                piezas.append({"tipo": "titulo", "texto": _titulo_rescatado(texto), "fuentes": [(0, i)],
                               "nivel": nivel_rescatado})
            else:
                piezas.append({"tipo": "titulo", "texto": texto, "fuentes": [(0, i)], "nivel": b.get("text_level")})
        else:
            parrafo(texto, i)
    return piezas


# ----------------------------------------------------------------------
#  Citas
# ----------------------------------------------------------------------
def es_cita(parte):
    """Dice si lo que hay entre dos punto y coma de un parentesis es una cita."""
    p = parte.strip()
    if not p:
        return False
    if _RE_SOLO_ANIO.fullmatch(p) or _RE_SIN_FECHA.search(p):
        return True
    return any(m.group(1).lower() not in _MESES for m in _RE_AUTOR_ANIO.finditer(p))


def tramos_de_cita(frase):
    """Los pedazos de la frase que son citas, y los parentesis dudosos.

    Devuelve ([(inicio, fin), ...], [texto, ...]). En "(n = 45; Beck, 1979)"
    solo se va la cita y queda "(n = 45)". Un parentesis con un ano que no
    tiene forma de cita, como "(desde enero de 2020)", se deja y se devuelve
    en la segunda lista para que el informe lo muestre.
    """
    tramos = [m.span() for m in _RE_CORCHETE.finditer(frase)]
    dudas = []
    for m in _RE_PARENTESIS.finditer(frase):
        partes, pos = [], m.start(1)
        for trozo in m.group(1).split(";"):
            partes.append((pos, pos + len(trozo)))
            pos += len(trozo) + 1
        son = [es_cita(frase[a:b]) for a, b in partes]
        if all(son):
            tramos.append(m.span())
        elif any(son):
            for k, ((a, b), cita) in enumerate(zip(partes, son)):
                if cita:
                    tramos.append((a - 1, b) if k else (a, min(b + 1, m.end(1))))
        elif _RE_ANIO.search(m.group(1)):
            dudas.append(m.group(0))
    unidos = []
    for a, b in sorted(tramos):
        if unidos and a <= unidos[-1][1]:
            unidos[-1] = (unidos[-1][0], max(b, unidos[-1][1]))
        else:
            unidos.append((a, b))
    return unidos, dudas


# ----------------------------------------------------------------------
#  Frases y texto para la voz
# ----------------------------------------------------------------------
def frases_de(texto):
    """Donde empieza y termina cada frase: [(inicio, fin), ...]."""
    cortes, ini = [], 0
    for m in _RE_CORTE.finditer(texto):
        if _RE_NO_CORTA.search(texto[ini:m.start()]):
            continue
        cortes.append((ini, m.end(1)))
        ini = m.end()
    cortes.append((ini, len(texto)))
    return [(a, b) for a, b in cortes if texto[a:b].strip()]


def _sin_gritar(m):
    """Pasa a minusculas lo que esta en mayusculas por ser titulo, no sigla.

    "ARTICULO SEXTO" o "CONSIDERANDO" se leen mejor como palabras corrientes.
    Una sigla se reconoce por corta: si ninguna palabra del tramo llega a
    seis letras ("PTSD, ADHD", "VR"), se deja como esta para que se deletree.
    """
    tramo = m.group(0)
    if not any(len(w) >= 6 for w in re.findall(r"[^\W\d_]+", tramo)):
        return tramo
    return re.sub(r"(^|[.!?]\s+)([^\W\d_])", lambda n: n.group(1) + n.group(2).upper(), tramo.lower())


def texto_de_voz(frase, tramos, idioma):
    """La frase tal como se le pasa a la voz: sin citas y con los signos dichos."""
    partes, pos = [], 0
    for a, b in tramos:
        partes.append(frase[pos:a])
        pos = b
    t = "".join(partes) + frase[pos:]
    t = re.sub(r"(?<=\s)\*(?=\s)", POR[idioma], t).replace("*", "")
    for signo, dicho in SIGNOS[idioma].items():
        t = t.replace(signo, dicho)
    for patron, dicho in DICHO[idioma]:
        t = re.sub(patron, dicho, t, flags=re.I)
    t = re.sub(r"(?<=\w)/(?=\w)", " ", t)
    t = re.sub(r"\s/\s*", ENTRE[idioma], t)
    t = _RE_EN_MAYUSCULAS.sub(_sin_gritar, t)
    t = re.sub(r"\(\s*\)|\[\s*\]", "", t)
    t = re.sub(r"\(\s+", "(", t)
    t = re.sub(r"\s+([,;:)]|\.(?!\d))", r"\1", t)     # el punto de ".05" no es de cierre
    t = re.sub(r"\s{2,}", " ", t).strip(" ,;:")
    return t if re.search(r"\w", t) else ""


def poner_frases(piezas, bloques, idioma):
    """Parte cada titulo y cada parrafo en frases, con su cita y su sitio."""
    for p in piezas:
        if p["tipo"] == "omitido":
            continue
        p["frases"] = []
        # Donde esta el parrafo en el PDF, en orden de lectura: sus bloques y los
        # bloques vacios donde sigue (ver leer_documento).
        indices = sorted({i for _, i in p["fuentes"]} | set(p.get("continuaciones", [])))
        p["zonas"] = [(_pagina(bloques[i]), bloques[i]["bbox"]) for i in indices if bloques[i].get("bbox")]
        cortes = [(0, len(p["texto"]))] if p["tipo"] == "titulo" else frases_de(p["texto"])
        for a, b in cortes:
            frase = p["texto"][a:b].strip()
            tramos, dudas = ([], []) if p["tipo"] == "titulo" else tramos_de_cita(frase)
            origen = [i for desde, i in p["fuentes"] if desde <= a][-1]
            voz = texto_de_voz(frase, tramos, idioma)
            if p["tipo"] == "titulo":
                # "2.1. Search strategy" se dice "Search strategy".
                voz = re.sub(r"^\d+(?:\.\d+)*\.?\s+(?=\D)", "", voz)
            p["frases"].append({
                "texto": frase, "tramos": tramos, "dudas": dudas, "voz": voz,
                "pagina": _pagina(bloques[origen]), "caja": bloques[origen].get("bbox"),
            })


def trozos(texto, tope=300):
    """Parte una frase larga en pedazos que el modelo alcance a decir enteros.

    Kokoro no pasa de 510 fonemas por tirada y fuera del ingles no parte solo:
    lo que sobra se pierde. Se corta en la ultima coma o punto y coma que quepa.
    """
    salida, resto = [], texto
    while len(resto) > tope:
        corte = max(resto.rfind(s, 0, tope) for s in ("; ", ": ", ", "))
        if corte < tope // 3:
            corte = resto.rfind(" ", 0, tope)
        if corte <= 0:
            corte = tope - 1
        salida.append(resto[:corte + 1].strip())
        resto = resto[corte + 1:]
    salida.append(resto.strip())
    return [t for t in salida if t]


# ----------------------------------------------------------------------
#  Voz
# ----------------------------------------------------------------------
def sintetizar(piezas, idioma, voz, acento, velocidad, tope, avisar=print, progreso=None):
    """Dice las frases con Kokoro y anota en cada una cuando empieza y termina.

    Usa por defecto `kokoro-onnx` (ONNX Runtime, sin PyTorch) cuando está
    disponible, y conserva el respaldo en PyTorch si el entorno lo prefiere.
    Devuelve (audio, piezas usadas, segundos que tardo). Con tope (en
    segundos) se detiene al terminar el parrafo en que lo pasa. A progreso,
    si se da, se le va pasando que parte va hecha, de 0 a 1.
    """
    preferencia = os.environ.get("AUDIOLECTOR_VOZ_BACKEND", "auto").strip().lower()
    if preferencia != "pytorch":
        try:
            import motor_onnx as MO
            if MO.disponible_voz():
                return MO.sintetizar_onnx(
                    piezas,
                    idioma=idioma,
                    voz=voz,
                    acento=acento,
                    velocidad=velocidad,
                    tope=tope,
                    trozos_fn=trozos,
                    problema_cls=Problema,
                    avisar=avisar,
                    progreso=progreso,
                )
        except ImportError:
            pass

    os.environ.setdefault("HF_HOME", str(MODELOS))
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    # Con el modelo y la voz ya en disco no se sale a internet para nada.
    cache = Path(os.environ["HF_HOME"]) / "hub" / ("models--" + REPO.replace("/", "--")) / "snapshots"
    if any(cache.glob(f"*/voices/{voz}.pt")) and any(cache.glob("*/*.pth")):
        os.environ.setdefault("HF_HUB_OFFLINE", "1")
    avisar("Cargando el motor de voz...")
    import warnings
    warnings.filterwarnings("ignore")
    import numpy as np
    from kokoro import KPipeline

    # La primera letra de la voz dice su idioma: e, espanol; a y b, ingles de
    # Estados Unidos y britanico.
    tubo = KPipeline(lang_code=voz[0] if voz[:1] in "abe" else CODIGO[idioma], repo_id=REPO)
    if idioma == "es" and acento == "latino":
        # Sin esto la z y la c suenan como en Espana.
        from misaki import espeak
        tubo.g2p = espeak.EspeakG2P(language="es-419")

    audio, largo, usadas = [], 0, []
    letras = sum(len(f["voz"]) for p in piezas if p["tipo"] != "omitido" for f in p["frases"]) or 1
    dichas = 0
    t0 = time.time()

    def callar(segundos):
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
            for parte in ([f["voz"]] if idioma == "en" else trozos(f["voz"])):
                for r in tubo(parte, voice=voz, speed=velocidad, split_pattern=None):
                    if r.audio is not None:
                        ondas.append(r.audio.detach().cpu().numpy())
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
            # Lo que se salto justo despues (la nota al pie de esa pagina) tambien cuenta.
            for q in piezas[n + 1:]:
                if q["tipo"] != "omitido":
                    break
                usadas.append(q)
            break
    if not audio:
        raise Problema("No quedó nada que leer en ese tramo.")
    return np.concatenate(audio), usadas, time.time() - t0


# Muestras de cada voz, para elegirla en la ventana antes de leer. Las de
# espanol se graban con los dos acentos (cambia la z y la c).
MUESTRAS = Path(
    os.environ.get("AUDIOLECTOR_MUESTRAS")
    or (DATOS_USUARIO / "muestras_voz" if FROZEN else AQUI / "muestras_voz")
)
TEXTO_MUESTRA = {
    "es": "Hola. Así suena esta voz al leer un texto académico: la memoria de trabajo nos permite mantener "
          "y usar información durante unos pocos segundos.",
    "en": "Hello. This is how this voice sounds reading an academic text: working memory lets us hold and use "
          "information for a few seconds.",
}


def archivo_de_muestra(voz, acento="latino", carpeta=None):
    carpeta = Path(carpeta) if carpeta else MUESTRAS
    return carpeta / (f"{voz}_{acento}.wav" if voz.startswith("e") else f"{voz}.wav")


def hacer_muestras(pedidas, carpeta=None, avisar=print):
    """Graba la muestra de cada (voz, acento) de pedidas que todavia no exista.

    Es un WAV corto (unos 10 s) porque la ventana lo reproduce con winsound,
    que solo sabe WAV. Devuelve las rutas.
    """
    import soundfile as sf
    hechas = []
    for voz, acento in pedidas:
        ruta = archivo_de_muestra(voz, acento, carpeta)
        if not ruta.is_file():
            idioma = "es" if voz.startswith("e") else "en"
            piezas = [{"tipo": "parrafo", "frases": [{"voz": TEXTO_MUESTRA[idioma]}]}]
            audio, _, _ = sintetizar(piezas, idioma, voz, acento, 1.0, 0, avisar=lambda *_: None)
            ruta.parent.mkdir(parents=True, exist_ok=True)
            temporal = ruta.with_name(ruta.stem + ".tmp.wav")
            sf.write(str(temporal), audio, FRECUENCIA, subtype="PCM_16")
            os.replace(temporal, ruta)
            avisar(f"muestra: {ruta.name}")
        hechas.append(ruta)
    return hechas


# ----------------------------------------------------------------------
#  Del documento a la carpeta convertida
# ----------------------------------------------------------------------
class Problema(Exception):
    """Algo que hay que decirle a la persona tal cual, sin traza."""


_HIJOS = set()


class _SinConsola:
    """El subprocess que usa convertir.py, con dos cambios: no abre una consola
    negra por cada llamada y deja anotado el proceso, para poder matarlo.

    Si la ventana se cierra a media conversion y nadie mata al motor, se queda
    vivo ocupando la tarjeta grafica (le paso a la app de MinerU).
    """

    def __getattr__(self, nombre):
        return getattr(subprocess, nombre)

    @staticmethod
    def run(cmd, capture_output=False, timeout=None, **k):
        if os.name == "nt":
            k.setdefault("creationflags", 0x08000000)       # CREATE_NO_WINDOW
        if capture_output:
            k["stdout"] = k["stderr"] = subprocess.PIPE
        with subprocess.Popen(cmd, **k) as p:
            _HIJOS.add(p)
            try:
                salida, error = p.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                p.kill()
                raise
            finally:
                _HIJOS.discard(p)
        return subprocess.CompletedProcess(cmd, p.returncode, salida, error)


def matar_hijos():
    """Mata el motor de MinerU si esta corriendo, con todo lo que haya lanzado."""
    for p in list(_HIJOS):
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True,
                           creationflags=0x08000000)
        else:
            p.kill()


def _nada(*_, **__):
    pass


LARGO_CARPETA = 100      # letras del nombre de la carpeta de una conversion por partes (OneDrive no sube rutas muy largas)


def nombre_de_conversion(doc):
    nombre = Path(doc).stem.strip() or "documento"
    return nombre if len(nombre) <= LARGO_CARPETA else nombre[:LARGO_CARPETA].rstrip(" .,_-")


def _sin_memoria(lineas):
    # 1455: Windows sin memoria virtual (RAM + archivo de paginacion) al cargar el modelo (2026-10-18).
    return any(re.search(r"MemoryError|out of memory|OutOfMemory|os error 1455|archivo de paginaci|paging file is too small", x, re.I) for x in lineas)


def _convertir_con_mineru(doc, avisar, eventos=_nada):
    """Convierte un documento con el motor de _MinerU: (su carpeta, motor que sirvio).

    Usa convertir.py tal como esta, sin tocarlo: prueba el motor de mas
    calidad y, si no cabe en la tarjeta, baja al siguiente. Un PDF largo (desde
    mineru_partes.UMBRAL paginas) se convierte por partes y se une: de una vez,
    los motores de calidad se quedan sin memoria (un libro de 459 paginas,
    2026-10-18).
    """
    motor, lineas = [], []

    def log(msg=""):
        texto = str(msg).strip()
        if texto:
            avisar(texto)
            lineas.append(texto)
            if texto.startswith("-> OK con"):
                motor.append(texto.split()[-1])

    sys.path.insert(0, str(MINERU))
    try:
        import convertir as M
    except ImportError:
        raise Problema("No encuentro _MinerU/convertir.py al lado de la carpeta Audiolector. "
                       "Sin MinerU solo puedo leer carpetas ya convertidas.") from None
    M.subprocess = _SinConsola()
    M.log = log
    try:
        base = M.comando_mineru()
    except SystemExit:
        raise Problema("No encuentro el motor de MinerU (C:\\Herramientas\\mineru4). "
                       "Abre la app de MinerU una vez para comprobar que funciona.") from None
    destino = CONVERTIDOS
    destino.mkdir(exist_ok=True)
    cuda = M.hay_cuda(base)
    try:
        from destilario import partes as MP
    except ImportError:
        import mineru_partes as MP
    total = MP.contar_paginas(doc) if Path(doc).suffix.lower() == ".pdf" else 0
    if total:
        # Un PDF va siempre con la maxima calidad, nunca con una menor (Samuel,
        # 2026-10-18). Si no cabe, se parte mas chico; no se baja de calidad.
        M.BACKENDS = [MAXIMA]
        return _convertir_por_partes(M, MP, base, doc, destino, total, cuda, avisar, eventos, motor, lineas)
    md = M.convertir_uno(base, doc, destino, None, None, solo_utiles=True, cuda=cuda)
    if not md:
        raise _no_convertido(lineas)
    return md.parent, (motor[-1] if motor else "")


MEMORIA_JUSTA = 3.0     # GB libres: con menos, la maxima calidad no alcanza a cargar su modelo


def memoria_libre():
    """GB de memoria del PC libres ahora, o None si no se pudo saber."""
    if os.name != "nt":
        return None
    import ctypes

    class Estado(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    e = Estado()
    e.dwLength = ctypes.sizeof(Estado)
    try:
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(e)):
            return e.ullAvailPhys / 1024 ** 3
    except (AttributeError, OSError):
        pass
    return None


def _no_convertido(lineas, parte="", libre=None):
    """El aviso cuando MinerU no convierte. La maxima calidad a veces se cae sin
    decir por que al cargar su modelo ("Convert to turbomind format"): con poca
    memoria libre es eso (2026-10-18, un guion de 29 paginas con 1,6 GB libres)."""
    libre = memoria_libre() if libre is None else libre
    poca = libre is not None and libre < MEMORIA_JUSTA
    if _sin_memoria(lineas) or poca:
        cuanto = f" (quedan {_coma(libre)} GB libres de memoria en el PC; necesita unos {_coma(MEMORIA_JUSTA)})" if poca else ""
        return Problema(f"A MinerU no le alcanzó la memoria{parte}{cuanto}. Cierra lo que no estés usando "
                        "(otras sesiones de Claude, pestañas del navegador) o pausa OneDrive, y vuelve a intentarlo.")
    return Problema(f"MinerU no pudo convertir este documento{parte}. Pasa con archivos dañados o "
                    "protegidos con contraseña.")


MAXIMA = "advanced"
PARTE_MINIMA = 10       # paginas: si ni asi cabe con la maxima calidad, se avisa


def _convertir_por_partes(M, MP, base, doc, destino, total, cuda, avisar, eventos, motor, lineas):
    """Convierte el PDF por tramos con la maxima calidad y une todo en una sola conversion.

    Un PDF corto es un solo tramo. Un tramo que no cabe en la memoria se parte
    en dos y se vuelve a intentar, hasta PARTE_MINIMA paginas; nunca se baja a
    un motor de menos calidad.
    """
    with tempfile.TemporaryDirectory(prefix="mnru_partes_") as tmp:
        tmp = Path(tmp)
        pendientes = MP.tramos(total) if total >= MP.UMBRAL else [(0, total)]
        if len(pendientes) > 1:
            avisar(f"Documento largo ({total} páginas): lo convierto en {len(pendientes)} partes, con la "
                   "máxima calidad, y las uno.")
        hechas, t0, hechas_pag = [], time.time(), 0
        while pendientes:
            a, b = pendientes.pop(0)
            falta = ""
            if hechas_pag:
                resto = (time.time() - t0) / hechas_pag * (total - hechas_pag)
                falta = f"; faltan unos {max(1, round(resto / 60))} min"
            if total >= MP.UMBRAL:
                eventos("paso", paso="convertir", estado="empieza",
                         detalle=f"Páginas {a + 1} a {b} de {total}{falta}")
                avisar(f"Páginas {a + 1} a {b} de {total}")
            ruta = MP.extraer(doc, a, b, tmp / "pdf" / f"p{a:04d}_{b:04d}.pdf") if (a, b) != (0, total) else Path(doc)
            ya = len(lineas)
            md = M.convertir_uno(base, ruta, tmp / "conv", None, None, solo_utiles=True, cuda=cuda)
            if md:
                hechas.append((md.parent, a))
                hechas_pag += b - a
                continue
            if _sin_memoria(lineas[ya:]) and b - a > PARTE_MINIMA:
                medio = a + (b - a) // 2
                avisar(f"Las páginas {a + 1} a {b} no cupieron en la memoria: las parto en dos.")
                pendientes[:0] = [(a, medio), (medio, b)]
                continue
            if _sin_memoria(lineas[ya:]):
                raise Problema(f"Ni {b - a} páginas ({a + 1} a {b}) cupieron en la memoria con la máxima calidad. "
                               "Cierra programas que no estés usando y vuelve a intentarlo.")
            raise _no_convertido(lineas[ya:], f" (páginas {a + 1} a {b})" if total >= MP.UMBRAL else "")
        hechas.sort(key=lambda x: x[1])
        nombre = nombre_de_conversion(doc)
        final = destino / nombre
        n = 2
        while final.exists() and any(final.iterdir()):
            final = destino / f"{nombre}_{n}"
            n += 1
        avisar("Uniendo las partes...")
        md = MP.unir(hechas, final, nombre)
    avisar(f"Convertido con la máxima calidad en {_reloj(time.time() - t0)}"
           + (f", en {len(hechas)} partes" if len(hechas) > 1 else "") + f": {final}")
    return md.parent, (motor[-1] if motor else "")


def carpeta_de(entrada, avisar=print, reusar=True, eventos=_nada, motor_pdf="auto", idioma_ocr="latin"):
    """(carpeta convertida, PDF) de lo que le den: una carpeta o un documento.

    A un documento que ya tiene al lado su carpeta convertida no se le repite
    la conversion; tampoco al que ya se convirtio aqui antes. Lo nuevo se
    convierte en convertidos/.
    """
    entrada = Path(entrada).resolve()      # rutas enteras: visor_datos.json las guarda
    if entrada.is_dir():
        if not any(entrada.glob("*_content_list.json")):
            raise Problema(f"La carpeta {entrada.name} no es de un documento convertido: "
                           "le falta el archivo que termina en _content_list.json.")
        eventos("paso", paso="convertir", estado="omitido", detalle="Ya estaba convertido")
        return entrada, buscar_pdf(entrada)
    if not entrada.is_file():
        raise Problema(f"No existe: {entrada}")
    ext = entrada.suffix.lower()
    if ext not in DOCUMENTOS:
        raise Problema(f"No sé leer archivos {entrada.suffix or 'sin extensión'}. "
                       "Sirven PDF, Word, PowerPoint, Excel e imágenes.")
    pdf = entrada if ext == ".pdf" else None
    if reusar:
        nombre = entrada.stem.strip() or "documento"
        for vieja in (entrada.with_suffix(""), CONVERTIDOS / nombre, CONVERTIDOS / nombre_de_conversion(entrada)):
            if vieja.is_dir() and any(vieja.glob("*_content_list.json")):
                avisar("Este documento ya estaba convertido. Uso esa conversión.")
                eventos("paso", paso="convertir", estado="omitido", detalle="Ya estaba convertido")
                return vieja, pdf or buscar_pdf(vieja)

    try:
        import motor_onnx as MO
    except ImportError:
        MO = None

    modo = (motor_pdf or "auto").strip().lower()
    puede_onnx = MO is not None and MO.disponible_pdf() and ext in (".pdf", ".docx", ".png", ".jpg", ".jpeg")
    puede_mineru = MO.mineru_disponible(MINERU) if MO is not None else (MINERU / "convertir.py").is_file()

    usar_onnx = False
    if modo == "onnx":
        if not puede_onnx:
            raise Problema(
                "El motor integrado ONNX no puede leer este tipo de archivo o no está instalado en este entorno."
            )
        usar_onnx = True
    elif modo == "mineru":
        usar_onnx = False
    else:
        # auto: prefiere ONNX integrado para PDF/imagen/DOCX; usa MinerU si existe para PPTX/XLSX o respaldo.
        usar_onnx = puede_onnx or not puede_mineru

    t0 = time.time()
    if usar_onnx and MO is not None:
        avisar("Analizando el documento con el motor integrado (ONNX)...")
        eventos("paso", paso="convertir", estado="empieza", detalle="En el procesador, sin tarjeta gráfica")
        carpeta, pdf_onnx, motor = MO.convertir_con_onnx(
            entrada,
            CONVERTIDOS,
            nombre_de_conversion(entrada),
            avisar=avisar,
            eventos=eventos,
            idioma_ocr=idioma_ocr,
            problema_cls=Problema,
        )
        eventos("paso", paso="convertir", estado="listo",
                detalle=f"Listo en {_reloj(time.time() - t0)}, con {CALIDADES.get(motor, 'ONNX')}")
        return carpeta, pdf or pdf_onnx

    avisar("Convirtiendo el documento con MinerU. Suele tardar de 1 a 3 minutos...")
    eventos("paso", paso="convertir", estado="empieza", detalle="De 1 a 3 minutos, con la tarjeta gráfica")
    carpeta, motor = _convertir_con_mineru(entrada, avisar, eventos)
    eventos("paso", paso="convertir", estado="listo",
            detalle=f"Listo en {_reloj(time.time() - t0)}, con {CALIDADES.get(motor, 'MinerU')}")
    return carpeta, pdf


# ----------------------------------------------------------------------
#  Paginas del PDF
# ----------------------------------------------------------------------
def buscar_pdf(carpeta):
    """El PDF del documento: el original si esta al lado, o el que deja MinerU."""
    for candidato in (carpeta.parent / (carpeta.name + ".pdf"),
                      *sorted(carpeta.glob("*_origin.pdf")), *sorted(carpeta.glob("*_layout.pdf"))):
        if candidato.is_file():
            return candidato
    return None


def paginas_jpeg(pdf, cuales, ancho=1000, calidad=72):
    """{pagina: (JPEG, ancho, alto)} de las paginas pedidas, ancho en pixeles."""
    import pymupdf
    salida = {}
    with pymupdf.open(pdf) as doc:
        for n in sorted(cuales):
            if 1 <= n <= len(doc):
                pag = doc[n - 1]
                z = ancho / pag.rect.width
                pix = pag.get_pixmap(matrix=pymupdf.Matrix(z, z))
                salida[n] = (pix.tobytes("jpeg", jpg_quality=calidad), pix.width, pix.height)
    return salida


def paginas_webp(pdf, cuales, ancho=1400, calidad=68):
    """{pagina: (WebP, ancho, alto)} de las paginas pedidas.

    Para texto academico sobre fondo blanco, WebP a 1400 px pesa ~55-60 % menos
    que JPEG a 1600 px manteniendo la misma nitidez (soportado por iOS 14+ y Android).
    """
    import pymupdf
    from PIL import Image, features
    if not features.check("webp"):
        return None
    salida = {}
    with pymupdf.open(pdf) as doc:
        for n in sorted(cuales):
            if 1 <= n <= len(doc):
                pag = doc[n - 1]
                z = ancho / pag.rect.width
                pix = pag.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=False)
                im = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                buf = io.BytesIO()
                im.save(buf, "WEBP", quality=calidad, method=4)
                salida[n] = (buf.getvalue(), pix.width, pix.height)
    return salida


def paginas_en_imagen(pdf, cuales, ancho=1000):
    """{pagina: JPEG en base64} de las paginas pedidas."""
    return {n: base64.b64encode(jpg).decode("ascii") for n, (jpg, _, _) in paginas_jpeg(pdf, cuales, ancho).items()}


def _normal(texto):
    """Solo letras y cifras, sin tildes y en minusculas. Asi se compara el texto
    de MinerU con el del PDF sin que estorben los guiones de fin de renglon, las
    ligaduras (la "fi" de una sola pieza) ni los espacios."""
    t = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in t.lower() if c.isalnum() and not unicodedata.combining(c))


def _palabras_de_pagina(doc, n):
    """Las palabras de una pagina: (caja en milesimas, texto normalizado, renglon)."""
    if not 1 <= n <= len(doc):
        return []
    pag = doc[n - 1]
    ancho, alto = pag.rect.width or 1, pag.rect.height or 1
    salida = []
    for x0, y0, x1, y1, texto, bloque, linea, _ in pag.get_text("words"):
        norma = _normal(texto)
        if norma:
            salida.append(((x0 / ancho * 1000, y0 / alto * 1000, x1 / ancho * 1000, y1 / alto * 1000),
                           norma, (bloque, linea)))
    return salida


def _zona(palabras, caja, margen=4, pagina=1, region=0):
    """Las palabras que caen dentro de un recuadro, pegadas en una sola cadena.

    Cada palabra lleva su pagina y su region (el numero de recuadro dentro del
    parrafo), para saber despues donde quedo cada frase.
    """
    x0, y0, x1, y1 = caja
    dentro = [(c, norma, (pagina, region) + tuple(renglon), pagina, region) for c, norma, renglon in palabras
              if x0 - margen <= (c[0] + c[2]) / 2 <= x1 + margen and y0 - margen <= (c[1] + c[3]) / 2 <= y1 + margen]
    cadena, duenos = [], []
    for i, palabra in enumerate(dentro):
        cadena.append(palabra[1])
        duenos.extend([i] * len(palabra[1]))
    return {"cadena": "".join(cadena), "duenos": duenos, "palabras": dentro, "cursor": 0}


def _juntar(zonas):
    """Una sola zona con las de varios recuadros, en orden de lectura."""
    junta = {"cadena": "", "duenos": [], "palabras": [], "cursor": 0}
    for z in zonas:
        base = len(junta["palabras"])
        junta["cadena"] += z["cadena"]
        junta["duenos"] += [base + i for i in z["duenos"]]
        junta["palabras"] += z["palabras"]
    return junta


def _ubicar(zona, objetivo):
    """Donde esta el texto objetivo dentro de la zona: {pagina, region, lineas}.

    Busca el comienzo con trozos cada vez mas cortos, por si MinerU y el PDF
    difieren en alguna letra (una llamada de nota, por ejemplo), y el final
    igual. Las frases de un parrafo se buscan en orden: cada una desde donde
    termino la anterior. lineas son los renglones (cajas en milesimas) de la
    pagina donde empieza la frase; si sigue en la pagina siguiente, esa parte
    no se marca.
    """
    cadena = zona["cadena"]
    if len(objetivo) < 3 or not cadena:
        return None
    ini = None
    minimo = min(8, len(objetivo))       # un titulo corto ("Anexo 2") se busca entero
    for desde in (zona["cursor"], 0):
        for corte in (0, 6, 14):
            for largo in (30, 18, 10):
                trozo = objetivo[corte:corte + largo]
                if len(trozo) < minimo:
                    continue
                pos = cadena.find(trozo, desde)
                if pos >= 0:
                    ini = max(0, pos - corte)
                    break
            if ini is not None:
                break
        if ini is not None:
            break
    if ini is None:
        return None
    fin = None
    for largo in (30, 18, 10):
        cola = objetivo[-largo:]                 # en una frase corta, mas corta que largo
        pos = cadena.find(cola, ini)
        if pos >= 0 and pos + len(cola) - ini <= len(objetivo) * 1.5 + 20:
            fin = pos + len(cola)
            break
    if fin is None:
        fin = min(len(cadena), ini + max(1, len(objetivo) - 2))     # mejor quedarse corto que tomar la palabra de la siguiente
    zona["cursor"] = fin
    usadas = [zona["palabras"][i] for i in sorted(set(zona["duenos"][ini:fin]))]
    if not usadas:
        return None
    pagina, region = usadas[0][3], usadas[0][4]
    renglones = {}
    for caja, _, linea, pag, reg in usadas:
        if pag != pagina:
            continue
        r = renglones.setdefault(linea, [reg] + list(caja))
        r[1], r[2] = min(r[1], caja[0]), min(r[2], caja[1])
        r[3], r[4] = max(r[3], caja[2]), max(r[4], caja[3])
    # Un renglon a la vista puede venir partido en dos (una cursiva, una cita): se
    # juntan, pero solo dentro del mismo recuadro, para no unir dos columnas.
    juntos = []
    for r in sorted(renglones.values(), key=lambda r: (r[0], r[2], r[1])):
        if juntos:
            u = juntos[-1]
            if u[0] == r[0] and min(u[4], r[4]) - max(u[2], r[2]) > 0.5 * min(u[4] - u[2], r[4] - r[2]):
                u[1], u[2], u[3], u[4] = min(u[1], r[1]), min(u[2], r[2]), max(u[3], r[3]), max(u[4], r[4])
                continue
        juntos.append(r)
    # La caja de una palabra incluye el aire de la letra, y la de un renglon pisa la
    # del siguiente: se reparte la franja compartida para que el resaltado no se encime.
    for a, b in zip(juntos, juntos[1:]):
        if a[0] == b[0] and a[4] > b[2]:
            a[4] = b[2] = (a[4] + b[2]) / 2
    lineas = [[round(r[1] - 1, 1), round(r[2] - 0.5, 1), round(r[3] + 1, 1), round(r[4] + 0.5, 1)] for r in juntos]
    return {"pagina": pagina, "region": region, "lineas": lineas}


def lineas_de_frases(piezas, pdf):
    """Le pone a cada frase leida los renglones que ocupa en la pagina.

    Con eso el visor resalta justo la frase que suena y no el parrafo entero.
    Las frases de cada parrafo se buscan, en orden, entre las palabras del PDF
    que caen en los recuadros del parrafo (los dos, si sigue en otra columna o
    en otra pagina). Cuando se encuentra, la frase toma la pagina y el recuadro
    donde de verdad esta. Si no (un PDF escaneado no trae texto), se queda sin
    renglones y el visor marca su parrafo.
    """
    if not pdf:
        return
    import pymupdf
    try:
        doc = pymupdf.open(pdf)
    except Exception:
        return
    with doc:
        palabras = {}
        for p in piezas:
            if p["tipo"] == "omitido":
                continue
            frases = [f for f in p["frases"] if "ini" in f]
            # Lecturas de antes de que existieran las zonas: los recuadros de sus frases.
            zonas = p.get("zonas") or list(dict.fromkeys(
                (f["pagina"], tuple(f["caja"])) for f in frases if f.get("caja") and f.get("pagina")))
            if not frases or not zonas:
                continue
            partes = []
            for k, (n, caja) in enumerate(zonas):
                if n not in palabras:
                    palabras[n] = _palabras_de_pagina(doc, n)
                partes.append(_zona(palabras[n], caja, pagina=n, region=k))
            zona = _juntar(partes)
            for f in frases:
                hallado = _ubicar(zona, _normal(f["texto"]))
                if hallado and hallado["lineas"]:
                    f["lineas"] = hallado["lineas"]
                    f["pagina"] = hallado["pagina"]
                    f["caja"] = list(zonas[hallado["region"]][1])
                else:
                    f.pop("lineas", None)


# ----------------------------------------------------------------------
#  Informe
# ----------------------------------------------------------------------
def _coma(numero):
    """Un numero con una cifra decimal como mucho, y coma."""
    return f"{numero:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _reloj(segundos):
    return f"{int(segundos) // 60}:{int(segundos) % 60:02d}"


def informe(datos, piezas, cuenta):
    """El informe en Markdown: que se leyo, que se salto y que quedo en duda."""
    frases = [f for p in piezas if p["tipo"] != "omitido" for f in p["frases"]]
    dichas = [f for f in frases if "ini" in f]
    omitidos = [p for p in piezas if p["tipo"] == "omitido"]
    citas = [f["texto"][a:b].strip(" ;") for f in frases for a, b in f["tramos"]]
    dudas = [d for f in frases for d in f["dudas"]]
    paginas = sorted({f["pagina"] for f in dichas})
    r = [f"# Informe de lectura: {datos['titulo']}", ""]
    r += ["| | |", "|---|---|",
          f"| Documento | `{datos['carpeta']}` |",
          f"| Voz | `{datos['voz']}` ({datos['idioma_largo']}) |",
          f"| Duración del audio | {_reloj(datos['duracion'])} |",
          f"| Tiempo de síntesis | {datos['tardo']:.0f} s ({_coma(datos['duracion'] / max(datos['tardo'], 0.1))} veces "
          f"más rápido que oírlo), en {datos['equipo']} |",
          f"| Tramo leído | {datos['tramo']} |",
          f"| Páginas del PDF | {', '.join(map(str, paginas))} |",
          f"| Frases leídas | {len(dichas)} en {_plural(sum(1 for p in piezas if p['tipo'] == 'parrafo'), 'párrafo')} "
          f"y {_plural(sum(1 for p in piezas if p['tipo'] == 'titulo'), 'título')} |", ""]

    r += ["## Lo que se saltó", ""]
    if omitidos:
        r += ["| Qué | Cuántos |", "|---|---|"]
        r += [f"| {clase} | {n} |" for clase, n in Counter(p["clase"] for p in omitidos).most_common()]
        r.append("")
        for p in omitidos:
            if p["texto"]:
                r.append(f"- p. {p['pagina']}, {p['clase']}: {p['texto']}")
        r.append("")
    else:
        r += ["Nada: en este tramo todos los bloques eran texto.", ""]

    r += [f"## Citas quitadas del texto: {len(citas)}", ""]
    r += [f"- `{c}`" for c in citas] or ["Ninguna."]
    r += ["", f"## Paréntesis con año que se dejaron: {len(dudas)}", "",
          "Tienen un año pero no la forma de una cita, así que se leen. Si alguno era una cita, "
          "hay que afinar la regla.", ""]
    r += [f"- `{d}`" for d in dudas] or ["Ninguno."]
    otros = [(k, v) for k, v in cuenta.items() if v]
    if otros:
        r += ["", "## Otras limpiezas, contadas en el documento completo", ""]
        r += [f"- {k}: {v}" for k, v in otros]
    return "\n".join(r) + "\n"


# ----------------------------------------------------------------------
#  Visor
# ----------------------------------------------------------------------
VISOR = r"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="audiolector-plantilla" content="__PLANTILLA__">
<title>Audiolector: __TITULO__</title>
<style>
:root{--fondo:#f5f4ef;--papel:#fff;--tinta:#1c1c1e;--suave:#6a6a70;--linea:#dcdad2;--marca:#ffe27a;
  --acento:#0b6b6b;--omitido:#a23b2c;--caja:rgba(255,196,0,.32);--borde:#e0a800;
  --n-amarillo:rgba(255,206,0,.42);--n-verde:rgba(52,186,94,.30);--n-azul:rgba(64,132,255,.28);
  --n-rojo:rgba(232,48,40,.26);--subrayado:#d0342c}
@media (prefers-color-scheme:dark){:root{--fondo:#151618;--papel:#1e1f22;--tinta:#e8e8ea;--suave:#9b9ba2;
  --linea:#33343a;--marca:#6a5a14;--acento:#5fc9c9;--omitido:#e58f80;--caja:rgba(255,206,60,.28);--borde:#ffd24a;
  --n-amarillo:rgba(255,214,10,.45);--n-verde:rgba(52,186,94,.32);--n-azul:rgba(64,132,255,.34);
  --n-rojo:rgba(255,72,64,.34);--subrayado:#ff7b72}}
*{box-sizing:border-box}
body{margin:0;background:var(--fondo);color:var(--tinta);font:17px/1.65 Georgia,"Times New Roman",serif}
header{position:sticky;top:0;z-index:5;background:var(--papel);border-bottom:1px solid var(--linea);
  padding:10px 16px;display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;
  font:14px/1.4 system-ui,"Segoe UI",sans-serif}
header h1{font-size:15px;margin:0;flex:1 1 260px;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
header h1 small{display:block;font-weight:400;color:var(--suave);overflow:hidden;text-overflow:ellipsis}
audio{flex:2 1 320px;min-width:0;height:36px}
header label{display:flex;align-items:center;gap:6px;color:var(--suave);white-space:nowrap}
#seguir{flex:1 1 100%;display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;padding:7px 12px;border-radius:6px;
  background:color-mix(in srgb,var(--acento) 12%,transparent);color:var(--tinta)}
#seguir[hidden]{display:none}
#seguir b{font-variant-numeric:tabular-nums}
#desde-cero{font:inherit;padding:3px 10px;border:1px solid var(--acento);border-radius:6px;background:none;
  color:var(--acento);cursor:pointer}
#desde-cero:hover{background:color-mix(in srgb,var(--acento) 12%,transparent)}
#cerrar-seguir{margin-left:auto;border:0;background:none;color:var(--suave);font-size:18px;line-height:1;cursor:pointer;
  padding:2px 6px;border-radius:4px}
select{font:inherit;padding:3px 6px;border:1px solid var(--linea);border-radius:6px;background:var(--papel);color:var(--tinta)}
main{display:grid;grid-template-columns:minmax(0,5fr) minmax(0,6fr);gap:24px;max-width:1400px;margin:0 auto;padding:20px 16px 80px}
aside{position:sticky;top:calc(var(--cabecera,64px) + 12px);align-self:start;font:13px/1.4 system-ui,"Segoe UI",sans-serif;color:var(--suave)}
#hoja{border:1px solid var(--linea);background:var(--fondo);border-radius:4px;overflow:auto;overscroll-behavior:contain;
  max-height:calc(100vh - var(--cabecera,64px) - 70px)}
/* El tamano de la pagina y volver a la frase que suena despues de mirar a otro lado.
   Van debajo de la pagina: encima tapaban el texto al acercarla. */
#hoja-botones{float:right;display:flex;flex-wrap:wrap;justify-content:flex-end;gap:6px;margin:8px 0 4px 14px}
#zoom{display:flex;align-items:center;border:1px solid var(--linea);border-radius:16px;background:var(--papel);
  overflow:hidden}
#zoom button{font:13px/1.2 system-ui,"Segoe UI",sans-serif;border:0;background:none;color:var(--tinta);cursor:pointer;
  padding:5px 0;min-width:32px}
#zoom-menos,#zoom-mas{font-size:17px!important;line-height:1!important}
#zoom #zoom-valor{min-width:52px;font-variant-numeric:tabular-nums}
#zoom button:hover:not(:disabled){color:var(--acento);background:color-mix(in srgb,var(--acento) 12%,transparent)}
#zoom button:focus-visible{outline:2px solid var(--acento);outline-offset:-2px;border-radius:14px}
#zoom button:disabled{color:var(--suave);opacity:.5;cursor:default}
.pastilla{font:13px/1.2 system-ui,"Segoe UI",sans-serif;padding:5px 12px;border:1px solid var(--linea);border-radius:16px;
  background:var(--papel);color:var(--tinta);cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.14)}
.pastilla:hover{border-color:var(--acento);color:var(--acento)}
.pastilla.volver{background:var(--acento);border-color:var(--acento);color:var(--papel)}
.pastilla.volver:hover{color:var(--papel);filter:brightness(1.1)}
.pastilla[hidden]{display:none}
#volver-frase{position:sticky;bottom:20px;display:block;margin:14px auto 0;z-index:3;font-size:14px;padding:7px 16px}
/* Los recuadros se miden contra cada pagina (.pag-hoja), no contra la caja con
   barra de desplazamiento: si no, se corren hacia arriba cuando la pagina no cabe. */
#marco{position:relative;display:flex;flex-direction:column;gap:10px;margin:0 auto}
.pag-hoja{position:relative;width:100%;flex:0 0 auto;background:#fff;box-shadow:0 1px 4px rgba(0,0,0,.1);overflow:hidden;
  -webkit-user-select:none;user-select:none}
.pag-hoja img{display:block;width:100%;height:100%;transition:opacity .15s}
.pag-hoja img:not([src]){opacity:0}
#caja{position:absolute;outline:2px solid var(--borde);border-radius:2px;
  transition:all .25s ease;pointer-events:none;display:none}
#caja.lleno{background:var(--caja)}
.renglon{position:absolute;background:rgba(255,212,0,.5);border-radius:2px;pointer-events:none;
  mix-blend-mode:multiply;transition:all .2s ease}
article{background:var(--papel);border:1px solid var(--linea);border-radius:6px;padding:26px clamp(16px,3vw,40px);min-width:0}
article h2{font:600 19px/1.35 system-ui,"Segoe UI",sans-serif;margin:1.5em 0 .5em}
article h2:first-child{margin-top:0}
article p{margin:0 0 1em;overflow-wrap:anywhere}
.f{cursor:pointer;border-radius:3px;padding:1px 0;-webkit-box-decoration-break:clone;box-decoration-break:clone}
.f:hover{background:color-mix(in srgb,var(--marca) 35%,transparent)}
.f.suena{background:var(--marca)}
.f.muda{cursor:default}
del{color:var(--omitido);text-decoration:line-through;opacity:.8}
details.omitido{font:13px/1.5 system-ui,"Segoe UI",sans-serif;color:var(--omitido);border-left:3px solid var(--omitido);
  padding:4px 10px;margin:0 0 1em;background:color-mix(in srgb,var(--omitido) 7%,transparent);border-radius:0 4px 4px 0}
details.omitido summary{cursor:pointer}
details.omitido ul{margin:6px 0 4px;padding-left:18px;color:var(--suave)}
details.omitido li{overflow-wrap:anywhere}
body.limpio del,body.limpio details.omitido{display:none}
body.sin-pagina aside{display:none}
body.sin-pagina main{grid-template-columns:minmax(0,1fr);max-width:820px}
body.solo-pdf article{display:none}
body.solo-pdf main{grid-template-columns:minmax(0,1fr);max-width:980px;padding:12px 16px 8px}
body.solo-pdf aside{position:relative;top:auto}
/* Pagina, pie y margenes caben justos: la ventana no se mueve y los botones no se esconden tras la cabecera. */
body.solo-pdf #hoja{max-height:calc(100vh - var(--cabecera,64px) - 68px)}
body.solo-pdf #pie{margin:6px 0 0}
.vista-modo{display:inline-flex;align-items:center;padding:2px;gap:2px;border:1px solid var(--linea);
  border-radius:8px;background:var(--fondo)}
.vista-modo[hidden]{display:none}
.vista-modo button{font:500 12.5px/1.2 system-ui,"Segoe UI",sans-serif;border:0;background:none;
  color:var(--suave);padding:4px 9px;border-radius:6px;cursor:pointer;white-space:nowrap}
.vista-modo button:hover{color:var(--tinta)}
.vista-modo button[aria-pressed=true]{background:var(--papel);color:var(--tinta);font-weight:600;
  box-shadow:0 1px 3px rgba(0,0,0,.12)}
#pie b{color:var(--tinta);font-weight:600}
#pie small{display:block;margin-top:2px}
#abrir-indice,#abrir-notas{font:inherit;display:flex;align-items:center;gap:6px;padding:4px 10px;border:1px solid var(--linea);
  border-radius:6px;background:var(--papel);color:var(--tinta);cursor:pointer}
#abrir-indice:hover,#abrir-indice[aria-expanded=true],#abrir-notas:hover{border-color:var(--acento);color:var(--acento)}
#abrir-notas b:empty{display:none}
#abrir-notas b{font-weight:600;font-size:12px;background:color-mix(in srgb,var(--acento) 16%,transparent);
  border-radius:9px;padding:0 6px}
/* Notas: lo resaltado y subrayado en el texto y en la pagina */
mark.nota{color:inherit;border-radius:2px;padding:1px 0;cursor:pointer;-webkit-box-decoration-break:clone;
  box-decoration-break:clone}
mark.c-amarillo{background:var(--n-amarillo)}mark.c-verde{background:var(--n-verde)}
mark.c-azul{background:var(--n-azul)}mark.c-rojo{background:var(--n-rojo)}
mark.nota.sub{background:none;text-decoration:underline;text-decoration-color:var(--subrayado);
  text-decoration-thickness:2px;text-underline-offset:3px}
mark.nota.fin.con-nota::after{content:"\270E";font:12px system-ui,"Segoe UI",sans-serif;margin-left:2px;
  color:var(--acento);vertical-align:super}
mark.nota.destello{outline:2px solid var(--acento);outline-offset:1px}
.marca-pag{position:absolute;pointer-events:none;border-radius:2px;mix-blend-mode:multiply}
.marca-pag.c-amarillo{background:var(--n-amarillo)}.marca-pag.c-verde{background:var(--n-verde)}
.marca-pag.c-azul{background:var(--n-azul)}.marca-pag.c-rojo{background:var(--n-rojo)}
.marca-pag.c-sub{border-bottom:2px solid var(--subrayado);mix-blend-mode:normal}
.sel-pag{position:absolute;pointer-events:none;border-radius:2px;mix-blend-mode:multiply;
  background:rgba(64,132,255,.28);outline:1.5px solid rgba(64,132,255,.65)}
.flotante{position:absolute;z-index:8;background:var(--papel);border:1px solid var(--linea);border-radius:8px;
  box-shadow:0 6px 24px rgba(0,0,0,.18);font:13px/1.3 system-ui,"Segoe UI",sans-serif;color:var(--tinta)}
.flotante[hidden]{display:none}
#barrita{display:flex;align-items:center;gap:4px;padding:5px}
#barrita[hidden]{display:none}
.flotante button{font:inherit;border:1px solid transparent;background:none;color:var(--tinta);border-radius:6px;
  padding:4px 8px;cursor:pointer}
.flotante button:hover{background:var(--fondo)}
.flotante .color{width:22px;height:22px;padding:0;border-radius:50%;border:1px solid rgba(0,0,0,.18)}
.color.c-amarillo{background:#ffd84d}.color.c-verde{background:#5fcf86}.color.c-azul{background:#6aa5ff}
.color.c-rojo{background:#f05a4f}
.flotante .color:hover{background-image:linear-gradient(rgba(0,0,0,.08),rgba(0,0,0,.08))}
.flotante .color.sel{outline:2px solid var(--acento);outline-offset:2px}
.flotante .sep{width:1px;height:20px;background:var(--linea);margin:0 2px}
.flotante [aria-pressed=true]{background:var(--fondo);border-color:var(--linea)}
#editor{width:min(340px,calc(100vw - 32px));padding:10px;display:grid;gap:8px}
#editor[hidden]{display:none}
#editor .fila{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
#texto-nota{font:14px/1.45 system-ui,"Segoe UI",sans-serif;width:100%;resize:vertical;min-height:64px;padding:6px 8px;
  border:1px solid var(--linea);border-radius:6px;background:var(--fondo);color:var(--tinta)}
#editor .peligro{color:var(--omitido)}
#editor .listo{margin-left:auto;border-color:var(--acento);color:var(--acento)}
/* El indice: una columna mas a la izquierda; en pantallas angostas, un panel encima. */
nav#indice{display:none;position:sticky;top:calc(var(--cabecera,64px) + 12px);align-self:start;
  height:calc(100vh - var(--cabecera,64px) - 24px);flex-direction:column;background:var(--papel);
  border:1px solid var(--linea);border-radius:6px;font:13px/1.35 system-ui,"Segoe UI",sans-serif;overflow:hidden}
body.con-indice nav#indice{display:flex}
body.con-indice main{grid-template-columns:minmax(230px,280px) minmax(0,4fr) minmax(0,5fr);max-width:1720px}
body.con-indice.sin-pagina main{grid-template-columns:minmax(230px,280px) minmax(0,1fr);max-width:1120px}
body.con-indice.solo-pdf main{grid-template-columns:minmax(230px,280px) minmax(0,1fr);max-width:1280px}
#indice .cab{display:flex;align-items:center;justify-content:space-between;padding:8px 10px 6px 12px;
  border-bottom:1px solid var(--linea)}
#indice .pestanas{display:flex;gap:2px}
#indice .pestanas button{font:600 13.5px system-ui,"Segoe UI",sans-serif;border:0;background:none;color:var(--suave);
  padding:4px 9px;border-radius:6px;cursor:pointer}
#indice .pestanas button[aria-selected=true]{color:var(--tinta);background:var(--fondo)}
#indice .pestanas b{font-weight:600;color:var(--acento);margin-left:3px}
#vista-indice,#vista-notas{display:flex;flex-direction:column;flex:1 1 auto;min-height:0}
nav#indice.en-notas #vista-indice,nav#indice:not(.en-notas) #vista-notas{display:none}
#lista-notas{list-style:none;margin:0;padding:6px 0;overflow-y:auto;flex:1 1 auto;min-height:80px;scrollbar-width:thin}
#lista-notas li{padding:8px 12px 8px 10px;border-left:4px solid var(--linea);margin:0 0 2px;cursor:pointer}
#lista-notas li:hover{background:color-mix(in srgb,var(--acento) 9%,transparent)}
#lista-notas li.c-amarillo{border-left-color:#ffd84d}#lista-notas li.c-verde{border-left-color:#5fcf86}
#lista-notas li.c-azul{border-left-color:#6aa5ff}#lista-notas li.c-rojo{border-left-color:#f05a4f}
#lista-notas li.c-sub{border-left-color:var(--subrayado)}
#lista-notas .cita{color:var(--tinta);font:13.5px/1.45 Georgia,"Times New Roman",serif;display:-webkit-box;
  -webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
#lista-notas .texto{margin-top:4px;color:var(--tinta);white-space:pre-wrap;overflow-wrap:anywhere}
#lista-notas .donde{margin-top:3px;font-size:12px;color:var(--suave)}
#lista-notas li.vacio{cursor:default;border-left-color:transparent;color:var(--suave);line-height:1.45}
#lista-notas li.perdida .cita{opacity:.6}
#notas-pie{border-top:1px solid var(--linea);padding:8px 12px 10px;display:grid;gap:6px;flex:none}
#copiar-md{font:inherit;padding:5px 10px;border:1px solid var(--linea);border-radius:6px;background:var(--papel);
  color:var(--tinta);cursor:pointer;justify-self:start}
#copiar-md:hover{border-color:var(--acento);color:var(--acento)}
#estado-guardado{font-size:12px;color:var(--suave)}
#estado-guardado.mal{color:var(--omitido)}
#cerrar-indice{border:0;background:none;color:var(--suave);font-size:20px;line-height:1;cursor:pointer;padding:2px 6px;border-radius:4px}
#cerrar-indice:hover{color:var(--tinta);background:var(--fondo)}
#titulos{list-style:none;margin:0;padding:4px 0;overflow-y:auto;flex:1 1 auto;min-height:80px;scrollbar-width:thin}
#titulos li{display:flex;gap:8px;align-items:baseline;padding:5px 10px 5px calc(12px + var(--sangria,0px));cursor:pointer;
  border-left:3px solid transparent}
#titulos li:hover,#titulos li.mira{background:color-mix(in srgb,var(--acento) 9%,transparent)}
#titulos li.dentro .nombre{color:var(--tinta);font-weight:600}
#titulos li.aqui{border-left-color:var(--acento);background:color-mix(in srgb,var(--acento) 13%,transparent)}
#titulos .nombre{flex:1;min-width:0;color:var(--tinta);overflow-wrap:anywhere}
#titulos li[data-nivel="2"]{--sangria:12px}#titulos li[data-nivel="3"]{--sangria:24px}#titulos li[data-nivel="4"]{--sangria:36px}
#titulos li:not([data-nivel="1"]) .nombre{color:var(--suave)}
#titulos .donde{flex:none;color:var(--suave);font-variant-numeric:tabular-nums;white-space:nowrap;font-size:12px}
#titulos .vacio{color:var(--suave);cursor:default;padding:10px 12px}
#paginas-cab{display:flex;justify-content:space-between;gap:8px;padding:7px 12px 4px;border-top:1px solid var(--linea);color:var(--suave)}
#paginas-cab span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
#tira{display:flex;gap:8px;overflow-x:auto;overflow-y:hidden;padding:2px 12px 10px;flex:none;scrollbar-width:thin}
.mini{flex:none;width:76px;padding:0;border:0;background:none;cursor:pointer;color:var(--suave);font:inherit;font-size:11px;text-align:center}
.mini img{display:block;width:76px;border:1px solid var(--linea);border-radius:3px;background:#fff;opacity:.55;transition:opacity .15s}
.mini.seccion img{opacity:1;border-color:color-mix(in srgb,var(--acento) 55%,var(--linea))}
.mini.esta img{outline:2px solid var(--acento);outline-offset:1px;opacity:1}
.mini.esta{color:var(--acento);font-weight:600}
.mini:hover img{opacity:1}
@media (max-width:1200px){
  body.con-indice main,body.con-indice.sin-pagina main{grid-template-columns:minmax(0,5fr) minmax(0,6fr);max-width:1400px}
  body.con-indice.sin-pagina main{grid-template-columns:minmax(0,1fr);max-width:820px}
  body.con-indice.solo-pdf main{grid-template-columns:minmax(0,1fr);max-width:980px}
  /* align-self:start haria que el panel tomara el alto de su contenido y se saliera por arriba. */
  nav#indice{position:fixed;z-index:6;left:0;top:var(--cabecera,64px);bottom:0;height:auto;align-self:auto;width:min(340px,88vw);
    border-radius:0 6px 0 0;box-shadow:0 8px 30px rgba(0,0,0,.25)}}
@media (max-width:900px){main{grid-template-columns:minmax(0,1fr);padding:12px 16px 60px}
  body.con-indice main{grid-template-columns:minmax(0,1fr)}
  aside{top:var(--cabecera,64px);z-index:4;background:var(--fondo);padding:8px 0 2px;margin:0 -16px;padding-inline:16px;
    border-bottom:1px solid var(--linea)}
  body.solo-pdf aside{margin:0;padding:0;border-bottom:0;background:none}
  #hoja{max-height:30vh}body.solo-pdf #hoja{max-height:calc(100vh - var(--cabecera,64px) - 64px)}
  #pie{margin:4px 0}body{font-size:16px}}
</style>
</head>
<body>
<header>
  <button id="abrir-indice" type="button" aria-expanded="false" aria-controls="indice" title="Índice (tecla I)">
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M2 3.5h12M2 8h12M2 12.5h8" stroke="currentColor"
      stroke-width="1.6" stroke-linecap="round" fill="none"/></svg>Índice</button>
  <button id="abrir-notas" type="button" title="Lo que resaltaste, subrayaste o anotaste">
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 13l1-3.2L11 2.8l2.2 2.2-7 7z
      M9.6 4.2l2.2 2.2" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" fill="none"/></svg>Notas
    <b id="n-notas"></b></button>
  <h1>__TITULO__<small>__DETALLE__</small></h1>
  <audio id="audio" controls preload="auto" src="__AUDIO__"></audio>
  <label>Velocidad <select id="velocidad">
    <option>0.75</option><option selected>1</option><option>1.15</option><option>1.25</option>
    <option>1.5</option><option>1.75</option><option>2</option><option>2.5</option></select></label>
  <label><input type="checkbox" id="ver" checked> Mostrar lo que se saltó</label>
  <div id="vista-modo" class="vista-modo" role="radiogroup" aria-label="Vista del lector">
    <button type="button" data-vista="ambos" aria-pressed="true">Ambos</button>
    <button type="button" data-vista="pdf" aria-pressed="false">Solo PDF</button>
    <button type="button" data-vista="texto" aria-pressed="false">Solo texto</button>
  </div>
  <div id="seguir" role="status" hidden><span>Sigues donde ibas: <b id="seguir-donde"></b></span>
    <button type="button" id="desde-cero">Empezar desde el principio</button>
    <button type="button" id="cerrar-seguir" aria-label="Cerrar este aviso">×</button></div>
</header>
<main>
  <nav id="indice" aria-label="Índice">
    <div class="cab"><div class="pestanas" role="tablist">
        <button type="button" role="tab" id="p-indice" aria-selected="true">Índice</button>
        <button type="button" role="tab" id="p-notas" aria-selected="false">Notas<b id="cuenta-notas"></b></button></div>
      <button id="cerrar-indice" type="button" aria-label="Cerrar el panel">×</button></div>
    <div id="vista-indice">
      <ol id="titulos"></ol>
      <div id="paginas-cab"><b>Páginas</b><span id="paginas-nota"></span></div>
      <div id="tira"></div>
    </div>
    <div id="vista-notas">
      <ol id="lista-notas"></ol>
      <div id="notas-pie"><button type="button" id="copiar-md">Copiar todo en Markdown</button>
        <span id="estado-guardado"></span></div>
    </div>
  </nav>
  <aside>
    <div id="hoja"><div id="marco"></div></div>
    <div id="hoja-botones">
      <button type="button" class="pastilla volver" id="seguir-voz" hidden title="Volver a la frase que suena">Seguir la voz</button>
      <div id="zoom" role="group" aria-label="Tamaño de la página">
        <button type="button" id="zoom-menos" aria-label="Alejar" title="Alejar (tecla -)">−</button>
        <button type="button" id="zoom-valor" title="Volver al 100 % (tecla 0)">100 %</button>
        <button type="button" id="zoom-mas" aria-label="Acercar" title="Acercar (tecla +, o Ctrl y la rueda del ratón)">+</button></div>
      <button type="button" class="pastilla" id="acercar">Ajustar a la columna</button></div>
    <p id="pie"></p>
  </aside>
  <article>
__TEXTO__
    <button type="button" class="pastilla volver" id="volver-frase" hidden>Volver a la frase</button>
  </article>
</main>
<div id="barrita" class="flotante" role="toolbar" aria-label="Marcar lo seleccionado" hidden>
  <button type="button" class="color c-amarillo" data-color="amarillo" title="Resaltar en amarillo"></button>
  <button type="button" class="color c-verde" data-color="verde" title="Resaltar en verde"></button>
  <button type="button" class="color c-azul" data-color="azul" title="Resaltar en azul"></button>
  <button type="button" class="color c-rojo" data-color="rojo" title="Resaltar en rojo"></button>
  <span class="sep"></span>
  <button type="button" data-accion="subrayar" title="Subrayar"><u>S</u> Subrayar</button>
  <button type="button" data-accion="nota" title="Resaltar y escribir una nota">&#9998; Nota</button>
</div>
<div id="editor" class="flotante" role="dialog" aria-label="Editar la marca" hidden>
  <div class="fila">
    <button type="button" class="color c-amarillo" data-color="amarillo" title="Amarillo"></button>
    <button type="button" class="color c-verde" data-color="verde" title="Verde"></button>
    <button type="button" class="color c-azul" data-color="azul" title="Azul"></button>
    <button type="button" class="color c-rojo" data-color="rojo" title="Rojo"></button>
    <span class="sep"></span>
    <button type="button" data-accion="subrayar" aria-pressed="false" title="Subrayado en vez de resaltado"><u>S</u> Subrayado</button>
  </div>
  <textarea id="texto-nota" rows="3" placeholder="Escribe una nota y pulsa Enter (Mayús+Enter: otra línea)"></textarea>
  <div class="fila">
    <button type="button" data-accion="escuchar">&#9654; Escuchar desde aquí</button>
    <button type="button" data-accion="borrar" class="peligro">Borrar</button>
    <button type="button" data-accion="listo" class="listo">Listo</button>
  </div>
</div>
<script>
const F = __FRASES__;
const I = __INDICE__;
const M = __MINIATURAS__;
const P = __PAGINAS__;
const D = __MEDIDAS__;
const audio = document.getElementById('audio'), pie = document.getElementById('pie'),
      hoja = document.getElementById('hoja'), marco = document.getElementById('marco');
const caja = document.createElement('div');
caja.id = 'caja';
let actual = -1, pagina = 0, img = null, pagCaja = 0, enScrollHoja = 0;
const renglones = [];
const pagNums = Object.keys(P).map(Number).sort((a, b) => a - b);
const pags = new Map();

// ---- Indice: los titulos con sus paginas y la tira de paginas ----
// Cada entrada de I: t (titulo), nivel, n y hasta (primera y ultima frase de la
// seccion, en F), ini (ms) y pi, pf (primera y ultima pagina).
const lista = document.getElementById('titulos'), tira = document.getElementById('tira'),
      nota = document.getElementById('paginas-nota'), botonIndice = document.getElementById('abrir-indice');
const rango = s => s.pi === s.pf ? 'p. ' + s.pi : 'pp. ' + s.pi + '-' + s.pf;
function reloj(ms) {
  const s = Math.floor(ms / 1000), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60;
  return (h ? h + ':' + String(m).padStart(2, '0') : m) + ':' + String(s % 60).padStart(2, '0');
}
I.forEach((s, k) => {
  const li = document.createElement('li'), nombre = document.createElement('span'), donde = document.createElement('span');
  li.dataset.k = k;
  li.dataset.nivel = s.nivel;
  li.title = s.t + '\n' + (s.pi === s.pf ? 'Página ' + s.pi : 'Páginas ' + s.pi + ' a ' + s.pf) + ', desde el minuto ' + reloj(s.ini);
  nombre.className = 'nombre'; nombre.textContent = s.t;
  donde.className = 'donde'; donde.textContent = rango(s);
  li.append(nombre, donde);
  lista.appendChild(li);
});
if (!I.length) lista.innerHTML = '<li class="vacio">Este documento no trae títulos: usa las páginas de abajo.</li>';
const minis = {};
Object.keys(P).map(Number).sort((a, b) => a - b).forEach(n => {
  const b = document.createElement('button'), im = document.createElement('img');
  b.type = 'button'; b.className = 'mini'; b.dataset.p = n; b.title = 'Ir a la página ' + n;
  im.alt = ''; im.loading = 'lazy'; im.src = 'data:image/jpeg;base64,' + (M[n] || P[n]);
  b.append(im, String(n));
  tira.appendChild(b);
  minis[n] = b;
});
let seccion = -1, mirando = -1, paginaTira = 0;
function seccionDe(i) {
  let r = -1;
  for (let k = 0; k < I.length && I[k].n <= i; k++) if (I[k].hasta >= i) r = k;
  return r;
}
function verEnTira(el) {
  if (!el || !abierto()) return;
  const a = el.offsetLeft - tira.offsetLeft, b = a + el.offsetWidth;
  if (a < tira.scrollLeft || b > tira.scrollLeft + tira.clientWidth) tira.scrollTo({left: a - 12, behavior: 'smooth'});
}
function verEnLista(li) {
  if (!li || !abierto()) return;
  const a = li.offsetTop - lista.offsetTop, b = a + li.offsetHeight;
  if (a < lista.scrollTop || b > lista.scrollTop + lista.clientHeight)
    lista.scrollTo({top: a - lista.clientHeight / 3, behavior: 'smooth'});
}
// Las paginas de una seccion se ven encendidas en la tira.
function pintarPaginas(k) {
  const s = I[k];
  for (const n in minis) minis[n].classList.toggle('seccion', !!s && +n >= s.pi && +n <= s.pf);
  nota.textContent = s ? rango(s) : Object.keys(minis).length + ' en total';
  nota.title = s ? s.t : '';
  if (s) verEnTira(minis[Object.keys(minis).find(n => +n >= s.pi)]);
}
function ponerPie() {
  if (!P[pagina]) { pie.textContent = 'No se encontró el PDF de este documento.'; return; }
  const linea = document.createElement('span'), leyenda = document.createElement('small'), s = I[seccion];
  linea.append('Página ' + pagina + ' del PDF');
  if (s) {
    const b = document.createElement('b');
    b.textContent = s.t;
    linea.append(', en ', b, ' (' + rango(s) + ')');
  }
  linea.append('.');
  leyenda.textContent = 'En amarillo, la frase que suena; clic salta ahí, arrastra o clic derecho para resaltar.';
  pie.replaceChildren(linea, leyenda);
}
function alSonar(i) {
  const pag = i < 0 ? 0 : F[i].pag, k = i < 0 ? -1 : seccionDe(i);
  if (pag !== paginaTira) {
    if (minis[paginaTira]) minis[paginaTira].classList.remove('esta');
    if (minis[pag]) minis[pag].classList.add('esta');
    paginaTira = pag;
    if (mirando < 0) verEnTira(minis[pag]);
  }
  if (k === seccion) return;
  seccion = k;
  lista.querySelectorAll('li[data-k]').forEach(li => {
    const s = I[li.dataset.k];
    li.classList.toggle('aqui', +li.dataset.k === k);
    li.classList.toggle('dentro', i >= 0 && s.n <= i && i <= s.hasta);
  });
  if (mirando < 0) pintarPaginas(k);
  verEnLista(lista.querySelector('li.aqui'));
  ponerPie();
}
const estrecho = () => matchMedia('(max-width:1200px)').matches;
const abierto = () => document.body.classList.contains('con-indice');
function ponerIndice(si, guardar) {
  document.body.classList.toggle('con-indice', si);
  botonIndice.setAttribute('aria-expanded', String(si));
  if (guardar) try { localStorage.setItem('audiolector-indice', si ? '1' : '0'); } catch (e) {}
  remedirPagina();
  if (si) { verEnLista(lista.querySelector('li.aqui')); verEnTira(minis[paginaTira]); }
}
function irA(ms) {
  soltarTodo();
  audio.currentTime = ms / 1000 + 0.01;
  marcar(cualSuena(ms + 10));
  audio.play().catch(() => {});
  if (estrecho()) ponerIndice(false);
}
botonIndice.addEventListener('click', () => ponerIndice(!abierto(), true));
document.getElementById('cerrar-indice').addEventListener('click', () => ponerIndice(false, true));
lista.addEventListener('click', e => { const li = e.target.closest('li[data-k]'); if (li) irA(I[li.dataset.k].ini); });
lista.addEventListener('mouseover', e => {
  const li = e.target.closest('li[data-k]');
  if (!li || +li.dataset.k === mirando) return;
  lista.querySelector('li.mira')?.classList.remove('mira');
  li.classList.add('mira');
  mirando = +li.dataset.k;
  pintarPaginas(mirando);
});
lista.addEventListener('mouseleave', () => {
  lista.querySelector('li.mira')?.classList.remove('mira');
  mirando = -1;
  pintarPaginas(seccion);
  verEnTira(minis[paginaTira]);
});
tira.addEventListener('click', e => {
  const b = e.target.closest('.mini');
  if (!b) return;
  const f = F.find(x => x.pag === +b.dataset.p);
  if (f) irA(f.ini);
});
// La rueda del raton mueve la tira de lado.
tira.addEventListener('wheel', e => {
  if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) { tira.scrollLeft += e.deltaY; e.preventDefault(); }
}, {passive: false});
// En pantallas angostas el indice va encima del texto: un clic afuera lo cierra.
document.addEventListener('click', e => {
  if (abierto() && estrecho() && !e.target.closest('#indice, #abrir-indice')) ponerIndice(false);
});

// ---- Paginas nitidas: al acercarlas, el servidor las dibuja del PDF ----
// La imagen que va adentro mide 1000 px de ancho. Si la pagina ocupa mas en la
// pantalla, se pide otra a su medida y solo para las que estan a la vista. Sin
// servidor o sin el PDF se queda la de siempre.
const NIVELES = [1500, 2000, 2800, 3600];     // los mismos de servidor.py (ANCHOS)
let sinNitidas = false, tNitidez = 0;
function pedirNitidez() { clearTimeout(tNitidez); tNitidez = setTimeout(afinar, 160); }
function soltarNitida(p) {
  if (p.url) URL.revokeObjectURL(p.url);
  p.url = null;
  p.nitida = 0;
}
// Que sea la misma pagina: si el PDF cambio despues de hacer la lectura, los
// renglones ya no caerian en su sitio. Se compara con la imagen que va adentro,
// promediando cuadros: medido en 30 lecturas, la misma da 0.99 y otra, hasta 0.95.
async function mismaPagina(n, nueva) {
  const p = pags.get(n), suya = new Image();
  if (Math.abs(nueva.naturalWidth * p.alto / (nueva.naturalHeight * p.ancho) - 1) > 0.02) return false;
  suya.src = 'data:image/jpeg;base64,' + P[n];
  await suya.decode();
  return parecido(cuadros(suya, suya.naturalHeight), cuadros(nueva, suya.naturalHeight)) > 0.97;
}
// La pagina a 1000 px de ancho, promediada en 100 x 140 cuadros.
function cuadros(im, H) {
  const W = 1000, C = 100, porCuadro = W * H / (C * 140);
  const l = document.createElement('canvas'), g = new Array(C * 140).fill(0);
  l.width = W; l.height = H;
  const c = l.getContext('2d', {willReadFrequently: true});
  c.imageSmoothingQuality = 'high';
  c.drawImage(im, 0, 0, W, H);
  const d = c.getImageData(0, 0, W, H).data;
  for (let y = 0, i = 0; y < H; y++) {
    const f = Math.floor(y * 140 / H) * C;
    for (let x = 0; x < W; x++, i += 4) g[f + (x / 10 | 0)] += (d[i] + d[i + 1] + d[i + 2]) / porCuadro;
  }
  return g;
}
// Correlacion entre las dos: 1 si son iguales, cerca de 0 si no tienen que ver.
function parecido(a, b) {
  const media = x => x.reduce((s, v) => s + v, 0) / x.length, ma = media(a), mb = media(b);
  let ab = 0, aa = 0, bb = 0;
  for (let i = 0; i < a.length; i++) { const x = a[i] - ma, y = b[i] - mb; ab += x * y; aa += x * x; bb += y * y; }
  return aa < 3e4 && bb < 3e4 ? 1 : ab / Math.sqrt(aa * bb || 1);     // dos paginas en blanco
}
function paginasALaVista() {
  const h = hoja.getBoundingClientRect(), c = pagNums.indexOf(paginaEnCentro()), vistas = [];
  const seVe = k => {
    const r = pags.get(pagNums[k])?.el.getBoundingClientRect();
    return !!r && r.bottom > h.top && r.top < h.bottom;
  };
  if (c < 0) return vistas;
  vistas.push(pagNums[c]);
  for (let k = c + 1; seVe(k); k++) vistas.push(pagNums[k]);
  for (let k = c - 1; seVe(k); k--) vistas.push(pagNums[k]);
  return vistas;
}
async function afinar() {
  if (!EN_SERVIDOR || sinNitidas || vistaActual === 'texto' || hoja.clientWidth < 40) return;
  for (const n of paginasALaVista()) {
    const p = pags.get(n), hace = p.el.offsetWidth * devicePixelRatio;
    if (hace <= 1080 || !p.img.getAttribute('src')) continue;
    const nivel = NIVELES.find(x => x >= hace * 0.92) || NIVELES[NIVELES.length - 1];
    if ((p.nitida || 0) >= nivel || (p.pidiendo || 0) >= nivel) continue;
    p.pidiendo = nivel;
    let url = null;
    try {
      const r = await fetch('pagina-' + n + '-' + nivel + '.jpg');
      if (r.status === 404) { sinNitidas = true; return; }
      if (!r.ok) { p.nitida = Infinity; continue; }
      url = URL.createObjectURL(await r.blob());
      const im = new Image();
      im.src = url;
      await im.decode();
      const misma = await mismaPagina(n, im);
      if (!p.img.getAttribute('src') || (p.nitida || 0) >= nivel) continue;
      if (!misma) { p.nitida = Infinity; continue; }
      soltarNitida(p);
      p.img.src = p.url = url;
      p.nitida = nivel;
      url = null;
    } catch (e) {                       // se corto: se vuelve a pedir la proxima vez
    } finally {
      if (url) URL.revokeObjectURL(url);
      p.pidiendo = 0;
    }
  }
}
hoja.addEventListener('scroll', pedirNitidez, {passive: true});

// ---- Pila continua de paginas del PDF con carga perezosa ----
const vigiaPags = 'IntersectionObserver' in window ? new IntersectionObserver(entradas => {
  for (const e of entradas) {
    const n = +e.target.dataset.p;
    if (e.isIntersecting) cargarPaginaEl(n);
    else descargarPaginaEl(n);
  }
}, {root: hoja, rootMargin: '1200px 0px'}) : null;

function cargarPaginaEl(n) {
  const p = pags.get(n);
  if (!p || !P[n] || p.img.getAttribute('src')) return;
  p.img.src = 'data:image/jpeg;base64,' + P[n];
}
function descargarPaginaEl(n) {
  const p = pags.get(n);
  if (!p) return;
  if (n === pagina || (actual >= 0 && F[actual] && F[actual].pag === n)) return;
  if (p.img.getAttribute('src')) p.img.removeAttribute('src');
  soltarNitida(p);
}
function precargarVecinas(n) {
  const idx = pagNums.indexOf(n);
  if (idx < 0) return;
  for (const d of [0, -1, 1]) {
    const k = pagNums[idx + d];
    if (k != null) cargarPaginaEl(k);
  }
}
(function construirPaginas() {
  const hay = pagNums.length > 0;
  hoja.style.display = hay ? '' : 'none';
  document.getElementById('hoja-botones').style.display = hay ? '' : 'none';
  if (!hay) return;
  const frag = document.createDocumentFragment();
  for (const n of pagNums) {
    const [w, h] = D[n] || [1000, 1414];
    const el = document.createElement('div');
    el.className = 'pag-hoja';
    el.dataset.p = String(n);
    el.style.aspectRatio = w + ' / ' + h;
    const im = document.createElement('img');
    im.alt = 'Página ' + n + ' del PDF';
    im.draggable = false;
    el.appendChild(im);
    frag.appendChild(el);
    pags.set(n, {n, el, img: im, ancho: w, alto: h});
    if (vigiaPags) vigiaPags.observe(el);
    else cargarPaginaEl(n);
  }
  marco.appendChild(frag);
})();

function mostrarPagina(n) {
  const antes = pags.get(pagina);
  if (antes && antes.img.id === 'pagina' && n !== pagina) antes.img.removeAttribute('id');
  pagina = n;
  const p = pags.get(n);
  if (p) {
    img = p.img;
    p.img.id = 'pagina';
    precargarVecinas(n);
    pedirNitidez();
  }
  ponerPie();
}
function paginaEnCentro() {
  if (!pagNums.length) return 0;
  const y = hoja.scrollTop + hoja.clientHeight * 0.45;
  let a = 0, b = pagNums.length - 1, r = 0;
  while (a <= b) {
    const m = (a + b) >> 1;
    const p = pags.get(pagNums[m]);
    if (p.el.offsetTop <= y) { r = m; a = m + 1; } else b = m - 1;
  }
  return pagNums[r];
}
hoja.addEventListener('scroll', () => {
  if (!libreHoja || !pagNums.length || enScrollHoja) return;
  enScrollHoja = requestAnimationFrame(() => {
    enScrollHoja = 0;
    if (!libreHoja) return;
    const vis = paginaEnCentro();
    if (vis && vis !== pagina) mostrarPagina(vis);
  });
}, {passive: true});

function fraseEnPunto(pagEl, clientX, clientY) {
  if (!pagEl) return -1;
  const pagNum = +pagEl.dataset.p, r = pagEl.getBoundingClientRect();
  if (!r.width || !r.height) return -1;
  const x = (clientX - r.left) / r.width * 1000, y = (clientY - r.top) / r.height * 1000;
  let mejor = -1, dist = Infinity;
  F.forEach((f, k) => {
    if (f.pag !== pagNum) return;
    for (const l of f.lin && f.lin.length ? f.lin : f.caja ? [f.caja] : []) {
      const dx = x < l[0] ? l[0] - x : x > l[2] ? x - l[2] : 0;
      const dy = y < l[1] ? l[1] - y : y > l[3] ? y - l[3] : 0;
      const d = dx + dy * 2;
      if (d < dist) { dist = d; mejor = k; }
    }
  });
  return mejor >= 0 && dist < 30 ? mejor : -1;
}
let suprimirClicPdf = 0;
// Clic en cualquier renglon de cualquier pagina del PDF para saltar el audio ahi.
marco.addEventListener('click', e => {
  if (suprimirClicPdf && Date.now() - suprimirClicPdf < 350) return;
  const pagEl = e.target.closest('.pag-hoja');
  if (!pagEl) return;
  const mejor = fraseEnPunto(pagEl, e.clientX, e.clientY);
  if (mejor >= 0) irA(F[mejor].ini);
});

// Las cajas vienen en milesimas de la pagina: x/10 es el porcentaje.
function ubicar(el, [x0, y0, x1, y1]) {
  Object.assign(el.style, {display: 'block', left: x0 / 10 + '%', top: y0 / 10 + '%',
    width: (x1 - x0) / 10 + '%', height: (y1 - y0) / 10 + '%'});
}
function ponerRenglones(lista, cont) {
  while (renglones.length < lista.length) {
    const d = document.createElement('div');
    d.className = 'renglon';
    renglones.push(d);
  }
  renglones.forEach((d, k) => {
    if (k < lista.length) {
      if (cont && d.parentNode !== cont) cont.appendChild(d);
      ubicar(d, lista[k]);
    } else d.style.display = 'none';
  });
}
function colocar(f, mover = true) {
  const p = f ? pags.get(f.pag) : null;
  if (!f.caja || !p) { caja.style.display = 'none'; ponerRenglones([]); return; }
  if (pagCaja !== f.pag || caja.parentNode !== p.el) {
    p.el.appendChild(caja);
    for (const d of renglones) p.el.appendChild(d);
    pagCaja = f.pag;
  }
  const lineas = f.lin || [];
  // Con los renglones de la frase, el parrafo queda solo con su borde; sin ellos, se rellena.
  caja.classList.toggle('lleno', !lineas.length);
  ubicar(caja, f.caja);
  ponerRenglones(lineas, p.el);
  if (mover) encuadrar(actual);
}

// ---- Acercar la pagina a la columna que se lee (como en el celular) ----
// Cada frase sabe en que recuadro (parrafo) esta. Para acercar la pagina sin
// que salte con cada titulo corto se usa el ancho de su columna: entre los
// parrafos anchos de esa pagina que pasan por el centro de la frase, el mas
// ancho de los que caben en media pagina (una de dos columnas); si no hay
// ninguno, el mas ancho de todos.
function anchosDeColumna() {
  const anchas = new Map();
  for (const f of F) {
    if (f.caja && f.caja[2] - f.caja[0] >= 250) {
      if (!anchas.has(f.pag)) anchas.set(f.pag, []);
      anchas.get(f.pag).push(f.caja);
    }
  }
  const media = c => c[2] <= 560 || c[0] >= 440;
  const mas = (a, c) => (!a || c[2] - c[0] > a[1] - a[0]) ? [c[0], c[2]] : a;
  return F.map(f => {
    if (!f.caja) return null;
    const cx = (f.caja[0] + f.caja[2]) / 2;
    let columna = null, entera = null;
    for (const c of anchas.get(f.pag) || []) {
      if (c[0] > cx || cx > c[2]) continue;
      if (media(c)) columna = mas(columna, c); else entera = mas(entera, c);
    }
    // Un parrafo propio que cruza la mitad (un resumen a todo lo ancho) no es de una columna.
    if (f.caja[0] < 400 && f.caja[2] > 600) columna = null;
    return columna || entera || [f.caja[0], f.caja[2]];
  });
}
const COLUMNAS = anchosDeColumna(), botonAcercar = document.getElementById('acercar');
const entre = (x, a, b) => Math.min(Math.max(x, a), b);
// entera: la pagina al ancho del panel. columna: se ajusta sola a lo que suena.
// manual: el tamano que cada quien elige, y se queda asi en todas las lecturas.
const ZOOM_MIN = 0.5, ZOOM_MAX = 3, PASOS_ZOOM = [0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3];
let modoPagina = 'entera', zoomManual = 1, zoomVisto = 1, anchoMarco = 0, anchoHoja = 0, anchoPrincipal = 0;
const principal = document.querySelector('main'), zoomMenos = document.getElementById('zoom-menos'),
      zoomMas = document.getElementById('zoom-mas'), zoomValor = document.getElementById('zoom-valor');
try {
  const modo = localStorage.getItem('audiolector-pagina'), z = +localStorage.getItem('audiolector-zoom');
  if (modo === 'columna') modoPagina = 'columna';
  else if (modo === 'manual' && z >= ZOOM_MIN && z <= ZOOM_MAX) { modoPagina = 'manual'; zoomManual = z; }
} catch (e) {}
function zoomDe(k) {
  if (modoPagina === 'manual') return zoomManual;
  const col = COLUMNAS[k];
  if (modoPagina !== 'columna' || !col) return 1;
  return entre(940 / Math.max(col[1] - col[0], 80), 1, 2.6);
}
// La frase de referencia: la que suena o, antes de empezar, la primera de la pagina.
const enFoco = () => actual >= 0 ? actual : F.findIndex(f => f.pag === pagina && f.caja);
function ajustarAnchoPaginas(pw) {
  if (pw === anchoMarco) return false;
  marco.style.width = pw ? pw + 'px' : '';
  anchoMarco = pw;
  for (const p of pags.values()) {
    p.el.style.height = pw ? Math.round(pw * p.alto / p.ancho) + 'px' : '';
  }
  return true;
}
// El ancho de la pagina con ese zoom. En Solo PDF el panel crece con la pagina
// mientras haya ventana, para no obligar a moverla de lado.
function aplicarZoom(z) {
  if (!anchoHoja) {
    principal.style.maxWidth = '';
    anchoHoja = hoja.clientWidth;
    anchoPrincipal = principal.offsetWidth;
  }
  if (anchoHoja < 40) { anchoHoja = 0; return false; }
  const pw = z === 1 ? 0 : Math.round(anchoHoja * z);
  principal.style.maxWidth = vistaActual === 'pdf' && modoPagina === 'manual' && z > 1
    ? anchoPrincipal + pw - anchoHoja + 'px' : '';
  zoomVisto = z;
  pintarZoom();
  pedirNitidez();
  return ajustarAnchoPaginas(pw);
}
function pintarZoom() {
  zoomValor.textContent = Math.round(zoomVisto * 100) + ' %';
  zoomMenos.disabled = zoomVisto <= ZOOM_MIN;
  zoomMas.disabled = zoomVisto >= ZOOM_MAX;
}
// Cambia el tamano sin perder el sitio: lo que esta en (x, y) sigue ahi; sin
// punto, el centro del panel. Si la voz se queda por fuera, vuelve a ella.
function cambiarTamano(cambio, x, y) {
  const r = hoja.getBoundingClientRect();
  if (r.width < 40) { cambio(); return; }
  const seguia = !libreHoja && actual >= 0;
  if (x == null) { x = r.left + hoja.clientWidth / 2; y = r.top + hoja.clientHeight / 2; }
  const p = pags.get(pagNums.find(n => pags.get(n).el.getBoundingClientRect().bottom >= y) ?? pagNums[pagNums.length - 1]);
  const a = p.el.getBoundingClientRect(), fx = (x - a.left) / a.width, fy = (y - a.top) / a.height;
  cambio();
  const b = p.el.getBoundingClientRect();
  hoja.scrollTo({left: hoja.scrollLeft + b.left + fx * b.width - x, top: hoja.scrollTop + b.top + fy * b.height - y,
    behavior: 'instant'});
  if (seguia && !renglonALaVista()) encuadrar(actual, false);
}
function ponerZoom(z, x, y) {
  z = entre(Math.round(z * 100) / 100, ZOOM_MIN, ZOOM_MAX);
  if (z === zoomVisto && modoPagina !== 'columna') return;
  cambiarTamano(() => {
    modoPagina = z === 1 ? 'entera' : 'manual';
    zoomManual = z;
    aplicarZoom(z);
  }, x, y);
  try {
    localStorage.setItem('audiolector-pagina', modoPagina);
    localStorage.setItem('audiolector-zoom', String(z));
  } catch (e) {}
  pintarAcercar();
}
const pasoZoom = d => ponerZoom(d > 0 ? PASOS_ZOOM.find(z => z > zoomVisto + 0.004) ?? ZOOM_MAX
                                      : PASOS_ZOOM.findLast(z => z < zoomVisto - 0.004) ?? ZOOM_MIN);
// Cambio el ancho de la ventana o del panel: se vuelve a medir y se conserva el zoom.
function remedirPagina() {
  anchoHoja = 0;
  anchoMarco = -1;
  if (vistaActual === 'texto' || !pagNums.length) return;
  if (actual >= 0 && !libreHoja) encuadrar(actual, false);
  else cambiarTamano(() => aplicarZoom(zoomDe(enFoco())));
}
zoomMenos.addEventListener('click', () => pasoZoom(-1));
zoomMas.addEventListener('click', () => pasoZoom(1));
zoomValor.addEventListener('click', () => ponerZoom(1));
// Ctrl y la rueda (o pellizcar en el panel tactil) sobre la pagina: solo crece la pagina, no toda la ventana.
hoja.addEventListener('wheel', e => {
  if (!e.ctrlKey) return;
  e.preventDefault();
  const d = entre(e.deltaY * (e.deltaMode ? 30 : 1), -100, 100);
  ponerZoom(zoomVisto * Math.exp(-d * 0.0015) + (d < 0 ? 0.004 : -0.004), e.clientX, e.clientY);
}, {passive: false});
// Que la frase quede a la vista dentro de la pila continua de paginas, con el zoom que haya.
function encuadrar(k, suave = true) {
  const f = F[k], p = f ? pags.get(f.pag) : null;
  if (!f || !f.caja || !p) return;
  if (hoja.clientWidth < 40 || hoja.clientHeight < 40) return;
  if (aplicarZoom(zoomDe(k))) suave = false;
  const W = hoja.clientWidth, H = hoja.clientHeight;
  precargarVecinas(f.pag);
  const ancho = p.el.offsetWidth, alto = p.el.offsetHeight, pagTop = p.el.offsetTop;
  if (alto < 50) return;
  const foco = f.lin && f.lin.length ? f.lin : [f.caja];
  const y0 = pagTop + Math.min(...foco.map(l => l[1])) / 1000 * alto;
  const y1 = pagTop + Math.max(...foco.map(l => l[3])) / 1000 * alto;
  const col = COLUMNAS[k] || [f.caja[0], f.caja[2]];
  const x0 = col[0] / 1000 * ancho, x1 = col[1] / 1000 * ancho;
  let left = hoja.scrollLeft, top = hoja.scrollTop;
  if (x0 < left || x1 > left + W) left = x1 - x0 <= W ? (x0 + x1) / 2 - W / 2 : x0 - 6;
  if (y0 < top + H * 0.1 || y1 > top + H * 0.9) top = (y0 + Math.min(y1, y0 + H * 0.7)) / 2 - H * 0.4;
  left = entre(left, 0, Math.max(0, ancho - W));
  top = entre(top, 0, Math.max(0, marco.offsetHeight - H));
  if (Math.abs(left - hoja.scrollLeft) > 1 || Math.abs(top - hoja.scrollTop) > 1)
    hoja.scrollTo({left, top, behavior: suave ? 'smooth' : 'auto'});
}
function pintarAcercar() {
  botonAcercar.textContent = modoPagina === 'columna' ? 'Página entera' : 'Ajustar a la columna';
  botonAcercar.title = modoPagina === 'columna' ? 'Ver la página completa' : 'Acercar sola la página a la columna que se lee';
}
botonAcercar.addEventListener('click', () => {
  modoPagina = modoPagina === 'columna' ? 'entera' : 'columna';
  try { localStorage.setItem('audiolector-pagina', modoPagina); } catch (e) {}
  pintarAcercar();
  soltarHoja(false);
  encuadrar(enFoco(), false);
});
pintarAcercar();

// ---- Mirar a otro lado: el texto o la pagina dejan de seguir la voz ----
// Al mover el texto o la pagina con la rueda, el teclado o la barra, esa vista
// se queda donde la dejaste y aparece un boton para volver a la frase que suena.
// Si la frase vuelve a quedar a la vista (la voz llego hasta ahi, o regresaste
// a mano), vuelve a seguirla sola.
const volverFrase = document.getElementById('volver-frase'), seguirVoz = document.getElementById('seguir-voz');
let libreTexto = 0, libreHoja = 0, revisado = 0;     // cuando se movio por ultima vez (0: sigue la voz)
function mirarAparte(cual) {
  if (actual < 0) return;
  if (cual === 'texto') { libreTexto = Date.now(); volverFrase.hidden = false; }
  else { libreHoja = Date.now(); seguirVoz.hidden = false; }
}
function soltarTexto(volver) {
  libreTexto = 0;
  volverFrase.hidden = true;
  if (volver && actual >= 0) document.getElementById('f' + F[actual].n).scrollIntoView({block: 'center', behavior: 'smooth'});
}
function soltarHoja(volver) {
  libreHoja = 0;
  seguirVoz.hidden = true;
  if (volver && actual >= 0) { mostrarPagina(F[actual].pag); colocar(F[actual]); }
}
const soltarTodo = () => { soltarTexto(false); soltarHoja(false); };
function fraseALaVista() {
  const r = document.getElementById('f' + F[actual].n).getBoundingClientRect();
  return r.top >= 90 && r.bottom <= innerHeight - 40;
}
function renglonALaVista() {
  const f = actual >= 0 ? F[actual] : null;
  if (!f || !pags.has(f.pag)) return false;
  const el = renglones.find(d => d.style.display !== 'none') || caja;
  if (el.style.display === 'none') return false;
  const r = el.getBoundingClientRect(), h = hoja.getBoundingClientRect();
  return r.top >= h.top && r.bottom <= h.bottom && r.left >= h.left - 1 && r.right <= h.right + 1;
}
function quizaSoltar() {
  const ahora = Date.now();
  if (actual < 0 || ahora - revisado < 400) return;
  revisado = ahora;
  if (libreTexto && ahora - libreTexto > 1500 && fraseALaVista()) soltarTexto(false);
  if (libreHoja && ahora - libreHoja > 1500 && renglonALaVista()) soltarHoja(false);
}
volverFrase.addEventListener('click', () => soltarTexto(true));
seguirVoz.addEventListener('click', () => soltarHoja(true));
addEventListener('wheel', e => {
  if (e.ctrlKey || e.target.closest('#indice, .flotante, header, #hoja-botones')) return;
  if (e.target.closest('#hoja')) {
    // En el borde de la pagina la rueda pasa al texto.
    const baja = e.deltaY > 0, puede = baja ? hoja.scrollTop + hoja.clientHeight < hoja.scrollHeight - 1 : hoja.scrollTop > 0;
    mirarAparte(puede || e.deltaX ? 'hoja' : 'texto');
  } else mirarAparte('texto');
}, {passive: true});
addEventListener('touchmove', e => {
  if (!e.target.closest('#indice, .flotante, header')) mirarAparte(e.target.closest('#hoja') ? 'hoja' : 'texto');
}, {passive: true});
// La barra de desplazamiento: la de la ventana o la de la pagina.
addEventListener('pointerdown', e => {
  if (e.clientX >= document.documentElement.clientWidth) mirarAparte('texto');
  else if (e.target === hoja && (e.offsetX >= hoja.clientWidth || e.offsetY >= hoja.clientHeight)) mirarAparte('hoja');
});
addEventListener('keydown', e => {
  if (/^(PageUp|PageDown|ArrowUp|ArrowDown|Home|End)$/.test(e.key) && !e.ctrlKey && !e.altKey
      && !/INPUT|SELECT|AUDIO|TEXTAREA/.test(e.target.tagName) && !e.target.closest('#indice')) mirarAparte('texto');
});

function marcar(i) {
  if (i === actual) return;
  if (actual >= 0) document.getElementById('f' + F[actual].n).classList.remove('suena');
  actual = i;
  alSonar(i);
  if (i < 0) { caja.style.display = 'none'; ponerRenglones([]); soltarTodo(); return; }
  const f = F[i], el = document.getElementById('f' + f.n);
  el.classList.add('suena');
  if (!libreTexto) {
    const r = el.getBoundingClientRect();
    if (r.top < 90 || r.bottom > innerHeight - 40) el.scrollIntoView({block: 'center', behavior: 'smooth'});
  }
  if (!libreHoja) { mostrarPagina(f.pag); colocar(f); }
  else colocar(f, false);
}
addEventListener('resize', () => { remedirPagina(); if (actual >= 0) colocar(F[actual], false); });
function cualSuena(ms) {
  let a = 0, b = F.length - 1, r = -1;
  while (a <= b) { const m = (a + b) >> 1; if (F[m].ini <= ms) { r = m; a = m + 1; } else b = m - 1; }
  return r;
}
function seguir() { marcar(cualSuena(audio.currentTime * 1000)); quizaSoltar(); if (!audio.paused) requestAnimationFrame(seguir); }
audio.addEventListener('play', seguir);
audio.addEventListener('seeked', seguir);
audio.addEventListener('timeupdate', seguir);
document.querySelector('article').addEventListener('click', e => {
  if (!getSelection().isCollapsed) return;           // se estaba seleccionando para marcar
  const marca = e.target.closest('mark.nota');
  if (marca) { abrirEditor(marca.dataset.nota); return; }
  const el = e.target.closest('.f[data-ini]');
  if (!el) return;
  soltarTodo();
  audio.currentTime = el.dataset.ini / 1000 + 0.01;
  audio.play().catch(() => {});
});
document.getElementById('velocidad').addEventListener('change', e => audio.playbackRate = +e.target.value);
document.getElementById('ver').addEventListener('change', e => document.body.classList.toggle('limpio', !e.target.checked));
const vistaModoEl = document.getElementById('vista-modo'), cabecera = document.querySelector('header');
function medir() { document.documentElement.style.setProperty('--cabecera', cabecera.offsetHeight + 'px'); }
let vistaActual = 'ambos';
// Van antes de aplicarVista: las usa al abrir con una vista guardada.
let selPdf = null;
const barrita = document.getElementById('barrita');
function aplicarVista(modo, guardar = false) {
  const hayPdf = pagNums.length > 0;
  vistaModoEl.hidden = !hayPdf;
  vistaActual = hayPdf && (modo === 'pdf' || modo === 'texto' || modo === 'ambos') ? modo : (hayPdf ? 'ambos' : 'texto');
  document.body.classList.toggle('sin-pagina', vistaActual === 'texto');
  document.body.classList.toggle('solo-pdf', vistaActual === 'pdf');
  vistaModoEl.querySelectorAll('button[data-vista]').forEach(b => {
    b.setAttribute('aria-pressed', String(b.dataset.vista === vistaActual));
  });
  if (guardar) try { localStorage.setItem('audiolector-vista', vistaActual); } catch (e) {}
  if (vistaActual === 'texto' && typeof limpiarSelPdf === 'function' && selPdf) {
    limpiarSelPdf();
    barrita.hidden = true;
  }
  if (vistaActual === 'pdf' && typeof selPdf !== 'undefined' && !selPdf) {
    barrita.hidden = true;
  }
  medir();
  anchoMarco = -1;
  anchoHoja = 0;
  principal.style.maxWidth = '';
  requestAnimationFrame(() => {
    if (vistaActual !== 'texto') { aplicarZoom(zoomDe(enFoco())); encuadrar(enFoco(), false); }
    if (vistaActual !== 'pdf' && !libreTexto && actual >= 0) {
      const el = document.getElementById('f' + F[actual].n);
      if (el) el.scrollIntoView({block: 'center', behavior: 'auto'});
    }
  });
}
vistaModoEl.addEventListener('click', e => {
  const b = e.target.closest('button[data-vista]');
  if (b) aplicarVista(b.dataset.vista, true);
});
let vistaGuardada = null;
try { vistaGuardada = localStorage.getItem('audiolector-vista'); } catch (e) {}
aplicarVista(vistaGuardada || (innerWidth > 900 ? 'ambos' : 'texto'), false);
addEventListener('resize', medir);
medir();
document.addEventListener('keydown', e => {
  const escribiendo = /INPUT|SELECT|AUDIO|SUMMARY|BUTTON|TEXTAREA/.test(e.target.tagName);
  if (e.code === 'Space' && !escribiendo) {
    e.preventDefault(); audio.paused ? audio.play() : audio.pause();
  } else if (e.key === 'Escape' && (!barrita.hidden || !editor.hidden)) { esconderFlotantes(); }
  else if (e.key === 'Escape' && abierto() && estrecho()) ponerIndice(false);
  else if ((e.key === 'i' || e.key === 'I') && !e.ctrlKey && !e.metaKey && !e.altKey && !/INPUT|SELECT|TEXTAREA/.test(e.target.tagName))
    ponerIndice(!abierto(), true);
  else if (/^[-+0]$/.test(e.key) && !e.ctrlKey && !e.metaKey && !e.altKey && vistaActual !== 'texto' && pagNums.length
           && !/INPUT|SELECT|TEXTAREA/.test(e.target.tagName))
    e.key === '0' ? ponerZoom(1) : pasoZoom(e.key === '+' ? 1 : -1);
});
// El indice abre solo en pantallas anchas, salvo que la ultima vez se haya cerrado.
let preferido = null;
try { preferido = localStorage.getItem('audiolector-indice'); } catch (e) {}
ponerIndice(!estrecho() && preferido !== '0');
alSonar(F.length ? 0 : -1);
if (F.length) mostrarPagina(F[0].pag);
// ---- Notas: resaltar, subrayar y anotar ----
// Desde Audiolector (http://127.0.0.1) se guardan en la carpeta de la lectura:
// notas.json y notas.md. Cada nota marca un pedazo del texto, desde la frase k0
// (letra o0) hasta la k1 (letra o1); k cuenta todas las frases del texto. Lleva
// la cita para encontrarla otra vez si el texto cambio al rehacer la lectura.
// Lo que no se alcanzo a guardar queda en este navegador y se manda despues.
const EN_SERVIDOR = /^https?:$/.test(location.protocol);
const CARPETA = decodeURIComponent(location.pathname.split('/').slice(-2, -1)[0] || '');
const PENDIENTES = 'audiolector-notas:' + CARPETA;
const articulo = document.querySelector('article');
const spanK = [];
articulo.querySelectorAll('.f[data-k]').forEach(s => { spanK[+s.dataset.k] = s; });
const nDeK = spanK.map(s => (s && s.id) ? +s.id.slice(1) : null);
const editor = document.getElementById('editor'),
      listaNotas = document.getElementById('lista-notas'), estadoEl = document.getElementById('estado-guardado'),
      textoNota = document.getElementById('texto-nota'), panel = document.getElementById('indice');
let notas = [], seleccion = null, editando = null, tGuardar = 0, tReintento = 0;
const vivas = () => notas.filter(x => !x.borrada);
window.conNotas = true;
const nuevoId = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);

// La frase que suena en k o la siguiente (para el minuto y la pagina de una nota).
function nCercano(k) {
  for (let j = k; j < spanK.length; j++) if (nDeK[j] != null) return nDeK[j];
  for (let j = k; j >= 0; j--) if (nDeK[j] != null) return nDeK[j];
  return -1;
}
// La letra off de la frase k, como (nodo de texto, posicion).
function punto(k, off) {
  const s = spanK[k];
  if (!s) return null;
  const w = document.createTreeWalker(s, NodeFilter.SHOW_TEXT);
  let llevo = 0, ultimo = null;
  while (w.nextNode()) {
    const t = w.currentNode;
    if (off < llevo + t.length) return {node: t, offset: off - llevo};
    llevo += t.length;
    ultimo = t;
  }
  return ultimo ? {node: ultimo, offset: ultimo.length} : null;
}
function offsetEn(s, nodo, pos) {
  const r = document.createRange();
  r.selectNodeContents(s);
  r.setEnd(nodo, pos);
  return r.toString().length;
}
// Lo seleccionado, como frases y letras; null si no toca el texto.
function anclasDe(r) {
  let a = null, b = null;
  for (let k = 0; k < spanK.length; k++) {
    const s = spanK[k];
    if (!s || !r.intersectsNode(s)) continue;
    if (a === null) a = k;
    b = k;
  }
  if (a === null) return null;
  let o0 = spanK[a].contains(r.startContainer) ? offsetEn(spanK[a], r.startContainer, r.startOffset) : 0;
  let o1 = spanK[b].contains(r.endContainer) ? offsetEn(spanK[b], r.endContainer, r.endOffset) : spanK[b].textContent.length;
  if (b > a && o1 === 0) { b--; o1 = spanK[b].textContent.length; }
  if (b > a && o0 >= spanK[a].textContent.length) { a++; o0 = 0; }
  const ta = spanK[a].textContent, tb = spanK[b].textContent;
  while (o0 < ta.length && /\s/.test(ta[o0])) o0++;
  while (o1 > 0 && /\s/.test(tb[o1 - 1])) o1--;
  if (a === b && o1 <= o0) return null;
  return {k0: a, o0, k1: b, o1};
}
function citaDe(x) {
  if (x.k0 === x.k1) return spanK[x.k0].textContent.slice(x.o0, x.o1);
  const partes = [spanK[x.k0].textContent.slice(x.o0)];
  for (let k = x.k0 + 1; k < x.k1; k++) if (spanK[k]) partes.push(spanK[k].textContent);
  partes.push(spanK[x.k1].textContent.slice(0, x.o1));
  return partes.join(' ').replace(/\s+/g, ' ').trim();
}
// Si el texto cambio (la lectura se rehizo), se busca la cita.
function buscarCita(cita) {
  const inicios = [];
  let todo = '';
  spanK.forEach((s, k) => {
    if (!s) return;
    inicios.push([k, todo.length]);
    todo += s.textContent.replace(/\s+/g, ' ') + ' ';
  });
  const i = todo.indexOf(cita);
  if (i < 0) return null;
  const donde = pos => {
    let j = 0;
    while (j + 1 < inicios.length && inicios[j + 1][1] <= pos) j++;
    return [inicios[j][0], pos - inicios[j][1]];
  };
  const [k0, o0] = donde(i), [k1, o1] = donde(i + cita.length);
  return {k0, o0, k1, o1};
}
function clasesDe(x) {
  return 'nota ' + (x.estilo === 'subrayado' ? 'sub' : 'c-' + x.color) + ((x.nota || '').trim() ? ' con-nota' : '');
}
function ponerClases(x) {
  const ms = articulo.querySelectorAll('mark[data-nota="' + x.id + '"]');
  ms.forEach((m, i) => { m.className = clasesDe(x) + (i === ms.length - 1 ? ' fin' : ''); });
}
function envolver(x) {
  const a = punto(x.k0, x.o0), b = punto(x.k1, x.o1);
  if (!a || !b) return false;
  const r = document.createRange();
  try { r.setStart(a.node, a.offset); r.setEnd(b.node, b.offset); } catch (e) { return false; }
  const raiz = r.commonAncestorContainer.nodeType === 1 ? r.commonAncestorContainer : r.commonAncestorContainer.parentNode;
  const w = document.createTreeWalker(raiz, NodeFilter.SHOW_TEXT), nodos = [];
  while (w.nextNode()) {
    const t = w.currentNode;
    if (r.intersectsNode(t) && t.parentNode.closest('.f[data-k]')) nodos.push(t);
  }
  for (const t of nodos) {
    const ini = t === a.node ? a.offset : 0, fin = t === b.node ? b.offset : t.length;
    if (fin <= ini) continue;
    let pieza = t;
    if (fin < pieza.length) pieza.splitText(fin);
    if (ini > 0) pieza = pieza.splitText(ini);
    const m = document.createElement('mark');
    m.dataset.nota = x.id;
    pieza.parentNode.insertBefore(m, pieza);
    m.appendChild(pieza);
  }
  ponerClases(x);
  return true;
}
function desenvolver(id) {
  articulo.querySelectorAll('mark[data-nota="' + id + '"]').forEach(m => {
    const padre = m.parentNode;
    while (m.firstChild) padre.insertBefore(m.firstChild, m);
    padre.removeChild(m);
    padre.normalize();
  });
}
function ubicarNota(x) {
  if (x.color === 'rosa') x.color = 'rojo';           // hasta el 2026-10-17 habia rosa
  const limpio = t => (t || '').replace(/\s+/g, ' ').trim();
  if (!(spanK[x.k0] && spanK[x.k1] && limpio(citaDe(x)) === limpio(x.cita))) {
    const otra = buscarCita(limpio(x.cita));
    if (!otra) { x.perdida = true; return; }
    Object.assign(x, otra);
  }
  x.perdida = false;
  if (!envolver(x)) x.perdida = true;
}

// En las paginas del PDF, los renglones de las frases marcadas.
function pintarMarcasPagina() {
  marco.querySelectorAll('.marca-pag').forEach(d => d.remove());
  for (const x of vivas()) {
    if (x.perdida) continue;
    for (let k = x.k0; k <= x.k1; k++) {
      const n = nDeK[k];
      if (n == null || !F[n].lin) continue;
      const p = pags.get(F[n].pag);
      if (!p) continue;
      for (const l of F[n].lin) {
        const d = document.createElement('div');
        d.className = 'marca-pag ' + (x.estilo === 'subrayado' ? 'c-sub' : 'c-' + x.color);
        d.dataset.nota = x.id;
        ubicar(d, l);
        if (caja.parentNode === p.el) p.el.insertBefore(d, caja);
        else p.el.appendChild(d);
      }
    }
  }
}

// ---- Guardar ----
function ponerEstado(texto, mal) {
  estadoEl.textContent = texto;
  estadoEl.classList.toggle('mal', !!mal);
}
function aMarkdown() {
  const v = vivas().filter(x => !x.perdida).sort((a, b) => a.k0 - b.k0 || a.o0 - b.o0);
  if (!v.length) return '';
  const h1 = document.querySelector('header h1'), titulo = h1.firstChild.textContent.trim();
  const hoy = new Date().toLocaleDateString('es-CO', {day: 'numeric', month: 'long', year: 'numeric'});
  const r = ['# Notas: ' + titulo, '', h1.querySelector('small').textContent + '. Notas de Audiolector, ' + hoy + '.', ''];
  let sec = -2;
  for (const x of v) {
    const n0 = nCercano(x.k0), k = n0 >= 0 ? seccionDe(n0) : -1;
    if (k !== sec) { sec = k; if (k >= 0) r.push('## ' + I[k].t, ''); }
    const pag = n0 >= 0 ? F[n0].pag : null;
    r.push('> ' + x.cita + (pag ? ' (p. ' + pag + ')' : ''), '');
    if ((x.nota || '').trim()) r.push(x.nota.trim(), '');
  }
  return r.join('\n');
}
function guardarNotas() {
  pintarListaNotas();
  pintarMarcasPagina();
  try { localStorage.setItem(PENDIENTES, JSON.stringify({notas, cuando: Date.now()})); } catch (e) {}
  clearTimeout(tGuardar);
  tGuardar = setTimeout(enviarNotas, 400);
}
async function enviarNotas() {
  clearTimeout(tReintento);
  if (!EN_SERVIDOR) return;
  const limpias = notas.map(({perdida, ...resto}) => resto);
  try {
    const r = await fetch('notas.json', {method: 'PUT', headers: {'Content-Type': 'application/json'},
                                         body: JSON.stringify({notas: limpias, md: aMarkdown()})});
    if (!r.ok) throw new Error('HTTP ' + r.status);
    try { localStorage.removeItem(PENDIENTES); } catch (e) {}
    ponerEstado('Guardado en la carpeta de la lectura (notas.json y notas.md).');
    // En el disco habia notas que este visor no tenia (llegaron del iPhone): se cargan.
    if ((await r.json().catch(() => ({}))).faltan) {
      for (const x of vivas()) desenvolver(x.id);
      await cargarNotas();
    }
  } catch (e) {
    ponerEstado('Todavía sin guardar: abre Audiolector y se guarda solo.', true);
    tReintento = setTimeout(enviarNotas, 15000);
  }
}
// La misma regla que el iPhone y servidor.py: por id, gana la editada despues.
function unirNotas(a, b) {
  const juntas = new Map();
  for (const lista of [a, b]) for (const n of lista || []) {
    if (!n || typeof n.id !== 'string') continue;
    const {perdida, ...x} = n, antes = juntas.get(x.id);
    if (!antes || (x.editada || 0) > (antes.editada || 0)) juntas.set(x.id, x);
  }
  return [...juntas.values()].sort((p, q) => (p.k0 || 0) - (q.k0 || 0) || (p.o0 || 0) - (q.o0 || 0));
}
async function cargarNotas() {
  if (!EN_SERVIDOR) { pintarListaNotas(); return; }
  let disco = {};
  try { disco = await (await fetch('notas.json', {cache: 'no-store'})).json(); } catch (e) {}
  let pendiente = null;
  try { pendiente = JSON.parse(localStorage.getItem(PENDIENTES) || 'null'); } catch (e) {}
  const deDisco = Array.isArray(disco.notas) ? disco.notas : [];
  if (pendiente && Array.isArray(pendiente.notas)) {
    notas = unirNotas(pendiente.notas, deDisco);       // lo que no se alcanzo a guardar, sin perder lo del disco
    setTimeout(enviarNotas, 500);
  } else {
    notas = deDisco;
    if (disco.rehacer_md) setTimeout(enviarNotas, 500);     // llegaron notas del iPhone: notas.md al dia
  }
  for (const x of vivas()) ubicarNota(x);
  pintarListaNotas();
  pintarMarcasPagina();
}

// ---- La barrita al seleccionar y el cuadro de cada marca ----
function posicionar(el, r) {
  el.hidden = false;
  const w = el.offsetWidth, h = el.offsetHeight, arriba = cabecera.offsetHeight + 6;
  let x = r.left + r.width / 2 - w / 2, y = r.top - h - 8;
  if (y < arriba) y = r.bottom + 8;
  x = Math.max(8, Math.min(x, innerWidth - w - 8));
  y = Math.max(arriba, Math.min(y, innerHeight - h - 8));
  el.style.left = (x + scrollX) + 'px';
  el.style.top = (y + scrollY) + 'px';
}
let dragPdf = null;
function kDeN(n) {
  const s = n >= 0 ? document.getElementById('f' + n) : null;
  return s && s.dataset.k != null ? +s.dataset.k : -1;
}
function anclasDeFrases(n0, n1) {
  const a = Math.min(n0, n1), b = Math.max(n0, n1);
  const k0 = kDeN(a), k1 = kDeN(b);
  if (k0 < 0 || k1 < 0 || !spanK[k0] || !spanK[k1]) return null;
  const ta = spanK[k0].textContent, tb = spanK[k1].textContent;
  let o0 = 0, o1 = tb.length;
  while (o0 < ta.length && /\s/.test(ta[o0])) o0++;
  while (o1 > 0 && /\s/.test(tb[o1 - 1])) o1--;
  if (k0 === k1 && o1 <= o0) return null;
  return {k0, o0, k1, o1};
}
function notaEnFrase(n) {
  const k = kDeN(n);
  if (k < 0) return null;
  return vivas().find(x => !x.perdida && x.k0 <= k && k <= x.k1) || null;
}
function limpiarSelPdf() {
  selPdf = null;
  marco.querySelectorAll('.sel-pag').forEach(d => d.remove());
}
function pintarSelPdf(n0, n1) {
  marco.querySelectorAll('.sel-pag').forEach(d => d.remove());
  const a = Math.min(n0, n1), b = Math.max(n0, n1);
  for (let i = a; i <= b; i++) {
    const f = F[i], p = f ? pags.get(f.pag) : null;
    if (!p) continue;
    for (const l of f.lin && f.lin.length ? f.lin : f.caja ? [f.caja] : []) {
      const d = document.createElement('div');
      d.className = 'sel-pag';
      ubicar(d, l);
      p.el.appendChild(d);
    }
  }
}
function rectDeFrasesPdf(n0, n1) {
  const sels = [...marco.querySelectorAll('.sel-pag')];
  if (sels.length) {
    const rs = sels.map(d => d.getBoundingClientRect());
    const left = Math.min(...rs.map(r => r.left)), right = Math.max(...rs.map(r => r.right));
    const top = Math.min(...rs.map(r => r.top)), bottom = Math.max(...rs.map(r => r.bottom));
    return {left, top, right, bottom, width: right - left, height: bottom - top};
  }
  const f = F[Math.min(n0, n1)], p = f ? pags.get(f.pag) : null;
  if (p && f && f.caja) {
    const rp = p.el.getBoundingClientRect();
    const left = rp.left + f.caja[0] / 1000 * rp.width, right = rp.left + f.caja[2] / 1000 * rp.width;
    const top = rp.top + f.caja[1] / 1000 * rp.height, bottom = rp.top + f.caja[3] / 1000 * rp.height;
    return {left, top, right, bottom, width: right - left, height: bottom - top};
  }
  return {left: innerWidth / 2, top: innerHeight / 2, width: 0, bottom: innerHeight / 2};
}
function abrirSelPdf(n0, n1) {
  if (!EN_SERVIDOR) return false;
  const a = Math.min(n0, n1), b = Math.max(n0, n1);
  if (a === b) {
    const ex = notaEnFrase(a);
    if (ex) {
      limpiarSelPdf();
      abrirEditor(ex.id, false, rectDeFrasesPdf(a, b));
      return true;
    }
  }
  const anc = anclasDeFrases(a, b);
  if (!anc) return false;
  getSelection().removeAllRanges();
  if (!editor.hidden) cerrarEditor();
  selPdf = {n0: a, n1: b};
  seleccion = anc;
  pintarSelPdf(a, b);
  posicionar(barrita, rectDeFrasesPdf(a, b));
  return true;
}
marco.addEventListener('mousedown', e => {
  if (!EN_SERVIDOR || e.button !== 0) return;
  const pagEl = e.target.closest('.pag-hoja');
  if (!pagEl) return;
  const n = fraseEnPunto(pagEl, e.clientX, e.clientY);
  if (n < 0) return;
  e.preventDefault();
  dragPdf = {nStart: n, nEnd: n, x0: e.clientX, y0: e.clientY, activo: false};
});
addEventListener('mousemove', e => {
  if (!dragPdf) return;
  if (!dragPdf.activo && Math.hypot(e.clientX - dragPdf.x0, e.clientY - dragPdf.y0) >= 6) {
    dragPdf.activo = true;
    getSelection().removeAllRanges();
    if (!editor.hidden) cerrarEditor();
    pintarSelPdf(dragPdf.nStart, dragPdf.nEnd);
  }
  if (!dragPdf.activo) return;
  const hit = document.elementFromPoint(e.clientX, e.clientY)?.closest('.pag-hoja');
  if (!hit) return;
  const n = fraseEnPunto(hit, e.clientX, e.clientY);
  if (n >= 0 && n !== dragPdf.nEnd) {
    dragPdf.nEnd = n;
    pintarSelPdf(dragPdf.nStart, dragPdf.nEnd);
  }
});
addEventListener('mouseup', () => {
  if (!dragPdf) return;
  const d = dragPdf;
  dragPdf = null;
  if (!d.activo) return;
  suprimirClicPdf = Date.now();
  abrirSelPdf(d.nStart, d.nEnd);
});
marco.addEventListener('contextmenu', e => {
  if (!EN_SERVIDOR) return;
  const pagEl = e.target.closest('.pag-hoja');
  if (!pagEl) return;
  const n = fraseEnPunto(pagEl, e.clientX, e.clientY);
  if (n < 0) return;
  e.preventDefault();
  abrirSelPdf(n, n);
});

function esconderFlotantes() {
  barrita.hidden = true;
  limpiarSelPdf();
  if (!editor.hidden) cerrarEditor();
}
function mirarSeleccion() {
  if (!EN_SERVIDOR) return;
  const sel = getSelection();
  if (!sel.rangeCount || sel.isCollapsed) { if (!selPdf) barrita.hidden = true; return; }
  const r = sel.getRangeAt(0);
  if (!articulo.contains(r.commonAncestorContainer)) { if (!selPdf) barrita.hidden = true; return; }
  limpiarSelPdf();
  seleccion = anclasDe(r);
  if (!seleccion) { barrita.hidden = true; return; }
  if (!editor.hidden) cerrarEditor();
  posicionar(barrita, r.getBoundingClientRect());
}
articulo.addEventListener('mouseup', () => setTimeout(mirarSeleccion, 0));
articulo.addEventListener('keyup', e => { if (e.shiftKey) mirarSeleccion(); });
let ultimoRectPdf = null;
function crear(props) {
  if (!seleccion) return null;
  ultimoRectPdf = selPdf ? rectDeFrasesPdf(selPdf.n0, selPdf.n1) : null;
  const dup = vivas().find(n => !n.perdida && n.k0 === seleccion.k0 && n.o0 === seleccion.o0 &&
                                n.k1 === seleccion.k1 && n.o1 === seleccion.o1);
  let x;
  if (dup) {
    x = dup;
    if (props.estilo === 'subrayado') x.estilo = 'subrayado';
    else if (props.color) { x.estilo = 'resaltado'; x.color = props.color; }
    x.editada = Date.now();
    ponerClases(x);
  } else {
    x = Object.assign({id: nuevoId(), k0: seleccion.k0, o0: seleccion.o0, k1: seleccion.k1, o1: seleccion.o1,
                       cita: citaDe(seleccion), color: 'amarillo', estilo: 'resaltado', nota: '',
                       creada: Date.now(), editada: Date.now()}, props);
    notas.push(x);
    envolver(x);
  }
  getSelection().removeAllRanges();
  seleccion = null;
  limpiarSelPdf();
  barrita.hidden = true;
  guardarNotas();
  return x;
}
// Que tocar la barrita no borre lo seleccionado.
barrita.addEventListener('mousedown', e => e.preventDefault());
barrita.addEventListener('click', e => {
  const b = e.target.closest('button');
  if (!b) return;
  if (b.dataset.color) crear({color: b.dataset.color});
  else if (b.dataset.accion === 'subrayar') crear({estilo: 'subrayado'});
  else if (b.dataset.accion === 'nota') { const x = crear({}); if (x) abrirEditor(x.id, true, ultimoRectPdf); }
});
function abrirEditor(id, escribir, rect) {
  const x = notas.find(n => n.id === id && !n.borrada);
  if (!x) return;
  editando = x;
  barrita.hidden = true;
  limpiarSelPdf();
  editor.querySelectorAll('.color').forEach(b => b.classList.toggle('sel', x.estilo !== 'subrayado' && b.dataset.color === x.color));
  editor.querySelector('[data-accion=subrayar]').setAttribute('aria-pressed', String(x.estilo === 'subrayado'));
  textoNota.value = x.nota || '';
  const m = articulo.querySelector('mark[data-nota="' + id + '"]');
  posicionar(editor, rect || (m ? m.getBoundingClientRect() : {left: innerWidth / 2, top: innerHeight / 2, width: 0, bottom: innerHeight / 2}));
  if (escribir) textoNota.focus();
}
function cerrarEditor() {
  if (editando && (editando.nota || '') !== textoNota.value) { editando.nota = textoNota.value; editando.editada = Date.now(); guardarNotas(); }
  editor.hidden = true;
  editando = null;
}
editor.addEventListener('click', e => {
  const b = e.target.closest('button'), x = editando;
  if (!b || !x) return;
  if (b.dataset.color) { x.estilo = 'resaltado'; x.color = b.dataset.color; }
  else if (b.dataset.accion === 'subrayar') x.estilo = x.estilo === 'subrayado' ? 'resaltado' : 'subrayado';
  else if (b.dataset.accion === 'borrar') {
    x.borrada = true;
    x.editada = Date.now();
    desenvolver(x.id);
    editando = null;
    editor.hidden = true;
    guardarNotas();
    return;
  } else if (b.dataset.accion === 'escuchar') {
    const n = nCercano(x.k0);
    cerrarEditor();
    if (n >= 0) { audio.currentTime = F[n].ini / 1000 + 0.01; audio.play().catch(() => {}); }
    return;
  } else if (b.dataset.accion === 'listo') { cerrarEditor(); return; }
  x.editada = Date.now();
  ponerClases(x);
  abrirEditor(x.id);
  guardarNotas();
});
let tEscribir = 0;
textoNota.addEventListener('input', () => {
  const x = editando;
  if (!x) return;
  x.nota = textoNota.value;
  x.editada = Date.now();
  ponerClases(x);
  clearTimeout(tEscribir);
  tEscribir = setTimeout(guardarNotas, 600);
});
// Enter guarda y cierra; Mayus+Enter es otra linea.
textoNota.addEventListener('keydown', e => {
  if (e.key === 'Escape' || (e.key === 'Enter' && !e.shiftKey && !e.isComposing)) {
    e.preventDefault();
    e.stopPropagation();
    cerrarEditor();
  }
});
document.addEventListener('mousedown', e => {
  if (!editor.hidden && !editor.contains(e.target) && !e.target.closest('mark.nota')) cerrarEditor();
  if (!barrita.hidden && !barrita.contains(e.target)) { barrita.hidden = true; limpiarSelPdf(); }
});

// ---- El panel de notas ----
function pintarListaNotas() {
  const v = vivas().sort((a, b) => a.k0 - b.k0 || a.o0 - b.o0);
  document.getElementById('n-notas').textContent = v.length || '';
  document.getElementById('cuenta-notas').textContent = v.length ? ' ' + v.length : '';
  const filas = [];
  if (!EN_SERVIDOR) {
    const li = document.createElement('li');
    li.className = 'vacio';
    li.textContent = 'Para resaltar, subrayar y anotar, abre esta lectura desde Audiolector (Mis lecturas, Escuchar): '
                   + 'así las notas quedan guardadas en su carpeta.';
    filas.push(li);
  } else if (!v.length) {
    const li = document.createElement('li');
    li.className = 'vacio';
    li.textContent = 'Selecciona con el ratón un pedazo del texto para resaltarlo, subrayarlo o dejarle una nota. '
                   + 'Aquí aparecen en orden, y un clic te lleva a cada una.';
    filas.push(li);
  }
  for (const x of v) {
    const li = document.createElement('li'), cita = document.createElement('div'), donde = document.createElement('div');
    li.className = (x.estilo === 'subrayado' ? 'c-sub' : 'c-' + x.color) + (x.perdida ? ' perdida' : '');
    li.dataset.nota = x.id;
    cita.className = 'cita';
    cita.textContent = '«' + x.cita + '»';
    li.append(cita);
    if ((x.nota || '').trim()) {
      const t = document.createElement('div');
      t.className = 'texto';
      t.textContent = x.nota.trim();
      li.append(t);
    }
    const n0 = nCercano(x.k0), k = n0 >= 0 ? seccionDe(n0) : -1;
    donde.className = 'donde';
    donde.textContent = x.perdida ? 'No encontré este pedazo en el texto de ahora.'
      : [n0 >= 0 ? 'p. ' + F[n0].pag : '', n0 >= 0 ? reloj(F[n0].ini) : '', k >= 0 ? I[k].t : ''].filter(Boolean).join(' · ');
    li.append(donde);
    filas.push(li);
  }
  listaNotas.replaceChildren(...filas);
}
listaNotas.addEventListener('click', e => {
  const li = e.target.closest('li[data-nota]');
  const x = li && notas.find(n => n.id === li.dataset.nota);
  if (!x || x.perdida) return;
  const m = articulo.querySelector('mark[data-nota="' + x.id + '"]');
  const n = nCercano(x.k0);
  soltarTodo();
  if (n >= 0) {
    audio.currentTime = F[n].ini / 1000 + 0.01;
    marcar(n);
  }
  if (m) {
    m.scrollIntoView({block: 'center', behavior: 'smooth'});
    const todas = articulo.querySelectorAll('mark[data-nota="' + x.id + '"]');
    todas.forEach(t => t.classList.add('destello'));
    setTimeout(() => todas.forEach(t => t.classList.remove('destello')), 1400);
  }
  if (estrecho()) ponerIndice(false);
});
function verPestana(cual) {
  panel.classList.toggle('en-notas', cual === 'notas');
  document.getElementById('p-indice').setAttribute('aria-selected', String(cual !== 'notas'));
  document.getElementById('p-notas').setAttribute('aria-selected', String(cual === 'notas'));
  try { localStorage.setItem('audiolector-pestana', cual); } catch (e) {}
}
document.getElementById('p-indice').addEventListener('click', () => verPestana('indice'));
document.getElementById('p-notas').addEventListener('click', () => verPestana('notas'));
document.getElementById('abrir-notas').addEventListener('click', () => {
  if (abierto() && panel.classList.contains('en-notas')) { ponerIndice(false, true); return; }
  verPestana('notas');
  ponerIndice(true, true);
});
document.getElementById('copiar-md').addEventListener('click', async () => {
  const md = aMarkdown();
  if (!md) { ponerEstado('Todavía no hay notas que copiar.'); return; }
  try { await navigator.clipboard.writeText(md); ponerEstado('Copiado: pégalo en Obsidian o donde quieras.'); }
  catch (e) { ponerEstado('No pude copiar. Las notas también están en notas.md, en la carpeta de la lectura.', true); }
});
try { if (localStorage.getItem('audiolector-pestana') === 'notas') verPestana('notas'); } catch (e) {}

// ---- Por donde iba: se guarda en este navegador y se sigue desde ahi ----
// La clave es la ruta del visor y cuantas frases tiene: si la lectura se
// rehace con otro audio, empieza de nuevo. Una lectura terminada se olvida.
const CLAVE = 'audiolector-va:' + decodeURIComponent(location.pathname) + ':' + F.length;
const seguirEl = document.getElementById('seguir');
let guardadoEn = 0;
function guardarPosicion() {
  guardadoEn = Date.now();
  const t = audio.currentTime || 0, dur = audio.duration || 0, terminada = audio.ended || (dur && t > dur - 10);
  try {
    if (terminada) localStorage.removeItem(CLAVE);
    else if (t > 5) localStorage.setItem(CLAVE, JSON.stringify({t: Math.round(t * 10) / 10, cuando: Date.now()}));
  } catch (e) {}
  // Desde Audiolector, tambien en la carpeta de la lectura: asi lo ve Mis lecturas.
  if (EN_SERVIDOR && (terminada || t > 5)) {
    fetch('avance.json', {method: 'PUT', headers: {'Content-Type': 'application/json'}, keepalive: true,
      body: JSON.stringify({t: Math.round(t * 10) / 10, duracion: Math.round(dur), terminada: !!terminada, cuando: Date.now()})})
      .catch(() => {});
  }
}
function irAlSegundo(seg) {
  marcar(cualSuena(seg * 1000));
  const ir = () => { audio.currentTime = seg; };
  audio.readyState ? ir() : audio.addEventListener('loadedmetadata', ir, {once: true});
}
function esconderSeguir() { seguirEl.hidden = true; medir(); }
audio.addEventListener('timeupdate', () => { if (!audio.paused && Date.now() - guardadoEn > 5000) guardarPosicion(); });
audio.addEventListener('pause', guardarPosicion);
audio.addEventListener('ended', guardarPosicion);
audio.addEventListener('seeked', () => { if (audio.paused) guardarPosicion(); });
addEventListener('pagehide', guardarPosicion);
document.addEventListener('visibilitychange', () => { if (document.hidden) guardarPosicion(); });
document.getElementById('desde-cero').addEventListener('click', () => {
  try { localStorage.removeItem(CLAVE); } catch (e) {}
  soltarTodo();
  irAlSegundo(0);
  esconderSeguir();
});
document.getElementById('cerrar-seguir').addEventListener('click', esconderSeguir);
audio.addEventListener('play', () => setTimeout(esconderSeguir, 8000), {once: true});
// visor.html#t=95 abre en el segundo 95; si no, donde se quedo la ultima vez
// (lo mas nuevo entre lo de este navegador y lo de la carpeta).
const arranque = +(location.hash.match(/t=([\d.]+)/) || [])[1];
async function restaurar() {
  if (arranque) { irAlSegundo(arranque); return; }
  let guardado = null;
  try { guardado = JSON.parse(localStorage.getItem(CLAVE) || 'null'); } catch (e) {}
  if (EN_SERVIDOR) {
    try {
      const d = await (await fetch('avance.json', {cache: 'no-store'})).json();
      if (d && typeof d.t === 'number' && (!guardado || (d.cuando || 0) > (guardado.cuando || 0)))
        guardado = d.terminada ? null : d;
    } catch (e) {}
  }
  if (guardado && guardado.t > 5) {
    irAlSegundo(guardado.t);
    document.getElementById('seguir-donde').textContent = reloj(guardado.t * 1000);
    seguirEl.hidden = false;
    medir();
  }
}
restaurar();
cargarNotas();
// Mientras el visor esta abierto, el servidor no se apaga.
if (EN_SERVIDOR) setInterval(() => fetch('../../vivo', {cache: 'no-store'}).catch(() => {}), 60000);
</script>
</body>
</html>
"""
# Que version de la plantilla lleva un visor: con esto se sabe, sin leerlo entero, si hay que ponerlo al dia.
PLANTILLA = hashlib.sha256(VISOR.encode("utf-8")).hexdigest()[:12]


def _plural(n, clase):
    if n == 1:
        return f"1 {clase}"
    primera, _, resto = clase.partition(" ")
    primera = primera[:-2] + "ones" if primera.endswith("ón") else primera + ("es" if primera[-1] in "nlr" else "s")
    return f"{n} {primera}{' ' + resto if resto else ''}"


_RE_NUMERACION = re.compile(r"\s*(\d+(?:\.\d+)*)\.?\)?\s+\S")


def indice(titulos, tabla):
    """El indice del visor: cada titulo con su nivel, donde empieza y hasta donde va.

    titulos es [(texto, nivel de MinerU, numero de su primera frase en tabla)].
    El nivel sale de la numeracion ("6.3.1." es 3) y, si no la hay, del que puso
    MinerU. Un titulo sin numero entre titulos numerados ("Tabla 6.1", "Cuadro 2")
    queda dentro de la seccion donde aparece, para no cortarla. Una seccion va
    hasta el siguiente titulo de su nivel o de uno mas alto.

    En un documento con titulos numerados, uno sin numero que empieza en
    minuscula no es titulo: es un pedazo de figura que MinerU marco asi ("come
    hamburguesa bebe cerveza" en PENSAMIENTO) y no va en el indice.
    """
    def numeracion(texto):
        m = _RE_NUMERACION.match(texto)
        numeros = m.group(1).split(".") if m else []
        return numeros if numeros and not (len(numeros) == 1 and int(numeros[0]) >= 1900) else []   # "2020 en cifras" no

    numerado = any(numeracion(t) for t, _, _ in titulos)
    filas, ultimo = [], 0
    for texto, nivel_minero, n in titulos:
        numeros = numeracion(texto)
        if numerado and not numeros and texto[:1].islower():
            continue
        if numeros:
            nivel = ultimo = len(numeros)
        elif ultimo:
            nivel = ultimo + 1
        else:
            nivel = nivel_minero if isinstance(nivel_minero, int) and nivel_minero > 0 else 1
        filas.append({"t": _titulo_rescatado(texto), "nivel": nivel, "n": n})
    if filas:
        base = min(f["nivel"] for f in filas)
        for f in filas:
            f["nivel"] = min(f["nivel"] - base + 1, 4)
    for k, f in enumerate(filas):
        hasta = next((g["n"] - 1 for g in filas[k + 1:] if g["nivel"] <= f["nivel"]), len(tabla) - 1)
        hasta = max(hasta, f["n"])
        paginas = [x["pag"] for x in tabla[f["n"]:hasta + 1]]
        f.update(hasta=hasta, ini=tabla[f["n"]]["ini"], pi=min(paginas), pf=max(paginas))
    return filas


def _con_capitulos_saltados(piezas, titulos, tabla):
    """Agrega al indice los capitulos que quedaron como encabezado de pagina.

    Es para las lecturas hechas antes de que el motor los leyera como titulo:
    el audio no los nombra, pero el indice si los muestra, desde la primera
    frase de su pagina. Si en esa frase ya empieza un titulo, se deja ese.
    """
    clases = {NO_SE_LEE["header"]: "header", NO_SE_LEE["footer"]: "footer"}
    cabeceras = [p for p in piezas if p["tipo"] == "omitido" and p["clase"] in clases]
    lista = [(clases[p["clase"]], p["texto"], p.get("pagina") or 0) for p in cabeceras]
    sueltos = [cabeceras[k] for k in sorted(encabezados_que_son_titulos(lista))]
    if not sueltos or not tabla:
        return titulos
    primero = piezas.index(sueltos[0])
    niveles = Counter(p.get("nivel") for p in piezas[primero:] if p["tipo"] == "titulo" and isinstance(p.get("nivel"), int))
    nivel = niveles.most_common(1)[0][0] if niveles else None
    ocupadas = {n for _, _, n in titulos}
    nuevos = []
    for p in sueltos:
        n = next((k for k, x in enumerate(tabla) if x["pag"] >= p["pagina"]), None)
        if n is None or tabla[n]["pag"] > p["pagina"] + 1 or n in ocupadas:
            continue
        ocupadas.add(n)
        nuevos.append((_titulo_rescatado(p["texto"]), nivel, n))
    return sorted(titulos + nuevos, key=lambda t: t[2])


def miniaturas_y_medidas(paginas, ancho=150):
    """({pagina: JPEG chico en base64}, {pagina: [ancho, alto]}) para el visor."""
    from PIL import Image
    chicas, medidas = {}, {}
    for n, b64 in paginas.items():
        try:
            with Image.open(io.BytesIO(base64.b64decode(b64))) as im:
                medidas[n] = [im.width, im.height]
                im = im.convert("RGB")
                im.thumbnail((ancho, ancho * 3))
                salida = io.BytesIO()
                im.save(salida, "JPEG", quality=72)
        except (OSError, ValueError):
            continue
        chicas[n] = base64.b64encode(salida.getvalue()).decode("ascii")
    return chicas, medidas


def miniaturas(paginas, ancho=150):
    """{pagina: JPEG chico en base64} para la tira de paginas del indice."""
    return miniaturas_y_medidas(paginas, ancho)[0]


def visor(datos, piezas, fuente_audio, paginas):
    """La pagina que muestra el PDF y el texto mientras suena el audio.

    fuente_audio es lo que va en el src: el audio entero en base64 o el nombre
    del .mp3 que queda al lado.
    """
    e = html.escape
    cuerpo, tabla, n, grupo, titulos = [], [], 0, [], []
    k = 0                   # todas las frases del texto, tambien las que no suenan: ancla de las notas

    def cerrar_grupo():
        if not grupo:
            return
        cuentas = Counter(p["clase"] for p in grupo)
        resumen = ", ".join(_plural(v, k) for k, v in cuentas.most_common())
        filas = "".join(f"<li><b>{e(p['clase'])}</b>, p. {p['pagina']}: {e(p['texto']) or '(sin texto)'}</li>"
                        for p in grupo)
        cuerpo.append(f'<details class="omitido"><summary>Se saltó: {e(resumen)}</summary><ul>{filas}</ul></details>')
        grupo.clear()

    for p in piezas:
        if p["tipo"] == "omitido":
            grupo.append(p)
            continue
        cerrar_grupo()
        trozos_html = []
        if p["tipo"] == "titulo" and any("ini" in f for f in p["frases"]):
            titulos.append((p["texto"], p.get("nivel"), n))
        for f in p["frases"]:
            partes, pos = [], 0
            for a, b in f["tramos"]:
                partes.append(e(f["texto"][pos:a]) + f"<del>{e(f['texto'][a:b])}</del>")
                pos = b
            partes.append(e(f["texto"][pos:]))
            if "ini" in f:
                tabla.append({"n": n, "ini": f["ini"], "fin": f["fin"], "pag": f["pagina"], "caja": f["caja"],
                              "lin": f.get("lineas")})
                trozos_html.append(f'<span class="f" id="f{n}" data-k="{k}" data-ini="{f["ini"]}">{"".join(partes)}</span>')
                n += 1
            else:
                trozos_html.append(f'<span class="f muda" data-k="{k}">{"".join(partes)}</span>')
            k += 1
        marca = "h2" if p["tipo"] == "titulo" else "p"
        cuerpo.append(f"<{marca}>{' '.join(trozos_html)}</{marca}>")
    cerrar_grupo()
    titulos = _con_capitulos_saltados(piezas, titulos, tabla)

    minis, medidas = miniaturas_y_medidas(paginas)
    detalle =(f"Voz {datos['voz']} · {_reloj(datos['duracion'])} · {datos['tramo']}")
    return (VISOR.replace("__PLANTILLA__", PLANTILLA).replace("__TITULO__", e(datos["titulo"])).replace("__DETALLE__", e(detalle))
            .replace("__TEXTO__", "\n".join(cuerpo))
            .replace("__FRASES__", json.dumps(tabla, separators=(",", ":")))
            .replace("__INDICE__", json.dumps(indice(titulos, tabla) if tabla else [], ensure_ascii=False,
                                              separators=(",", ":")).replace("</", "<\\/"))
            .replace("__MINIATURAS__", json.dumps({str(k): v for k, v in minis.items()}))
            .replace("__PAGINAS__", json.dumps({str(k): v for k, v in paginas.items()}))
            .replace("__MEDIDAS__", json.dumps({str(k): v for k, v in medidas.items()}, separators=(",", ":")))
            .replace("__AUDIO__", fuente_audio))


# ----------------------------------------------------------------------
#  Todo junto
# ----------------------------------------------------------------------
def _nombre_corto(texto, largo=50):
    # Hay nombres que traen la tilde aparte de la letra; sin juntarlas, la tilde se va y la palabra se parte.
    limpio = re.sub(r"[^\w\- ]+", " ", unicodedata.normalize("NFC", texto), flags=re.U)
    limpio = re.sub(r"\s+", "_", limpio.strip())[:largo].strip("_")
    return limpio or "documento"


def titulo_bonito(texto):
    """El titulo para mostrarlo: sin espacios de mas y, si viene todo en
    mayusculas ("RESOLUCION RECTORAL No 1784"), con mayuscula solo al empezar
    cada palabra."""
    t = re.sub(r"\s+", " ", texto or "").strip()
    letras = [c for c in t if c.isalpha()]
    if letras and sum(c.isupper() for c in letras) / len(letras) > 0.8:
        t = t.title()
    return t


def resumen_saltos(piezas):
    """Cuanto se salto de cada cosa, en el lenguaje de la ventana."""
    clases = Counter(p["clase"] for p in piezas if p["tipo"] == "omitido")
    return {
        "citas": sum(len(f["tramos"]) for p in piezas if p["tipo"] != "omitido" for f in p["frases"]),
        "notas": clases["nota al pie"],
        "encabezados": sum(clases[c] for c in ("encabezado de página", "pie de página", "número de página",
                                                "texto al margen")),
        "tablas": sum(clases[c] for c in ("tabla", "figura", "gráfico", "ecuación", "código")),
        "portada": clases[PORTADA],
        "referencias": clases[REFERENCIAS] + clases["referencia"],
        "agradecimientos": clases[ADMINISTRATIVO],
        "indice": clases[INDICE_LIBRO],
    }


def guardar_portada(salida, pdf=None, paginas=None, ancho=180):
    """Guarda una miniatura ligera (portada.jpg) de la primera pagina del PDF para Mis lecturas."""
    salida = Path(salida)
    destino = salida / "portada.jpg"
    try:
        if pdf and Path(pdf).is_file():
            import pymupdf
            from PIL import Image
            with pymupdf.open(str(pdf)) as doc:
                if len(doc) > 0:
                    pag = doc[0]
                    escala = min(2.0, max(0.25, ancho / max(pag.rect.width, 1)))
                    pix = pag.get_pixmap(matrix=pymupdf.Matrix(escala, escala), alpha=False)
                    im = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                    im.save(destino, "JPEG", quality=78, optimize=True)
                    return destino
    except Exception:
        pass
    if paginas:
        try:
            from PIL import Image
            primera = paginas[min(paginas)]
            raw = base64.b64decode(primera) if isinstance(primera, str) else primera
            with Image.open(io.BytesIO(raw)) as im:
                im = im.convert("RGB")
                im.thumbnail((ancho, ancho * 3))
                im.save(destino, "JPEG", quality=78, optimize=True)
                return destino
        except Exception:
            pass
    return None


PDF_COPIA = "documento.pdf"             # el mismo nombre en servidor.py


def guardar_copia_pdf(salida, pdf):
    """Deja una copia del PDF junto a la lectura: de ahi salen las paginas nitidas
    al acercarlas, aunque el original se mueva o se borre."""
    pdf, destino = Path(pdf), Path(salida) / PDF_COPIA
    try:
        if destino.is_file() and (pdf.resolve() == destino.resolve() or
                                  (destino.stat().st_size, int(destino.stat().st_mtime))
                                  == (pdf.stat().st_size, int(pdf.stat().st_mtime))):
            return destino
        tmp = destino.with_name(destino.name + ".tmp")
        shutil.copy2(pdf, tmp)
        os.replace(tmp, destino)
        return destino
    except OSError:
        return None                     # sin la copia, la lectura sirve igual


def armar_visor(salida, datos, piezas, pdf, mp3, paginas=None):
    """Escribe visor.html: las paginas del PDF, los renglones de cada frase y el audio.

    paginas ({pagina: JPEG en base64}) sirve cuando el PDF ya no esta.
    """
    lineas_de_frases(piezas, pdf)
    usadas = {f["pagina"] for p in piezas if p["tipo"] != "omitido" for f in p["frases"] if "ini" in f}
    if pdf:
        paginas = paginas_en_imagen(pdf, usadas)
        guardar_copia_pdf(salida, pdf)
    guardar_portada(salida, pdf=pdf, paginas=paginas)
    # Un audio corto va dentro del visor, que asi es un solo archivo. Uno largo
    # lo haria pesar decenas de megas: se queda al lado y el visor lo nombra.
    if mp3.stat().st_size <= AUDIO_ADENTRO:
        fuente = "data:audio/mpeg;base64," + base64.b64encode(mp3.read_bytes()).decode("ascii")
    else:
        fuente = urllib.parse.quote(mp3.name)
    (salida / "visor.html").write_text(visor(datos, piezas, fuente, paginas or {}), encoding="utf-8")


def rehacer_visor(carpeta):
    """Vuelve a armar el visor de una lectura ya hecha, sin generar el audio otra vez.

    Sirve cuando el visor mejora: lo que hace falta quedo en visor_datos.json.
    """
    carpeta = Path(carpeta)
    try:
        guardado = json.loads((carpeta / "visor_datos.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Problema(f"En {carpeta.name} no está visor_datos.json: esa lectura es de antes de que "
                       "existiera y hay que generarla de nuevo.") from None
    mp3s = sorted(carpeta.glob("*.mp3"))
    if not mp3s:
        raise Problema(f"En {carpeta.name} no está el MP3.")
    pdf = guardado.get("pdf")
    pdf = Path(pdf) if pdf and Path(pdf).is_file() else None
    if pdf is None and (carpeta / PDF_COPIA).is_file():
        pdf = carpeta / PDF_COPIA
    viejo = carpeta / "visor.html"
    antes = viejo.stat() if viejo.is_file() else None
    # Sin el PDF, las paginas salen del visor que ya estaba.
    paginas = None if pdf else {n: base64.b64encode(jpg).decode("ascii") for n, jpg in _paginas_del_visor(viejo).items()}
    armar_visor(carpeta, guardado["datos"], guardado["piezas"], pdf, mp3s[0], paginas)
    # Mis lecturas ordena por la fecha del visor cuando falta la de lectura.json: que no cambie.
    if antes:
        os.utime(viejo, (antes.st_atime, antes.st_mtime))
    # Los renglones recien buscados quedan guardados, para la proxima vez.
    (carpeta / "visor_datos.json").write_text(json.dumps(guardado, ensure_ascii=False, default=str),
                                              encoding="utf-8")
    return carpeta / "visor.html"


def poner_al_dia(carpeta):
    """Antes de abrir una lectura: si su visor es de otra version de Audiolector, le
    pone la plantilla de ahora y guarda la copia del PDF. Si ya esta al dia, solo mira
    el comienzo del archivo. Un visor que no se pueda cambiar se abre como esta."""
    carpeta = Path(carpeta)
    try:
        with (carpeta / "visor.html").open(encoding="utf-8") as f:
            if f'content="{PLANTILLA}"' in f.read(2000):
                return False
        if not (carpeta / PDF_COPIA).is_file():
            guardado = json.loads((carpeta / "visor_datos.json").read_text(encoding="utf-8"))
            if guardado.get("pdf") and Path(guardado["pdf"]).is_file():
                guardar_copia_pdf(carpeta, guardado["pdf"])
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    try:
        return actualizar_visor(carpeta)
    except (Problema, OSError, ValueError):
        return False


def actualizar_visor(carpeta):
    """Le pone a un visor ya hecho la plantilla de ahora, con sus mismos datos.

    A diferencia de rehacer_visor no vuelve a sacar las paginas ni a buscar los
    renglones: el texto, las frases, las paginas y el audio pasan tal cual.
    Devuelve False si ya estaba al dia.
    """
    ruta = Path(carpeta) / "visor.html"
    antes = ruta.stat()
    with ruta.open(encoding="utf-8", newline="") as f:
        viejo = f.read().replace("\r\n", "\n")
    datos = {}
    for clave, patron in (
        ("DETALLE", r"<h1>.*?<small>(.*?)</small></h1>"),
        ("TITULO", r"<title>Audiolector: (.*?)</title>"),
        ("AUDIO", r'<audio id="audio"[^>]* src="([^"]*)"'),
        ("TEXTO", r"<article>\n(.*?)\n    <button type=\"button\" class=\"pastilla volver\" id=\"volver-frase\""),
        ("FRASES", r"^const F = (.*);$"), ("INDICE", r"^const I = (.*);$"), ("MINIATURAS", r"^const M = (.*);$"),
        ("PAGINAS", r"^const P = (.*);$"), ("MEDIDAS", r"^const D = (.*);$"),
    ):
        # Los datos van en un solo renglon; lo demas puede ocupar varios.
        m = re.search(patron, viejo, re.M if patron.startswith("^") else re.S)
        if not m:
            raise Problema(f"El visor de {ruta.parent.name} es de una versión anterior: hay que usar --rehacer-visor.")
        datos[clave] = m.group(1)
    datos["PLANTILLA"] = PLANTILLA
    # De una sola pasada: un dato que llevara por casualidad otra marca adentro no se toca.
    nuevo = re.sub(r"__(" + "|".join(datos) + ")__", lambda m: datos[m.group(1)], VISOR)
    if nuevo == viejo:
        return False
    _escribir_atomico(ruta, nuevo)
    os.utime(ruta, (antes.st_atime, antes.st_mtime))
    return True


def etiquetas_previas(salida):
    """Las etiquetas que tenia una lectura que se va a rehacer."""
    try:
        viejas = json.loads((Path(salida) / "lectura.json").read_text(encoding="utf-8")).get("etiquetas")
    except (OSError, ValueError, AttributeError):
        return []
    return [e for e in viejas if isinstance(e, str) and e.strip()] if isinstance(viejas, list) else []


LARGO_NOMBRE = 120


def nombre_previo(salida):
    """El nombre puesto a mano de una lectura que se va a rehacer, o None.

    Una lectura renombrada guarda en lectura.json el nombre que se saco del
    documento ("titulo_original"); asi se sabe que "titulo" lo puso Samuel.
    """
    try:
        d = json.loads((Path(salida) / "lectura.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(d, dict) and d.get("titulo_original") and isinstance(d.get("titulo"), str) and d["titulo"].strip():
        return d["titulo"]
    return None


def _escribir_atomico(ruta, texto):
    """Escribe a un archivo temporal y reemplaza de una vez para no dejar archivos a medias."""
    ruta = Path(ruta)
    tmp = ruta.with_name(f"{ruta.name}.{os.getpid()}.{time.time_ns()}.tmp")
    try:
        tmp.write_text(texto, encoding="utf-8")
        for intento in range(8):
            try:
                os.replace(tmp, ruta)
                return
            except PermissionError:
                if intento == 7:
                    raise
                time.sleep(0.15)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def renombrar_visor(carpeta, nombre):
    """Actualiza el nombre en visor_datos.json y en la cabecera de visor.html.

    En libros largos visor.html puede pesar >100 MB, pero <title> y <h1> van al
    principio: solo se reescribe la cabecera y se copia el resto por bloques,
    conservando la fecha original del visor.
    """
    carpeta = Path(carpeta)
    try:
        datos_path = carpeta / "visor_datos.json"
        guardado = json.loads(datos_path.read_text(encoding="utf-8"))
        guardado["datos"]["titulo"] = nombre
        _escribir_atomico(datos_path, json.dumps(guardado, ensure_ascii=False, default=str))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    visor_html = carpeta / "visor.html"
    try:
        antes = visor_html.stat()
        cab_limite = 65536
        with visor_html.open("rb") as f:
            cab_bytes = f.read(cab_limite)
        if antes.st_size > cab_limite:
            # Retrocede hasta 3 bytes para no partir un carácter UTF-8 multibyte
            corte = len(cab_bytes)
            for _ in range(4):
                try:
                    cab = cab_bytes[:corte].decode("utf-8")
                    cab_bytes = cab_bytes[:corte]
                    break
                except UnicodeDecodeError:
                    corte -= 1
            else:
                cab = cab_bytes.decode("utf-8", errors="replace")
        else:
            cab = cab_bytes.decode("utf-8")
        cab_nueva = re.sub(
            r"<title>Audiolector: .*?</title>",
            lambda m: f"<title>Audiolector: {html.escape(nombre)}</title>",
            cab,
            count=1,
            flags=re.S,
        )
        cab_nueva = re.sub(
            r"<h1>.*?<small>",
            lambda m: f"<h1>{html.escape(nombre)}<small>",
            cab_nueva,
            count=1,
            flags=re.S,
        )
        if cab_nueva != cab:
            tmp = visor_html.with_name(f"{visor_html.name}.{os.getpid()}.{time.time_ns()}.tmp")
            try:
                with visor_html.open("rb") as src, tmp.open("wb") as dst:
                    dst.write(cab_nueva.encode("utf-8"))
                    src.seek(len(cab_bytes))
                    shutil.copyfileobj(src, dst, length=4 * 1024 * 1024)
                for intento in range(8):
                    try:
                        os.replace(tmp, visor_html)
                        break
                    except PermissionError:
                        if intento == 7:
                            raise
                        time.sleep(0.15)
                os.utime(visor_html, (antes.st_atime, antes.st_mtime))  # la fecha de la lectura no cambia
            finally:
                if tmp.exists():
                    try:
                        tmp.unlink()
                    except OSError:
                        pass
        elif antes.st_size > cab_limite and ("<title>Audiolector: " not in cab or "<h1>" not in cab):
            # Respaldo poco probable: etiquetas fuera de los primeros 64 KB
            t = visor_html.read_text(encoding="utf-8")
            t = re.sub(r"<title>Audiolector: .*?</title>", lambda m: f"<title>Audiolector: {html.escape(nombre)}</title>",
                       t, count=1, flags=re.S)
            t = re.sub(r"<h1>.*?<small>", lambda m: f"<h1>{html.escape(nombre)}<small>", t, count=1, flags=re.S)
            _escribir_atomico(visor_html, t)
            os.utime(visor_html, (antes.st_atime, antes.st_mtime))
    except OSError:
        pass


def renombrar(carpeta, nombre, respaldo=None, actualizar_visor=True):
    """Le cambia el nombre a una lectura hecha: en Mis lecturas, en el visor y
    en el paquete del iPhone. Sin nombre vuelve al que se saco del documento.

    respaldo son los datos que se tienen de la lectura, para las de antes de
    lectura.json. Devuelve el nombre que quedo.
    """
    carpeta = Path(carpeta)
    archivo = carpeta / "lectura.json"
    try:
        lectura = json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lectura = dict(respaldo or {})
    original = lectura.get("titulo_original") or lectura.get("titulo") or carpeta.name
    nombre = " ".join(str(nombre or "").split())[:LARGO_NOMBRE].strip() or original
    lectura["titulo"] = nombre
    if nombre == original:
        lectura.pop("titulo_original", None)
    else:
        lectura["titulo_original"] = original
    _escribir_atomico(archivo, json.dumps(lectura, ensure_ascii=False, indent=1))
    if actualizar_visor:
        renombrar_visor(carpeta, nombre)
    return nombre


# ----------------------------------------------------------------------
#  Paquete para el celular
# ----------------------------------------------------------------------
# La app del celular (carpeta celular/) no sabe nada de MinerU ni de la voz:
# recibe un solo archivo con el audio, las paginas y el texto partido en
# frases, y lo guarda en el telefono. Es un .zip sin comprimir (el MP3 y las
# imagenes ya vienen comprimidos), asi la app lo abre sin bibliotecas.
PAQUETE = "audiolector-paquete"
PAQUETE_VERSION = 1
# En el celular la pagina se acerca hasta que la columna llena la pantalla:
# 1400 px en WebP mantiene nitidez de texto reduciendo ~58 % el peso frente a JPEG 1600 px.
PAQUETE_ANCHO = 1400
MINIATURA_ANCHO = 240
# Palabras con las que no debe terminar un nombre de archivo recortado.
_CONECTORES = {"y", "e", "o", "u", "a", "de", "del", "la", "el", "los", "las", "en", "con", "por", "para",
               "of", "the", "and", "or", "to", "in", "for", "on", "with"}


def _bloques_y_frases(piezas):
    """El texto como lo pinta la app del celular: (bloques, frases).

    Cada bloque es un titulo o un parrafo con sus frases, o lo que se salto
    seguido, agrupado como en el visor. frases es la tabla de las que suenan,
    en orden: cuando empieza y termina cada una y donde esta en la pagina.
    Cada frase de un bloque que suena lleva su numero n en esa tabla.
    """
    bloques, tabla, grupo = [], [], []

    def cerrar_grupo():
        if grupo:
            bloques.append({"tipo": "omitido", "items": [
                {"clase": p["clase"], "pagina": p.get("pagina"), "texto": p.get("texto") or ""} for p in grupo]})
            grupo.clear()

    for p in piezas:
        if p["tipo"] == "omitido":
            grupo.append(p)
            continue
        cerrar_grupo()
        frases = []
        for f in p["frases"]:
            item = {"texto": f["texto"]}
            if f.get("tramos"):
                item["citas"] = [[a, b] for a, b in f["tramos"]]
            if "ini" in f:
                item["n"] = len(tabla)
                tabla.append({"ini": f["ini"], "fin": f["fin"], "pag": f.get("pagina"), "caja": f.get("caja"),
                              "lin": f.get("lineas")})
            frases.append(item)
        bloques.append({"tipo": p["tipo"], "frases": frases})
    cerrar_grupo()
    return bloques, tabla


def indice_de_piezas(piezas, tabla):
    """El indice (como en el visor) para la tabla de frases de _bloques_y_frases."""
    titulos, n = [], 0
    for p in piezas:
        if p["tipo"] == "omitido":
            continue
        dichas = sum(1 for f in p["frases"] if "ini" in f)
        if p["tipo"] == "titulo" and dichas:
            titulos.append((p["texto"], p.get("nivel"), n))
        n += dichas
    return indice(_con_capitulos_saltados(piezas, titulos, tabla), tabla) if tabla else []


def _paginas_del_visor(visor_html):
    """Las paginas que lleva dentro visor.html, por si el PDF ya no esta: {pagina: JPEG}."""
    try:
        texto = Path(visor_html).read_text(encoding="utf-8")
    except OSError:
        return {}
    m = re.search(r"^const P = (\{.*\});$", texto, re.M)
    if not m:
        return {}
    try:
        return {int(k): base64.b64decode(v) for k, v in json.loads(m.group(1)).items()}
    except (ValueError, TypeError):
        return {}


def _medidas(jpg):
    """(ancho, alto) de una imagen."""
    from PIL import Image
    with Image.open(io.BytesIO(jpg)) as im:
        return im.size


def _miniatura(datos_img, ancho=MINIATURA_ANCHO, formato="JPEG"):
    """Una imagen en chiquito, para la lista de lecturas o la tira de paginas."""
    from PIL import Image
    with Image.open(io.BytesIO(datos_img)) as im:
        im = im.convert("RGB")
        im.thumbnail((ancho, ancho * 3))
        salida = io.BytesIO()
        if formato == "WEBP":
            im.save(salida, "WEBP", quality=70, method=4)
        else:
            im.save(salida, "JPEG", quality=70)
    return salida.getvalue()


def mp3_constante(mp3):
    """Si el MP3 va a tasa de bits constante (CBR).

    LAME marca el primer cuadro con "Info" a >=64 kbps y con "Xing" en VBR;
    a <=56 kbps (MPEG-2 24 kHz) cada cuadro mide <=168 bytes y LAME omite
    el cuadro "Info" aunque todos los cuadros sean CBR exactos. Por eso, si
    no hay "Info" ni "Xing"/"VBRI", se revisa que los primeros cuadros MPEG
    tengan todos exactamente el mismo bitrate.
    """
    with open(mp3, "rb") as f:
        cabeza = f.read(64 * 1024)
    i = cabeza.find(b"Info")
    j = cabeza.find(b"Xing")
    if i >= 0 and (j < 0 or i < j):
        return True
    if j >= 0 or cabeza.find(b"VBRI") >= 0:
        return False
    # Saltar cabecera ID3v2 si existe
    pos = 0
    if cabeza[:3] == b"ID3" and len(cabeza) >= 10:
        tam_id3 = ((cabeza[6] & 0x7F) << 21) | ((cabeza[7] & 0x7F) << 14) | ((cabeza[8] & 0x7F) << 7) | (cabeza[9] & 0x7F)
        pos = 10 + tam_id3
    br_v1 = (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0)
    br_v2 = (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0)
    sr_map = {3: (44100, 48000, 32000, 0), 2: (22050, 24000, 16000, 0), 0: (11025, 12000, 8000, 0)}
    # Buscar primer cuadro MPEG Layer III válido
    while pos + 4 <= len(cabeza) and not (cabeza[pos] == 0xFF and (cabeza[pos + 1] & 0xE0) == 0xE0):
        pos += 1
    bitrates = set()
    cuadros = 0
    while pos + 4 <= len(cabeza) and cuadros < 16:
        h = int.from_bytes(cabeza[pos : pos + 4], "big")
        if (h >> 21) != 0x7FF:
            break
        ver = (h >> 19) & 0x3       # 3=MPEG1, 2=MPEG2, 0=MPEG2.5
        capa = (h >> 17) & 0x3      # 1=Layer III
        bri = (h >> 12) & 0xF
        sri = (h >> 10) & 0x3
        pad = (h >> 9) & 0x1
        if capa != 1 or ver not in sr_map:
            break
        br = (br_v1 if ver == 3 else br_v2)[bri]
        sr = sr_map[ver][sri]
        if not br or not sr:
            break
        flen = ((144 if ver == 3 else 72) * br * 1000) // sr + pad
        if flen < 4:
            break
        bitrates.add(br)
        cuadros += 1
        pos += flen
    return cuadros >= 6 and len(bitrates) == 1


def _audio_constante(mp3):
    """(MP3 para el celular, si es un archivo temporal).

    Safari (el del iPhone) calcula mal en que segundo va un MP3 de tasa
    variable: lo estima con una tabla de 100 puntos y en una hora de audio
    erraba en mas de medio minuto, asi que el resaltado iba atrasado respecto
    a la voz (visto en el iPhone de Samuel el 2026-10-15). Chrome no tiene ese
    problema. Un MP3 variable se pasa a tasa constante (64 kbps, unos 15 s por
    hora de audio); uno ya constante se usa tal cual."""
    if mp3_constante(mp3):
        return Path(mp3), False
    import soundfile as sf
    audio, frecuencia = sf.read(str(mp3), dtype="float32")
    fd, ruta = tempfile.mkstemp(prefix="audiolector_", suffix=".mp3")
    os.close(fd)
    sf.write(ruta, audio, frecuencia, format="MP3", bitrate_mode="CONSTANT", compression_level=MP3_NIVEL)
    return Path(ruta), True


def nombre_de_archivo(texto, largo=80):
    """Un nombre de archivo que se lee bien: con tildes y espacios, sin los
    signos que Windows no admite y, si es largo, sin el subtitulo y cortado
    en una palabra entera."""
    t = re.sub(r"\s+", " ", unicodedata.normalize("NFC", texto or "")).strip()
    if len(t) > largo and ":" in t[20:]:
        t = t[:t.index(":", 20)]
    t = re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", t)).strip(" .")
    if len(t) > largo:
        palabras = t[:largo + 1].split(" ")[:-1] or [t[:largo]]
        while len(palabras) > 1 and palabras[-1].casefold() in _CONECTORES:
            palabras.pop()
        t = " ".join(palabras).rstrip(" .,;-")
    return t or "Lectura"


def id_de_lectura(carpeta):
    """El que identifica una lectura en el celular: el mismo mientras la carpeta se llame igual."""
    return hashlib.sha1(Path(carpeta).resolve().name.encode("utf-8")).hexdigest()[:16]


def _titulo_y_prueba(carpeta, datos=None, lectura=None):
    """(titulo, si es de prueba) de una lectura ya hecha, como los muestra el celular."""
    carpeta = Path(carpeta)
    if datos is None:
        try:
            datos = json.loads((carpeta / "visor_datos.json").read_text(encoding="utf-8")).get("datos") or {}
        except (OSError, ValueError, AttributeError):
            datos = {}
    if lectura is None:
        try:
            lectura = json.loads((carpeta / "lectura.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            lectura = {}
    tramo = datos.get("tramo") or lectura.get("tramo") or ""
    titulo = lectura.get("titulo") or titulo_bonito(datos.get("titulo")) or carpeta.name
    return titulo, bool(lectura.get("prueba", "minutos" in tramo or "desde" in tramo))


def nombre_del_paquete(titulo, prueba):
    """El comienzo del nombre del paquete y de los archivos de notas: "Titulo[ (prueba)]"."""
    return nombre_de_archivo(titulo) + (" (prueba)" if prueba else "")


def _notas_de(carpeta):
    try:
        d = json.loads((Path(carpeta) / "notas.json").read_text(encoding="utf-8"))
        return [n for n in d.get("notas") or [] if isinstance(n, dict) and isinstance(n.get("id"), str)]
    except (OSError, ValueError, AttributeError):
        return []


NOTAS_FORMATO = "audiolector-notas"
NOTAS_DEL_PC = " (notas del PC).json"
NOTAS_DEL_IPHONE = "notas del iPhone"          # el iPhone las guarda como "Titulo (notas del iPhone).json"
NOTAS_DEL_CELULAR = ("notas del iPhone", "notas del celular", "notas de Android")


def notas_para_el_celular(carpeta, destino):
    """Deja junto al paquete de la lectura, en destino, un archivo chico solo con
    sus notas, para pasarlas al iPhone sin volver a copiar el audio. Solo si el
    paquete esta ahi y las notas cambiaron. Devuelve la ruta si lo escribio."""
    carpeta, destino = Path(carpeta), Path(destino)
    notas = _notas_de(carpeta)
    titulo, prueba = _titulo_y_prueba(carpeta)
    base = nombre_del_paquete(titulo, prueba)
    if not notas or not (destino / (base + " (Audiolector).zip")).is_file():
        return None
    ruta = destino / (base + NOTAS_DEL_PC)
    try:
        if json.loads(ruta.read_text(encoding="utf-8")).get("notas") == notas:
            return None
    except (OSError, ValueError, AttributeError):
        pass
    datos = {"formato": NOTAS_FORMATO, "version": 1, "id": id_de_lectura(carpeta), "titulo": titulo,
             "desde": "pc", "hecho": time.strftime("%Y-%m-%dT%H:%M:%S"), "notas": notas}
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, ruta)
    return ruta


def armar_paquete(carpeta, destino, ancho=PAQUETE_ANCHO):
    """Guarda en destino el paquete de una lectura ya hecha, para la app del celular.

    Es un .zip con paquete.json (titulo, voz, duracion y el texto en frases,
    con sus tiempos y sus renglones en la pagina), audio.mp3, una imagen por
    pagina y una miniatura de la primera. Las paginas salen del PDF; si ya no
    esta donde estaba, de las que lleva dentro visor.html, que son mas chicas.
    Se arma fuera de destino y se pone ahi al final, para que OneDrive no suba
    un archivo a medio hacer. Devuelve la ruta del paquete.
    """
    carpeta = Path(carpeta)
    try:
        guardado = json.loads((carpeta / "visor_datos.json").read_text(encoding="utf-8"))
        datos, piezas = guardado["datos"], guardado["piezas"]
    except (OSError, ValueError, KeyError, TypeError):
        raise Problema(f"En {carpeta.name} no está visor_datos.json: esa lectura es de antes de que existiera "
                       "y hay que generarla de nuevo.") from None
    mp3s = sorted(carpeta.glob("*.mp3"))
    if not mp3s:
        raise Problema(f"En {carpeta.name} no está el MP3.")
    try:
        lectura = json.loads((carpeta / "lectura.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lectura = {}
    bloques, tabla = _bloques_y_frases(piezas)
    if not tabla:
        raise Problema("Esta lectura no tiene frases con audio.")
    usadas = sorted({t["pag"] for t in tabla if t.get("pag")})
    paginas = {}
    formato_img = "JPEG"
    pdf = guardado.get("pdf")
    if not (pdf and Path(pdf).is_file()):
        pdf = carpeta / PDF_COPIA
    if Path(pdf).is_file():
        try:
            webp = paginas_webp(pdf, usadas, ancho, calidad=68)
            if webp:
                paginas = webp
                formato_img = "WEBP"
            else:
                paginas = paginas_jpeg(pdf, usadas, ancho, calidad=72)
        except Exception:       # un PDF dañado o protegido: quedan las del visor
            paginas = {}
    if not paginas:
        paginas = {n: (jpg, *_medidas(jpg)) for n, jpg in _paginas_del_visor(carpeta / "visor.html").items()
                   if n in usadas}
        formato_img = "JPEG"

    ext_img = "webp" if formato_img == "WEBP" else "jpg"
    tipo_img = "image/webp" if formato_img == "WEBP" else "image/jpeg"

    tramo = datos.get("tramo") or lectura.get("tramo") or ""
    titulo, prueba = _titulo_y_prueba(carpeta, datos, lectura)
    idioma = lectura.get("idioma") or ("es" if "español" in (datos.get("idioma_largo") or "") else "en")
    fecha = lectura.get("fecha") or time.strftime(
        "%Y-%m-%dT%H:%M:%S", time.localtime((carpeta / "visor.html").stat().st_mtime))
    mp3, mp3_temporal = _audio_constante(mp3s[0])
    manifiesto = {
        "formato": PAQUETE, "version": PAQUETE_VERSION,
        # El mismo para la misma lectura: si se vuelve a guardar, en el celular se reemplaza.
        "id": id_de_lectura(carpeta),
        "titulo": titulo, "voz": datos.get("voz") or lectura.get("voz"), "idioma": idioma,
        "duracion": datos.get("duracion") or lectura.get("duracion"), "tramo": tramo, "prueba": prueba,
        "fecha": fecha, "etiquetas": lectura.get("etiquetas") or [],
        "saltos": lectura.get("saltos") or datos.get("saltos") or resumen_saltos(piezas),
        "audio": {"archivo": "audio.mp3", "tipo": "audio/mpeg", "bytes": mp3.stat().st_size},
        "paginas": {str(n): {"archivo": f"paginas/{n:03d}.{ext_img}", "tipo": tipo_img, "ancho": w, "alto": h}
                    for n, (_, w, h) in sorted(paginas.items())},
        "miniatura": f"miniatura.{ext_img}" if paginas else None,
        "bloques": bloques, "frases": tabla,
        # Para el indice de la app: los titulos con sus paginas y una miniatura de cada pagina.
        "indice": indice_de_piezas(piezas, tabla),
        "miniaturas": {str(n): f"miniaturas/{n:03d}.{ext_img}" for n in sorted(paginas)},
        # Lo resaltado y anotado en el PC (tambien lo borrado, para que se borre alla).
        # El celular lo junta con lo suyo sin perder nada.
        "notas": _notas_de(carpeta),
        "hecho": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }

    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    final = destino / (nombre_del_paquete(titulo, prueba) + " (Audiolector).zip")
    fd, temporal = tempfile.mkstemp(prefix="audiolector_", suffix=".zip")
    os.close(fd)
    temporal = Path(temporal)
    try:
        hora = time.localtime()[:6]
        with zipfile.ZipFile(temporal, "w", zipfile.ZIP_STORED) as zf:
            zf.comment = b"Audiolector: paquete de lectura para la app del celular"
            zf.writestr(zipfile.ZipInfo("paquete.json", hora),
                        json.dumps(manifiesto, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
            if paginas:
                zf.writestr(zipfile.ZipInfo(f"miniatura.{ext_img}", hora),
                            _miniatura(paginas[min(paginas)][0], formato=formato_img))
            for n, (img_bytes, _, _) in sorted(paginas.items()):
                zf.writestr(zipfile.ZipInfo(f"paginas/{n:03d}.{ext_img}", hora), img_bytes)
            for n, (img_bytes, _, _) in sorted(paginas.items()):
                try:
                    mini_bytes = _miniatura(img_bytes, ancho=120, formato=formato_img)
                except Exception:
                    continue
                zf.writestr(zipfile.ZipInfo(f"miniaturas/{n:03d}.{ext_img}", hora), mini_bytes)
            zf.write(mp3, "audio.mp3")
        try:
            os.replace(temporal, final)
        except OSError:
            shutil.move(str(temporal), str(final))      # otra unidad
    finally:
        temporal.unlink(missing_ok=True)
        if mp3_temporal:
            mp3.unlink(missing_ok=True)
    return final


def _equipo_usado():
    try:
        import motor_onnx as MO
        if MO.disponible_voz() and os.environ.get("AUDIOLECTOR_VOZ_BACKEND", "auto").strip().lower() != "pytorch":
            return "el procesador (ONNX Runtime, local)"
    except ImportError:
        pass
    try:
        import torch
        if torch.cuda.is_available():
            return "la tarjeta gráfica"
    except ImportError:
        pass
    return "el procesador (sin tarjeta gráfica)"


def leer(entrada, salida=None, idioma=None, voz=None, acento="latino", velocidad=1.0,
         minutos=0.0, desde=None, pdf=None, avisar=print, progreso=None, voces=None, reusar=True,
         eventos=None, motor_pdf="auto", idioma_ocr="latin"):
    """Lee en voz alta un documento (PDF, Word...) o una carpeta ya convertida.

    Devuelve (carpeta de salida, datos de la lectura). voces es
    {"es": voz, "en": voz}, para cuando el idioma se sabe solo al abrir el
    documento. A eventos(tipo, **datos), si se da, se le cuenta cada paso: es
    lo que escucha la ventana.
    """
    eventos = eventos or _nada
    carpeta, pdf_hallado = carpeta_de(entrada, avisar, reusar, eventos, motor_pdf=motor_pdf, idioma_ocr=idioma_ocr)
    jsons = sorted(carpeta.glob("*_content_list.json"))
    if not jsons:
        raise Problema(f"En {carpeta} no hay un _content_list.json de MinerU.")
    bloques = json.loads(jsons[0].read_text(encoding="utf-8"))
    idioma = idioma or idioma_de(bloques)
    voz = voz or (voces or {}).get(idioma) or VOCES[idioma]
    cuenta = Counter()

    piezas = leer_documento(bloques, cuenta)
    poner_frases(piezas, bloques, idioma)
    titulo = next((p["texto"] for p in piezas if p["tipo"] == "titulo"), carpeta.name)
    tramo = "documento completo"
    if desde:
        # Primero entre los titulos: "Anexo 2" tambien sale nombrado en algun parrafo anterior.
        aguja = desde.casefold()
        k = next((i for tipos in (("titulo",), ("titulo", "parrafo")) for i, p in enumerate(piezas)
                  if p["tipo"] in tipos and aguja in p["texto"].casefold()), None)
        if k is None:
            raise Problema(f'No encontré "{desde}" en el texto que se lee.')
        piezas = piezas[k:]
        tramo = f'desde "{piezas[0]["texto"][:60]}"'
    if minutos:
        tramo += f", unos {_coma(minutos)} minutos"

    letras = sum(len(f["voz"]) for p in piezas if p["tipo"] != "omitido" for f in p["frases"])
    if not letras:
        raise Problema("En este documento no encontré texto que leer. Si es un PDF escaneado, "
                       "puede que MinerU no haya reconocido las letras.")
    segundos = letras / LETRAS_POR_SEGUNDO[idioma]
    # En una prueba de pocos minutos la cuenta de lo saltado seria la del documento entero: no se da.
    eventos("plan", idioma=idioma, voz=voz, titulo=titulo_bonito(titulo),
            segundos=min(segundos, minutos * 60) if minutos else segundos,
            saltos=None if (minutos or desde) else resumen_saltos(piezas))
    avisar(f"Idioma: {'español' if idioma == 'es' else 'inglés'}. Voz: {voz}. Generando el audio...")
    eventos("paso", paso="voz", estado="empieza")
    audio, piezas, tardo = sintetizar(piezas, idioma, voz, acento, velocidad, minutos * 60, avisar, progreso)
    eventos("paso", paso="voz", estado="listo",
            detalle=f"{_reloj(len(audio) / FRECUENCIA)} de audio en {_reloj(tardo)}")

    avisar("Guardando el audio y armando el visor...")
    eventos("paso", paso="visor", estado="empieza")
    import soundfile as sf
    salida = Path(salida) if salida else SALIDAS / _nombre_corto(carpeta.name)
    salida.mkdir(parents=True, exist_ok=True)
    mp3 = salida / (salida.name + ".mp3")
    propio = nombre_previo(salida)          # si Samuel la habia renombrado, se queda su nombre
    # Tasa constante: con la variable, Safari (iPhone) no sabe en que segundo va (ver _audio_constante).
    sf.write(str(mp3), audio, FRECUENCIA, format="MP3", bitrate_mode="CONSTANT", compression_level=MP3_NIVEL)

    datos = {
        "titulo": propio or titulo, "carpeta": carpeta.name, "voz": voz, "tramo": tramo,
        "idioma_largo": {"es": "español, acento " + ("latinoamericano" if acento == "latino" else "de España"),
                         "en": "inglés"}[idioma],
        "duracion": len(audio) / FRECUENCIA, "tardo": tardo,
        "equipo": _equipo_usado(),
    }
    pdf = Path(pdf) if pdf else pdf_hallado
    (salida / "informe.md").write_text(informe(datos, piezas, cuenta), encoding="utf-8")
    armar_visor(salida, datos, piezas, pdf, mp3)
    tiempos = [{"texto": f["texto"], "dicho": f["voz"], "ini_ms": f["ini"], "fin_ms": f["fin"],
                "pagina": f["pagina"], "caja": f["caja"], "renglones": f.get("lineas")}
               for p in piezas if p["tipo"] != "omitido" for f in p["frases"] if "ini" in f]
    (salida / "frases.json").write_text(json.dumps(tiempos, ensure_ascii=False, indent=1), encoding="utf-8")

    # Lo que muestra la pestana Mis lecturas.
    datos["saltos"] = resumen_saltos(piezas)
    lectura = {"titulo": propio or titulo_bonito(titulo), "documento": Path(entrada).name, "voz": voz,
               "idioma": idioma, "duracion": datos["duracion"], "tramo": tramo,
               "prueba": bool(minutos or desde), "fecha": time.strftime("%Y-%m-%dT%H:%M:%S"),
               "mp3": mp3.name, "saltos": datos["saltos"],
               # Para que al borrar la lectura se sepa que conversion de MinerU va con ella.
               "conversion": str(Path(carpeta).resolve())}
    # Si el documento ya se habia leido, sus etiquetas (las pone la ventana) se conservan.
    etiquetas = etiquetas_previas(salida)
    if etiquetas:
        lectura["etiquetas"] = etiquetas
    if propio and propio != titulo_bonito(titulo):
        lectura["titulo_original"] = titulo_bonito(titulo)
    _escribir_atomico(salida / "lectura.json", json.dumps(lectura, ensure_ascii=False, indent=1))
    # Lo necesario para rehacer el visor sin generar el audio otra vez (rehacer_visor).
    (salida / "visor_datos.json").write_text(json.dumps(
        {"version": 1, "pdf": str(pdf) if pdf else None, "datos": datos, "piezas": piezas},
        ensure_ascii=False, default=str), encoding="utf-8")
    eventos("paso", paso="visor", estado="listo")

    avisar(f"Listo: {_reloj(datos['duracion'])} de audio en {tardo:.0f} s. Carpeta: {salida}")
    datos.update(visor=salida / "visor.html", mp3=mp3, informe=salida / "informe.md", salida=salida,
                 titulo_bonito=titulo_bonito(titulo), idioma=idioma, prueba=lectura["prueba"])
    return salida, datos


def main(argv):
    ap = argparse.ArgumentParser(description="Lee en voz alta un documento o una carpeta convertida por MinerU.")
    ap.add_argument("carpeta", help="un PDF (se convierte con MinerU) o la carpeta de un documento ya convertido")
    ap.add_argument("--salida", help="donde dejar el audio y el visor (por defecto, salidas/ junto a este archivo)")
    ap.add_argument("--idioma", choices=sorted(VOCES), help="si no se da, se detecta")
    ap.add_argument("--voz", help="voz de Kokoro; por defecto ef_dora en español y af_heart en inglés")
    ap.add_argument("--acento", choices=("latino", "espana"), default="latino", help="solo para español")
    ap.add_argument("--velocidad", type=float, default=1.0)
    ap.add_argument("--minutos", type=float, default=0.0, help="cuánto leer; 0 es todo")
    ap.add_argument("--desde", help="empezar en el primer título o párrafo que contenga este texto")
    ap.add_argument("--pdf", help="PDF del documento, si no está junto a la carpeta")
    ap.add_argument("--voz-es", help="voz si el documento resulta estar en español")
    ap.add_argument("--voz-en", help="voz si el documento resulta estar en inglés")
    ap.add_argument("--sin-reusar", action="store_true", help="convertir de nuevo aunque ya exista la conversión")
    ap.add_argument("--motor-pdf", choices=("auto", "onnx", "mineru"), default="auto",
                    help="motor para analizar documentos: auto, onnx (integrado) o mineru")
    ap.add_argument("--idioma-ocr", default="latin",
                    help="idioma de OCR para páginas escaneadas (latin por defecto)")
    ap.add_argument("--eventos", action="store_true",
                    help="contar cada paso en líneas JSON por la salida (lo usa la ventana)")
    ap.add_argument("--rehacer-visor", action="store_true",
                    help="la carpeta es una lectura ya hecha: solo volver a armar su visor")
    ap.add_argument("--actualizar-visor", action="store_true",
                    help="la carpeta es una lectura ya hecha: ponerle a su visor los botones de ahora, sin rehacerlo")
    ap.add_argument("--paquete", metavar="DESTINO",
                    help="la carpeta es una lectura ya hecha: guardar en DESTINO su paquete para la app del celular")
    ap.add_argument("--muestras-voz", nargs="+", metavar="VOZ[:ACENTO]",
                    help="grabar en la carpeta una muestra corta de esas voces (la ventana las deja oir)")
    a = ap.parse_args(argv)
    if a.muestras_voz:
        pedidas = [(x.split(":")[0], (x.split(":") + ["latino"])[1]) for x in a.muestras_voz]
        hacer_muestras(pedidas, a.carpeta)
        return
    if a.actualizar_visor:
        try:
            print("Actualizado" if actualizar_visor(a.carpeta) else "Ya estaba al día")
        except (Problema, OSError) as e:
            raise SystemExit(str(e)) from None
        return
    if a.rehacer_visor or a.paquete:
        try:
            print(armar_paquete(a.carpeta, a.paquete) if a.paquete else rehacer_visor(a.carpeta))
        except Problema as e:
            raise SystemExit(str(e)) from None
        return
    voces = {k: v for k, v in (("es", a.voz_es), ("en", a.voz_en)) if v}
    if not a.eventos:
        try:
            leer(a.carpeta, a.salida, a.idioma, a.voz, a.acento, a.velocidad, a.minutos, a.desde, a.pdf,
                 voces=voces, reusar=not a.sin_reusar, motor_pdf=a.motor_pdf, idioma_ocr=a.idioma_ocr)
        except Problema as e:
            raise SystemExit(str(e)) from None
        return

    def emitir(tipo, **datos):
        print(json.dumps({"t": tipo, **datos}, ensure_ascii=False, default=str), flush=True)

    ultimo = [-1.0, 0.0]

    def progreso(parte):
        # Una linea por cada medio punto de avance basta: mas inundaria la ventana.
        ahora = time.time()
        if parte >= 1 or parte - ultimo[0] >= 0.005 or ahora - ultimo[1] > 1.5:
            ultimo[:] = [parte, ahora]
            emitir("avance", v=round(parte, 4))

    try:
        _, datos = leer(a.carpeta, a.salida, a.idioma, a.voz, a.acento, a.velocidad, a.minutos, a.desde,
                        a.pdf, avisar=lambda t: emitir("texto", v=str(t)), progreso=progreso, voces=voces,
                        reusar=not a.sin_reusar, eventos=emitir, motor_pdf=a.motor_pdf, idioma_ocr=a.idioma_ocr)
        emitir("listo", **datos)
    except Problema as e:
        emitir("problema", v=str(e))
        raise SystemExit(2) from None
    except Exception:
        import traceback
        emitir("falla", v=traceback.format_exc())
        raise SystemExit(1) from None


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main(sys.argv[1:])
