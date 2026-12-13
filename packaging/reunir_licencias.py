"""Reúne en `licencias/` el texto completo de las licencias de todo lo que viaja
dentro del instalador de Audiolector, y comprueba que no falte ninguna.

Uso, con el Python del entorno con el que se compila:

    python packaging/reunir_licencias.py                 # vuelve a armar licencias/ (necesita internet)
    python packaging/reunir_licencias.py --revisar DIST  # compara licencias/ con la app compilada

Correr las dos cosas cada vez que cambie la versión de una librería. La revisión
termina en error si en la app hay un paquete de Python o una DLL sin texto.
"""
import importlib.metadata as md
import re
import sys
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "licencias"

# Paquetes de Python que PyInstaller mete en la app: módulo importable -> paquete.
PAQUETES = {
    "PIL": "pillow",
    "_distutils_hack": "setuptools",
    "_soundfile": "soundfile",
    "_soundfile_data": "soundfile",
    "attr": "attrs",
    "bottle": "bottle",
    "certifi": "certifi",
    "cffi": "cffi",
    "charset_normalizer": "charset-normalizer",
    "cloudpickle": "cloudpickle",
    "clr": "pythonnet",
    "clr_loader": "clr_loader",
    "colorama": "colorama",
    "colorlog": "colorlog",
    "cv2": "opencv-python-headless",
    "dlinfo": "dlinfo",
    "docx": "python-docx",
    "espeakng_loader": "espeakng-loader",
    "fitz": "pymupdf",
    "idna": "idna",
    "joblib": "joblib",
    "kokoro_onnx": "kokoro-onnx",
    "lxml": "lxml",
    "num2words": "num2words",
    "numpy": "numpy",
    "omegaconf": "omegaconf",
    "onnxruntime": "onnxruntime",
    "packaging": "packaging",
    "phonemizer": "phonemizer",
    "proxy_tools": "proxy_tools",
    "pyclipper": "pyclipper",
    "pycparser": "pycparser",
    "pymupdf": "pymupdf",
    "pythonnet": "pythonnet",
    "rapid_layout": "rapid-layout",
    "rapidocr": "rapidocr",
    "requests": "requests",
    "setuptools": "setuptools",
    "shapely": "shapely",
    "soundfile": "soundfile",
    "tqdm": "tqdm",
    "typing_extensions": "typing_extensions",
    "urllib3": "urllib3",
    "webview": "pywebview",
    "yaml": "pyyaml",
}
PROPIOS = {"audiolector", "motor_onnx", "servidor", "ui_web", "ventana"}
# No se importa en la app, pero su cargador es el que arranca Audiolector.exe.
ADICIONALES = ["pyinstaller"]

GH = "https://raw.githubusercontent.com/"
ART = GH + "ArtifexSoftware/"

# Textos que el paquete de Python no trae y hay que tomar del proyecto original.
EXTRA_PYTHON = {
    "espeakng-loader": [GH + "thewh1teagle/espeakng-loader/main/LICENSE"],
    # El lxml de Windows trae libxml2 y libxslt por dentro.
    "lxml": [GH + "GNOME/libxml2/master/Copyright", GH + "GNOME/libxslt/master/Copyright"],
    "proxy_tools": [GH + "jtushman/proxy_tools/master/LICENSE.txt"],
}

