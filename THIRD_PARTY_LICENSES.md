# Licencias y avisos de terceros: Audiolector v1.0.1

**Audiolector** se distribuye como software libre bajo la **GNU Affero General Public License v3.0 (AGPL-3.0)** (ver archivo `LICENSE`).

Copyright (C) 2026 Samuel Zapata Jurado. Corporación Universitaria Minuto de Dios (UNIMINUTO).

El **texto completo** de la licencia de cada componente está en la carpeta `licencias/`, junto a este archivo: `licencias/python/` para las librerías de Python y `licencias/nativas/` para el resto.

> **Aviso sobre contenidos del usuario:** Audiolector procesa únicamente documentos aportados localmente por el usuario. La licencia del software no autoriza a reproducir ni redistribuir obras protegidas por derecho de autor (libros, artículos o audios generados a partir de ellos) sin permiso del titular o excepción legal aplicable.

---

## Componentes principales

| Componente | Uso en Audiolector | Licencia | Proyecto o fuente | Texto en `licencias/` |
|---|---|---|---|---|
| **kokoro-onnx** | Motor de inferencia ONNX para Kokoro-82M | MIT | `https://github.com/thewh1teagle/kokoro-onnx` | `python/kokoro-onnx.txt` |
| **ONNX Runtime** | Ejecución local de modelos ONNX | MIT | `https://github.com/microsoft/onnxruntime` | `python/onnxruntime.txt` |
| **RapidLayout** | Detección del diseño de página y orden de lectura | Apache-2.0 | `https://github.com/RapidAI/RapidLayout` | `python/rapid-layout.txt` |
| **RapidOCR** | Reconocimiento de texto en páginas escaneadas | Apache-2.0 | `https://github.com/RapidAI/RapidOCR` | `python/rapidocr.txt` |
| **PyMuPDF y MuPDF 1.28.2** | Texto, coordenadas e imagen de las páginas PDF | AGPL-3.0 (doble licencia Artifex) | `https://github.com/pymupdf/PyMuPDF` y `https://github.com/ArtifexSoftware/mupdf` | `LICENSE` de Audiolector, `python/pymupdf.txt` y `nativas/MuPDF_bibliotecas_incluidas.txt` |
| **eSpeak NG 1.52.0** (`espeak-ng.dll`) | Conversión de texto a fonemas | GPL-3.0 o posterior | `https://github.com/espeak-ng/espeak-ng/tree/1.52.0` | `nativas/espeak-ng.txt` |
| **phonemizer** | Interfaz de Python para eSpeak NG | GPL-3.0 o posterior | `https://github.com/bootphon/phonemizer` | `python/phonemizer.txt` |
| **espeakng-loader** | Empaquetado de eSpeak NG | MIT | `https://github.com/thewh1teagle/espeakng-loader` | `python/espeakng-loader.txt` |
| **pywebview** | Ventana de escritorio con Microsoft Edge WebView2 | BSD-3-Clause | `https://github.com/r0x0r/pywebview` | `python/pywebview.txt` |
| **Microsoft WebView2 SDK** | Conexión con Edge WebView2 | BSD-3-Clause (Microsoft) | `https://www.nuget.org/packages/Microsoft.Web.WebView2` | `nativas/Microsoft_WebView2.txt` |
| **pythonnet y clr_loader** | Puente .NET para WebView2 | MIT | `https://github.com/pythonnet` | `python/pythonnet.txt` y `python/clr_loader.txt` |
| **bottle** | Servidor local que usa pywebview | MIT | `https://bottlepy.org/` | `python/bottle.txt` |
| **soundfile** | Escritura de audio WAV y MP3 | BSD-3-Clause | `https://github.com/bastibe/python-soundfile` | `python/soundfile.txt` |
| **libsndfile 1.2.2**, con LAME, mpg123, FLAC, Ogg, Vorbis y Opus | Códecs de audio | LGPL-2.1, LGPL-2.0 o posterior (LAME) y BSD | `https://github.com/libsndfile/libsndfile/tree/1.2.2` | `nativas/libsndfile_y_codecs.txt` |
| **Pillow** | Imágenes de página | MIT-CMU | `https://github.com/python-pillow/Pillow` | `python/pillow.txt` |
| **NumPy** (con OpenBLAS) | Cálculo sobre audio e imágenes | BSD-3-Clause y otras compatibles | `https://github.com/numpy/numpy` | `python/numpy.txt` |
| **OpenCV** | Preparación de imágenes para diseño y OCR | Apache-2.0 | `https://github.com/opencv/opencv` | `python/opencv-python-headless.txt` |
| **Shapely** (con GEOS) | Geometría de los bloques de página | BSD-3-Clause y LGPL-2.1 (GEOS) | `https://github.com/shapely/shapely` y `https://github.com/libgeos/geos` | `python/shapely.txt` |
| **pyclipper** | Geometría de los bloques de página | MIT | `https://github.com/fonttools/pyclipper` | `python/pyclipper.txt` |
| **python-docx** | Lectura de archivos Word `.docx` | MIT | `https://github.com/python-openxml/python-docx` | `python/python-docx.txt` |
| **lxml** (con libxml2 y libxslt) | Lectura del XML de Word | BSD-3-Clause y MIT | `https://github.com/lxml/lxml` | `python/lxml.txt` |
| **num2words** | Conversión de números a palabras (respaldo) | LGPL-2.1 | `https://github.com/savoirfairelinux/num2words` | `python/num2words.txt` |
| **Python 3.12** | Lenguaje y biblioteca estándar | PSF-2.0 | `https://www.python.org/` | `nativas/Python.txt` |
| **OpenSSL 3.5** | Conexiones seguras al descargar los modelos | Apache-2.0 | `https://www.openssl.org/` | `nativas/OpenSSL.txt` |
| **libffi** | Llamadas a bibliotecas nativas | MIT | `https://github.com/libffi/libffi` | `nativas/libffi.txt` |
| **PyInstaller** (cargador del ejecutable) | Arranque de `Audiolector.exe` | GPL-2.0 o posterior, con excepción para el cargador | `https://github.com/pyinstaller/pyinstaller` | `python/pyinstaller.txt` |
| **Newsreader** (tipografía) | Títulos de la ventana y de la app del iPhone | SIL OFL 1.1 | `https://github.com/google/fonts/tree/main/ofl/newsreader` | `nativas/Newsreader_OFL.txt` |

