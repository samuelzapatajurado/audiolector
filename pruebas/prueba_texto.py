# -*- coding: utf-8 -*-
"""Pruebas de las reglas de texto de audiolector.py.

No sintetiza nada ni carga el modelo: revisa que se salte lo que hay que
saltar y que se quiten las citas sin llevarse lo que no lo es.

Uso, con cualquier Python 3:

    python prueba_texto.py
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import audiolector as A  # noqa: E402


def dicho(frase, idioma="es"):
    """La frase como se le pasa a la voz."""
    return A.texto_de_voz(frase, A.tramos_de_cita(frase)[0], idioma)


def texto(tipo, t, pagina=0, nivel=None):
    b = {"type": tipo, "text": t, "page_idx": pagina, "bbox": [50, 50, 900, 100]}
    if nivel:
        b["text_level"] = nivel
    return b


def prueba_citas_entre_parentesis():
    assert dicho("La terapia funciona (Pérez y Gómez, 2020, p. 15).") == "La terapia funciona."
    assert dicho("Hay evidencia (Smith et al., 2021; Jones & Lee, 2019) de sobra.", "en") == "Hay evidencia de sobra."
    assert dicho("Lo define la OMS (World Health Organization, 2019).", "en") == "Lo define la OMS."
    assert dicho("Aún no se publica (UNESCO, s.f.).") == "Aún no se publica."


def prueba_cita_narrativa():
    assert dicho("Según Beck (1979), el esquema es estable.") == "Según Beck, el esquema es estable."
    assert dicho("Velasco et al. (2021) highlight the risks.", "en") == "Velasco et al. highlight the risks."


def prueba_citas_con_numero():
    assert dicho("Es frecuente [7] y grave [3-5, 9].") == "Es frecuente y grave."


def prueba_parentesis_que_no_son_cita():
    assert dicho("La muestra (n = 45) fue pequeña.") == "La muestra (n igual a 45) fue pequeña."
    assert dicho("Los resultados (véase la Tabla 2) lo confirman.") == "Los resultados (véase la Tabla 2) lo confirman."
    assert dicho("El criterio (DSM-5-TR) lo incluye.") == "El criterio (DSM-5-TR) lo incluye."


def prueba_parentesis_mixto():
    # Solo se va la cita; lo demas se lee.
    assert dicho("El trastorno (GbD; APA, 2022) es común.") == "El trastorno (GbD) es común."
    assert dicho("Participaron pocos (Ruiz, 2020; n = 12).") == "Participaron pocos (n igual a 12)."


def prueba_parentesis_dudoso():
    tramos, dudas = A.tramos_de_cita("La búsqueda (del 1 de enero de 2000 al 31 de octubre de 2025) fue amplia.")
    assert not tramos and len(dudas) == 1
    tramos, dudas = A.tramos_de_cita("Se recogió todo (January 2000) and analyzed.")
    assert not tramos and len(dudas) == 1


def prueba_limpieza():
    c = Counter()
    assert A.texto_limpio("La conducta<sup>1</sup> cambia.", c) == "La conducta cambia."
    assert A.texto_limpio("La variedad85. Así mismo", c) == "La variedad. Así mismo"
    assert A.texto_limpio("La vitamina B12 y el CO2.", c) == "La vitamina B12 y el CO2."
    assert A.texto_limpio("Ver https://doi.org/10.1016/x.2026 para más.", c) == "Ver para más."
    assert A.texto_limpio("Minuto de Dios – UNIMINUTO, páginas 71–84.", c) == "Minuto de Dios, UNIMINUTO, páginas 71-84."
    assert A.texto_limpio("A B S T R A C T", c) == "ABSTRACT"
    assert A.texto_limpio("Est´evez y Núnez ˜ et al.", c) == "Estevez y Núnez et al."
    assert A.texto_limpio("speci\x00ically re\x00lects Grif\x00ith", c) == "specifically reflects Griffith"
    assert c["llamadas de nota"] == 1 and c["llamadas de nota pegadas a la palabra"] == 1


def prueba_formulas():
    c = Counter()
    t = A.texto_limpio(r"Fue significativo $t _ { ( 7 3 ) } = 3 3 . 4 5 ; p < . 0 0 1 ; \eta ^ { 2 } = . 9 3$.", c)
    assert t == "Fue significativo t (73) = 33.45; p < .001; η² = .93.", t
    assert A.texto_de_voz(t, [], "es") == ("Fue significativo t (73) igual a 33.45; p menor que .001; "
                                           "eta al cuadrado igual a .93.")
    assert A.texto_limpio(r"Raro $\frac { a } { b }$ aquí.", c) == "Raro fórmula aquí."
    assert c["fórmulas leídas"] == 1 and c["fórmulas que no se pudieron leer"] == 1


def prueba_mayusculas():
    assert dicho("ARTÍCULO SEXTO. ALTOS ESTÁNDARES DE INTEGRIDAD.") == "Artículo sexto. Altos estándares de integridad."
    assert dicho("Se usó VR y AR en PTSD, ADHD y TOC.") == "Se usó VR y AR en PTSD, ADHD y TOC."


def prueba_frases():
    def partes(t):
        return [t[a:b] for a, b in A.frases_de(t)]

    assert partes("Una frase. Otra frase.") == ["Una frase.", "Otra frase."]
    assert partes("Velasco et al. (2021) lo dicen. Fin.") == ["Velasco et al. (2021) lo dicen.", "Fin."]
    assert partes("Véase la Fig. 2 y el art. 5. Sigue.") == ["Véase la Fig. 2 y el art. 5.", "Sigue."]
    assert partes('Dijo "basta." Y se fue.') == ['Dijo "basta."', "Y se fue."]
    largos = A.trozos("palabra, " * 80)
    assert len(largos) > 1 and all(len(x) <= 300 for x in largos)


def prueba_documento():
    bloques = [
        texto("text", "Un estudio de prueba", nivel=1),
        texto("text", "Ana Ruiz<sup>a</sup>, Luis Gil<sup>b</sup>"),
        texto("text", "Keywords: prueba, voz"),
        texto("text", "A B S T R A C T", nivel=2),
        texto("text", "Este es el resumen del estudio."),
        texto("text", "1. Introducción", nivel=2),
        texto("text", "El párrafo empieza en una página y sigue en la otra, con más prevalencia en"),
        texto("page_footnote", "* Autor de correspondencia."),
        texto("header", "Revista de Prueba 12 (2026) 1-9"),
        texto("page_number", "1"),
        texto("text", "hombres (Bailey et al., 2024).", pagina=1),
        {"type": "table", "table_caption": ["Tabla 1. Medias por grupo."], "page_idx": 1},
        texto("text", "Agradecimientos", pagina=1, nivel=2),
        texto("text", "A quienes participaron.", pagina=1),
        texto("text", "Conclusiones", pagina=1, nivel=2),
        texto("text", "Funciona.", pagina=1),
        texto("text", "Referencias", pagina=1, nivel=2),
        texto("text", "Bailey, A. (2024). Un título. Revista, 3, 1-9.", pagina=1),
    ]
    piezas = A.leer_documento(bloques, Counter())
    A.poner_frases(piezas, bloques, "es")
    leido = [f["voz"] for p in piezas if p["tipo"] != "omitido" for f in p["frases"]]
    assert leido == [
        "Un estudio de prueba", "Abstract", "Este es el resumen del estudio.", "Introducción",
        "El párrafo empieza en una página y sigue en la otra, con más prevalencia en hombres.",
        "Conclusiones", "Funciona.",
    ], leido
    clases = Counter(p["clase"] for p in piezas if p["tipo"] == "omitido")
    assert clases == {A.PORTADA: 2, "nota al pie": 1, "encabezado de página": 1, "número de página": 1,
                      "tabla": 1, A.ADMINISTRATIVO: 2, A.REFERENCIAS: 2}, clases
    # La frase que cruza de pagina sabe en cual de las dos esta cada pedazo.
    unido = next(p for p in piezas if p["tipo"] == "parrafo" and len(p["fuentes"]) == 2)
    assert unido["frases"][0]["pagina"] == 1


def prueba_sin_resumen_no_se_salta_nada():
    bloques = [texto("text", "RESOLUCIÓN 1784", nivel=1), texto("text", "13 de marzo de 2026"),
               texto("text", "CONSIDERANDO", nivel=2), texto("text", "Que hay que probar.")]
    piezas = A.leer_documento(bloques, Counter())
    assert [p["tipo"] for p in piezas] == ["titulo", "parrafo", "titulo", "parrafo"]


def prueba_renglones():
    # Dos renglones de un parrafo, con una palabra partida por guion al final del primero.
    def palabra(x0, x1, y, texto, renglon):
        return ((x0, y, x1, y + 10), A._normal(texto), (0, renglon))

    palabras = [palabra(100, 130, 100, "The", 0), palabra(135, 160, 100, "use", 0), palabra(165, 180, 100, "of", 0),
                palabra(185, 230, 100, "tech-", 0), palabra(100, 150, 115, "nology", 1),
                palabra(155, 175, 115, "(Ko", 1), palabra(180, 190, 115, "et", 1), palabra(195, 210, 115, "al.,", 1),
                palabra(215, 250, 115, "2020).", 1), palabra(255, 300, 115, "Gambling", 1),
                palabra(305, 350, 115, "involves", 1),
                palabra(600, 650, 115, "afuera", 1)]           # otra columna: no es del parrafo
    zona = A._zona(palabras, (90, 90, 360, 130))
    primera = A._ubicar(zona, A._normal("The use of technology (Ko et al., 2020)."))["lineas"]
    assert len(primera) == 2, primera
    assert primera[0][0] < 100 and primera[0][2] > 230 and primera[1][2] > 250 and primera[1][2] < 255, primera
    segunda = A._ubicar(zona, A._normal("Gambling involves"))["lineas"]
    assert len(segunda) == 1 and segunda[0][0] > 250 and segunda[0][2] < 360, segunda
    assert A._ubicar(zona, A._normal("Nada de esto está en la página")) is None
    assert A._normal("ﬁnal — “Pérez”") == "finalperez"


def prueba_parrafo_en_dos_columnas():
    # MinerU deja todo el texto en el bloque de la izquierda y vacio el de la derecha,
    # donde sigue el parrafo. La frase que esta en la derecha debe marcarse alla.
    def palabra(x0, x1, y, texto, renglon):
        return ((x0, y, x1, y + 10), A._normal(texto), (0, renglon))

    pagina = [palabra(60, 120, 800, "Primera", 0), palabra(125, 200, 800, "frase.", 0),
              palabra(60, 110, 815, "Segunda", 1), palabra(115, 160, 815, "empieza", 1),
              palabra(520, 560, 100, "aquí", 9), palabra(565, 575, 100, "y", 9), palabra(580, 620, 100, "sigue.", 9),
              palabra(520, 570, 115, "Tercera", 10), palabra(575, 640, 115, "frase.", 10)]
    zona = A._juntar([A._zona(pagina, (55, 795, 490, 830), pagina=1, region=0),
                      A._zona(pagina, (510, 95, 940, 130), pagina=1, region=1)])
    assert A._ubicar(zona, A._normal("Primera frase."))["region"] == 0
    segunda = A._ubicar(zona, A._normal("Segunda empieza aquí y sigue."))
    assert segunda["region"] == 0 and len(segunda["lineas"]) == 2      # un renglon en cada columna
    assert segunda["lineas"][0][0] < 100 and segunda["lineas"][1][0] > 500, segunda
    tercera = A._ubicar(zona, A._normal("Tercera frase."))
    assert tercera["region"] == 1 and tercera["lineas"][0][0] > 500, tercera

    # Y de punta a punta: el bloque vacio queda anotado como continuacion del parrafo.
    bloques = [texto("text", "Primera frase. Segunda empieza aquí y sigue. Tercera frase."),
               {"type": "text", "text": "", "page_idx": 0, "bbox": [510, 95, 940, 130]}]
    bloques[0]["bbox"] = [55, 795, 490, 830]
    piezas = A.leer_documento(bloques, Counter())
    A.poner_frases(piezas, bloques, "es")
    assert piezas[0].get("continuaciones") == [1]
    assert piezas[0]["zonas"] == [(1, [55, 795, 490, 830]), (1, [510, 95, 940, 130])]


def prueba_etiquetas_se_conservan():
    """Al rehacer una lectura, el motor no le quita las etiquetas."""
    import json
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        assert A.etiquetas_previas(t) == []                        # no hay lectura.json
        (t / "lectura.json").write_text(json.dumps({"titulo": "x", "etiquetas": ["Beca", " ", 3, "Tesis"]}),
                                        encoding="utf-8")
        assert A.etiquetas_previas(t) == ["Beca", "Tesis"], A.etiquetas_previas(t)
        (t / "lectura.json").write_text("{roto", encoding="utf-8")
        assert A.etiquetas_previas(t) == []


def prueba_mp3_constante():
    """El paquete del iPhone lleva el MP3 a tasa constante: con la variable,
    Safari no sabe en que segundo va y el resaltado se atrasa."""
    import tempfile
    import numpy as np
    import soundfile as sf
    with tempfile.TemporaryDirectory() as t:
        voz = np.sin(np.linspace(0, 3000, 24000 * 4)).astype("float32") * np.linspace(0, 1, 24000 * 4).astype("float32")
        variable, constante = Path(t) / "v.mp3", Path(t) / "c.mp3"
        sf.write(str(variable), voz, 24000, format="MP3")
        sf.write(str(constante), voz, 24000, format="MP3", bitrate_mode="CONSTANT", compression_level=A.MP3_NIVEL)
        assert not A.mp3_constante(variable) and A.mp3_constante(constante)
        ruta, temporal = A._audio_constante(variable)
        assert temporal and A.mp3_constante(ruta)
        assert abs(sf.info(str(ruta)).duration - 4) < 0.1
        ruta.unlink()
        assert A._audio_constante(constante) == (constante, False)


def leido_de(bloques):
    piezas = A.leer_documento(bloques, Counter())
    A.poner_frases(piezas, bloques, "es")
    return [f["voz"] for p in piezas if p["tipo"] != "omitido" for f in p["frases"]]


def prueba_referencias_con_numeracion():
    """Como en el capitulo "PENSAMIENTO" (2026-10-16): "6.6. Bibliografía
    recomendada" y "6.8. Referencias de páginas web" cortan; "Referencias
    legales y normativas" no; un capitulo nuevo vuelve a leer."""
    for corte in ("6.6. BIBLIOGRAFÍA RECOMENDADA", "6.7. REFERENCIAS BIBLIOGRÁFICAS",
                  "6.8. REFERENCIAS DE PÁGINAS WEB", "Webgrafía", "2.3.1) Lecturas recomendadas"):
        assert A._RE_FIN.fullmatch(A._clave(corte)), corte
    for sigue in ("Referencias legales y normativas", "Referencias culturales en la adolescencia",
                  "6.4. Bibliografía y método"):
        assert not A._RE_FIN.fullmatch(A._clave(sigue)), sigue
    bloques = [
        texto("text", "6.5. RESUMEN Y CONCLUSIÓN", nivel=2),
        texto("text", "El razonamiento tiene dos formas."),
        texto("text", "6.6. BIBLIOGRAFÍA RECOMENDADA", nivel=2),
        texto("text", "Carretero, M. (1995). Razonamiento. Madrid: Alianza."),
        texto("text", "6.8. REFERENCIAS DE PÁGINAS WEB", nivel=2),
        texto("text", "Modelos mentales", nivel=2),
        texto("text", "Página sobre la teoría de los modelos mentales."),
        texto("text", "2019. Un año de estudios", nivel=2),            # un año no es un capitulo nuevo
        texto("text", "Más referencias."),
        texto("text", "7. MEMORIA", nivel=2),
        texto("text", "La memoria guarda lo aprendido."),
    ]
    assert leido_de(bloques) == ["Resumen y conclusión", "El razonamiento tiene dos formas.", "Memoria",
                                 "La memoria guarda lo aprendido."], leido_de(bloques)


