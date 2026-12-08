# -*- coding: utf-8 -*-
"""Prueba de la ventana de punta a punta, o fotos de cada estado.

Abre la ventana de verdad, asi que hay que correrla en el escritorio oculto
de PsicoScribe para que no aparezca en la pantalla. Con el Python de
C:\\Herramientas\\audiolector:

    PY ..\\..\\PsicoScribe\\scripts\\prueba_interfaz\\escritorio_oculto.py RUTA\\prueba_ventana.py fotos CARPETA_DE_FOTOS
    PY ...escritorio_oculto.py RUTA\\prueba_ventana.py leer DOCUMENTO [--convertir]

"fotos" pone la ventana en cada estado (sin generar audio) y le toma una
foto. "leer" elige el documento, pide la prueba de 3 minutos, pulsa el boton
y espera: el motor corre en su propio proceso, como cuando la usa Samuel.
Con --convertir no reusa una conversion vieja: pasa el PDF por MinerU (usa la
tarjeta). Todo lo que genera va a carpetas temporales que se borran.
"""
import ctypes
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
TEMPORAL = Path(tempfile.mkdtemp(prefix="audiolector_"))
# Antes de importar: el motor y la ventana leen de aqui donde guardar.
os.environ["AUDIOLECTOR_SALIDAS"] = str(TEMPORAL / "salidas")
os.environ["AUDIOLECTOR_CONVERTIDOS"] = str(TEMPORAL / "convertidos")
sys.path.insert(0, str(AQUI.parent))
import ventana as V  # noqa: E402
V.CONFIG = TEMPORAL / "config.json"     # cambiar el tema en la prueba no toca las preferencias de verdad

LIMITE = 20 * 60        # segundos; pasado esto se da por colgada
MUESTRA = AQUI / "articulo_ambientes_virtuales"


if hasattr(sys.__stdout__, "reconfigure"):
    sys.__stdout__.reconfigure(encoding="utf-8", errors="replace")


def decir(*a):
    sys.__stdout__.write(" ".join(str(x) for x in a) + "\n")
    sys.__stdout__.flush()


def callar_avisos(avisos):
    # Un cuadro de aviso en el escritorio oculto no lo cierra nadie.
    for nombre in ("showwarning", "showerror", "showinfo"):
        setattr(V.messagebox, nombre, lambda *a, _n=nombre, **k: avisos.append((_n, a, k)))


def foto(root, ruta):
    from PIL import ImageGrab
    root.update()
    time.sleep(0.3)
    root.update()
    ImageGrab.grab(window=int(root.wm_frame(), 16)).save(ruta)
    decir("foto:", ruta.name)


def lecturas_de_mentira():
    """Lecturas falsas en la carpeta temporal, con fechas repartidas, para
    ver Mis lecturas con muchas filas, los grupos por fecha y el buscador."""
    import datetime
    import json
    hoy = datetime.datetime.now()
    filas = [("La teoría de los marcos relacionales", "LA TEORIA DE LOS MARCOS.pdf", "em_alex", 3480, False, 0),
             ("Terapia de aceptación y compromiso en adolescentes", "act_adolescentes.pdf", "ef_dora", 2100, False, 0),
             ("Mindfulness and rumination: a meta-analysis", "mindfulness_meta.pdf", "af_heart", 190, True, 1),
             ("Resolución Rectoral No 1784", "Resolución+Rectoral+No.+1784.pdf", "ef_dora", 192, True, 3),
             ("Evaluación funcional de la conducta", "evaluacion_funcional.pdf", "ef_dora", 2700, False, 12),
             ("Behavioral activation for depression", "ba_depression.pdf", "af_bella", 3900, False, 45),
             ("El análisis de la conducta verbal", "skinner_conducta_verbal.pdf", "em_alex", 4300, False, 70)]
    etiquetas = {0: ["Beca", "Tesis"], 1: ["Tesis"], 4: ["Clase TCC"]}
    for i, (titulo, doc, voz, seg, prueba, dias) in enumerate(filas):
        c = Path(os.environ["AUDIOLECTOR_SALIDAS"]) / f"falsa_{i}"
        c.mkdir(parents=True, exist_ok=True)
        (c / "visor.html").write_text("<html></html>", encoding="utf-8")
        conv = Path(os.environ["AUDIOLECTOR_CONVERTIDOS"]) / ("compartida" if i in (1, 2) else f"conv_{i}")
        conv.mkdir(parents=True, exist_ok=True)
        (conv / "x_content_list.json").write_text("[]", encoding="utf-8")
        (c / "lectura.json").write_text(json.dumps({
            "titulo": titulo, "documento": doc, "voz": voz, "duracion": seg, "prueba": prueba,
            "fecha": (hoy - datetime.timedelta(days=dias)).isoformat(), "conversion": str(conv),
            "etiquetas": etiquetas.get(i, [])},
            ensure_ascii=False), encoding="utf-8")
        if i == 0:      # lo que deja el visor abierto desde Audiolector
            (c / "avance.json").write_text(json.dumps({"t": 754.2, "duracion": seg, "terminada": False}), encoding="utf-8")
            (c / "notas.json").write_text(json.dumps({"notas": [{"id": "a", "cita": "x"}, {"id": "b", "cita": "y"},
                                                                {"id": "c", "cita": "z", "borrada": True}]}),
                                          encoding="utf-8")


