# Audiolector

**Aplicación de escritorio 100 % local y de código abierto para escuchar documentos académicos en voz alta, con filtrado inteligente de citas/ruido editorial y visor sincronizado frase por frase.**

Desarrollado por **Samuel Zapata Jurado** — Programa de Psicología (Grupo GIPSS), **Corporación Universitaria Minuto de Dios – UNIMINUTO**.  
Licencia: **GNU AGPL-3.0** ([LICENSE](LICENSE) · [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) · textos completos en [licencias/](licencias/)).

---

## Qué resuelve

Leer artículos científicos y capítulos extensos en PDF genera fatiga visual y sobrecarga cognitiva; por otro lado, los lectores de voz convencionales leen encabezados repetidos, números de página, notas al pie, tablas desordenadas y cadenas de citas `(Autor, 2020; Autor, 2021)`, rompiendo el hilo argumentativo. Los servicios comerciales en la nube exigen suscripción y suben los archivos a servidores externos.

**Audiolector** ejecuta todo localmente en el computador del usuario (sin cuentas, sin telemetría y sin tarjeta gráfica obligatoria):

1. **Análisis visual de páginas en ONNX (`PP-DocLayoutV3` + `RapidOCR`)**: clasifica bloques de texto, títulos, encabezados, pies, notas al pie, tablas, figuras y fórmulas en 1 o 2 columnas en orden de lectura natural, con OCR automático solo en páginas escaneadas.
2. **Filtrado académico auditable**: omite portada/filiaciones, encabezados, pies, números de página, tablas, figuras, notas al pie, índice impreso y lista de referencias (reanudando automáticamente al siguiente capítulo en libros completos), y retira citas APA/Vancouver del audio dejándolas tachadas a la vista en el visor.
3. **Síntesis neuronal local (`Kokoro-82M` en `kokoro-onnx`)**: genera un MP3 a tasa constante con marcas de tiempo por frase en español (latinoamericano o de España) e inglés (EE. UU. y británico).
4. **Visor sincronizado + app móvil offline (`celular/`)**: muestra la página real del PDF y resalta línea por línea la frase que suena, con notas personales guardadas localmente y envío de paquetes `.zip` optimizados (WebP + 48 kbps CBR) al celular por **Wi-Fi local (QR)** o carpeta en la nube, para escuchar sin internet en iOS y Android.
5. **Interfaz nativa fluida**: ventana de escritorio en **Microsoft Edge WebView2** (`pywebview`, 100 % offline, 60 FPS) con instancia única nativa de Windows y soporte opcional para **MinerU** cuando está instalado.

---

## Evaluación cuantitativa reproducible (CPU ONNX vs. MinerU GPU)

Comparación directa ejecutando exactamente el mismo pipeline de filtrado (`audiolector.leer_documento` + `poner_frases` + `texto_de_voz`) sobre 5 documentos académicos reales (138 páginas en español e inglés, 1 y 2 columnas, tablas, figuras, 43 notas al pie y 21 páginas escaneadas) más un escaneo puro de 2 columnas, usando MinerU 2.5 Pro (12,35 GB, RTX 4060) como referencia:

| Documento real | Págs | Características | **PP-DocLayoutV3 + RapidOCR (CPU, 149 MB)** Word-F1 | Orden (Bigram-F1) | Tiempo CPU |
|---|---:|---|---:|---:|---:|
| Artículo umbrella review (EN) | 13 | 2 columnas, citas APA, refs | **99,0 %** | **98,1 %** | 15,2 s (1,17 s/p) |
| Artículo psicología experimental (ES) | 22 | 2 columnas, citas, 95 refs | **99,5 %** | **99,2 %** | 25,4 s (1,16 s/p) |
| Capítulo cognición (ES) | 22 | 8 tablas, encabezados | **98,1 %** | **97,6 %** | 25,4 s (1,16 s/p) |
| Capítulo ética profesional (ES) | 45 | 43 notas al pie + 21 págs escaneadas | **98,2 %** | **97,3 %** | 208,9 s *(OCR)* |
| Capítulo inteligencia (ES) | 36 | 19 figuras, encabezados/pies | **98,6 %** | **97,7 %** | 41,1 s (1,14 s/p) |
| Escaneo puro 2 columnas (EN) | 3 | 0 texto embebido | **98,7 %** | **97,5 %** | 40,2 s *(OCR)* |

**Motor de voz (`kokoro-onnx` CPU vs. PyTorch CPU):**
- Tiempo de arranque del motor: **2,64 s** frente a **56,7 s** (**21× más rápido**).
- Velocidad sostenida en CPU (12 hilos): **2,95× tiempo real** sin requerir PyTorch ni spaCy (**−600 MB** en el paquete instalado).
- Reducción total de modelos frente al stack completo MinerU + PyTorch: de **~13,6 GB** a **~503 MB** (descargados una sola vez a `%LOCALAPPDATA%\Audiolector\modelos`).

---

## Instalación y uso

### Opción 1: Instalador de Windows (recomendado)
Descarga y ejecuta `Audiolector_Setup_v1.0.1.exe`. No requiere Python ni tarjeta gráfica dedicada. En el primer arranque descarga automáticamente los modelos abiertos ONNX (~503 MB) a `%LOCALAPPDATA%\Audiolector\modelos`; a partir de ahí funciona 100 % sin conexión.

### Opción 2: Desde código fuente (desarrolladores)
```bash
uv venv .venv --python 3.12
uv pip install --python .venv/Scripts/python.exe -e .
.venv/Scripts/python.exe audiolector_main.py
```

### Pruebas automatizadas
```bash
.venv/Scripts/python.exe pruebas/prueba_texto.py
.venv/Scripts/python.exe pruebas/prueba_ui_web.py
.venv/Scripts/python.exe pruebas/prueba_notas_celular.py
```

---

## Cómo citar

> Zapata-Jurado, S. (2026). *Audiolector: aplicación de escritorio para escuchar documentos académicos en voz alta con IA 100 % local* (Versión 1.0.1) [Software de computación]. Corporación Universitaria Minuto de Dios – UNIMINUTO.

---

## Arquitectura

- `audiolector_main.py` — Despachador único de GUI y workers internos (`--worker-leer`, `--worker-servidor`).
- `audiolector.py` — Reglas lingüísticas y editoriales (filtrado de citas, secciones, ligaduras, informe y visor HTML).
- `motor_onnx.py` — Inferencia ONNX local (`PP-DocLayoutV3`, `RapidOCR` multilingüe bajo demanda y `kokoro-onnx`) + gestor de descarga atómica con verificación SHA-256.
- `ui_web/` — Interfaz nativa Edge WebView2 (`app.py`, `bridge.py`, `nucleo.py`, `instancia_unica.py`, `wifi.py` para transferencia Wi-Fi local con QR y `assets/` 100 % offline).
- `servidor.py` — Servidor HTTP local autenticado (`127.0.0.1`) para persistir progreso de escucha y notas del visor.
- `celular/` — Aplicación web instalable (PWA) Liquid Glass Editorial para iOS y Android con importación streaming por lotes, temporizador de apagado, *Wake Lock*, respaldo/restauración de avance y soporte sin conexión.
- `packaging/` e `installer/` — Especificación PyInstaller (`onedir`) y script Inno Setup 6.
- `docs/dnda/` — Memoria descriptiva técnica, manual de usuario y formulario base para registro de soporte lógico ante la DNDA.