def prueba_referencias_sin_numero_en_un_libro():
    """Como en el Palgrave Handbook (2026-11-02): cada capitulo termina en
    "References" sin numero y el siguiente empieza en "2. Defining..." sin
    decir "Chapter". La lectura se quedaba en el capitulo 1."""
    bloques = [
        texto("text", "1. The Evolution of Psychotherapies", nivel=1),
        texto("text", "Introduction", nivel=2),
        texto("text", "Therapy has changed."),
        texto("text", "References", nivel=2),
        texto("text", "Hayes, S. C. (2004). Acceptance and commitment therapy."),
        texto("text", "1. Smith, J. A study of therapy", nivel=2),     # no es un capitulo mayor
        texto("text", "Más referencias."),
        texto("text", "2. Defining Mindfulness", nivel=1),
        texto("text", "Mindfulness is attention."),
    ]
    assert leido_de(bloques) == ["The Evolution of Psychotherapies", "Introduction", "Therapy has changed.",
                                 "Defining Mindfulness", "Mindfulness is attention."], leido_de(bloques)


def prueba_pie_que_no_se_repite():
    """Un "pie de página" que sale una sola vez y es una frase se lee; el que se
    repite en cada pagina y las lineas editoriales, no."""
    libro = "PROCESOS PSICOLÓGICOS BÁSICOS Aplicaciones para Ciencias Sociales y de la Salud"
    bloques = [
        texto("text", "O en el contenido anteriormente enunciado:"),
        texto("footer", "Si Pedro come hamburguesa, entonces bebe cerveza. Por tanto, Pedro bebe cerveza."),
        texto("footer", libro), texto("footer", libro, pagina=1), texto("footer", libro, pagina=2),
        texto("footer", "© 2026 The Authors. Published by Elsevier Ltd. This is an open access article.", pagina=2),
        texto("footer", "Ver más", pagina=2),                           # muy corto para ser texto
    ]
    assert A.pies_que_se_leen(bloques) == {1}
    assert leido_de(bloques) == ["O en el contenido anteriormente enunciado",
                                 "Si Pedro come hamburguesa, entonces bebe cerveza.", "Por tanto, Pedro bebe cerveza."], \
        leido_de(bloques)