def etiquetas(app, root, carpeta, sufijo):
    """Etiquetas: se ven en cada fila y arriba, filtran, el buscador las
    encuentra, y el cuadro de editar las crea sin repetirlas."""
    import json
    assert all(Path(d["carpeta"]).parent != AQUI for d in app.lecturas), "las muestras no van en la lista"
    app.refrescar_lecturas()
    assert V.todas_las_etiquetas(app.lecturas) == ["Beca", "Clase TCC", "Tesis"]
    foto(root, carpeta / f"6f_etiquetas{sufijo}.png")

    app._poner_etiqueta("tesis")                # sin importar mayusculas
    assert sorted(Path(d["carpeta"]).name for d in app._visibles()) == ["falsa_0", "falsa_1"]
    foto(root, carpeta / f"6g_filtro_etiqueta{sufijo}.png")
    app._poner_etiqueta("Tesis")                # otra vez: quita el filtro
    assert app.etiqueta is None and len(app._visibles()) == len(app.lecturas)
    app.buscador.var.set("beca")
    root.after(300)
    root.update()
    assert [Path(d["carpeta"]).name for d in app._visibles()] == ["falsa_0"], "el buscador mira las etiquetas"
    app._ver_todas()

    d4 = next(d for d in app.lecturas if Path(d["carpeta"]).name == "falsa_4")

    def escribir(texto, siguiente):
        v = app._dialogo
        v.campo.var.set(texto)
        root.after(400, siguiente)

    def enter_y(siguiente):
        def hacer():
            app._dialogo.campo.entrada.event_generate("<Return>")
            root.after(300, siguiente)
        return hacer

    def mirar_y_crear():
        foto(app._dialogo, carpeta / f"6h_editar_etiquetas{sufijo}.png")
        enter_y(lambda: escribir("tesis", enter_y(cerrar)))()

    def cerrar():
        foto(app._dialogo, carpeta / f"6i_editar_etiquetas_listo{sufijo}.png")
        app._dialogo.event_generate("<Escape>")

    root.after(800, lambda: escribir("Por escuchar", mirar_y_crear))
    app.editar_etiquetas(d4)
    assert d4["etiquetas"] == ["Clase TCC", "Por escuchar", "Tesis"], d4["etiquetas"]
    en_disco = json.loads((Path(d4["carpeta"]) / "lectura.json").read_text(encoding="utf-8"))
    assert en_disco["etiquetas"] == d4["etiquetas"]
    decir("etiquetas: bien")
    foto(root, carpeta / f"6j_lecturas_con_etiquetas{sufijo}.png")


def oir_voces(app, root):
    """El boton Oir junto a cada voz: suena la muestra de la voz y el acento
    elegidos, otro clic la detiene, y cambiar la voz o el acento la calla. El
    sonido se finge: en la prueba no suena nada."""
    llamadas = []
    V.winsound.PlaySound = lambda *a: llamadas.append(a)
    b = app.b_oir["es"]
    app.oir_voz("es", b)
    assert llamadas and str(llamadas[-1][0]).endswith("ef_dora_latino.wav") and b.texto == "Detener", (llamadas, b.texto)
    app.oir_voz("es", b)
    assert llamadas[-1][0] is None and b.texto == "Oír" and app._sonando is None
    app._poner("acento", "espana")
    app.oir_voz("es", b)
    assert str(llamadas[-1][0]).endswith("ef_dora_espana.wav")
    app._poner("voz_es", "em_alex")         # cambiar la voz la calla
    assert llamadas[-1][0] is None and b.texto == "Oír"
    app.oir_voz("en", app.b_oir["en"])
    assert str(llamadas[-1][0]).endswith("af_heart.wav") and app.b_oir["en"].texto == "Detener"
    root.update()
    app._callar()
    app._poner("acento", "latino")
    app._poner("voz_es", "ef_dora")
    decir("oír voces: bien")


