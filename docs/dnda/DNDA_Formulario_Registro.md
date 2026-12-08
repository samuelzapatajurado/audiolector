# FORMULARIO BASE DE REGISTRO DE SOPORTE LÓGICO (SOFTWARE) — DNDA

*Documento preparatorio para radicación ante la Dirección Nacional de Derecho de Autor (República de Colombia, Decreto 1360 de 1989) y soporte de producto tecnológico (MinCiencias / Resolución Rectoral No. 1784 de UNIMINUTO).*

---

## 1. Datos de la obra

| Campo | Contenido |
|---|---|
| **Título de la obra** | Audiolector: aplicación de escritorio con inteligencia artificial local para lectura académica en voz alta y seguimiento sincronizado de documentos |
| **Versión** | 1.0.0 |
| **Año de creación / terminación** | 2026 |
| **Carácter de la obra** | Individual · Originaria · Inédita (o publicada bajo GNU AGPL-3.0 al momento del lanzamiento) |
| **País de origen** | Colombia |
| **Categoría / Tipo de software** | Software aplicativo especializado — Tecnología asistiva y apoyo a la lectura académica e investigación |
| **Lenguajes de programación** | Python 3.12, JavaScript (ES2020), HTML5, CSS3, Inno Setup Pascal Script |
| **Sistema operativo destino** | Microsoft Windows 10 / 11 (x64) |
| **Licencia de distribución propuesta** | GNU Affero General Public License v3.0 (AGPL-3.0) |

---

## 2. Autoría y filiación institucional

| Campo | Contenido |
|---|---|
| **Autor** | Samuel Zapata Jurado |
| **Filiación institucional** | Corporación Universitaria Minuto de Dios – UNIMINUTO |
| **Programa / Unidad** | Programa de Psicología — Facultad de Ciencias Humanas y Sociales |
| **Grupo de investigación** | Grupo de Investigación en Psicología, Sujeto y Sociedad (GIPSS) |
| **Titularidad patrimonial** | *(Definir previo a radicación conforme al contrato docente y Acuerdo 407 / Art. 11 Parágrafo de la Resolución Rectoral No. 1784 de UNIMINUTO: titularidad individual, cotitularidad o cesión parcial a favor de UNIMINUTO)* |

---

## 3. Elementos que se acompañan en el depósito DNDA (Decreto 1360 de 1989, art. 3)

1. **Descripción técnica del programa** (`docs/dnda/DNDA_Descripcion_Tecnica.md`): arquitectura, algoritmos, modelos ONNX, etapas de análisis, diseño, implementación y validación cuantitativa.
2. **Manual de usuario** (`docs/dnda/DNDA_Manual_Usuario.md`): instalación, flujo operativo, visor sincronizado, notas y modo móvil.
3. **Código fuente**: archivos fuente del proyecto (`audiolector_main.py`, `audiolector.py`, `motor_onnx.py`, `servidor.py`, `ui_web/`, `celular/`, excluyendo datos y lecturas de terceros).

---

## 4. Declaración sobre software y modelos de terceros

Audiolector es una creación original en su arquitectura de filtrado editorial académico, alineación frase-PDF, interfaz WebView2 de escritorio y sincronización local de notas. Emplea componentes y modelos abiertos de terceros debidamente documentados en `THIRD_PARTY_LICENSES.md` (`Kokoro-82M`, `kokoro-onnx`, `PP-DocLayoutV3`, `RapidOCR`, `ONNX Runtime`, `PyMuPDF`, `eSpeak NG`, `pywebview`, `soundfile`).