def prueba_capitulo_en_encabezado():
    """Como en Han 2022: el nombre del capitulo sale una vez como encabezado,
    despues de los parrafos de su pagina. Se lee como titulo y antes de ellos;
    el encabezado que se repite, el de la primera pagina, el colofon y la leyenda
    de una tabla no."""
    bloques = [
        texto("header", "Revista de Psicología", pagina=0),
        texto("text", "Un texto de la página uno."),
        texto("header", "Pensamiento Herder · Fundada por Manuel Cruz", pagina=1),
        texto("text", "La primera frase del capítulo.", pagina=2),
        texto("header", "algofobia", pagina=2),
        texto("header", "TAB LE 1 Cha racteristics of i ncluded stud ies", pagina=3),
        texto("text", "Sigue el capítulo.", pagina=3),
        texto("header", "La sociedad paliativa", pagina=3), texto("header", "La sociedad paliativa", pagina=4),
    ]
    piezas = [p for p in A.leer_documento(bloques, Counter()) if p["tipo"] != "omitido"]
    assert [(p["tipo"], p["texto"]) for p in piezas] == [
        ("parrafo", "Un texto de la página uno."), ("titulo", "Algofobia"),
        ("parrafo", "La primera frase del capítulo."), ("parrafo", "Sigue el capítulo.")], piezas


