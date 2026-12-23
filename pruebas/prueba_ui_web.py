# -*- coding: utf-8 -*-
"""Pruebas automatizadas del núcleo y puente WebView2 de Audiolector.

Corre sin abrir ventana gráfica, sin cargar Tkinter ni el modelo Kokoro:

    C:\\Herramientas\\audiolector\\.venv\\Scripts\\python.exe pruebas\\prueba_ui_web.py
"""
import datetime
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
import wave
import zipfile
from pathlib import Path
from unittest import mock

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from ui_web import nucleo as N  # noqa: E402
from ui_web.bridge import AudiolectorBridge  # noqa: E402

MUESTRA = AQUI / "articulo_ambientes_virtuales"


class _FakeWindow:
    def __init__(self):
        self.eventos = []

    def evaluate_js(self, script):
        # Extrae el JSON enviado a window.__audiolectorEvent(...)
        pref = "window.__audiolectorEvent && window.__audiolectorEvent("
        if script.startswith(pref) and script.endswith(");"):
            self.eventos.append(json.loads(script[len(pref) : -2]))


class _FakeWinsound:
    SND_FILENAME = 0x20000
    SND_ASYNC = 0x0001
    SND_NODEFAULT = 0x0002

    def __init__(self):
        self.llamadas = []

    def PlaySound(self, sound, flags):
        self.llamadas.append((sound, flags))


class _FakeProc:
    def __init__(self, lineas, codigo=0, esperar_cancelar=False):
        self._lineas = list(lineas)
        self._codigo = codigo
        self._esperar_cancelar = esperar_cancelar
        self._muerto = False
        self.pid = 999999
        self.stdout = self._gen()

    def _gen(self):
        for ln in self._lineas:
            if self._muerto:
                break
            yield ln + "\n"
        if self._esperar_cancelar:
            limite = time.time() + 5
            while not self._muerto and time.time() < limite:
                time.sleep(0.02)

    def poll(self):
        return self._codigo if self._muerto else None

    def wait(self):
        self._muerto = True
        return self._codigo


def _crear_lectura(salidas: Path, convertidos: Path, nombre: str, **extra) -> Path:
    c = salidas / nombre
    c.mkdir(parents=True, exist_ok=True)
    (c / "visor.html").write_text("<html></html>", encoding="utf-8")
    (c / "audio.mp3").write_bytes(b"ID3" + b"\x00" * 1024)
    conv_nombre = extra.pop("conv_nombre", f"conv_{nombre}")
    conv = convertidos / conv_nombre
    conv.mkdir(parents=True, exist_ok=True)
    (conv / "doc_content_list.json").write_text("[]", encoding="utf-8")
    datos = {
        "titulo": extra.pop("titulo", f"Título {nombre}"),
        "documento": extra.pop("documento", f"{nombre}.pdf"),
        "voz": extra.pop("voz", "ef_dora"),
        "duracion": extra.pop("duracion", 1200),
        "prueba": extra.pop("prueba", False),
        "fecha": extra.pop("fecha", datetime.datetime.now().isoformat()),
        "conversion": str(conv),
        "etiquetas": extra.pop("etiquetas", []),
    }
    datos.update(extra)
    (c / "lectura.json").write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    return c