def renombrar(app, root, carpeta, sufijo):
    """El lapiz de cada fila: cambia el nombre en lectura.json (guardando el
    original), el buscador lo encuentra, y vacio vuelve al original."""
    import json
    d3 = next(d for d in app.lecturas if Path(d["carpeta"]).name == "falsa_3")
    archivo = Path(d3["carpeta"]) / "lectura.json"

    # El lapiz solo se ve con el raton sobre la fila.
    def todos(w):
        for h in w.winfo_children():
            yield h
            yield from todos(h)
    fila = next(w for w in todos(app.lec_lista) if hasattr(w, "lapiz"))
    root.update()
    assert not fila.lapiz.winfo_ismapped()
    fila.event_generate("<Enter>")
    root.update()
    assert fila.lapiz.winfo_ismapped(), "no salió el lápiz"
    foto(root, carpeta / f"6l_lapiz{sufijo}.png")

    def escribir_y_guardar(texto, con_foto):
        def hacer():
            v = app._dialogo
            v.campo.var.set(texto)
            root.update()
            if con_foto:
                foto(v, carpeta / f"6l_cambiar_nombre{sufijo}.png")
            v.campo.entrada.event_generate("<Return>")
        return hacer

    root.after(800, escribir_y_guardar("Incentivo por producción académica", True))
    app.cambiar_nombre(d3)
    en_disco = json.loads(archivo.read_text(encoding="utf-8"))
    assert en_disco["titulo"] == "Incentivo por producción académica", en_disco
    assert en_disco["titulo_original"] == "Resolución Rectoral No 1784", en_disco
    app.buscador.var.set("incentivo")
    root.after(300)
    root.update()
    assert [Path(d["carpeta"]).name for d in app._visibles()] == ["falsa_3"]
    app._ver_todas()
    foto(root, carpeta / f"6m_lecturas_renombrada{sufijo}.png")

    d3 = next(d for d in app.lecturas if Path(d["carpeta"]).name == "falsa_3")
    root.after(800, escribir_y_guardar("", False))      # vacio: vuelve al original
    app.cambiar_nombre(d3)
    en_disco = json.loads(archivo.read_text(encoding="utf-8"))
    assert en_disco["titulo"] == "Resolución Rectoral No 1784" and "titulo_original" not in en_disco, en_disco

    def cancelar():
        app._dialogo.campo.var.set("No se guarda")
        app._dialogo.campo.entrada.event_generate("<Escape>")
    root.after(800, cancelar)
    app.cambiar_nombre(next(d for d in app.lecturas if Path(d["carpeta"]).name == "falsa_3"))
    assert json.loads(archivo.read_text(encoding="utf-8"))["titulo"] == "Resolución Rectoral No 1784"
    decir("cambiar nombre: bien")


def borrar(app, root, carpeta, sufijo):
    """El boton de borrar: siempre pregunta, Esc cancela, borra la lectura y
    su conversion y deja una conversion compartida."""
    salidas = Path(os.environ["AUDIOLECTOR_SALIDAS"])
    convertidos = Path(os.environ["AUDIOLECTOR_CONVERTIDOS"])
    por_nombre = {Path(d["carpeta"]).name: d for d in app.lecturas}
    d0 = por_nombre["falsa_0"]

    def mirar():
        foto(app._dialogo, carpeta / f"6d_confirmar_borrar{sufijo}.png")
        app._dialogo.event_generate("<Escape>")

    root.after(800, mirar)
    app.borrar_lectura(d0)                      # se cancela: no borra nada
    assert (salidas / "falsa_0").is_dir() and (convertidos / "conv_0").is_dir()

    app._confirmar = lambda *a, **k: True       # de aqui en adelante se acepta
    app.borrar_lectura(d0)
    assert not (salidas / "falsa_0").exists() and not (convertidos / "conv_0").exists()
    app.borrar_lectura(por_nombre["falsa_1"])
    assert not (salidas / "falsa_1").exists()
    assert (convertidos / "compartida").is_dir(), "la usa falsa_2"
    app.borrar_lectura(next(d for d in app.lecturas if Path(d["carpeta"]).name == "falsa_2"))
    assert not (convertidos / "compartida").exists()
    del app._confirmar
    decir("borrar: bien")
    foto(root, carpeta / f"6e_lecturas_tras_borrar{sufijo}.png")


