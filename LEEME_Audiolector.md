---
titulo: "Audiolector: lectura académica en voz alta 100 % local"
tipo: manual
proyecto: Audiolector
actualizado: 2026-12-23
---

# Audiolector v1.1.0

Aplicación de escritorio libre (**GNU AGPL-3.0**) y 100 % local que convierte documentos académicos (PDF digitales o escaneados, Word `.docx`, imágenes o carpetas convertidas por [[MOC_MinerU|_MinerU]]) en audio sincronizado, saltándose lo que estorba al oído. Índice del proyecto: [[MOC_Audiolector]].

> **Novedades v1.1.0 (2026-12-23):** zoom a gusto en el visor (50 a 300 %) y páginas nítidas al acercarlas; las lecturas vuelven a abrir donde ibas aunque hayan quedado en "Solo PDF" o "Solo texto"; la pantalla Nueva lectura ya no se desborda con el texto de Windows agrandado; las lecturas de versiones anteriores se ponen al día solas al abrirlas.
>
> **Novedades v1.0.1 (2026-12-12):** el instalador lleva en `licencias/` el texto completo de la licencia de cada librería incluida. No cambia el funcionamiento. La carpeta se arma con `packaging/reunir_licencias.py`; después de compilar, `packaging/reunir_licencias.py --revisar DIST` avisa si alguna librería quedó sin texto.
>
> **Novedades v1.0.0 (2026-12-08):**
> - **Ventana nativa Edge WebView2** (`ui_web/`, 60 FPS GPU, 100 % offline, instancia única por mutex Win32).
> - **Motor visual integrado ONNX** (`motor_onnx.py`: `PP-DocLayoutV3` + `RapidOCR` PP-OCRv5/v6 latino, 149 MB en CPU sin GPU, 98,1 %–99,5 % de paridad frente a MinerU en 5 documentos reales + escaneo; conserva MinerU como opción avanzada en Ajustes).
> - **Motor de voz `kokoro-onnx`** (ONNX Runtime, arranque en 2,6 s frente a 56,7 s en PyTorch, 0 MB de PyTorch/spaCy).
> - **Instalador autónomo Windows**: `Audiolector_Setup_v1.0.0.exe` (PyInstaller `onedir` + Inno Setup 6) con licencia `LICENSE` (AGPL-3.0), `THIRD_PARTY_LICENSES.md` y dossier en `docs/dnda/`.

## Qué hace

1. Lee el `_content_list.json` que deja MinerU, donde cada bloque ya trae su tipo.
2. No lee encabezados ni pies de página, números de página, notas al pie, tablas,
   figuras, la portada del artículo (autores, filiaciones, palabras clave), los
   agradecimientos y declaraciones, ni nada desde "Referencias". Corta también
   con numeración de varios niveles ("6.7. Referencias bibliográficas") y con
   títulos como "Bibliografía recomendada", "Referencias de páginas web" o
   "Webgrafía". Si después empieza otro capítulo ("Capítulo 7", o "7. Memoria"
   tras "6.7. Referencias"), vuelve a leer.
   Un "pie de página" que MinerU marcó así por estar al final de la página, pero
   que sale una sola vez y es una frase (un ejemplo centrado abajo), sí se lee.
   Los pies que se repiten (el título del libro) y las líneas editoriales
   (©, DOI, "Published by"), no.
   Lo mismo arriba: el nombre de un capítulo que MinerU tomó por encabezado de
   página (sale una sola vez, de la página 2 en adelante, corto y sin año) se lee
   como título, al comienzo de su página. Así pasaba con los capítulos de Han 2022.
   El índice impreso del libro tampoco se lee: ni su título ("Índice", "Contenido",
   "Índice del capítulo"), ni las líneas con puntos hasta el número de página, ni
   los apartados que siguen al título hasta el primer párrafo de verdad.
3. Quita las citas del texto: `(Pérez y Gómez, 2020)`, `[7]` y el año de
   `Beck (1979)`. Un paréntesis con año que no tiene forma de cita se deja y queda
   anotado en el informe.
4. Sintetiza frase por frase con Kokoro-82M (modelo de voz abierto, licencia
   Apache 2.0) y guarda en qué milisegundo empieza y termina cada frase.

## Cómo usarlo

1. Doble clic en el icono **Audiolector** del escritorio o del menú Inicio (si no
   está, doble clic en `Crear acceso directo.bat`, o el botón "Crear el icono" de
   la pestaña Ajustes). También sirve `ABRIR_AUDIOLECTOR.bat`. Se abre la ventana,
   en la pestaña Leer. Para la barra de tareas: con la ventana abierta, clic
   derecho en su icono de la barra y "Anclar a la barra de tareas".
2. "Elegir documento..." y se escoge el PDF, o se arrastra el PDF hasta la ventana.
   Si el documento ya pasó por MinerU, sirve también "Usar una carpeta ya
   convertida".
