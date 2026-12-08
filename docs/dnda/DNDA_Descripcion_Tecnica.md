# MEMORIA DESCRIPTIVA Y ARQUITECTURA TÉCNICA — AUDIOLECTOR v1.0.0

**Autor:** Samuel Zapata Jurado  
**Filiación:** Corporación Universitaria Minuto de Dios – UNIMINUTO (Programa de Psicología — Grupo GIPSS)  
**Soporte para:** Depósito de Soporte Lógico DNDA y criterios MinCiencias de Producto de Desarrollo Tecnológico e Innovación (Análisis, Diseño, Implementación y Validación).

---

## 1. Fase de Análisis

### 1.1 Problema identificado
En educación superior e investigación en psicología y ciencias sociales, la revisión intensiva de artículos científicos y libros en PDF genera fatiga visual y barreras de accesibilidad (estudiantes con baja visión, fatiga lectora, TDAH o jornadas extensas de estudio). Las soluciones existentes presentan dos limitaciones críticas:
1. **Lectores de pantalla / TTS genéricos**: leen el flujo bruto del PDF, verbalizando encabezados repetitivos, números de página, tablas desordenadas, pies de página y cadenas extensas de citas bibliográficas `(Autor, 2020; Autor, 2021)`, lo que destruye la comprensión auditiva.
2. **Servicios comerciales en la nube**: requieren suscripciones de pago (barrera económica en Latinoamérica) y obligan a subir manuscritos inéditos o documentos institucionales a servidores de terceros.

### 1.2 Requisitos funcionales y no funcionales
- **Procesamiento 100 % local (*on-premises*)**: tras una descarga única de pesos abiertos (~503 MB), la aplicación opera sin internet y sin enviar documentos ni telemetría fuera del equipo.
- **Compatibilidad con hardware estándar**: ejecución fluida en portátiles con Windows 10/11 sin tarjeta gráfica NVIDIA dedicada.
- **Trazabilidad y auditabilidad académica**: todo bloque omitido (citas, tablas, notas al pie, encabezados, referencias) queda visible y tachado en el visor sincronizado y documentado en un informe (`informe.md`).
- **Instalación autónoma en un solo ejecutable**: instalador Windows `Audiolector_Setup_v1.0.0.exe` sin requerir Python preinstalado.

---

## 2. Fase de Diseño

### 2.1 Arquitectura modular

```
┌─────────────────────────────────────────────────────────────────────────┐
│                    Audiolector.exe (PyInstaller onedir)                 │
├──────────────────────────────┬──────────────────────────────────────────┤
│  Interfaz Edge WebView2      │  Workers internos (mismo ejecutable)     │
│  ui_web/app.py + bridge.py   │  --worker-leer     → audiolector.py      │
│  ui_web/assets/ (100% local) │  --worker-servidor → servidor.py (HTTP)  │
│  instancia_unica.py (Mutex)  │                                          │
└──────────────┬───────────────┴────────────────────┬─────────────────────┘
               │                                    ▼
               │                ┌─────────────────────────────────────────┐
               │                │  1. Motor Visual PDF (motor_onnx.py)    │
               │                │     PP-DocLayoutV3 (ONNX, 130 MB)       │
               │                │     + Extracción PyMuPDF (digital)      │
               │                │     + RapidOCR PP-OCRv5/v6 (escaneado)  │
               │                │     [Opcional: MinerU externo si existe]│
               │                └───────────────────┬─────────────────────┘
               │                                    ▼
               │                ┌─────────────────────────────────────────┐
               │                │  2. Filtrado Académico (audiolector.py) │
               │                │     Reglas de portada, citas APA/Num,   │
               │                │     tablas, notas al pie, referencias,  │
               │                │     ligaduras y continuación de libros  │
               │                └───────────────────┬─────────────────────┘
               │                                    ▼
               │                ┌─────────────────────────────────────────┐
               │                │  3. Motor de Voz Local (motor_onnx.py)  │
               │                │     kokoro-onnx + Kokoro-82M (353 MB)   │
               │                │     + eSpeak NG (es-419 / es / en-us)   │
               │                │     → MP3 CBR 64 kbps + frases.json     │
               │                └───────────────────┬─────────────────────┘
               │                                    ▼
               │                ┌─────────────────────────────────────────┐
               │                │  4. Salida y Seguimiento                │
               │                │     visor.html + informe.md + lectura   │
               │                │     + paquete .zip para PWA móvil       │
               └────────────────┴─────────────────────────────────────────┘
```