def prueba_indice_impreso():
    """El indice del libro no se lee: ni su titulo, ni las lineas con puntos, ni
    los apartados sueltos que siguen; se vuelve a leer en el primer parrafo."""
    bloques = [
        texto("text", "índice", nivel=1),
        texto("text", "ALGOFOBIA .... 11\nLA OBLIGACIÓN DE SER FELIZ .... 19\nSUPERVIVENCIA .... 29"),
        texto("text", "2. Lenguaje, Comunicación y Cerebro 2.1. ¿Qué es el lenguaje?"),
        texto("text", "3.1. Reconocimiento de Palabras"),
        texto("text", "De entre todas las sensaciones corporales, el dolor es la única que nos acompaña."),
    ]
    piezas = A.leer_documento(bloques, Counter())
    assert [p["clase"] for p in piezas[:4]] == [A.INDICE_LIBRO] * 4, piezas
    assert piezas[4]["tipo"] == "parrafo"
    # Un parrafo numerado que es frase no es del indice, y "Índice de masa corporal" no lo abre.
    assert not A._entrada_de_indice("1. En este capítulo se revisa la memoria de trabajo.")
    assert not A._RE_TITULO_INDICE.fullmatch(A._clave("Índice de masa corporal"))


def prueba_indice():
    """El indice del visor: niveles por la numeracion, una tabla queda dentro de su
    seccion y cada seccion va hasta el siguiente titulo de su nivel o mas alto."""
    paginas = [1, 1, 2, 3, 3, 4, 5, 6, 6, 7]                 # pagina de cada frase
    tabla = [{"ini": k * 1000, "pag": p} for k, p in enumerate(paginas)]
    titulos = [("6.1. INTRODUCCIÓN", 1, 0), ("6.2. Inducción", 1, 2), ("6.2.1. Representatividad", 1, 3),
               ("Tabla 6.1. Linda es cajera", 1, 4), ("6.2.2. Disponibilidad", 1, 6), ("6.3. Deducción", 1, 8)]
    filas = A.indice(titulos, tabla)
    assert [f["nivel"] for f in filas] == [1, 1, 2, 3, 2, 1], filas
    assert [(f["pi"], f["pf"]) for f in filas] == [(1, 1), (2, 6), (3, 4), (3, 4), (5, 6), (6, 7)], filas
    assert filas[1]["hasta"] == 7 and filas[-1]["hasta"] == 9
    # Entre titulos numerados, uno sin numero y en minuscula es un pedazo de figura: fuera.
    filas = A.indice(titulos[:5] + [("come hamburguesa bebe cerveza", 1, 7)] + titulos[5:], tabla)
    assert "come hamburguesa bebe cerveza" not in [f["t"].lower() for f in filas] and len(filas) == 6, filas
    # Sin numeracion (Han 2022), "ontología del dolor" si es titulo.
    assert [f["t"] for f in A.indice([("Algofobia", 1, 0), ("ontología del dolor", 2, 5)], tabla)] == \
        ["Algofobia", "Ontología del dolor"]
    # Sin numeracion manda el nivel de MinerU; un año al empezar no es numeracion.
    filas = A.indice([("2020 en cifras", 1, 0), ("Methods", 1, 1), ("Search strategy", 2, 2)], tabla)
    assert [f["nivel"] for f in filas] == [1, 1, 2] and filas[1]["pf"] == 7, filas