3. Se eligen las voces (una para español y otra para inglés: el idioma se detecta
   solo), el acento y si se lee todo o solo una prueba de 3 minutos. La ventana
   recuerda la elección. El botón **Oír** junto a cada voz hace sonar una muestra
   de unos 9 segundos (en español, con el acento elegido); otro clic la detiene.
   Las muestras están en `muestras_voz/` (WAV); si falta alguna, el motor la graba
   la primera vez (`audiolector.py muestras_voz --muestras-voz em_alex:espana`).
4. "Leer en voz alta". La tarjeta muestra los tres pasos (convertir con MinerU,
   generar el audio, armar el visor), cuánto falta y, a la derecha, cuántas citas,
   notas al pie y demás se van a saltar. "Cancelar" lo detiene de verdad, MinerU
   incluido.
5. Al terminar, el visor se abre solo en el navegador. Desde ahí también se abre la
   carpeta del MP3 y el informe.

La pestaña **Mis lecturas** lista todo lo que ya se convirtió en audio, con su
título, duración, voz y fecha, para volver a oírlo. Va agrupada por fecha (Hoy,
Ayer, Últimos 7 días, Últimos 30 días y luego por mes), con un buscador (Ctrl+F;
busca en el título, el nombre del archivo, la voz y las etiquetas, sin importar
tildes ni el orden de las palabras) y un filtro Todas, Completas o Pruebas. Solo
muestra lo de `salidas/`: las dos muestras de `pruebas/` no salen, porque son de
las pruebas automáticas (sus archivos siguen ahí, las pruebas los usan).

**Etiquetas.** El botón con forma de etiqueta de cada fila abre un cuadro para
ponerle o quitarle etiquetas a esa lectura: se escribe y Enter crea una nueva, o
se marcan las que ya existen (escribir las filtra). Se guarda al momento, en el
`lectura.json` de la lectura; una misma lectura puede tener varias. No se repiten
aunque se escriban con otras mayúsculas o sin tilde. Las etiquetas de cada
lectura se ven bajo su título, y todas juntas arriba de la lista: un clic filtra
por esa etiqueta y otro clic quita el filtro. Una etiqueta que ya nadie usa
desaparece sola. Si se vuelve a leer el mismo documento, sus etiquetas se
conservan.

**Cambiar el nombre.** Al pasar el ratón por una fila sale un lápiz junto al
título (también sirve doble clic en el título). Abre un cuadro con el nombre
actual; Enter guarda y Esc cancela. Ofrece de un clic el nombre del archivo y, si
ya se había renombrado, el original; dejarlo vacío vuelve al original. El nombre
nuevo queda en `lectura.json` (el que se sacó del documento, en
`titulo_original`), arriba del visor y en el paquete del iPhone, y se conserva si
la lectura se vuelve a generar. No cambia el nombre de la carpeta ni del MP3.

La papelera de cada fila **borra la lectura**, siempre después de confirmar (Esc,
Enter o cerrar el cuadro cancelan). Borra del disco de una vez, sin pasar por la
papelera de Windows, la carpeta de la lectura en `salidas/` y su conversión en
`convertidos/`, salvo que otra lectura use esa misma conversión. Nunca toca el
documento original ni una conversión que esté al lado del PDF. Como la carpeta
está en OneDrive, OneDrive guarda lo borrado unos 30 días en su papelera de la
web.

La pestaña **Ajustes** tiene el tema (Claro, Oscuro o Predeterminado, que sigue al
de Windows; cambia al momento, sin cerrar), el botón para crear el icono y el
autor con la cita APA para copiarla, igual que en MinerU.