### 2.2 Separación de datos y cumplimiento de seguridad
- En modo instalado (`Program Files`), los binarios son de solo lectura; los modelos ONNX, lecturas generadas, conversiones, muestras de voz y registros viven en `%LOCALAPPDATA%\Audiolector\`, y las preferencias en `%APPDATA%\Audiolector\config.json`.
- El servidor local de notas (`servidor.py`) escucha exclusivamente en `127.0.0.1` y valida un token local por equipo (`clave_del_pc`) y rutas confinadas a `salidas/`.
- El registro de ejecución (`ventana.log`) omite nombres de documentos y contenidos para proteger la privacidad de lectura.

---

## 3. Fase de Implementación

- **Motor visual ONNX (`motor_onnx.py`)**: mapea las 25 clases de `PP-DocLayoutV3` (`text`, `doc_title`, `paragraph_title`, `header`, `footer`, `number`, `footnote`, `table`, `image`, `chart`, `display_formula`, `reference_content`, etc.) al esquema estructurado `_content_list.json`. Para páginas digitales extrae palabras exactas con `PyMuPDF` y recompone guiones de fin de renglón (incluyendo guion blando U+00AD); para páginas escaneadas (< 15 palabras embebidas) activa automáticamente `RapidOCR` con soporte multilingüe bajo demanda.
- **Motor lingüístico (`audiolector.py`)**: segmentación en oraciones evitando cortes falsos (`et al.`, `p.`, `Fig.`, iniciales), eliminación precisa de citas APA y numéricas preservando paréntesis estadísticos (`n = 45`), verbalización de símbolos matemáticos/estadísticos (`≤`, `±`, `α`, `χ²`), corrección de ligaduras perdidas (`fi`, `fl`) y detección de múltiples capítulos en libros completos.
- **Motor de síntesis (`motor_onnx.py`)**: inferencia en `ONNX Runtime` con `kokoro-onnx` (sin PyTorch ni spaCy), configuración explícita de `espeak-ng` empaquetado, acento latinoamericano (`es-419`) y de España (`es`), inglés (`en-us` / `en-gb`), y registro exacto de tiempos (`ini_ms`, `fin_ms`) por frase.
- **Interfaz nativa (`ui_web/`)**: ventana Microsoft Edge WebView2 con renderizado GPU a 60 FPS, caché de biblioteca mediante firma rápida `os.scandir` (~2,6 ms), renombrado atómico en segundo plano, instancia única mediante mutex Win32 (`Local\Audiolector_SingleInstance_v1`), descarga atómica de modelos con verificación SHA-256 y visor de licencias integrado.

---

## 4. Fase de Validación

### 4.1 Pruebas automatizadas
- `pruebas/prueba_texto.py` (26 casos): reglas de citas, portada, índices, referencias, capítulos de libros, ligaduras, fórmulas y renombrado atómico.
- `pruebas/prueba_ui_web.py` (pruebas integrales): arquitectura 100 % offline sin dependencias externas, gestión de etiquetas/renombrado/borrado seguro, simulación de subproceso `--eventos`, cancelación, motor ONNX, licencias e instancia única entre procesos.
- `pruebas/prueba_notas_celular.py` (4 casos): sincronización bidireccional de notas entre visor de escritorio y aplicación móvil.

### 4.2 Validación cuantitativa frente a referencia GPU (MinerU 2.5 Pro)
Evaluación ejecutada sobre 5 documentos académicos reales (138 páginas en español e inglés, 1 y 2 columnas, 8 tablas, 19 figuras, 43 notas al pie y 21 páginas escaneadas) más un escaneo puro de 2 columnas, midiendo similitud exacta sobre el texto final verbalizado por `audiolector.py`:

| Documento de prueba | Págs | Tipo / Complejidad | Word-F1 vs. MinerU | Orden (Bigram-F1) | Tiempo CPU |
|---|---:|---|---:|---:|---:|
| Umbrella review salud mental (EN) | 13 | 2 columnas, citas APA | **99,0 %** | **98,1 %** | 15,2 s |
| Artículo marcos relacionales (ES) | 22 | 2 columnas, 95 refs | **99,5 %** | **99,2 %** | 25,4 s |
| Capítulo pensamiento (ES) | 22 | 8 tablas | **98,1 %** | **97,6 %** | 25,4 s |
| Capítulo ética profesional (ES) | 45 | 43 pies + 21 págs escaneadas | **98,2 %** | **97,3 %** | 208,9 s |
| Capítulo inteligencia (ES) | 36 | 19 figuras | **98,6 %** | **97,7 %** | 41,1 s |
| Escaneo puro 2 columnas (EN) | 3 | 0 texto embebido | **98,7 %** | **97,5 %** | 40,2 s |

En el motor de voz, la migración de PyTorch CPU a `kokoro-onnx` redujo el tiempo de arranque de **56,7 s a 2,64 s** (**21×**), manteniendo síntesis a **2,95× tiempo real** en CPU y reduciendo el peso total de modelos frente al stack original de **~13,6 GB a ~503 MB** (reducción del **96 %**).
