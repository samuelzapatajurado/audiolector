# Licencias y avisos de terceros — Audiolector v1.0.0

**Audiolector** se distribuye como software libre bajo la **GNU Affero General Public License v3.0 (AGPL-3.0)** (ver archivo `LICENSE`).

Copyright (C) 2026 Samuel Zapata Jurado — Corporación Universitaria Minuto de Dios – UNIMINUTO.

> **Aviso sobre contenidos del usuario:** Audiolector procesa únicamente documentos aportados localmente por el usuario. La licencia del software no autoriza a reproducir ni redistribuir obras protegidas por derecho de autor (libros, artículos o audios generados a partir de ellos) sin permiso del titular o excepción legal aplicable.

---

## Componentes de terceros y modelos abiertos

| Componente | Uso en Audiolector | Licencia | Proyecto / Fuente |
|---|---|---|---|
| **Kokoro-82M** (pesos `kokoro-v1.0.onnx` y `voices-v1.0.bin`) | Modelo neuronal de síntesis de voz (82 M parámetros) | Apache-2.0 | `hexgrad/Kokoro-82M` / `thewh1teagle/kokoro-onnx` |
| **kokoro-onnx** | Motor de inferencia ONNX para Kokoro-82M | MIT | `https://github.com/thewh1teagle/kokoro-onnx` |
| **RapidLayout & PP-DocLayoutV3** (`pp_doc_layoutv3.onnx`) | Detección visual de diseño de página y orden de lectura | Apache-2.0 | `RapidAI/RapidLayout` · PaddleOCR |
| **RapidOCR & PP-OCRv5 / PP-OCRv6** | Reconocimiento óptico de caracteres (OCR) en páginas escaneadas | Apache-2.0 | `RapidAI/RapidOCR` · PaddleOCR |
| **ONNX Runtime** | Motor de ejecución local de modelos ONNX en CPU/GPU | MIT | `microsoft/onnxruntime` |
| **PyMuPDF (MuPDF)** | Extracción textual, coordenadas de palabras y renderizado de páginas PDF | GNU AGPL-3.0 (doble licencia Artifex) | `https://github.com/pymupdf/PyMuPDF` |
| **eSpeak NG** (`espeak-ng.dll` vía `espeakng-loader`) | Conversión texto a fonemas (G2P) para español e inglés | GNU GPL-3.0 o posterior | `https://github.com/espeak-ng/espeak-ng` |
| **phonemizer** | Interfaz Python para eSpeak NG | GNU GPL-3.0 o posterior | `https://github.com/bootphon/phonemizer` |
| **espeakng-loader** | Empaquetado de bibliotecas eSpeak NG | MIT (biblioteca binaria GPL-3.0+) | `thewh1teagle/espeakng-loader` |
| **pywebview** | Ventana nativa de escritorio con Microsoft Edge WebView2 | BSD-3-Clause | `https://github.com/r0x0r/pywebview` |
| **pythonnet** | Puente .NET para integración WebView2 en Windows | MIT | `https://github.com/pythonnet/pythonnet` |
| **bottle** | Servidor HTTP local embebido por pywebview | MIT | `https://bottlepy.org/` |
| **soundfile / libsndfile** | Escritura de audio WAV y MP3 (con LAME/mpg123 vía libsndfile) | BSD-3-Clause / LGPL-2.1 | `bastibe/python-soundfile` · `libsndfile` |
| **Pillow** | Procesamiento de imágenes de página | MIT-CMU | `python-pillow/Pillow` |
| **NumPy** | Operaciones numéricas sobre señales de audio e imágenes | BSD-3-Clause | `numpy/numpy` |
| **OpenCV (`opencv-python-headless`)** | Preprocesamiento de imágenes para layout/OCR | Apache-2.0 | `opencv/opencv` |
| **python-docx** (opcional) | Lectura directa de archivos Word `.docx` | MIT | `python-openxml/python-docx` |
| **num2words** | Conversión de números a palabras (respaldo) | LGPL-2.1 | `savoirfairelinux/num2words` |
| **Newsreader** (tipografía variable `.woff2` local) | Tipografía serif editorial para títulos de la interfaz de escritorio y de la app del iPhone (`celular/fonts`, con su `OFL.txt`) | SIL Open Font License 1.1 (OFL-1.1) | Production Type (`google/fonts/ofl/newsreader`) |
| **MinerU** (integración opcional externa, no incluida en el instalador) | Motor alternativo de conversión documental con GPU | Apache-2.0 con términos adicionales (umbrales comerciales 100 M MAU / USD 20 M) | `opendatalab/MinerU` |

---

## Notas sobre cumplimiento de licencias

1. **Copyleft (AGPL-3.0 / GPL-3.0+):** el código fuente completo de Audiolector se distribuye bajo GNU AGPL-3.0, compatible con PyMuPDF (AGPL-3.0) y eSpeak NG / phonemizer (GPL-3.0+).
2. **LGPL (`libsndfile`, `num2words`):** en la distribución instalada (`onedir`), las bibliotecas dinámicas permanecen como archivos independientes reemplazables por el usuario.
3. **Modelos descargados bajo demanda:** los pesos `kokoro-v1.0.onnx`, `voices-v1.0.bin`, `pp_doc_layoutv3.onnx` y los modelos ONNX de RapidOCR se descargan directamente en el equipo del usuario desde sus repositorios abiertos oficiales en el primer uso y se conservan en `%LOCALAPPDATA%\Audiolector\modelos`.
4. **Instalador Windows:** empaquetado con Inno Setup 6 (uso no comercial / software libre gratuito).