**Por qué no se abre con el `pythonw.exe` del entorno.** El que deja uv en
`C:\Herramientas\audiolector\.venv\Scripts\` es un programa de consola: abre una
ventana negra (en Windows 11, una de Terminal) que queda como segundo icono en la
barra de tareas. El icono y el `.bat` usan el `pythonw.exe` del Python base (la
carpeta `home` del `pyvenv.cfg`), que no abre consola, y `ventana.py` le suma las
bibliotecas del entorno. El acceso directo lleva además el identificador de app
`SamuelZapataJurado.Audiolector`, el mismo que se pone la ventana al abrir: así
Windows junta el icono anclado y la ventana abierta en uno solo.

También se puede arrastrar un PDF sobre `ABRIR_AUDIOLECTOR.bat`: la ventana abre
con ese documento ya elegido.

El diseño de la ventana está en el lienzo "Audiolector: rediseño de la ventana"
(https://claude.ai/artifact/WeXP2dSMUYqabtY4LdZKvE), de la misma familia que la
interfaz nueva de MinerU: la ventana usa sus piezas (`_MinerU/mineru_piezas.py`),
con su letra Source Sans 3 y sus temas claro y oscuro. Las
opciones elegidas se guardan en `%APPDATA%\Audiolector\config.json`.

El trabajo pesado corre en un proceso aparte (`audiolector.py --eventos`), que le
va contando a la ventana cada paso en líneas JSON. Por eso la ventana abre rápido,
nunca se congela, y cancelar es matar ese proceso con todo lo que lanzó.

Un PDF nuevo se convierte primero con el motor de _MinerU (de 1 a 3 minutos, usa
la tarjeta gráfica). La conversión queda en `convertidos/` y no se repite. Si el
PDF ya tiene al lado su carpeta de MinerU, se usa esa. El audio y el visor quedan
en `salidas/<nombre>/`. Ni el documento ni su carpeta se tocan.

**Solo máxima calidad, por partes (desde el 2026-10-18).** Un PDF se convierte
siempre con el motor de máxima calidad de MinerU (`advanced` desde el 2026-12-16,
antes `hybrid-auto-engine`); nunca
baja a "equilibrado" ni a "liviano". De una vez, ese motor no cabe con un libro:
desde 80 páginas el PDF se parte en tramos de 40 (`_MinerU/mineru_partes.py`), se
convierte cada uno y se unen en una sola conversión (el `.md`, el
`_content_list.json` con la página del libro, el `_layout.pdf` y las figuras), así
que el audio, el visor y el índice salen de una pieza. Si un tramo no cabe en la
memoria, se parte en dos y se vuelve a intentar, hasta 10 páginas; si ni así cabe,
se detiene y lo dice (antes decía "archivo dañado o protegido", que no era). La
pestaña Leer muestra qué páginas va convirtiendo y cuánto falta. Un nombre de
archivo de más de 100 letras se acorta en la carpeta de la conversión (OneDrive
no sube rutas muy largas). Los Word, PowerPoint e imágenes siguen como antes.

Si algo falla, la ventana lo dice y el detalle queda en
`C:\Herramientas\audiolector\ventana.log` (sin el nombre ni el texto del documento).

Desde consola, con más control:

```
C:\Herramientas\audiolector\.venv\Scripts\python.exe audiolector.py "DOCUMENTO.pdf o CARPETA" --minutos 3 --desde "Introduction"
```

| Opción | Para qué |
|---|---|
| `--minutos N` | Leer solo unos N minutos. Sin esto lee todo |
| `--desde "texto"` | Empezar en el primer título (o párrafo) que contenga ese texto |
| `--idioma es` o `en` | Si no se da, se detecta |
| `--voz ef_dora` | Voz de Kokoro. Español: `ef_dora`, `em_alex`, `em_santa`. Inglés: `af_heart` y otras |
| `--acento latino` o `espana` | Solo español. `latino` (por defecto) pronuncia z y c como s |
| `--velocidad 1.0` | Velocidad de la voz al sintetizar |
| `--pdf ruta` | PDF para el visor, si no está junto a la carpeta |
| `--salida carpeta` | Dónde dejar los archivos |
| `--actualizar-visor` | Con la carpeta de una lectura ya hecha: le pone a su visor los botones de hoy sin volver a sacar las páginas; tarda segundos |
| `--rehacer-visor` | Con la carpeta de una lectura ya hecha: vuelve a armar su visor con el código de hoy, sin generar el audio |

## Qué deja

| Archivo | Qué es |
|---|---|
| `<nombre>.mp3` | El audio. Es el que se copia al celular |
| `visor.html` | Se abre con doble clic. A la izquierda, la página del PDF: la frase que suena va resaltada en amarillo, renglón por renglón, y su párrafo con un recuadro. A la derecha, el texto con la misma frase resaltada. Lo que se saltó sale tachado o en un aviso rojo. Clic en una frase para saltar a ella |
| `informe.md` | Qué se leyó, qué se saltó, qué citas se quitaron y qué quedó en duda |
| `frases.json` | Los tiempos de cada frase |
| `lectura.json` | Título, duración, voz, fecha, cuentas de lo saltado, ruta de la conversión y etiquetas: lo que muestra Mis lecturas |
| `notas.json`, `notas.md` | Lo resaltado, subrayado y anotado en el visor (si hay) |
| `avance.json` | Por dónde vas, según el visor: lo muestra Mis lecturas |
| `visor_datos.json` | Lo necesario para volver a armar el visor sin generar el audio otra vez (`--rehacer-visor`) y para el paquete del iPhone |
| `documento.pdf` | Copia del PDF, si la lectura tiene uno: de ahí salen las páginas nítidas al acercarlas, aunque el original se mueva o se borre. Ocupa lo mismo que el PDF. `--rehacer-visor` la usa cuando el original ya no está |
| `<Título> (Audiolector).zip` | Solo si se pide, y no aquí sino en la carpeta de OneDrive elegida: el paquete para el iPhone (ver "En el iPhone") |

Para encontrar los renglones de cada frase, se buscan sus palabras en el texto del
propio PDF, dentro del recuadro de su párrafo; si el párrafo sigue en la otra
columna o en la otra página, también allá. En un PDF escaneado, que no trae texto,
no se encuentran y el visor marca el párrafo entero.

El visor funciona sin internet y lleva las páginas adentro. Si el audio pesa menos
de 8 MB (unos 17 minutos) también va adentro y el visor es un solo archivo; si
pesa más, el visor usa el `.mp3` que tiene al lado, así que hay que moverlos
juntos. `visor.html#t=95` abre en el segundo 95.