class TestAudiolectorUIWeb(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="audiolector_web_test_")
        self.base = Path(self.tmp.name)
        self.salidas = self.base / "salidas"
        self.convertidos = self.base / "convertidos"
        self.salidas.mkdir()
        self.convertidos.mkdir()
        self.cfg_path = self.base / "config.json"
        self.reg_path = self.base / "ventana.log"

    def tearDown(self):
        self.tmp.cleanup()

    def _make_bridge(self, **kwargs):
        defaults = dict(
            abrir_al_terminar=False,
            config_path=self.cfg_path,
            salidas_dir=self.salidas,
            convertidos_dir=self.convertidos,
            registro_path=self.reg_path,
            precargar_lecturas=False,
        )
        defaults.update(kwargs)
        b = AudiolectorBridge(**defaults)
        win = _FakeWindow()
        b.attach_window(win)
        b.get_initial_state()
        return b, win

    def test_no_importa_tkinter_ni_mineru_piezas(self):
        self.assertNotIn("tkinter", sys.modules)
        self.assertNotIn("mineru_piezas", sys.modules)

    def test_assets_100_offline(self):
        assets = RAIZ / "ui_web" / "assets"
        for nombre in ("index.html", "styles.css", "app.js"):
            contenido = (assets / nombre).read_text(encoding="utf-8")
            self.assertNotIn("https://fonts.", contenido)
            self.assertNotIn("cdn.jsdelivr", contenido)
            self.assertNotIn("unpkg.com", contenido)
            self.assertNotIn("<script src=\"http", contenido)
            self.assertNotIn("<link rel=\"stylesheet\" href=\"http", contenido)
        # Tipografía Newsreader empacada localmente (SIL OFL 1.1)
        fuentes = assets / "fonts"
        self.assertTrue((fuentes / "newsreader-latin.woff2").is_file())
        self.assertTrue((fuentes / "newsreader-latin-ext.woff2").is_file())
        self.assertTrue((fuentes / "OFL.txt").is_file())

    def test_nucleo_fechas_busqueda_etiquetas_y_nube(self):
        hoy = datetime.date(2026, 12, 7)
        self.assertEqual(N.grupo_de_fecha("2026-12-07T10:00:00", hoy=hoy), "Hoy")
        self.assertEqual(N.grupo_de_fecha("2026-12-06T10:00:00", hoy=hoy), "Ayer")
        self.assertEqual(N.grupo_de_fecha("2026-12-03T10:00:00", hoy=hoy), "Últimos 7 días")
        self.assertEqual(N.grupo_de_fecha("2026-11-20T10:00:00", hoy=hoy), "Últimos 30 días")
        self.assertEqual(N.grupo_de_fecha("2026-10-15T10:00:00", hoy=hoy), "Octubre de 2026")
        self.assertEqual(N.grupo_de_fecha("invalida", hoy=hoy), "Sin fecha")

        d = {
            "titulo": "La teoría de los marcos relacionales",
            "documento": "Resolución+Rectoral+1784.pdf",
            "voz": "em_alex",
            "etiquetas": ["Ética Profesional", "ACT"],
        }
        self.assertTrue(N.coincide(d, "teoria relacional"))
        self.assertTrue(N.coincide(d, "rectoral alex"))
        self.assertTrue(N.coincide(d, "etica"))
        self.assertFalse(N.coincide(d, "psicoanalisis"))

        lecs = [{"etiquetas": ["Tesis", "ética"]}, {"etiquetas": ["Ética", "ACT"]}]
        self.assertEqual(N.todas_las_etiquetas(lecs), ["ACT", "ética", "Tesis"])

        self.assertEqual(N.nube_de(Path(r"G:\Mi unidad\Audiolector iPhone")), "Google Drive")
        self.assertEqual(N.ruta_corta(Path(r"G:\Mi unidad\Audiolector iPhone")), "Google Drive › Mi unidad › Audiolector iPhone")
        self.assertEqual(N.nube_de(Path(r"C:\Users\X\OneDrive - EAFIT\Audiolector")), "OneDrive")

    def test_firma_salidas_detecta_cambios(self):
        c1 = _crear_lectura(self.salidas, self.convertidos, "L1")
        f1 = N.firma_salidas(self.salidas)
        f2 = N.firma_salidas(self.salidas)
        self.assertEqual(f1, f2)

        (c1 / "avance.json").write_text(json.dumps({"t": 120.5, "terminada": False}), encoding="utf-8")
        f3 = N.firma_salidas(self.salidas)
        self.assertNotEqual(f1, f3)

        (c1 / "notas.json").write_text(json.dumps({"notas": [{"id": "1"}]}), encoding="utf-8")
        f4 = N.firma_salidas(self.salidas)
        self.assertNotEqual(f3, f4)

    def test_preferencias_y_tema(self):
        temas_recibidos = []
        b, _ = self._make_bridge(on_theme_change=temas_recibidos.append)
        r = b.guardar_opcion("voz_es", "em_alex")
        self.assertTrue(r["ok"])
        r2 = b.guardar_opcion("tema", "oscuro")
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["tema_efectivo"], "oscuro")
        self.assertEqual(temas_recibidos, ["oscuro"])
        self.assertFalse(b.guardar_opcion("voz_es", "inexistente")["ok"])

        # Persistencia al reabrir
        b2, _ = self._make_bridge()
        self.assertEqual(b2.cfg["voz_es"], "em_alex")
        self.assertEqual(b2.cfg["tema"], "oscuro")

    def test_seleccion_documentos_y_carpetas(self):
        b, _ = self._make_bridge()
        # Archivo inválido
        txt = self.base / "notas.txt"
        txt.write_text("hola", encoding="utf-8")
        self.assertFalse(b.seleccionar_ruta(str(txt))["ok"])

        # Carpeta inválida (sin *_content_list.json)
        vacia = self.base / "carpeta_vacia"
        vacia.mkdir()
        self.assertFalse(b.seleccionar_ruta(str(vacia))["ok"])

        # Carpeta válida de MinerU
        valida = self.base / "mi_doc"
        valida.mkdir()
        (valida / "mi_doc_content_list.json").write_text(
            json.dumps([{"page_idx": 0}, {"page_idx": 4}]), encoding="utf-8"
        )
        res = b.seleccionar_ruta(str(valida))
        self.assertTrue(res["ok"])
        self.assertEqual(res["leer"]["estado"], "elegido")
        self.assertEqual(res["leer"]["entrada"]["paginas"], 5)
        self.assertTrue(res["leer"]["entrada"]["convertido"])

        res_otro = b.otro_documento()
        self.assertEqual(res_otro["leer"]["estado"], "vacio")

    def test_flujo_lectura_simulado_y_cancelacion(self):
        valida = self.base / "doc_ok"
        valida.mkdir()
        (valida / "doc_ok_content_list.json").write_text(json.dumps([{"page_idx": 1}]), encoding="utf-8")
        salida_ok = _crear_lectura(self.salidas, self.convertidos, "salida_ok", titulo="Artículo de prueba")

        eventos_motor = [
            "Log inicial del motor",
            json.dumps({"t": "paso", "paso": "convertir", "estado": "omitido", "detalle": "Ya estaba convertido"}),
            json.dumps({"t": "plan", "idioma": "es", "voz": "ef_dora", "segundos": 240, "saltos": {"citas": 8, "notas": 2}}),
            json.dumps({"t": "paso", "paso": "voz", "estado": "empieza", "detalle": ""}),
            json.dumps({"t": "avance", "v": 0.55}),
            json.dumps({"t": "avance", "v": 1.0}),
            json.dumps({"t": "paso", "paso": "visor", "estado": "listo", "detalle": "Listo"}),
            json.dumps({
                "t": "listo",
                "titulo": "Artículo de prueba",
                "titulo_bonito": "Artículo de prueba",
                "duracion": 240,
                "tardo": 12,
                "voz": "ef_dora",
                "idioma": "es",
                "prueba": False,
                "visor": str(salida_ok / "visor.html"),
                "mp3": str(salida_ok / "audio.mp3"),
                "informe": str(salida_ok / "informe.md"),
                "salida": str(salida_ok),
                "saltos": {"citas": 8, "notas": 2},
            }),
        ]

        b, win = self._make_bridge(subprocess_popen=lambda *a, **k: _FakeProc(eventos_motor, codigo=0))
        b.seleccionar_ruta(str(valida))
        self.assertTrue(b.empezar()["ok"])
        limite = time.time() + 5
        while b.estado == "trabajando" and time.time() < limite:
            time.sleep(0.03)
        self.assertEqual(b.estado, "listo")
        self.assertEqual(b.datos["titulo_bonito"], "Artículo de prueba")
        self.assertIn("Log inicial del motor", b.obtener_registro()["texto"])

        # Probar cancelación limpia
        proc_lento = _FakeProc(
            [json.dumps({"t": "paso", "paso": "voz", "estado": "empieza", "detalle": ""})],
            codigo=1,
            esperar_cancelar=True,
        )
        matar_orig = N.matar
        N.matar = lambda p: setattr(p, "_muerto", True)
        try:
            b2, _ = self._make_bridge(subprocess_popen=lambda *a, **k: proc_lento)
            b2.seleccionar_ruta(str(valida))
            b2.empezar()
            time.sleep(0.05)
            self.assertTrue(b2.esta_trabajando())
            b2.cancelar()
            limite = time.time() + 5
            while b2.esta_trabajando() and time.time() < limite:
                time.sleep(0.03)
            self.assertEqual(b2.estado, "elegido")
        finally:
            N.matar = matar_orig

    def test_muestras_de_voz(self):
        fake_ws = _FakeWinsound()
        b, _ = self._make_bridge(winsound_mod=fake_ws)
        wav = self.base / "ef_dora_latino.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b"\x00\x00" * 4000)

        orig = N.A.archivo_de_muestra
        N.A.archivo_de_muestra = lambda voz, acento: wav
        try:
            r1 = b.oir_voz("es")
            self.assertEqual(r1["estado"], "sonando")
            self.assertEqual(fake_ws.llamadas[-1][0], str(wav))
            # Segundo clic detiene
            r2 = b.oir_voz("es")
            self.assertEqual(r2["estado"], "detenido")
            self.assertIsNone(fake_ws.llamadas[-1][0])
            # Cambiar voz calla la muestra
            b.oir_voz("es")
            b.guardar_opcion("voz_es", "em_alex")
            self.assertIsNone(fake_ws.llamadas[-1][0])
        finally:
            N.A.archivo_de_muestra = orig
            b.cerrar_limpio()

    def test_lectura_de_otra_version_se_pone_al_dia(self):
        """Al abrir una lectura vieja cambia solo la plantilla; al día, no se toca; si no se puede, no estorba."""
        import audiolector as A

        with tempfile.TemporaryDirectory() as td:
            c = Path(td)
            datos = {"titulo": "Prueba", "voz": "x", "idioma_largo": "español", "duracion": 10, "carpeta": "x"}
            nuevo = A.VISOR
            for k, v in (("PLANTILLA", A.PLANTILLA), ("TITULO", datos["titulo"]), ("DETALLE", "d"), ("AUDIO", "a.mp3"),
                         ("TEXTO", "<p>Hola</p>"), ("FRASES", "[]"), ("INDICE", "[]"), ("MINIATURAS", "{}"),
                         ("PAGINAS", '{"1":"abc"}'), ("MEDIDAS", "{}")):
                nuevo = nuevo.replace(f"__{k}__", v)
            viejo = nuevo.replace(f'<meta name="audiolector-plantilla" content="{A.PLANTILLA}">\n', "").replace("async function afinar", "async function otra")
            pdf = c / "original.pdf"
            pdf.write_bytes(b"%PDF-1.4 prueba")
            (c / "visor_datos.json").write_text(json.dumps({"pdf": str(pdf)}), encoding="utf-8")
            (c / "visor.html").write_text(viejo, encoding="utf-8", newline="")
            self.assertTrue(A.poner_al_dia(c))
            self.assertEqual((c / "visor.html").read_text(encoding="utf-8"), nuevo)
            self.assertEqual((c / "documento.pdf").read_bytes(), pdf.read_bytes())
            self.assertFalse(A.poner_al_dia(c))
            (c / "visor.html").write_text("<html>muy viejo</html>", encoding="utf-8")
            self.assertFalse(A.poner_al_dia(c))
            self.assertEqual((c / "visor.html").read_text(encoding="utf-8"), "<html>muy viejo</html>")

    def test_biblioteca_etiquetas_renombrar_y_borrar(self):
        c0 = _crear_lectura(self.salidas, self.convertidos, "L0", titulo="Primera", conv_nombre="conv_unica", etiquetas=["Tesis"])
        c1 = _crear_lectura(self.salidas, self.convertidos, "L1", titulo="Segunda", conv_nombre="conv_compartida")
        c2 = _crear_lectura(self.salidas, self.convertidos, "L2", titulo="Tercera", conv_nombre="conv_compartida")
        (c0 / "avance.json").write_text(json.dumps({"t": 754.2, "duracion": 1200, "terminada": False}), encoding="utf-8")
        (c0 / "notas.json").write_text(
            json.dumps({"notas": [{"id": "a"}, {"id": "b"}, {"id": "c", "borrada": True}]}),
            encoding="utf-8",
        )

        b, _ = self._make_bridge()
        payload = b.cargar_lecturas_sincrono()
        self.assertEqual(payload["total"], 3)
        l0 = next(x for x in payload["lecturas"] if x["id"] == "L0")
        self.assertEqual(l0["va"], "vas en 12:34")
        self.assertEqual(l0["idioma"], "ES")
        self.assertEqual(l0["progreso"], 63)
        self.assertEqual(l0["notas"], 2)
        self.assertIn("vas en 12:34", l0["meta"])
        self.assertIn("2 notas", l0["meta"])

        # Etiquetas: guarda sin duplicar tildes/mayúsculas
        r_etq = b.guardar_etiquetas_lectura(str(c0), ["Tesis", "tesis", "Por escuchar"])
        self.assertTrue(r_etq["ok"])
        self.assertEqual(r_etq["etiquetas"], ["Tesis", "Por escuchar"])
        en_disco = json.loads((c0 / "lectura.json").read_text(encoding="utf-8"))
        self.assertEqual(en_disco["etiquetas"], ["Tesis", "Por escuchar"])

        # Renombrar y volver al original con cadena vacía
        r_ren = b.renombrar_lectura(str(c0), "Nuevo título clínico")
        self.assertTrue(r_ren["ok"])
        self.assertEqual(r_ren["titulo"], "Nuevo título clínico")
        en_disco = json.loads((c0 / "lectura.json").read_text(encoding="utf-8"))
        self.assertEqual(en_disco["titulo_original"], "Primera")

        r_orig = b.renombrar_lectura(str(c0), "")
        self.assertTrue(r_orig["ok"])
        self.assertEqual(r_orig["titulo"], "Primera")

        # Borrado exclusivo borra lectura y conversión
        plan0 = b.plan_borrar_lectura(str(c0))
        self.assertTrue(plan0["ok"])
        self.assertTrue(any("conversión de MinerU" in ln for ln in plan0["lineas"]))
        self.assertTrue(b.confirmar_borrar_lectura(str(c0))["ok"])
        self.assertFalse(c0.exists())
        self.assertFalse((self.convertidos / "conv_unica").exists())

        # Borrado con conversión compartida conserva la conversión hasta borrar la última
        plan1 = b.plan_borrar_lectura(str(c1))
        self.assertTrue(any("se queda" in ln for ln in plan1["lineas"]))
        self.assertTrue(b.confirmar_borrar_lectura(str(c1))["ok"])
        self.assertFalse(c1.exists())
        self.assertTrue((self.convertidos / "conv_compartida").is_dir())

        self.assertTrue(b.confirmar_borrar_lectura(str(c2))["ok"])
        self.assertFalse((self.convertidos / "conv_compartida").exists())
        self.assertEqual(len(b.lecturas), 0)

    def test_llevar_al_celular_y_refresco_foco(self):
        c0 = _crear_lectura(self.salidas, self.convertidos, "incompleta", titulo="Incompleta")
        b, win = self._make_bridge()
        b.cargar_lecturas_sincrono()

        # Sin carpeta configurada pide elegirla
        r0 = b.llevar_al_celular(str(c0))
        self.assertTrue(r0.get("necesita_carpeta"))

        destino = self.base / "OneDrive - Prueba" / "Audiolector iPhone"
        destino.mkdir(parents=True)
        b.guardar_carpeta_celular(str(destino))

        # Con muestra real genera paquete .zip válido
        if MUESTRA.is_dir():
            r_ok = b.llevar_al_celular(str(MUESTRA), "Muestra")
            self.assertTrue(r_ok["ok"])
            limite = time.time() + 30
            while not any(e["tipo"] == "paquete" for e in win.eventos) and time.time() < limite:
                time.sleep(0.05)
            ev = next(e for e in win.eventos if e["tipo"] == "paquete")
            self.assertTrue(ev["datos"]["ok"], ev)
            zips = list(destino.glob("*.zip"))
            self.assertEqual(len(zips), 1)
            with zipfile.ZipFile(zips[0]) as zf:
                self.assertIn("paquete.json", zf.namelist())
                self.assertIn("audio.mp3", zf.namelist())

        # Con lectura incompleta notifica error sin romperse
        win.eventos.clear()
        r_err = b.llevar_al_celular(str(c0))
        self.assertTrue(r_err["ok"])
        limite = time.time() + 10
        while not any(e["tipo"] == "paquete" for e in win.eventos) and time.time() < limite:
            time.sleep(0.05)
        ev_err = next(e for e in win.eventos if e["tipo"] == "paquete")
        self.assertFalse(ev_err["datos"]["ok"])

        # Refresco por foco detecta cambios de avance.json y respeta throttle de 2 s
        win.eventos.clear()
        (c0 / "avance.json").write_text(json.dumps({"t": 95.0, "terminada": False}), encoding="utf-8")
        r_foco1 = b.al_volver_foco()
        self.assertFalse(r_foco1["omitido"])
        r_foco2 = b.al_volver_foco()
        self.assertTrue(r_foco2["omitido"])
        limite = time.time() + 5
        while not any(e["tipo"] == "lecturas" for e in win.eventos) and time.time() < limite:
            time.sleep(0.03)
        ev_lec = next(e for e in win.eventos if e["tipo"] == "lecturas")
        self.assertEqual(ev_lec["datos"]["lecturas"][0]["va"], "vas en 1:35")

    def test_instancia_unica_mutex_y_procesos(self):
        from ui_web.instancia_unica import CandadoInstanciaUnica
        from ui_web import app as web_app

        nombre = f"Local\\Audiolector_Test_{uuid.uuid4().hex}"
        primero = CandadoInstanciaUnica(nombre)
        segundo = CandadoInstanciaUnica(nombre)
        try:
            self.assertTrue(primero.adquirir())
            self.assertFalse(segundo.adquirir())

            # Un segundo proceso independiente también queda bloqueado mientras el primero viva
            sonda = (
                f"import sys; sys.path.insert(0, {str(RAIZ)!r}); "
                "from ui_web.instancia_unica import CandadoInstanciaUnica; "
                f"c = CandadoInstanciaUnica({nombre!r}); "
                "ok = c.adquirir(); print('OK' if ok else 'BLOQUEADO'); c.liberar()"
            )
            r_bloq = subprocess.run([sys.executable, "-c", sonda], capture_output=True, text=True, check=True)
            self.assertEqual(r_bloq.stdout.strip(), "BLOQUEADO")

            primero.liberar()
            r_libre = subprocess.run([sys.executable, "-c", sonda], capture_output=True, text=True, check=True)
            self.assertEqual(r_libre.stdout.strip(), "OK")
        finally:
            segundo.liberar()
            primero.liberar()

        # Cierre brusco (os._exit): Windows libera el mutex solo
        nombre_crash = f"Local\\Audiolector_Crash_{uuid.uuid4().hex}"
        crash = (
            f"import os, sys; sys.path.insert(0, {str(RAIZ)!r}); "
            "from ui_web.instancia_unica import CandadoInstanciaUnica; "
            f"c = CandadoInstanciaUnica({nombre_crash!r}); assert c.adquirir(); os._exit(0)"
        )
        subprocess.run([sys.executable, "-c", crash], check=True)
        despues = CandadoInstanciaUnica(nombre_crash)
        try:
            self.assertTrue(despues.adquirir())
        finally:
            despues.liberar()

        # Si ya está abierta, lanzar_web enfoca la ventana existente y no crea puente ni ventana
        falso_candado = mock.Mock()
        falso_candado.adquirir.return_value = False
        with (
            mock.patch.object(web_app, "CandadoInstanciaUnica", return_value=falso_candado),
            mock.patch.object(web_app, "enfocar_ventana_existente", return_value=True) as foco_mock,
            mock.patch.object(web_app, "AudiolectorBridge") as bridge_cls,
        ):
            web_app.lanzar_web()
            foco_mock.assert_called_once()
            bridge_cls.assert_not_called()

    def test_motor_onnx_licencias_y_workers(self):
        import motor_onnx as MO

        # Licencias offline accesibles desde el puente y opciones de motor/OCR
        b, _ = self._make_bridge()
        try:
            lic = b.obtener_licencias()
            self.assertTrue(lic["ok"])
            self.assertIn("GNU AGPL", lic["licencia"])
            self.assertIn("Kokoro-82M", lic["texto"])
            self.assertIn("PP-DocLayoutV3", lic["texto"])

            r_m = b.guardar_opcion("motor_pdf", "mineru")
            self.assertTrue(r_m["ok"])
            self.assertEqual(b.cfg["motor_pdf"], "mineru")
            r_o = b.guardar_opcion("idioma_ocr", "el")
            self.assertTrue(r_o["ok"])
            self.assertEqual(b.cfg["idioma_ocr"], "el")
            r_bad = b.guardar_opcion("motor_pdf", "inexistente")
            self.assertFalse(r_bad["ok"])
        finally:
            b.cerrar_limpio()

        # Despachador de comandos en modo fuente y modo congelado (.exe)
        with mock.patch.object(N, "FROZEN", False):
            cmd_l = N.comando_leer("doc.pdf", "--eventos")
            self.assertTrue(any("audiolector.py" in x for x in cmd_l))
            cmd_s = N.comando_servidor("--salidas", "s")
            self.assertTrue(any("servidor.py" in x for x in cmd_s))
        with mock.patch.object(N, "FROZEN", True):
            cmd_lf = N.comando_leer("doc.pdf", "--eventos")
            self.assertEqual(cmd_lf[1], "--worker-leer")
            cmd_sf = N.comando_servidor("--salidas", "s")
            self.assertEqual(cmd_sf[1], "--worker-servidor")

        # Estado de modelos y conversión .docx directa sin MinerU
        est = MO.estado_modelos(raiz=self.base / "modelos_vacios")
        self.assertFalse(est["listo"])
        self.assertGreater(est["mb_faltan"], 400)

        try:
            import docx

            doc_p = self.base / "prueba.docx"
            d = docx.Document()
            d.add_heading("Introducción clínica", level=1)
            d.add_paragraph("Este es un párrafo de prueba para el motor integrado de Audiolector.")
            d.save(str(doc_p))
            conv_dir, pdf_p, motor = MO.convertir_con_onnx(
                doc_p, self.convertidos, "prueba_docx", avisar=lambda *_: None
            )
            self.assertEqual(motor, "onnx-docx")
            self.assertIsNone(pdf_p)
            bloques = json.loads((conv_dir / "prueba_docx_content_list.json").read_text(encoding="utf-8"))
            self.assertEqual(len(bloques), 2)
            self.assertEqual(bloques[0].get("text_level"), 1)
        except ImportError:
            pass

        # Si el entorno tiene los modelos ONNX locales, prueba PDF + síntesis real sin PyTorch
        est_real = MO.estado_modelos()
        if est_real["listo"] and est_real["disponible_pdf"] and est_real["disponible_voz"]:
            import pymupdf

            pdf_p = self.base / "mini.pdf"
            doc = pymupdf.open()
            pg = doc.new_page()
            pg.insert_text((72, 90), "Resumen de prueba", fontsize=16)
            pg.insert_text(
                (72, 130),
                "La flexibilidad psicológica facilita la adaptación ante el malestar emocional.",
                fontsize=11,
            )
            doc.save(str(pdf_p))
            doc.close()

            conv_dir, pdf_out, motor = MO.convertir_con_onnx(
                pdf_p, self.convertidos, "mini", avisar=lambda *_: None
            )
            self.assertEqual(motor, "onnx")
            self.assertEqual(pdf_out, pdf_p.resolve())
            bloques = json.loads((conv_dir / "mini_content_list.json").read_text(encoding="utf-8"))
            texto_todo = " ".join(x.get("text", "") for x in bloques)
            self.assertIn("flexibilidad", texto_todo.lower())

            piezas = [{"tipo": "parrafo", "frases": [{"voz": "Hola, esta es una prueba en ONNX."}]}]
            audio, usadas, _t = MO.sintetizar_onnx(
                piezas,
                idioma="es",
                voz="ef_dora",
                acento="latino",
                velocidad=1.0,
                tope=0,
                trozos_fn=N.A.trozos,
                avisar=lambda *_: None,
            )
            self.assertGreater(len(audio), 12000)
            self.assertIn("ini", usadas[0]["frases"][0])
            self.assertGreater(usadas[0]["frases"][0]["fin"], usadas[0]["frases"][0]["ini"])

    def test_wifi_local_qr_y_descarga(self):
        import urllib.request
        from ui_web import wifi

        svg = wifi.qr_svg("http://192.168.1.50:50000/abc123/")
        self.assertTrue(svg.startswith("<svg ") and "</svg>" in svg)
        zp = self.base / "prueba (Audiolector).zip"
        zp.write_bytes(b"PK\x03\x04" + b"A" * 65536)
        b, _win = self._make_bridge()
        try:
            r = b.iniciar_wifi_local("", "Lectura Wi-Fi", ruta_zip=str(zp))
            self.assertTrue(r.get("ok"))
            fin = time.time() + 5.0
            while b._wifi is None and time.time() < fin:
                time.sleep(0.05)
            self.assertIsNotNone(b._wifi)
            srv = b._wifi
            op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            pag = op.open(f"http://127.0.0.1:{srv.puerto}/{srv.token}/", timeout=5).read().decode("utf-8")
            self.assertIn("Lectura Wi-Fi", pag)
            datos = op.open(f"http://127.0.0.1:{srv.puerto}/{srv.token}/descargar", timeout=5).read()
            self.assertEqual(len(datos), zp.stat().st_size)
            b.detener_wifi_local()
            self.assertIsNone(b._wifi)
        finally:
            b.cerrar_limpio()


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestAudiolectorUIWeb)
    resultado = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if resultado.wasSuccessful() else 1)