# Componentes que no son paquetes de Python: nombre -> (descripción, direcciones o archivos).
NATIVOS = {
    "espeak-ng": (
        "eSpeak NG 1.52.0 (espeak-ng.dll y sus datos de voz). GPL-3.0 o posterior.\n"
        "Código fuente de esta versión: https://github.com/espeak-ng/espeak-ng/tree/1.52.0",
        [GH + "espeak-ng/espeak-ng/1.52.0/" + n
         for n in ("COPYING", "COPYING.APACHE", "COPYING.BSD2", "COPYING.UCD")],
    ),
    "libsndfile_y_codecs": (
        "libsndfile 1.2.2 (libsndfile_x64.dll), LGPL-2.1, con estas piezas dentro:\n"
        "LAME (LGPL-2.0 o posterior), mpg123 (LGPL-2.1), FLAC 1.4.3, Ogg, Vorbis 1.3.7 y\n"
        "Opus 1.5.2 (BSD).\n"
        "Código fuente: https://github.com/libsndfile/libsndfile/tree/1.2.2\n"
        "Compilación usada: https://github.com/bastibe/libsndfile-binaries\n"
        "LAME: https://lame.sourceforge.io  mpg123: https://www.mpg123.de\n"
        "La DLL queda como archivo aparte y se puede cambiar por otra compatible.",
        [
            "paquete:soundfile:_soundfile_data/COPYING",
            GH + "despoa/LAME/master/COPYING",
            GH + "madebr/mpg123/master/COPYING",
            GH + "xiph/flac/1.4.3/COPYING.Xiph",
            GH + "xiph/ogg/main/COPYING",
            GH + "xiph/vorbis/v1.3.7/COPYING",
            GH + "xiph/opus/v1.5.2/COPYING",
        ],
    ),
    "MuPDF_bibliotecas_incluidas": (
        "Bibliotecas y fuentes incluidas en MuPDF 1.28.2 (mupdfcpp64.dll). La licencia de\n"
        "MuPDF y PyMuPDF es la AGPL-3.0 (archivo LICENSE de Audiolector).\n"
        "Código fuente: https://github.com/ArtifexSoftware/mupdf/tree/1.28.2\n"
        "y https://github.com/pymupdf/PyMuPDF/tree/1.28.2\n"
        "Portions of this software are copyright The FreeType Project (www.freetype.org).\n"
        "This software is based in part on the work of the Independent JPEG Group.",
        [
            ART + "thirdparty-brotli/2523f3314501aa5c90e561922b2e668b3ccee26e/LICENSE",
            ART + "thirdparty-cmark-gfm/74e0f5b6b62bbdd1e262c92f4bb2c6c871c6307e/COPYING",
            ART + "thirdparty-curl/f43c6fbb2dbdf68dfdd0f0c3399e3711a621614a/COPYING",
            ART + "extract/8750ac39c30a0d65119b426b5a491c5b8e8bf674/COPYING",
            ART + "thirdparty-freetype2/0a0221a1347e2f1e07c395263540026e9a0aa7c7/LICENSE.TXT",
            ART + "thirdparty-freetype2/0a0221a1347e2f1e07c395263540026e9a0aa7c7/docs/FTL.TXT",
            ART + "thirdparty-gumbo-parser/61bd4e736c3b342e592f65be0d65ec6a0acd8dcb/COPYING",
            ART + "thirdparty-harfbuzz/c28ba35a1e6dc4b6b32e2b1d11fd2a408f6c86bb/COPYING",
            ART + "jbig2dec/dc15c39bbbddc90f79c14563d2eb5a794106be8f/LICENSE",
            ART + "thirdparty-lcms2/d69c64417c4a33a4629957fc0e08f4f4c5abcc3d/LICENSE",
            ART + "thirdparty-leptonica/7fbe9ea76d1e0c48a02b2ed371d24f92c7bac40c/leptonica-license.txt",
            ART + "thirdparty-libjpeg/627faae398468d5d11e3d694dc325432f734b5c4/README",
            ART + "mujs/e892c9fdbbddba94e52f656ccb378ed4885e30cc/COPYING",
            ART + "thirdparty-openjpeg/957029eb875eee1118743f200cb86da9d8289de2/LICENSE",
            ART + "thirdparty-tesseract/ad0f76d971946512a62c933f490c8111877eddaa/LICENSE",
            ART + "thirdparty-zint/7a9fdd6cd00cd5bfd0082705d934c13ef84f25e1/LICENSE",
            ART + "thirdparty-zlib/da607da739fa6047df13e66a2af6b8bec7c2a498/LICENSE",
            ART + "thirdparty-zxing-cpp/742aef959e12a41eda494df78fd567c2e715ff57/LICENSE",
            ART + "mupdf/1.28.2/resources/fonts/urw/OFL.txt",
            ART + "mupdf/1.28.2/resources/fonts/noto/COPYING",
            ART + "mupdf/1.28.2/resources/fonts/droid/NOTICE",
            ART + "mupdf/1.28.2/resources/fonts/sil/OFL.txt",
            ART + "mupdf/1.28.2/resources/fonts/han/LICENSE.txt",
        ],
    ),
    "Python": (
        "Python 3.12 (python312.dll y biblioteca estándar) y las piezas que trae.",
        ["python:LICENSE.txt"],
    ),
    "OpenSSL": (
        "OpenSSL 3.5 (libssl-3-x64.dll y libcrypto-3-x64.dll). Apache-2.0.",
        [GH + "openssl/openssl/openssl-3.5/LICENSE.txt"],
    ),
    "libffi": ("libffi (libffi-8.dll). MIT.", [GH + "libffi/libffi/master/LICENSE"]),
    "Microsoft_WebView2": (
        "Microsoft WebView2 SDK (Microsoft.Web.WebView2.*.dll y WebView2Loader.dll).",
        ["nuget:Microsoft.Web.WebView2"],
    ),
    "Newsreader_OFL": (
        "Tipografía Newsreader, incluida en la ventana de Audiolector. SIL OFL 1.1.",
        ["proyecto:ui_web/assets/fonts/OFL.txt"],
    ),
    "Modelos_Apache-2.0": (
        "Modelos que Audiolector descarga en el primer uso (no van en el instalador):\n"
        "Kokoro-82M (hexgrad), PP-DocLayoutV3 y PP-OCR (PaddlePaddle, vía RapidAI).\n"
        "Todos con licencia Apache-2.0.",
        ["https://www.apache.org/licenses/LICENSE-2.0.txt"],
    ),
}