**El tamaño de la página.** Debajo de la página están "-", el porcentaje y "+": van
del 50 al 300 %, también con las teclas + y - o con Ctrl y la rueda sobre la página
(un clic en el porcentaje, o la tecla 0, vuelve al 100 %). El tamaño se recuerda para
todas las lecturas y la página sigue la voz igual. En Solo PDF el panel se ensancha
con la página mientras quepa en la ventana. "Ajustar a la columna" agranda sola la
página hasta que la columna que suena llena el ancho y la va siguiendo, igual que en
el iPhone ("Página entera" la devuelve).

**Páginas nítidas al acercar.** Las imágenes que van dentro del visor miden 1000 px
de ancho. Si la página ocupa más en la pantalla, `servidor.py` la dibuja de nuevo
desde el PDF, a esa medida (hasta 3600 px de ancho), y el visor cambia la imagen
por la nítida, solo en las páginas a la vista. Todo pasa en el PC, sin internet.
Usa `documento.pdf` de la carpeta de la lectura y, si no está, el original donde
estaba. Se queda la imagen de siempre, algo borrosa al acercar, si la lectura no
tiene PDF, si el PDF cambió y ya no es la misma página, o si el visor se abre como
archivo y no desde Audiolector. Las lecturas de una versión anterior se
ponen al día solas al abrirlas desde Audiolector (o con `--actualizar-visor`).

**Mirar a otro lado.** Si mueves el texto (rueda,
teclado o barra) para mirar otro apartado, el texto se queda ahí y abajo aparece
"Volver a la frase"; si mueves la página, aparece "Seguir la voz" y la página no
cambia aunque la voz pase a otra. Vuelven a seguir la voz solos si la frase que
suena queda otra vez a la vista. Un clic en una frase, en el índice o en una nota
también los suelta.

**Abierto desde Audiolector.** "Escuchar" ya no abre `visor.html` como archivo:
lo abre por `servidor.py`, un servidor pequeño que solo responde en este PC
(`http://127.0.0.1:47318/<clave>/l/<lectura>/visor.html`). Así el visor puede
guardar en la carpeta de la lectura. Solo atiende pedidos con la clave de este PC
(se crea una vez en `%LOCALAPPDATA%\Audiolector\servidor.json`), con el nombre
127.0.0.1 o localhost, y solo de una lectura dentro de `salidas/`: sus archivos y
las páginas que dibuja de su PDF (ver "Páginas nítidas al acercar"); no
usa internet. Corre aparte y sin ventana, para seguir guardando aunque se cierre
Audiolector, y se apaga solo 15 minutos después del último pedido (el visor le
avisa cada minuto que sigue abierto). Si no arranca, se abre el archivo como antes.

**Notas.** Seleccionando con el ratón un pedazo del texto sale una barrita:
resaltar en amarillo, verde, azul o rojo, subrayar, o "Nota" (resalta y abre un
cuadro para escribir). Clic en lo marcado abre su cuadro: cambiar el color, pasar
a subrayado, escribir o cambiar la nota (Enter la guarda y cierra; Mayús+Enter es otra
línea; también se guarda sola mientras se escribe), escuchar desde ahí o
borrar. En la página del PDF se marcan los renglones de esas frases. El botón
Notas (y la pestaña Notas del panel del Índice) lista todo en orden, con la cita,
la nota, la página, el minuto y la sección; un clic lleva ahí. "Copiar todo en
Markdown" lo deja listo para pegar. Se guarda en la carpeta de la lectura:
`notas.json` y `notas.md` (por secciones, cada cita con su página y su nota). Lo
que no se alcanzó a guardar (por ejemplo, con el servidor apagado) queda en el
navegador, el visor avisa, y se manda solo cuando vuelve. Cada nota guarda la
cita: si la lectura se rehace y el texto se corre, la busca y la vuelve a poner.
Abierto como archivo (doble clic en `visor.html`), el visor no puede guardar y lo
dice en el panel. Prueba: `node pruebas\prueba_notas.mjs CARPETA_DE_FOTOS
salidas\LECTURA` (en una copia, con su propio servidor y su propia clave).