def celular(app, root, carpeta, sufijo, avisos):
    """El boton del iPhone: arma el paquete de la muestra en una carpeta "de
    OneDrive" temporal, muestra el cuadro de listo, y con una lectura que no
    sirve (las de mentira no tienen visor_datos.json) avisa sin romperse."""
    import zipfile
    destino = TEMPORAL / "OneDrive - Prueba" / "Audiolector iPhone"
    destino.mkdir(parents=True, exist_ok=True)
    app.cfg["carpeta_celular"] = str(destino)
    visto = {"listo": False}

    # El boton del celular de cada fila dice para que es si el raton se queda encima.
    def todos(w):
        for h in w.winfo_children():
            yield h
            yield from todos(h)
    boton = next(w for w in todos(app.lec_lista) if isinstance(w, V.BotonIcono) and w.ayuda)
    boton.event_generate("<Enter>")
    limite = time.time() + 3
    while boton._globo is None and time.time() < limite:
        root.update()
        time.sleep(0.05)
    assert boton._globo is not None, "no salió el globo de ayuda"
    boton.event_generate("<Leave>")
    root.update()
    assert boton._globo is None

    def mirar():
        if app._dialogo is not None and app._dialogo.winfo_exists():
            foto(app._dialogo, carpeta / f"6k_listo_para_iphone{sufijo}.png")
            visto["listo"] = True
            app._dialogo.event_generate("<Escape>")
        else:
            root.after(150, mirar)

    root.after(150, mirar)
    app.llevar_al_celular(V.leer_lectura(MUESTRA))
    assert app._paquete is not None, "no empezó"
    limite = time.time() + 90
    while not visto["listo"] and time.time() < limite:
        root.update()
        time.sleep(0.05)
    assert visto["listo"], "no apareció el cuadro de listo"
    zips = list(destino.glob("*.zip"))
    assert len(zips) == 1, zips
    with zipfile.ZipFile(zips[0]) as zf:
        nombres = zf.namelist()
        assert "paquete.json" in nombres and "audio.mp3" in nombres, nombres
    decir("paquete:", zips[0].name, zips[0].stat().st_size)

    antes = len(avisos)
    falsa = next(d for d in app.lecturas if not (Path(d["carpeta"]) / "visor_datos.json").exists())
    app.llevar_al_celular(falsa)
    limite = time.time() + 20
    while (app._paquete is not None or len(avisos) == antes) and time.time() < limite:
        root.update()
        time.sleep(0.05)
    assert any("No pude preparar" in str(a) for a in avisos[antes:]), avisos[antes:]
    del avisos[antes:]
    assert app._paquete is None
    decir("iPhone: bien")