# DLL de la app (por patrón) -> archivo de licencias/ que la cubre.
DLL = [
    (r"espeak-ng", "nativas/espeak-ng.txt"),
    (r"libsndfile", "nativas/libsndfile_y_codecs.txt"),
    (r"mupdfcpp64", "nativas/MuPDF_bibliotecas_incluidas.txt"),
    (r"python3(12)?\.dll", "nativas/Python.txt"),
    (r"lib(ssl|crypto)", "nativas/OpenSSL.txt"),
    (r"libffi", "nativas/libffi.txt"),
    (r"WebView2", "nativas/Microsoft_WebView2.txt"),
    (r"WebBrowserInterop", "python/pywebview.txt"),
    (r"Python\.Runtime", "python/pythonnet.txt"),
    (r"ClrLoader", "python/clr_loader.txt"),
    (r"onnxruntime", "python/onnxruntime.txt"),
    (r"geos", "python/shapely.txt"),
    (r"openblas", "python/numpy.txt"),
    # Bibliotecas de ejecución de Visual C++: Microsoft permite redistribuirlas con la app.
    (r"(msvcp|vcruntime)140", None),
]

ES_LICENCIA = re.compile(r"(licen[cs]e|copying|notice|authors)", re.I)


def leer(ruta):
    return Path(ruta).read_bytes().decode("utf-8", "replace").replace("\r\n", "\n")