**Por dónde iba.** El visor guarda el minuto en que vas (cada 5 segundos mientras
suena, al pausar, al saltar y al cerrar), en `avance.json` de la carpeta y en el
navegador. Al volver a abrir la lectura sigue desde ahí, con un aviso arriba y el
botón "Empezar desde el principio". Mis lecturas lo muestra ("vas en 23:10" o
"terminada", y cuántas notas) y se pone al día al volver a la ventana. Una lectura
terminada se olvida, y si se vuelve a generar con otro audio empieza de cero. No
se cruza con el iPhone. `#t=95` en la dirección manda sobre lo guardado.

**Índice.** El botón Índice (o la tecla I) abre a la izquierda la lista de títulos,
con sangría según el nivel ("6.3.1." va dentro de "6.3.") y las páginas que abarca
cada sección: va hasta el siguiente título de su nivel o de uno más alto. Un título
sin número entre títulos numerados ("Tabla 6.1", "Cuadro 2") queda dentro de la
sección donde aparece. La sección que suena va marcada, y debajo de la página se
dice en cuál estás y qué páginas tiene. Abajo del índice, la tira de páginas: todas
en miniatura, la actual con borde y las de la sección encendidas (al pasar el ratón
por un título se encienden las suyas). Clic en un título o en una página para ir
ahí. En pantalla ancha el índice es una columna y abre solo; en una angosta va
encima y se cierra con Esc o con un clic afuera. Los títulos son los que detectó
MinerU: si no marcó los capítulos (pasa en algunos libros), el índice queda corto y
se navega con la tira. Prueba: `node pruebas\prueba_visor.mjs CARPETA_DE_FOTOS
salidas\*\visor.html` (Chrome sin ventana, también en vista de celular).

## En el iPhone

El computador sigue haciendo todo (conversión y voz); el iPhone solo reproduce.
Hay dos piezas:

1. **El paquete de lectura.** En Mis lecturas, el botón del celular de cada fila
   (junto a "Escuchar"; dice "Llevar al iPhone" si se deja el ratón encima), o
   "Guardar para el iPhone" en la pantalla de una lectura recién hecha. La primera
   vez pide una carpeta de OneDrive (se puede crear ahí mismo) y la recuerda; se
   cambia en Ajustes › En el iPhone. Deja un solo archivo,
   `<Título> (Audiolector).zip`: el MP3, una imagen de cada página que suena
   (1600 px de ancho, para que se lea al acercar la columna), una miniatura y
   `paquete.json` con el texto en frases, sus tiempos y sus renglones en la página.
   Va sin comprimir (el MP3 y las imágenes ya lo están). El MP3 va a tasa
   constante (64 kbps): con la variable, Safari no sabe en qué segundo va y el
   resaltado se atrasa. Desde el 2026-10-15 el motor ya lo escribe así; los de
   antes se convierten al armar el paquete. Las páginas salen del PDF;
   si el PDF ya no está donde estaba, de las que lleva dentro `visor.html`. Una
   lectura de 58 minutos da un paquete de 33 MB en unos 4 segundos. Se arma fuera
   de OneDrive y se pone en la carpeta al final, para que OneDrive no suba un
   archivo a medias. Desde consola:
   `audiolector.py salidas\<lectura> --paquete CARPETA`.
2. **La app del iPhone**, en `celular/`: una página web instalable (PWA) sin ningún
   dato adentro. Se abre una vez con internet desde Safari, se agrega a la pantalla
   de inicio y desde ahí funciona sin conexión. "Agregar lectura" abre Archivos;
   se elige el paquete en OneDrive y la app lo copia al teléfono (IndexedDB). Ya no
   necesita OneDrive ni internet para oírlo.

En el reproductor: arriba la página, acercada hasta que la columna que suena llena
el ancho ("Página entera" la muestra completa), con la frase en amarillo renglón
por renglón; abajo el texto con la misma frase marcada y lo que se saltó tachado;
al fondo, la barra de tiempo, velocidad, 15 s atrás y adelante, reproducir y
mostrar u ocultar la página. La barrita entre página y texto se arrastra para
repartir el alto. Tocar una frase del texto, o un renglón de la página, salta ahí.
Si se mueve la página o el texto con el dedo, se quedan donde los dejaste y
aparece "Seguir la voz" o "Volver a la frase" para regresar a lo que suena; vuelven
a seguir la voz solos si la frase queda otra vez a la vista (desde el 2026-10-25;
antes regresaban solos a los 9 s). Recuerda por dónde iba cada
lectura, la velocidad y el tamaño de letra. Con la pantalla bloqueada se maneja
desde la pantalla de bloqueo o los audífonos (pausa, 15 s, barra), con el título
de la lectura. Acostado, la página va a la izquierda y el texto a la derecha.
Sigue el tema claro u oscuro del teléfono.