def prueba_renombrar():
    """El nombre nuevo queda en lectura.json (con el original aparte), arriba
    del visor y en visor_datos.json, sin cambiar la fecha del visor; vacio
    vuelve al original, y al rehacer la lectura se conserva."""
    import json
    import os
    import tempfile
    from pathlib import Path
    c = Path(tempfile.mkdtemp(prefix="audiolector_nombre_"))
    (c / "lectura.json").write_text(json.dumps({"titulo": "Check for updates", "etiquetas": ["Beca"]}), encoding="utf-8")
    (c / "visor_datos.json").write_text(json.dumps({"datos": {"titulo": "Check for updates"}}), encoding="utf-8")
    (c / "visor.html").write_text("<title>Audiolector: Check for updates</title><h1>Check for updates<small>x</small>"
                                  "<h2>Check for updates</h2>", encoding="utf-8")
    os.utime(c / "visor.html", (1_000_000_000, 1_000_000_000))
    assert A.renombrar(c, "  Salud mental y migración  ") == "Salud mental y migración"
    lectura = json.loads((c / "lectura.json").read_text(encoding="utf-8"))
    assert lectura == {"titulo": "Salud mental y migración", "etiquetas": ["Beca"],
                       "titulo_original": "Check for updates"}, lectura
    visor = (c / "visor.html").read_text(encoding="utf-8")
    assert visor == ("<title>Audiolector: Salud mental y migración</title><h1>Salud mental y migración<small>x</small>"
                     "<h2>Check for updates</h2>"), visor
    assert (c / "visor.html").stat().st_mtime == 1_000_000_000
    assert json.loads((c / "visor_datos.json").read_text(encoding="utf-8"))["datos"]["titulo"] == "Salud mental y migración"
    assert A.nombre_previo(c) == "Salud mental y migración"
    assert A.renombrar(c, "") == "Check for updates"
    assert "titulo_original" not in json.loads((c / "lectura.json").read_text(encoding="utf-8"))
    assert A.nombre_previo(c) is None