def fotos(carpeta, tema=None):
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    avisos = []
    callar_avisos(avisos)
    root, app = V.crear(abrir_al_terminar=False, tema=tema)
    sufijo = f"_{tema}" if tema else ""
    pdf = Path(r"C:\Users\Usuario\OneDrive - Universidad EAFIT\Plan_PhD\Becas\04_Colombia"
               r"\EAFIT_Beca_Talento_Doctorado_Artes_Humanidades\Papers_Fuente\1-s2.0-S0022395626002773-main.pdf")

    def paso(n=0):
        try:
            if n == 0:
                foto(root, carpeta / f"1_vacia{sufijo}.png")
            elif n == 1:
                app.forzar_conversion = True          # para ver el aviso de conversion
                app.elegir(pdf)
                foto(root, carpeta / f"2_elegido{sufijo}.png")
                oir_voces(app, root)
            elif n == 2:
                app.estado = "trabajando"
                app.pasos = {"convertir": ("listo", "Listo en 1:12, con la máxima calidad"), "voz": ("empieza", "")}
                app.plan = {"idioma": "en", "voz": "af_heart", "segundos": 3190,
                            "saltos": {"citas": 99, "notas": 6, "encabezados": 46, "tablas": 11, "portada": 6,
                                       "referencias": 3, "agradecimientos": 6}}
                app.avance, app._inicio_avance = 0.42, (time.time() - 280, 0.0)
                app.pintar()
                foto(root, carpeta / f"3_trabajando{sufijo}.png")
            elif n == 3:
                lectura = V.leer_lectura(MUESTRA)
                app.datos = {"titulo_bonito": lectura["titulo"], "duracion": lectura["duracion"], "voz": "af_heart",
                             "idioma": "en", "prueba": True, "mp3": lectura["mp3"], "visor": lectura["visor"],
                             "informe": MUESTRA / "informe.md", "salida": MUESTRA,
                             "saltos": {"citas": 10, "notas": 6, "encabezados": 7, "tablas": 0, "portada": 0,
                                        "referencias": 0, "agradecimientos": 0}}
                app.estado = "listo"
                app.pintar()
                foto(root, carpeta / f"4_listo{sufijo}.png")
            elif n == 4:
                app.problema = ("aviso", "En este documento no encontré texto que leer. Si es un PDF escaneado, "
                                          "puede que MinerU no haya reconocido las letras.")
                app.estado = "problema"
                app.pintar()
                foto(root, carpeta / f"5_problema{sufijo}.png")
            elif n == 5:
                lecturas_de_mentira()
                app.ir_a("lecturas")
                d0 = next(d for d in app.lecturas if Path(d["carpeta"]).name == "falsa_0")
                assert d0["notas"] == 2 and d0["avance"]["t"] == 754.2, (d0["notas"], d0["avance"])
                textos = []
                pila = [app.lec_lista]
                while pila:
                    w = pila.pop()
                    pila.extend(w.winfo_children())
                    if isinstance(w, V.tk.Label):
                        textos.append(str(w.cget("text")))
                assert any("vas en 12:34" in t and "2 notas" in t for t in textos), [t for t in textos if "min" in t][:3]
                decir("vas en y notas en Mis lecturas: bien")
                foto(root, carpeta / f"6_lecturas{sufijo}.png")
            elif n == 6:
                app.buscador.var.set("teoria relacional")      # sin tildes y en otro orden
                root.after(300)
                root.update()
                assert [d["titulo"] for d in app._visibles()] == ["La teoría de los marcos relacionales"],                     [d["titulo"] for d in app._visibles()]
                foto(root, carpeta / f"6b_lecturas_buscar{sufijo}.png")
            elif n == 7:
                app.buscador.var.set("rectoral")                # el + del nombre del archivo
                root.after(300)
                root.update()
                assert len(app._visibles()) >= 1
                app.lec_filtro.poner("pruebas")
                app._filtrar("pruebas")
                assert all(d.get("prueba") for d in app._visibles())
                app.buscador.var.set("zzz")
                root.after(300)
                root.update()
                assert not app._visibles()
                foto(root, carpeta / f"6c_lecturas_nada{sufijo}.png")
                app._ver_todas()
                root.after(300)
                root.update()
                assert len(app._visibles()) == len(app.lecturas)
            elif n == 8:
                etiquetas(app, root, carpeta, sufijo)
                renombrar(app, root, carpeta, sufijo)
                borrar(app, root, carpeta, sufijo)
                celular(app, root, carpeta, sufijo, avisos)
            elif n == 9:
                app.ir_a("ajustes")
                foto(root, carpeta / f"7_ajustes{sufijo}.png")
                app.aj_lienzo.yview_moveto(0.42)
                foto(root, carpeta / f"7b_ajustes_iphone{sufijo}.png")
                app.aj_lienzo.yview_moveto(0)
            elif n == 10:
                # Cambiar el tema rehace la ventana entera: tiene que quedar en
                # Ajustes y con el mismo documento en Leer.
                otro = "claro" if V.P.TEMA == "oscuro" else "oscuro"
                app.cambiar_tema(otro)
                assert V.P.TEMA == otro and app.pestana == "ajustes", (V.P.TEMA, app.pestana)
                assert V.cargar_cfg()["tema"] == otro
                foto(root, carpeta / f"8_ajustes_{otro}.png")
                app.aj_lienzo.yview_moveto(1)
                foto(root, carpeta / f"8_ajustes_{otro}_abajo.png")
            elif n == 11:
                app.ir_a("leer")
                assert app.estado == "problema"
                foto(root, carpeta / f"9_leer_tras_cambiar{sufijo}.png")
                app.ir_a("lecturas")
                foto(root, carpeta / f"9b_lecturas_tras_cambiar{sufijo}.png")
            else:
                decir("avisos:", avisos)
                root.destroy()
                return
        except Exception:
            import traceback
            decir("MAL en el paso", n, traceback.format_exc())
            root.destroy()
            return
        root.after(400, paso, n + 1)

    root.after(700, paso)
    root.mainloop()