**Índice (desde el 2026-10-17).** El botón de tres rayas de arriba abre, desde
abajo, la lista de títulos con sangría y las páginas de cada sección, con la que
suena marcada, y debajo la tira de páginas en miniatura (la actual con borde, las
de la sección encendidas). Tocar un título o una página lleva ahí y sigue
sonando. El índice lo arma el computador al guardar el paquete (`indice` en
`paquete.json`, con los capítulos que MinerU dejó como encabezado) y trae
miniaturas de 120 px (`miniaturas/`). A un paquete de antes la app le arma el
índice con sus títulos y usa las páginas enteras como miniaturas.

**Notas (desde el 2026-10-25).** Las mismas del visor del PC, en los dos
sentidos. En el iPhone: mantener el dedo sobre el texto y ajustar las
agarraderas; encima de los controles sale una barrita con los cuatro colores,
"Subrayar" y "Nota". Tocar algo marcado abre su hoja (color, subrayado, el texto
de la nota, "Escuchar desde aquí", "Borrar", "Listo"); tocar una frase sin marca
sigue saltando ahí. El botón del lápiz (con la cuenta) abre la lista en orden, con
la cita, la nota, página, minuto y sección; tocar una lleva ahí. "Copiar en
Markdown" y "Enviar notas al PC". En la página se marcan los renglones, y la
tarjeta de Mis lecturas dice cuántas notas tiene. Se guardan en el teléfono
(almacén `notas` de IndexedDB, base versión 2), con el mismo formato que
`notas.json` del PC (frase y letra de inicio y fin, la cita, color, estilo, nota,
fechas; lo borrado queda con `borrada` para que el borrado también viaje).

- **Del iPhone al PC:** "Enviar notas al PC" abre el menú de compartir; ahí,
  "Guardar en Archivos" y la carpeta de OneDrive de los paquetes. Queda
  `<Título> (notas del iPhone).json`. Al abrir Mis lecturas (o volver a la
  ventana), Audiolector busca esos archivos en la carpeta del iPhone, reconoce la
  lectura por el id de adentro (no por el nombre) y las junta en su `notas.json`.
  Juntar otra vez lo mismo no cambia nada, así que los archivos se pueden dejar
  ahí. `notas.md` lo rehace el visor la próxima vez que se abra (`rehacer_md`).
- **Del PC al iPhone:** el paquete lleva las notas (`notas` en `paquete.json`), y
  junto a cada paquete que ya está en la carpeta Audiolector deja
  `<Título> (notas del PC).json`, que se pone al día solo. En el iPhone se elige
  con "Agregar lectura" y se juntan, sin volver a copiar el audio.
- **La regla para juntar** es la misma en los tres lados (`unirNotas` del visor y
  de `celular/app.js`, `servidor.unir_notas`): por id, y si una nota está en los
  dos, gana la editada después. Nada se pierde: volver a agregar una lectura
  conserva las notas del teléfono, y el servidor junta lo que manda el visor con
  lo del disco (si llegaron notas del iPhone con el visor abierto, se las devuelve
  y el visor las carga).
- Pruebas: `pruebas\prueba_notas_celular.py` (la regla, juntar sin escribir de
  más, el servidor, el intercambio por la carpeta) y el paso 5b de
  `prueba_celular.mjs`.

Esta parte de la app la escribió DeepSeek (modelo gratuito de OpenCode Zen) con un
encargo detallado, en una copia aislada que solo tenía el código (nunca las
lecturas); Claude la revisó, la corrigió y la probó.

Volver a guardar la misma lectura reemplaza la que hay en el iPhone y conserva por
dónde iba y las notas. Quitarla del iPhone (papelera de la lista) no toca el paquete de
OneDrive.

**Privacidad.** La app no puede conectarse a ningún otro sitio: lo impide su propia
regla de seguridad (Content-Security-Policy). El sitio donde se publique solo
entrega el código de la app; las lecturas viajan por el OneDrive de Samuel, como
el resto de esta carpeta, y se guardan solo en el teléfono.

**Instalarla.** Está publicada en **https://audiolector-samuel.netlify.app**
(cuenta de Netlify de Samuel, gratis). En el iPhone: abrirla en Safari, Compartir ›
"Agregar a pantalla de inicio", y agregar las lecturas desde ese icono. Lo que se
agregue en Safari sin instalarla no pasa a la app: cada una guarda lo suyo. La
misma dirección sale en Ajustes › En el iPhone de la ventana (`DIRECCION_CELULAR`
en `ventana.py`). No cambiarle el nombre al sitio después de instalarla: el iPhone
la tomaría como otra app y se perderían las lecturas guardadas.

