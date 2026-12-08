# MANUAL DE USUARIO — AUDIOLECTOR v1.0.0

**Autor:** Samuel Zapata Jurado  
**Institución:** Corporación Universitaria Minuto de Dios – UNIMINUTO  
**Licencia:** GNU AGPL-3.0

---

## 1. Requisitos del sistema

- **Sistema operativo:** Windows 10 (versión 1903 o superior) o Windows 11 (64 bits).
- **Hardware:** Procesador moderno multinúcleo y al menos 4 GB de RAM libres. **No requiere tarjeta gráfica NVIDIA.**
- **Espacio en disco:** ~450 MB para la aplicación + ~503 MB para los modelos locales de IA + espacio para los audios que generes.
- **Internet:** solo necesario la primera vez para descargar los modelos abiertos de IA (~503 MB). Después funciona 100 % sin conexión.

---

## 2. Instalación y primer arranque

1. Ejecuta `Audiolector_Setup_v1.0.0.exe` y sigue el asistente (no requiere permisos de administrador).
2. Al abrir **Audiolector**, si es la primera vez, verás un aviso para descargar los modelos locales de IA (~503 MB: voz Kokoro-82M + analizador visual PP-DocLayoutV3 + OCR latino). Puedes pulsar **Descargar ahora** (en *Leer* o en *Ajustes*) o simplemente elegir un documento y pulsar **Leer**: los modelos se descargarán una única vez.

---

## 3. Cómo convertir un documento en audio (Pestaña «Leer»)

1. **Elige o arrastra un documento:** PDF (digital o escaneado), documento Word (`.docx`), imagen (`.png`, `.jpg`) o una carpeta ya convertida. También puedes hacer clic derecho sobre cualquier PDF en el Explorador de Windows y elegir **«Escuchar con Audiolector»**.
2. **Elige las opciones de voz:**
   - **Voz en español:** Dora, Alex o Santa.
   - **Voz en inglés:** Heart, Bella, Michael o Emma (británica).
   - **Acento (español):** Latinoamérica o España.
   - **Cuánto leer:** *Todo el documento* o *Una prueba de 3 minutos*.
   - El idioma del documento se detecta automáticamente.
3. Pulsa **Empezar a leer**. Verás el avance de las 3 etapas (*Analizar el documento* → *Generar el audio* → *Armar el visor*) y qué elementos se omitieron (citas, notas al pie, encabezados, tablas, figuras, referencias).
4. Al terminar, se abre el **visor sincronizado** en tu navegador predeterminado.

---

## 4. Biblioteca y organización (Pestaña «Mis lecturas»)

- **Escuchar:** abre el visor sincronizado con la página del PDF y la frase activa resaltada línea por línea.
- **Buscar y filtrar:** busca instantáneamente por título, nombre de archivo, voz o etiqueta (`Ctrl+F`), o filtra por *Todas / Completas / Pruebas*.
- **Cambiar el nombre:** pasa el puntero sobre una lectura y haz clic en el icono del lápiz.
- **Etiquetas:** clasifica lecturas por curso, proyecto o tema.
- **Llevar al iPhone / móvil:** genera un paquete `.zip` autocontenido en la carpeta de tu nube (Google Drive o OneDrive) para escucharlo sin conexión desde la app web de Audiolector.
- **Borrar:** elimina la lectura con confirmación explícita.

---

## 5. Configuración avanzada (Pestaña «Ajustes»)

- **Apariencia:** tema claro, oscuro o predeterminado de Windows.
- **Motores de IA (100 % local):**
  - *Análisis de documentos:* usa el motor integrado **ONNX** (rápido, sin GPU) o, si tienes **MinerU** instalado aparte en tu equipo, permite alternarlo como opción avanzada.
  - *Idioma de OCR:* selecciona el alfabeto para páginas escaneadas (Latino por defecto; otros alfabetos se descargan bajo demanda solo si los seleccionas).
  - *Modelos locales:* muestra el estado, ubicación y descarga de los modelos ONNX.
- **Autor, cita y licencias:** cita APA copiable con un clic y consulta offline de todas las licencias de terceros (`THIRD_PARTY_LICENSES.md`).