def bajar(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def obtener(fuente):
    """Devuelve [(origen, texto)] de una dirección o de un archivo instalado."""
    if fuente.startswith("paquete:"):
        _, paquete, ruta = fuente.split(":", 2)
        return [(f"{paquete}/{ruta}", leer(md.distribution(paquete).locate_file(ruta)))]
    if fuente.startswith("python:"):
        ruta = fuente.split(":", 1)[1]
        return [(f"Python/{ruta}", leer(Path(sys.base_prefix) / ruta))]
    if fuente.startswith("proyecto:"):
        ruta = fuente.split(":", 1)[1]
        return [(ruta, leer(RAIZ / ruta))]
    if fuente.startswith("nuget:"):
        import io
        import zipfile

        nombre = fuente.split(":", 1)[1]
        z = zipfile.ZipFile(io.BytesIO(bajar(f"https://www.nuget.org/api/v2/package/{nombre}")))
        return [
            (f"{nombre} (NuGet)/{n}", z.read(n).decode("utf-8-sig", "replace").replace("\r\n", "\n"))
            for n in z.namelist()
            if n in ("LICENSE.txt", "NOTICE.txt")
        ]
    return [(fuente, bajar(fuente).decode("utf-8-sig", "replace").replace("\r\n", "\n"))]


def escribir(ruta, cabecera, textos):
    textos = [(o, t) for o, t in textos if t.strip()]
    if not textos:
        raise SystemExit(f"Sin texto de licencia: {ruta.name}")
    partes = [cabecera.strip() + "\n"]
    for origen, texto in textos:
        partes.append("\n" + "=" * 78 + f"\n{origen}\n" + "=" * 78 + "\n\n" + texto.strip() + "\n")
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("".join(partes), encoding="utf-8", newline="\n")


def textos_de_paquete(nombre):
    dist = md.distribution(nombre)
    hallados = []
    for f in dist.files or []:
        s = f.as_posix()
        if "__pycache__" in s or s.endswith((".py", ".pyc", ".pyi")):
            continue
        # El nombre del archivo, o estar en la carpeta `licenses/` de sus metadatos.
        if ES_LICENCIA.search(f.name) or ".dist-info/licenses/" in s:
            ruta = Path(dist.locate_file(f))
            if ruta.is_file():
                hallados.append((s, leer(ruta)))
    for url in EXTRA_PYTHON.get(nombre, []):
        hallados += obtener(url)
    return dist, hallados


def armar():
    # No se borra la carpeta: Google Drive, que la respalda, puede tenerla ocupada.
    nuevos = set()
    for nombre in sorted(set(PAQUETES.values()) | set(ADICIONALES)):
        dist, textos = textos_de_paquete(nombre)
        enlaces = [u.split(",", 1)[-1].strip() for u in dist.metadata.get_all("Project-URL") or []]
        web = dist.metadata.get("Home-page") or (enlaces[0] if enlaces else "")
        cab = f"{dist.metadata['Name']} {dist.version}\n{web}"
        ruta = DESTINO / "python" / f"{nombre}.txt"
        escribir(ruta, cab, textos)
        nuevos.add(ruta)
    for nombre, (cab, fuentes) in NATIVOS.items():
        textos = [t for f in fuentes for t in obtener(f)]
        ruta = DESTINO / "nativas" / f"{nombre}.txt"
        escribir(ruta, cab, textos)
        nuevos.add(ruta)
    for viejo in set(DESTINO.rglob("*.txt")) - nuevos:
        viejo.unlink()
    archivos = sorted(nuevos)
    print(f"{len(archivos)} archivos, {sum(a.stat().st_size for a in archivos) / 1e6:.2f} MB en {DESTINO}")


def revisar(dist):
    from PyInstaller.archive.readers import CArchiveReader

    dist = Path(dist)
    faltan = []
    exe = CArchiveReader(str(dist / "Audiolector.exe"))
    pyz = exe.open_embedded_archive(next(n for n in exe.toc if n.upper().startswith("PYZ")))
    modulos = {n.split(".")[0] for n in pyz.toc}
    # Los paquetes que quedan como carpeta (cv2, por ejemplo) no salen en el PYZ.
    modulos |= {p.parent.name for p in (dist / "_internal").glob("*/*.pyd")}
    modulos -= set(sys.stdlib_module_names) | PROPIOS
    for m in sorted(modulos):
        if m not in PAQUETES:
            faltan.append(f"módulo sin paquete conocido: {m}")
        elif not (DESTINO / "python" / f"{PAQUETES[m]}.txt").is_file():
            faltan.append(f"paquete sin texto: {PAQUETES[m]}")
    dlls = sorted((dist / "_internal").rglob("*.dll"))
    for d in dlls:
        regla = next((r for p, r in DLL if re.search(p, d.name, re.I)), "?")
        if regla == "?" or (regla and not (DESTINO / regla).is_file()):
            faltan.append(f"DLL sin texto: {d.name}")
    print(f"Revisados {len(modulos)} módulos y {len(dlls)} DLL.")
    if faltan:
        raise SystemExit("FALTAN:\n  " + "\n  ".join(faltan))
    print("Todo lo que viaja en la app tiene su licencia.")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--revisar":
        revisar(sys.argv[2])
    elif len(sys.argv) == 1:
        armar()
    else:
        raise SystemExit(__doc__)