def prueba_por_partes():
    """Un PDF largo se parte en tramos y las conversiones se unen con la pagina
    del libro (mineru_partes)."""
    import json
    import tempfile
    from pathlib import Path
    import pymupdf
    sys.path.insert(0, str(A.MINERU))
    try:
        from destilario import partes as MP
    except ImportError:
        import mineru_partes as MP
    assert MP.tramos(459) == [(a, min(a + 40, 459)) for a in range(0, 440, 40)] + [(440, 459)]
    assert MP.tramos(85) == [(0, 40), (40, 85)]           # el pedazo de 5 se suma a la parte anterior
    c = Path(tempfile.mkdtemp(prefix="audiolector_partes_"))
    with pymupdf.open() as d:
        for i in range(85):
            d.new_page().insert_text((72, 72), f"Pagina {i + 1}")
        d.save(str(c / "libro.pdf"))
    trozos = MP.partir(c / "libro.pdf", c / "pdf")
    assert [(a, b) for _, a, b in trozos] == [(0, 40), (40, 85)] and MP.contar_paginas(trozos[1][0]) == 45
    # Dos conversiones de mentira, cada una con sus paginas desde 0.
    partes = []
    for k, (_, a, b) in enumerate(trozos, 1):
        conv = c / "conv" / f"p{k:02d}"
        (conv / "images").mkdir(parents=True)
        (conv / "images" / f"fig{k}.jpg").write_bytes(b"x")
        bloques = [{"type": "text", "text": f"Parte {k}", "page_idx": 0},
                   {"type": "image", "img_path": f"images/fig{k}.jpg", "page_idx": 3}]
        (conv / f"p{k:02d}_content_list.json").write_text(json.dumps(bloques), encoding="utf-8")
        (conv / f"p{k:02d}.md").write_text(f"# Parte {k}\n", encoding="utf-8")
        partes.append((conv, a))
    md = MP.unir(partes, c / "final", "Libro")
    unidos = json.loads((c / "final" / "Libro_content_list.json").read_text(encoding="utf-8"))
    assert [b["page_idx"] for b in unidos] == [0, 3, 40, 43], unidos
    assert md.read_text(encoding="utf-8") == "# Parte 1\n\n# Parte 2\n"
    assert sorted(x.name for x in (c / "final" / "images").iterdir()) == ["fig1.jpg", "fig2.jpg"]
    # Sin memoria, el aviso lo dice (y no habla de archivos danados).
    e = A._no_convertido(["    -> fallo (MemoryError | Error: 1 task(s) failed)"], " en la parte 3")
    assert "memoria en la parte 3" in str(e) and "dañados" not in str(e)
    # La maxima calidad se cae sin decir por que al cargar su modelo: con poca memoria libre, es eso.
    e = A._no_convertido(["    -> fallo ( | Convert to turbomind format: 0%| Error: 1 task(s) failed)"], libre=1.6)
    assert "1,6 GB libres" in str(e) and "dañados" not in str(e), e
    assert "dañados" in str(A._no_convertido(["    -> fallo (otra cosa)"], libre=9.0))
    assert len(A.nombre_de_conversion("x" * 240 + ".pdf")) == A.LARGO_CARPETA