def leer(documento, convertir):
    avisos, estados, t0 = [], [], time.time()
    callar_avisos(avisos)
    # Como con pythonw, que es como la abre el .bat: sin salida ninguna. Si una
    # biblioteca escribe en ella sin mirar, aqui es donde se rompe.
    sys.stdout = sys.stderr = None
    V.preparar_proceso()
    root, app = V.crear(abrir_al_terminar=False)
    app.forzar_conversion = convertir
    assert app.elegir(documento), avisos
    decir("elegido:", app.entrada.name, "| convertido:", app.convertido, "| páginas:", app.paginas)
    app.cfg["cuanto"] = "prueba"

    def vigilar():
        texto = f"{app.estado} | {app.pie_titulo.cget('text')} {app.pie_detalle.cget('text')}"
        if not estados or estados[-1] != texto:
            estados.append(texto)
        if app.estado == "trabajando" and time.time() - t0 < LIMITE:
            root.after(400, vigilar)
            return
        try:
            revisar()
        except BaseException as e:
            decir("MAL:", type(e).__name__, e)
            V.matar(app.proceso)
            os._exit(1)
        root.destroy()

    def revisar():
        root.update()
        decir("tardó", round(time.time() - t0), "s; estados vistos:", len(estados))
        for e in estados[:6] + ["..."] + estados[-3:]:
            decir("   ", e)
        decir("avisos:", avisos)
        decir("registro (últimas líneas):")
        for linea in app.registro[-8:]:
            decir("    ", linea[:200])
        assert app.estado == "listo", f"terminó en {app.estado}: {app.problema}"
        assert not avisos, avisos
        d = app.datos
        for archivo in sorted(d["salida"].iterdir()):
            decir("   ", archivo.name, archivo.stat().st_size)
        assert d["visor"].is_file() and d["mp3"].stat().st_size > 100_000
        assert (d["salida"] / "lectura.json").is_file()
        app.ir_a("lecturas")
        root.update()
        assert any(x["carpeta"] == d["salida"] for x in app.lecturas), "no aparece en Mis lecturas"
        decir(f"BIEN: {V.duracion_corta(d['duracion'])} de audio, voz {d['voz']}, idioma {d['idioma']}")

    root.after(300, app.empezar)
    root.after(900, vigilar)
    root.mainloop()


def cancelar(documento, a_los=25):
    """Empieza a convertir, cancela a los pocos segundos y revisa que el motor
    de MinerU no quede vivo ocupando la tarjeta."""
    import subprocess
    avisos, t0 = [], time.time()
    callar_avisos(avisos)
    root, app = V.crear(abrir_al_terminar=False)
    app.forzar_conversion = True
    assert app.elegir(documento), avisos

    def memoria_gpu():
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True)
        return int(r.stdout.strip().splitlines()[0]) if r.returncode == 0 else -1

    antes = memoria_gpu()

    def cortar():
        decir(f"a los {round(time.time() - t0)} s: {app.pie_titulo.cget('text')} | gpu {memoria_gpu()} MiB")
        app.cancelar()
        root.after(500, esperar)

    def esperar():
        if app.estado == "trabajando" and time.time() - t0 < 120:
            root.after(300, esperar)
            return
        time.sleep(3)
        despues = memoria_gpu()
        decir(f"estado: {app.estado} | pie: {app.pie_detalle.cget('text')} | gpu antes {antes}, después {despues} MiB")
        if app.estado != "elegido" or app.proceso is not None or despues > antes + 300:
            decir("MAL: no se canceló limpio")
            os._exit(1)
        decir("BIEN: cancelado y la tarjeta libre")
        root.destroy()

    root.after(300, app.empezar)
    root.after(a_los * 1000, cortar)
    root.mainloop()


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    try:
        modo, resto = sys.argv[1], sys.argv[2:]
        if modo == "fotos":
            fotos(resto[0], resto[1] if len(resto) > 1 else None)
        elif modo == "cancelar":
            cancelar(resto[0], int(resto[1]) if len(resto) > 1 else 25)
        else:
            leer(resto[0], "--convertir" in resto)
    except BaseException:
        # Sin salida (como con pythonw) la traza se perderia: va por la salida de verdad.
        import traceback
        decir("MAL:", traceback.format_exc())
        raise
    finally:
        shutil.rmtree(TEMPORAL, ignore_errors=True)