## Librerías auxiliares

Todas están en `licencias/python/`, cada una con su nombre.

| Licencia | Librerías |
|---|---|
| MIT o MIT-0 | attrs, cffi, charset-normalizer, colorlog, dlinfo, PyYAML, setuptools, urllib3 |
| BSD | cloudpickle, colorama, idna, joblib, omegaconf, proxy_tools, pycparser |
| Apache-2.0 | requests, packaging (Apache-2.0 o BSD-2-Clause) |
| MPL-2.0 | certifi, tqdm (MPL-2.0 y MIT) |
| PSF-2.0 | typing_extensions |

## Componentes que no van en el instalador

| Componente | Uso en Audiolector | Licencia | Fuente |
|---|---|---|---|
| **Kokoro-82M** (`kokoro-v1.0.onnx` y `voices-v1.0.bin`) | Modelo de voz | Apache-2.0 | `hexgrad/Kokoro-82M`, en la versión de `thewh1teagle/kokoro-onnx` |
| **PP-DocLayoutV3** (`pp_doc_layoutv3.onnx`) | Modelo de diseño de página | Apache-2.0 | PaddlePaddle, en la versión de `RapidAI/RapidLayout` |
| **PP-OCRv4, PP-OCRv5 y PP-OCRv6** | Modelos de reconocimiento de texto | Apache-2.0 | PaddlePaddle, en la versión de `RapidAI/RapidOCR` |
| **MinerU** (integración opcional) | Motor alternativo de conversión con GPU | Apache-2.0 con términos adicionales (umbrales comerciales 100 M MAU / USD 20 M) | `opendatalab/MinerU` |

---

## Notas sobre cumplimiento de licencias

1. **Copyleft (AGPL-3.0 y GPL-3.0 o posterior):** el código fuente completo de Audiolector se publica bajo GNU AGPL-3.0 en `https://github.com/samuelzapatajurado/audiolector`, compatible con PyMuPDF (AGPL-3.0) y con eSpeak NG y phonemizer (GPL-3.0 o posterior). El código fuente de las versiones exactas de eSpeak NG y MuPDF está en los enlaces de la tabla.
2. **LGPL:** `libsndfile` y GEOS quedan en la carpeta de instalación como archivos DLL independientes, que el usuario puede reemplazar por otra versión compatible. `num2words` es código de Python incluido en el ejecutable: para cambiarlo, se recompila Audiolector desde su código fuente con `packaging/audiolector.spec`.
3. **Modelos descargados bajo demanda:** se descargan en el equipo del usuario desde sus repositorios abiertos en el primer uso y se conservan en `%LOCALAPPDATA%\Audiolector\modelos`. El texto de la licencia Apache-2.0 está en `licencias/nativas/Modelos_Apache-2.0.txt`.
4. **Bibliotecas de Visual C++** (`msvcp140*.dll`, `vcruntime140*.dll`): son de Microsoft, que permite redistribuirlas con las aplicaciones que las necesitan.
5. **Instalador de Windows:** hecho con Inno Setup 6.