def prueba_solo_maxima_calidad():
    """Con un MinerU de mentira que se queda sin memoria con mas de 20 paginas:
    los tramos de 40 se parten en dos, todo va con la maxima calidad (nunca se
    pide otra) y se une con las paginas del libro. Si ni 10 caben, se avisa."""
    import json
    import tempfile
    from pathlib import Path
    import pymupdf
    sys.path.insert(0, str(A.MINERU))
    try:
        from destilario import partes as MP
    except ImportError:
        import mineru_partes as MP
    c = Path(tempfile.mkdtemp(prefix="audiolector_maxima_"))
    with pymupdf.open() as d:
        for i in range(100):
            d.new_page().insert_text((72, 72), f"Pagina {i + 1}")
        d.save(str(c / "libro.pdf"))

    class Falso:
        BACKENDS = ["advanced", "standard", "basic"]
        limite = 20
        pedidos = []

        def convertir_uno(self, base, doc, salida, forzado, idioma, solo_utiles=True, cuda=True):
            self.pedidos.append((list(self.BACKENDS), forzado))
            n = MP.contar_paginas(doc)
            if n > self.limite:
                self.log("    -> fallo (MemoryError | Error: 1 task(s) failed)")
                return None
            conv = Path(salida) / Path(doc).stem
            conv.mkdir(parents=True)
            (conv / f"{Path(doc).stem}_content_list.json").write_text(
                json.dumps([{"type": "text", "text": "x", "page_idx": i} for i in range(n)]), encoding="utf-8")
            md = conv / f"{Path(doc).stem}.md"
            md.write_text(f"{n} paginas\n", encoding="utf-8")
            self.log("    -> OK con advanced")
            return md

    m, lineas, motor = Falso(), [], []
    m.log = lambda t: (lineas.append(t.strip()), motor.append("advanced") if "OK con" in t else None)
    m.BACKENDS = [A.MAXIMA]                     # lo que hace _convertir_con_mineru con un PDF
    carpeta, _ = A._convertir_por_partes(m, MP, None, c / "libro.pdf", c / "convertidos", 100, True,
                                         lambda *_: None, A._nada, motor, lineas)
    assert all(b == ["advanced"] and f is None for b, f in m.pedidos), m.pedidos
    bloques = json.loads(next(carpeta.glob("*_content_list.json")).read_text(encoding="utf-8"))
    assert [x["page_idx"] for x in bloques] == list(range(100)), "faltan o sobran paginas"
    m.limite, m.pedidos = 5, []
    try:
        A._convertir_por_partes(m, MP, None, c / "libro.pdf", c / "otra", 100, True, lambda *_: None, A._nada,
                                [], lineas)
        raise AssertionError("debio avisar")
    except A.Problema as e:
        assert "máxima calidad" in str(e) and "páginas" in str(e), e


def prueba_idioma():
    assert A.idioma_de([texto("text", "El uso de la tecnología en los juegos de azar que se describen")]) == "es"
    assert A.idioma_de([texto("text", "The use of technology in online gambling and gaming is growing")]) == "en"


if __name__ == "__main__":
    pruebas = [v for k, v in sorted(globals().items()) if k.startswith("prueba_")]
    for p in pruebas:
        p()
        print("bien ", p.__name__)
    print(f"{len(pruebas)} pruebas bien")