**Actualizarla (sin perder lecturas).** Subir `VERSION` en `celular/sw.js`, y en
Netlify (proyecto `audiolector-samuel` › Deploys) arrastrar otra vez la carpeta
`celular`. **Importante en iOS: nunca borres el icono de la pantalla de inicio para
actualizar** (borrar el icono borra IndexedDB en iOS). Solo abre tu icono actual con
internet —o toca **ⓘ (Acerca de) › Buscar actualización**— y la app se actualiza
conservando todos tus libros, progreso, etiquetas y notas. Si algún día quieres
reinstalar el icono o cambiar de celular, usa primero **ⓘ › Guardar respaldo** y
luego **Restaurar** en la app nueva. Netlify añade a la página un distintivo suyo;
la regla de seguridad de la app lo bloquea y no se ve. Las cuentas nuevas de Netlify
crean los proyectos privados: la visibilidad se cambia en Project configuration ›
General › Visitor access › Project visibility.

**Novedades móvil y transferencia v1.0.0 (`sw.js` `1.0.0-3`):**
- **Diseño Liquid Glass Editorial:** controles flotantes, cápsulas y hojas
  translúcidas sobre el papel cálido de lectura (con respeto a *Reducir transparencia*
  y *Reducir movimiento*), selector manual de apariencia (Auto/Claro/Oscuro),
  temporizador de apagado (minutos o fin de sección con desvanecimiento suave),
  *Screen Wake Lock*, zoom con dos dedos y doble toque en la página, cierre de hojas
  deslizando hacia abajo, tarjeta *Seguir escuchando* y buscador de biblioteca.
- **Soporte completo de Android:** instalación en 1 toque (`beforeinstallprompt`),
  `share_target` para compartir `.zip`/`.json` directo desde Drive, `file_handlers`,
  `shortcuts`, vibración háptica sutil y notas `(notas del celular).json` reconocidas
  automáticamente por el PC junto con `(notas del iPhone).json`.
- **Velocidad y tamaño:** páginas de paquetes nuevos en **WebP 1400 px** (−58 % frente
  a JPEG 1600 px, retrocompatible con paquetes JPEG viejos), audio de nuevas lecturas
  en **48 kbps CBR** (−25 % manteniendo 98 % de fidelidad hasta 11 kHz) e importación
  streaming por lotes paralelos en `zip.js`/`app.js` (baja memoria RAM).
- **Transferencia dual (Wi-Fi local QR + Nube):** el botón del celular en la app de
  escritorio ofrece **Wi-Fi local** (`ui_web/wifi.py`: código QR SVG sin dependencias
  y servidor HTTP efímero de 1 MB por bloque para bajar directo a *Descargas* del
  celular y abrir desde *Audiolector › + Agregar lectura › Recientes/Descargas*) o
  **Google Drive / OneDrive**.
- **Actualizaciones seguras y respaldo:** botón **Buscar actualización** en *Acerca de*,
  protección contra recargas durante importación/edición, y **Guardar / Restaurar
  respaldo** (`.json` liviano de avance, etiquetas y notas).

**Archivos de `celular/`:** `index.html` (las dos pantallas), `app.js` (lo
guardado, el reproductor, el resaltado y la pantalla de bloqueo), `zip.js` (lee el
paquete), `sw.js` (la guarda para usarla sin conexión), `estilo.css` (los colores
de la ventana: papel cálido y acento terracota), `fonts/` (Newsreader para los
títulos, la misma de la ventana, con su `OFL.txt`), `manifest.webmanifest` e
`iconos/` (los hace `ventana.py --iconos-celular`, con el color `COLOR_ICONO`).
Cada etiqueta lleva el punto de color de su estantería, calculado con la misma
`colorEstante` de la ventana (copiada en `celular/app.js`): si se cambia la paleta
en un lado, cambiarla en el otro. **Al cambiar cualquiera, subir `VERSION` en
`sw.js`**: si no, el iPhone sigue con la copia vieja.

Si el audio guardado no se deja reproducir directamente, la app lo pide a su
propio `sw.js`, que lo entrega por pedazos desde lo guardado (plan B, probado
forzándolo con `?audio=servicio`). Y si dice que suena pero el tiempo no avanza
(falla conocida de iOS 26 al volver a abrir una app de la pantalla de inicio, bug
295518 de WebKit), vuelve a poner la fuente una vez antes de avisar.

## Dónde vive el motor

Fuera de OneDrive, como el de MinerU:

- Entorno de Python 3.12: `C:\Herramientas\audiolector\.venv` (931 MB).
- Modelo y voces: `C:\Herramientas\audiolector\modelos` (313 MB).

El torch instalado es el de procesador, sin tarjeta gráfica. Así sintetiza unas
cinco veces más rápido que el tiempo real (3 minutos de audio en 35 segundos), de
modo que por ahora no hace falta la GPU ni compite por ella con las otras apps.

Para reinstalar:

```
uv venv --python 3.12 C:\Herramientas\audiolector\.venv
uv pip install --python C:\Herramientas\audiolector\.venv\Scripts\python.exe "kokoro>=0.9.4" soundfile pymupdf
uv pip install --python C:\Herramientas\audiolector\.venv\Scripts\python.exe https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
uv pip install --python C:\Herramientas\audiolector\.venv\Scripts\python.exe "pillow==12.3.0" "tkinterdnd2==0.6.3"
```

Pillow dibuja las piezas suavizadas de la ventana y `tkinterdnd2` permite soltar
documentos encima. `servidor.py` usa Pillow y PyMuPDF para las páginas nítidas, y
los carga solo al pedir la primera. El 2026-10-14 se instalaron con `--offline`, desde la caché de
uv, porque ya estaban ahí por MinerU.

El modelo se descarga solo de Hugging Face (`hexgrad/Kokoro-82M`) la primera vez.
Después el programa trabaja sin salir a internet.

## Pruebas

```
C:\Herramientas\audiolector\.venv\Scripts\python.exe pruebas\prueba_texto.py
```

Revisan las reglas de texto (citas, portada, referencias, fórmulas) sin cargar el
modelo. `pruebas\prueba_notas_celular.py` revisa las notas entre el PC y el
iPhone, con lecturas de mentira en una carpeta temporal. En `pruebas/` están también las dos lecturas de muestra del 2026-10-12.

Las páginas nítidas del visor se prueban con
`node pruebas\prueba_nitidez.mjs CARPETA_DE_FOTOS salidas\LECTURA`.

`pruebas/prueba_ventana.py` abre la ventana de verdad. Hay que correrla en el
escritorio oculto de PsicoScribe (`PsicoScribe/scripts/prueba_interfaz/escritorio_oculto.py`)
para que no aparezca en la pantalla; las instrucciones están al comienzo del
archivo. Tiene tres modos:

- `fotos CARPETA [claro|oscuro]`: una foto de cada estado, para compararla con el lienzo.
- `leer DOCUMENTO [--convertir]`: elige el documento, pide la prueba de 3 minutos,
  pulsa el botón y espera el resultado, con el motor en su propio proceso.
- `cancelar DOCUMENTO [SEGUNDOS]`: empieza a convertir, cancela y revisa que la
  tarjeta gráfica quede libre.

`fotos` revisa también el botón del iPhone: arma el paquete de una muestra en una
carpeta "de OneDrive" temporal, el cuadro de listo, el aviso cuando la lectura no
sirve y el globito de ayuda.

La app del iPhone se prueba con Node (22 o más nuevo) y Chrome sin ventana: no
aparece nada en la pantalla y no suena.

```
node pruebas\prueba_celular.mjs CARPETA_DE_FOTOS
```

Arma los paquetes de las dos muestras, sirve `celular/` en localhost y, con la vista
de un iPhone, agrega las lecturas, reproduce, revisa que el resaltado caiga en la
frase que suena (en el texto y en la página, también en la página 2 y acercado a la
columna), salta tocando una frase, las notas (la del PC que trae el paquete,
resaltar seleccionando, escribir, la lista, enviarlas al PC, borrar y juntar un
"(notas del PC).json"), la página entera, que recuerde por dónde iba, un
paquete vuelto a comprimir, todo **con el servidor apagado** (sin conexión), el audio
servido por `sw.js`, tema oscuro, teléfono acostado, quitar una lectura, y que
ningún pedido salga de localhost. Con `AUDIOLECTOR_PAQUETE_EXTRA=ruta.zip` prueba
además un paquete de verdad (una lectura larga) saltando a la mitad.

## Límites conocidos

- Solo hay tres voces en español y vienen del mismo modelo que las de inglés, que
  está mejor entrenado en inglés.
- Las palabras en inglés dentro de un texto en español se leen con fonética
  española.
- El resaltado es por frase, no por palabra.
- Las tablas y figuras se saltan enteras, sin leer su título.
- Una nota al pie que MinerU confunda con texto normal se lee.
- Todo lo que venga después de "Referencias" se corta, también los anexos (salvo
  que empiece otro capítulo).
- Un pie de página de verdad que salga una sola vez y sea una frase larga se
  lee (por ejemplo, una certificación al final de un estatuto).
- Un encabezado que salga una sola vez y no sea editorial se lee como título.
  Si en un libro el encabezado de cada capítulo es su propio nombre (se repite en
  sus páginas), el capítulo no se rescata.
- Las lecturas hechas antes del 2026-10-16 muestran los capítulos rescatados en
  el índice del visor, pero la voz no los dice; para eso hay que generarlas de nuevo.
- La app del iPhone está probada en Chrome con la vista de un iPhone, no en un
  iPhone. Falta comprobar allá lo que solo pasa en iOS (ver la lista en la entrada
  2026-10-15 (3) de `MEMORIA_PROYECTO.md`), sobre todo que siga sonando con la
  pantalla bloqueada.
