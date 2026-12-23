# -*- coding: utf-8 -*-
"""Puente Python <-> JavaScript (`window.pywebview.api`) para Audiolector WebView2.

Toda la lógica de estado, subprocesos del motor, biblioteca de lecturas con
caché y firma rápida, muestras de voz y empaquetado para iPhone vive aquí,
desacoplada de la ventana para poder probarse con unittest sin abrir GUI.
"""
import json
import os
import subprocess
import sys
import threading
import time
import traceback
import wave
import webbrowser
import winsound
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ui_web import nucleo as N
from ui_web.nucleo import A


def _dialog_constant(webview_mod, modern_name: str, legacy_name: str):
    fd = getattr(webview_mod, "FileDialog", None)
    if fd is not None and hasattr(fd, modern_name):
        return getattr(fd, modern_name)
    return getattr(webview_mod, legacy_name)


def _normalize_dialog_result(result: Any) -> List[str]:
    if not result:
        return []
    if isinstance(result, (str, Path)):
        return [str(result)]
    return [str(x) for x in result if x]


class AudiolectorBridge:
    """API expuesta a JavaScript en `window.pywebview.api`."""

    def __init__(
        self,
        entrada: Optional[str] = None,
        abrir_al_terminar: bool = True,
        config_path: Optional[Path] = None,
        salidas_dir: Optional[Path] = None,
        convertidos_dir: Optional[Path] = None,
        registro_path: Optional[Path] = None,
        precargar_lecturas: bool = True,
        on_theme_change: Optional[Callable[[str], None]] = None,
        subprocess_popen: Optional[Callable[..., Any]] = None,
        winsound_mod: Any = None,
    ):
        self._window: Any = None
        self._lock = threading.RLock()
        self._io_lock = threading.Lock()
        self._visor_renombre_pend: Dict[str, str] = {}
        self._cerrando = False
        self._listo_js = False

        self.abrir_al_terminar = abrir_al_terminar
        self.forzar_conversion = False
        self._config_path = Path(config_path) if config_path is not None else N.CONFIG
        self._salidas = Path(salidas_dir) if salidas_dir is not None else A.SALIDAS
        self._convertidos = Path(convertidos_dir) if convertidos_dir is not None else A.CONVERTIDOS
        self._registro_path = Path(registro_path) if registro_path is not None else N.REGISTRO
        self._on_theme_change = on_theme_change
        self._popen = subprocess_popen or subprocess.Popen
        self._winsound = winsound_mod if winsound_mod is not None else winsound

        self.cfg = N.cargar_cfg(self._config_path)

        # Estado de la pestaña Leer
        self.estado = "vacio"  # vacio, elegido, trabajando, listo, problema
        self.entrada: Optional[Path] = None
        self.paginas: Optional[int] = None
        self.convertido = False
        self.pasos: Dict[str, Any] = {}
        self.plan: Optional[Dict[str, Any]] = None
        self.avance = 0.0
        self._inicio_avance: Optional[tuple] = None
        self.datos: Optional[Dict[str, Any]] = None
        self.problema: Optional[tuple] = None
        self.proceso: Any = None
        self.cancelado = False
        self.registro: List[str] = []
        self._ultimo_push_avance = 0.0

        # Muestras de voz
        self._sonando_idioma: Optional[str] = None
        self._timer_voz: Optional[threading.Timer] = None
        self._preparando_voz: Optional[str] = None

        # Biblioteca Mis lecturas (caché en memoria + firma rápida)
        self.lecturas: List[Dict[str, Any]] = []
        self._lecturas_cargadas = False
        self._refrescando_lecturas = False
        self._firma_lecturas: Optional[tuple] = None
        self._mirado_en = 0.0

        # Tareas en segundo plano
        self._paquete: Optional[Dict[str, Any]] = None
        self._wifi: Optional[Any] = None
        self._wifi_seq = 0
        self._notas_cel = False
        self._creando_acceso = False
        self._abriendo_visor: Optional[str] = None
        self._descarga_modelos: Optional[Dict[str, Any]] = None
        self._cancelar_descarga = False

        if entrada:
            self.seleccionar_ruta(entrada)
        if precargar_lecturas:
            self._lanzar_refresco_lecturas(forzar=True)

    def attach_window(self, window: Any) -> None:
        self._window = window

    def _anotar(self, texto: str) -> None:
        N.anotar(texto, registro=self._registro_path)

    def _push(self, tipo: str, datos: Any) -> None:
        win = self._window
        if win is None or self._cerrando or not self._listo_js:
            return
        try:
            payload = json.dumps({"tipo": tipo, "datos": datos}, ensure_ascii=False)
            win.evaluate_js(f"window.__audiolectorEvent && window.__audiolectorEvent({payload});")
        except Exception:
            pass

    # ------------------------------------------------------------------
    #  Serializadores de estado
    # ------------------------------------------------------------------
    def _nube(self) -> str:
        carpeta = self.cfg.get("carpeta_celular")
        return (N.nube_de(carpeta) if carpeta else None) or "Google Drive"

    def _paso_activo(self) -> Optional[str]:
        for clave, _ in reversed(N.PASOS):
            if self.pasos.get(clave, ("",))[0] == "empieza":
                return clave
        return None

    def _avance_total(self) -> float:
        convertir = self.pasos.get("convertir", ("",))[0]
        con_conversion = convertir in ("empieza", "listo")
        ini, fin = (0.15, 0.95) if con_conversion else (0.0, 0.95)
        activo = self._paso_activo()
        if activo == "convertir":
            return 0.04
        if activo == "voz":
            return ini + (fin - ini) * self.avance
        if activo == "visor" or self.pasos.get("visor", ("",))[0] == "listo":
            return 0.97
        return ini if self.pasos.get("voz") else 0.0

    def _texto_avance(self) -> str:
        if self.avance <= 0:
            return "Cargando la voz..."
        texto = f"{int(self.avance * 100)} %"
        if self._inicio_avance and 0.03 < self.avance < 1:
            t0, p0 = self._inicio_avance
            hecho = self.avance - p0
            if hecho > 0.01 and time.time() - t0 > 4:
                falta = (time.time() - t0) / hecho * (1 - self.avance)
                texto += (
                    " · faltan unos " + N.minutos_texto(falta)
                    if falta >= 50
                    else " · falta menos de un minuto"
                )
        return texto

    def _estimacion_elegido(self) -> str:
        prueba = self.cfg.get("cuanto") == "prueba"
        minutos = (0 if self.convertido else 2) + (1 if prueba else (self.paginas or 10) * 0.8)
        minutos = max(1, round(minutos))
        unos = "1 minuto" if minutos == 1 else f"{minutos} minutos"
        if prueba:
            return f"Una prueba: lista en unos {unos}."
        return f"Todo el documento: unos {unos} de trabajo."

    def _estado_leer(self) -> Dict[str, Any]:
        with self._lock:
            entrada_info = None
            if self.entrada is not None:
                es_dir = self.entrada.is_dir()
                if es_dir:
                    detalle = "Carpeta ya convertida por MinerU"
                    if self.paginas:
                        detalle += f" · {self.paginas} páginas"
                else:
                    tipo = self.entrada.suffix.lower().lstrip(".").upper()
                    detalle = f"{tipo} de {self.paginas} páginas" if self.paginas else tipo
                entrada_info = {
                    "ruta": str(self.entrada),
                    "nombre": self.entrada.name,
                    "es_carpeta": es_dir,
                    "paginas": self.paginas,
                    "detalle": detalle,
                    "convertido": self.convertido,
                }

            activo = self._paso_activo()
            pasos_lista = []
            for clave, titulo in N.PASOS:
                est, det = (self.pasos.get(clave) or ("cola", ""))[:2]
                if est in ("listo", "omitido"):
                    texto_det = det or "Listo"
                elif est == "empieza":
                    texto_det = self._texto_avance() if clave == "voz" else (det or "Un momento...")
                else:
                    texto_det = "En cola"
                pasos_lista.append(
                    {
                        "clave": clave,
                        "titulo": titulo,
                        "estado": est,
                        "detalle": texto_det,
                        "activo": clave == activo,
                    }
                )

            plan_texto = "Revisando el documento..."
            plan_saltos = None
            if self.plan:
                voz = N.NOMBRE_VOZ.get(self.plan.get("voz"), self.plan.get("voz", ""))
                idioma = "español" if self.plan.get("idioma") == "es" else "inglés"
                cuanto = (
                    "Será una prueba de unos " + N.minutos_texto(self.plan["segundos"])
                    if self.cfg.get("cuanto") == "prueba"
                    else "Saldrán unos " + N.minutos_texto(self.plan["segundos"]) + " de audio"
                )
                plan_texto = f"Está en {idioma}: lo lee {voz}. {cuanto}."
                plan_saltos = self.plan.get("saltos")

            datos_info = None
            if self.datos:
                d = self.datos
                voz = N.NOMBRE_VOZ.get(d.get("voz"), d.get("voz", ""))
                idioma = "en español" if d.get("idioma") == "es" else "en inglés"
                meta = f"{N.duracion_corta(d.get('duracion', 0))} de audio · lo lee {voz}, {idioma}"
                if d.get("prueba"):
                    meta += " · prueba"
                mp3 = Path(d["mp3"]) if d.get("mp3") else None
                mp3_peso = N.megas(mp3.stat().st_size) if (mp3 and mp3.exists()) else ""
                salida = Path(d["salida"]) if d.get("salida") else None
                datos_info = {
                    "titulo": d.get("titulo_bonito") or d.get("titulo", ""),
                    "meta": meta,
                    "visor": str(d["visor"]) if d.get("visor") else None,
                    "mp3": str(mp3) if mp3 else None,
                    "mp3_nombre": mp3.name if mp3 else "",
                    "mp3_peso": mp3_peso,
                    "informe": str(d["informe"]) if d.get("informe") else None,
                    "salida": str(salida) if salida else None,
                    "salida_carpeta_bonita": N.ruta_bonita(salida.parent) if salida else "",
                    "saltos": d.get("saltos") or {},
                }

            problema_info = None
            if self.problema:
                tipo_p, texto_p = self.problema
                if tipo_p == "falla":
                    titulo_p, resto_p = "Algo falló por dentro", texto_p
                else:
                    titulo_p, _, resto_p = texto_p.partition(". ")
                    titulo_p = titulo_p.rstrip(".")
                problema_info = {"titulo": titulo_p, "resto": resto_p}

            nombres_paso = {
                "convertir": "Analizando el documento",
                "voz": "Generando el audio",
                "visor": "Armando el visor",
            }
            numero_paso = [c for c, _ in N.PASOS].index(activo) + 1 if activo else 1
            pie_trabajando_titulo = (
                "Cancelando..." if self.cancelado else nombres_paso.get(activo, "Empezando...")
            )

            return {
                "estado": self.estado,
                "entrada": entrada_info,
                "estimacion": self._estimacion_elegido() if self.estado == "elegido" else "",
                "pasos": pasos_lista,
                "paso_activo": activo,
                "paso_numero": numero_paso,
                "pie_trabajando_titulo": pie_trabajando_titulo,
                "avance": self.avance,
                "avance_total": self._avance_total(),
                "texto_avance": self._texto_avance(),
                "cancelado": self.cancelado,
                "plan_texto": plan_texto,
                "plan_saltos": plan_saltos,
                "datos": datos_info,
                "problema": problema_info,
                "nube": self._nube(),
                "paquete_activo": self._paquete is not None,
                "voz_sonando": self._sonando_idioma,
                "voz_preparando": self._preparando_voz,
            }

    def _payload_lecturas(self) -> Dict[str, Any]:
        with self._lock:
            lecs = list(self.lecturas)
            cargadas = self._lecturas_cargadas
            paq = dict(self._paquete) if self._paquete else None
        serializadas = [N.serializar_lectura(d) for d in lecs]
        peso_total = sum(int(d.get("peso") or 0) for d in lecs)
        return {
            "cargadas": cargadas,
            "lecturas": serializadas,
            "todas_etiquetas": N.todas_las_etiquetas(lecs),
            "total": len(lecs),
            "peso_total": peso_total,
            "peso_total_texto": N.megas(peso_total),
            "ruta_salidas": N.ruta_bonita(self._salidas),
            "paquete_titulo": (paq.get("titulo") or paq.get("documento") or "la lectura") if paq else None,
        }

    def _estado_modelos(self) -> Dict[str, Any]:
        if N.MO is None:
            base = {
                "carpeta": "",
                "listo": False,
                "voz_listo": False,
                "pdf_listo": False,
                "disponible_voz": False,
                "disponible_pdf": False,
                "mineru_disponible": False,
                "mb_total": 0.0,
                "mb_faltan": 0.0,
                "faltan": [],
                "listos": [],
            }
        else:
            base = N.MO.estado_modelos()
        with self._lock:
            desc = dict(self._descarga_modelos) if self._descarga_modelos else None
        base["descargando"] = bool(desc and desc.get("activo"))
        base["descarga_progreso"] = float(desc.get("progreso", 0.0)) if desc else 0.0
        base["descarga_archivo"] = str(desc.get("archivo", "")) if desc else ""
        base["descarga_error"] = str(desc.get("error", "")) if desc else ""
        return base

    def _estado_ajustes(self) -> Dict[str, Any]:
        carpeta = self.cfg.get("carpeta_celular") or ""
        return {
            "tema": self.cfg.get("tema", "sistema"),
            "tema_efectivo": N.tema_efectivo(self.cfg),
            "motor_pdf": self.cfg.get("motor_pdf", "auto"),
            "idioma_ocr": self.cfg.get("idioma_ocr", "latin"),
            "modelos": self._estado_modelos(),
            "frozen": N.FROZEN,
            "carpeta_celular": carpeta,
            "carpeta_celular_corta": N.ruta_corta(carpeta) if carpeta else "",
            "nube": self._nube(),
            "direccion_celular": N.DIRECCION_CELULAR,
            "version": N.VERSION,
            "licencia": N.LICENCIA,
            "autor": N.AUTOR,
            "autor_filiacion": N.AUTOR_FILIACION,
            "cita_apa": N.CITA_APA,
            "credito": N.CREDITO,
            "registro_ruta": str(self._registro_path),
        }

    # ------------------------------------------------------------------
    #  Estado inicial y preferencias
    # ------------------------------------------------------------------
    def get_initial_state(self) -> Dict[str, Any]:
        with self._lock:
            self._listo_js = True
        return {
            "cfg": dict(self.cfg),
            "tema_efectivo": N.tema_efectivo(self.cfg),
            "voces": {
                k: [{"clave": c, "texto": t} for c, t in lista]
                for k, lista in N.VOCES.items()
            },
            "acentos": [{"clave": c, "texto": t} for c, t in N.ACENTOS],
            "cuanto": [{"clave": c, "texto": t} for c, t in N.CUANTO],
            "temas": [{"clave": c, "texto": t} for c, t in N.TEMAS],
            "motores_pdf": [{"clave": c, "texto": t} for c, t in N.MOTORES_PDF],
            "idiomas_ocr": [{"clave": c, "texto": t} for c, t in N.IDIOMAS_OCR],
            "filtros": [{"clave": c, "texto": t} for c, t in N.FILTROS],
            "que_se_salta": [
                {"icono": ic, "titulo": t, "detalle": det} for ic, t, det in N.QUE_SE_SALTA
            ],
            "largo_etiqueta": N.LARGO_ETIQUETA,
            "largo_nombre": A.LARGO_NOMBRE,
            "leer": self._estado_leer(),
            "lecturas": self._payload_lecturas(),
            "ajustes": self._estado_ajustes(),
            "registro": list(self.registro),
        }

    def guardar_opcion(self, clave: str, valor: str) -> Dict[str, Any]:
        permitidas = {
            "voz_es": {c for c, _ in N.VOCES["es"]},
            "voz_en": {c for c, _ in N.VOCES["en"]},
            "acento": {c for c, _ in N.ACENTOS},
            "cuanto": {c for c, _ in N.CUANTO},
            "tema": {c for c, _ in N.TEMAS},
            "motor_pdf": {c for c, _ in N.MOTORES_PDF},
            "idioma_ocr": {c for c, _ in N.IDIOMAS_OCR},
        }
        if clave not in permitidas or valor not in permitidas[clave]:
            return {"ok": False, "error": "Opción no válida."}
        with self._lock:
            self.cfg[clave] = valor
            N.guardar_cfg(self.cfg, self._config_path)
        if clave in ("voz_es", "voz_en", "acento"):
            self.detener_voz()
        tema_eff = N.tema_efectivo(self.cfg)
        if clave == "tema" and self._on_theme_change:
            try:
                self._on_theme_change(tema_eff)
            except Exception:
                pass
        return {
            "ok": True,
            "cfg": dict(self.cfg),
            "tema_efectivo": tema_eff,
            "leer": self._estado_leer(),
            "ajustes": self._estado_ajustes(),
        }

    # ------------------------------------------------------------------
    #  Pestaña Leer: elegir, soltar, muestras de voz, convertir
    # ------------------------------------------------------------------
    def elegir_documento(self) -> Dict[str, Any]:
        if self.estado == "trabajando":
            return {"ok": False, "error": "Hay una lectura en curso."}
        if self._window is None:
            return {"ok": False, "error": "Sin ventana activa."}
        import webview

        inicial = self.cfg.get("ultima_carpeta") or ""
        if inicial and not Path(inicial).is_dir():
            inicial = ""
        file_types = (
            "Documentos (*.pdf;*.docx;*.pptx;*.xlsx;*.png;*.jpg;*.jpeg)",
            "PDF (*.pdf)",
            "Todos los archivos (*.*)",
        )
        dlg = _dialog_constant(webview, "OPEN", "OPEN_DIALOG")
        res = self._window.create_file_dialog(
            dlg, directory=inicial, allow_multiple=False, file_types=file_types
        )
        rutas = _normalize_dialog_result(res)
        if not rutas:
            return {"ok": True, "cancelado": True}
        return self.seleccionar_ruta(rutas[0])

    def elegir_carpeta(self) -> Dict[str, Any]:
        if self.estado == "trabajando":
            return {"ok": False, "error": "Hay una lectura en curso."}
        if self._window is None:
            return {"ok": False, "error": "Sin ventana activa."}
        import webview

        inicial = self.cfg.get("ultima_carpeta") or ""
        if inicial and not Path(inicial).is_dir():
            inicial = ""
        dlg = _dialog_constant(webview, "FOLDER", "FOLDER_DIALOG")
        res = self._window.create_file_dialog(dlg, directory=inicial)
        rutas = _normalize_dialog_result(res)
        if not rutas:
            return {"ok": True, "cancelado": True}
        return self.seleccionar_ruta(rutas[0])

    def seleccionar_ruta(self, ruta: str) -> Dict[str, Any]:
        if self.estado == "trabajando":
            return {"ok": False, "titulo": N.TITULO, "error": "Espera a que termine la lectura en curso."}
        p = Path(str(ruta).strip().strip('"'))
        if p.is_dir():
            if not any(p.glob("*_content_list.json")):
                return {
                    "ok": False,
                    "titulo": "Esa carpeta no sirve",
                    "error": (
                        "Esa carpeta no es de un documento convertido por MinerU.\n\n"
                        "Si lo que tienes es el PDF, usa «Elegir documento...» y yo lo convierto."
                    ),
                }
        elif not (p.is_file() and p.suffix.lower() in A.DOCUMENTOS):
            return {
                "ok": False,
                "titulo": "Ese archivo no sirve",
                "error": (
                    "Sirven PDF, Word, PowerPoint, Excel e imágenes, o la carpeta de un documento "
                    "ya convertido por MinerU."
                ),
            }
        paginas = N.contar_paginas(p)
        convertido = N.ya_convertido(p, convertidos=self._convertidos) and not self.forzar_conversion
        with self._lock:
            self.entrada = p
            self.paginas = paginas
            self.convertido = convertido
            self.cfg["ultima_carpeta"] = str(p.parent)
            N.guardar_cfg(self.cfg, self._config_path)
            self.estado = "elegido"
            self.problema = None
        leer = self._estado_leer()
        self._push("leer", leer)
        return {"ok": True, "leer": leer}

    def soltar_rutas(self, rutas: List[str]) -> Dict[str, Any]:
        if not rutas or self.estado == "trabajando":
            return {"ok": False}
        self._push("cambiar_pestana", {"pestana": "leer"})
        res = self.seleccionar_ruta(rutas[0])
        if not res.get("ok") and res.get("error"):
            self._push("aviso", {"titulo": res.get("titulo") or N.TITULO, "mensaje": res["error"]})
        return res

    def otro_documento(self) -> Dict[str, Any]:
        if self.estado == "trabajando":
            return {"ok": False, "error": "Hay una lectura en curso."}
        with self._lock:
            self.estado = "vacio"
            self.entrada = None
            self.paginas = None
            self.convertido = False
            self.datos = None
            self.problema = None
        leer = self._estado_leer()
        self._push("leer", leer)
        return {"ok": True, "leer": leer}

    # --- muestras de voz ---
    def oir_voz(self, idioma: str) -> Dict[str, Any]:
        if idioma not in ("es", "en"):
            return {"ok": False}
        with self._lock:
            if self._sonando_idioma == idioma:
                self.detener_voz()
                return {"ok": True, "estado": "detenido", "leer": self._estado_leer()}
            if self._preparando_voz == idioma:
                return {"ok": True, "estado": "preparando", "leer": self._estado_leer()}
        self.detener_voz()
        voz = self.cfg["voz_" + idioma]
        acento = self.cfg["acento"]
        ruta = A.archivo_de_muestra(voz, acento)
        if ruta.is_file():
            self._sonar_muestra(ruta, idioma)
            return {"ok": True, "estado": "sonando", "leer": self._estado_leer()}

        with self._lock:
            self._preparando_voz = idioma
        self._push("leer", self._estado_leer())

        def trabajo():
            try:
                r = subprocess.run(
                    N.comando_leer(
                        str(A.MUESTRAS),
                        "--muestras-voz",
                        f"{voz}:{acento}",
                    ),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=N.SIN_CONSOLA,
                    timeout=600,
                )
                error = "" if r.returncode == 0 else (r.stderr or r.stdout)[-600:]
            except (OSError, subprocess.SubprocessError) as e:
                error = str(e)
            with self._lock:
                if self._preparando_voz == idioma:
                    self._preparando_voz = None
            if ruta.is_file():
                self._sonar_muestra(ruta, idioma)
            else:
                self._anotar("no se grabó la muestra de voz:\n" + error)
                self._push("leer", self._estado_leer())
                self._push(
                    "aviso",
                    {
                        "titulo": N.TITULO,
                        "mensaje": (
                            "No pude preparar la muestra de esa voz. Si es la primera vez que la usas, "
                            "el motor necesita internet para bajarla (medio mega)."
                        ),
                    },
                )

        threading.Thread(target=trabajo, daemon=True, name="muestra-voz").start()
        return {"ok": True, "estado": "preparando", "leer": self._estado_leer()}

    def _sonar_muestra(self, ruta: Path, idioma: str) -> None:
        try:
            with wave.open(str(ruta)) as w:
                seg = w.getnframes() / max(1, w.getframerate())
            self._winsound.PlaySound(
                str(ruta),
                self._winsound.SND_FILENAME | self._winsound.SND_ASYNC | self._winsound.SND_NODEFAULT,
            )
        except (OSError, RuntimeError, wave.Error) as e:
            self._anotar(f"no sonó la muestra: {e}")
            self._push("leer", self._estado_leer())
            return
        with self._lock:
            self._sonando_idioma = idioma
            if self._timer_voz is not None:
                self._timer_voz.cancel()
            t = threading.Timer(seg + 0.3, self._fin_muestra, args=(idioma,))
            t.daemon = True
            self._timer_voz = t
            t.start()
        self._push("leer", self._estado_leer())

    def _fin_muestra(self, idioma: str) -> None:
        with self._lock:
            if self._sonando_idioma != idioma:
                return
            self._sonando_idioma = None
            self._timer_voz = None
        self._push("leer", self._estado_leer())

    def detener_voz(self) -> Dict[str, Any]:
        cambio = False
        with self._lock:
            if self._timer_voz is not None:
                self._timer_voz.cancel()
                self._timer_voz = None
            if self._sonando_idioma is not None:
                self._sonando_idioma = None
                cambio = True
        try:
            self._winsound.PlaySound(None, 0)
        except Exception:
            pass
        if cambio:
            self._push("leer", self._estado_leer())
        return {"ok": True}

    # --- conversión / lectura ---
    def empezar(self) -> Dict[str, Any]:
        with self._lock:
            if self.estado != "elegido" or self.proceso is not None or self.entrada is None:
                return {"ok": False, "error": "Primero elige un documento."}
            orden = N.comando_leer(
                str(self.entrada),
                "--eventos",
                "--voz-es",
                self.cfg["voz_es"],
                "--voz-en",
                self.cfg["voz_en"],
                "--acento",
                self.cfg["acento"],
                "--motor-pdf",
                self.cfg.get("motor_pdf", "auto"),
                "--idioma-ocr",
                self.cfg.get("idioma_ocr", "latin"),
            )
            if self.cfg["cuanto"] == "prueba":
                orden += ["--minutos", "3"]
            if self.forzar_conversion:
                orden.append("--sin-reusar")
            self.pasos = {}
            self.plan = None
            self.datos = None
            self.problema = None
            self.avance = 0.0
            self._inicio_avance = None
            self.cancelado = False
            self.registro = []
            try:
                proc = self._popen(
                    orden,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    cwd=str(N.AQUI),
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=N.SIN_CONSOLA,
                )
            except OSError as e:
                self.problema = ("falla", f"No pude arrancar el motor de voz ({e}).")
                self.estado = "problema"
                leer = self._estado_leer()
                self._push("leer", leer)
                return {"ok": False, "leer": leer}
            self.proceso = proc
            self.estado = "trabajando"
            tipo = "carpeta" if self.entrada.is_dir() else self.entrada.suffix.lower()
            self._anotar(
                f"empieza: {tipo}, {self.cfg['voz_es']}/{self.cfg['voz_en']}, "
                f"{self.cfg['acento']}, {self.cfg['cuanto']}"
            )
        self.detener_voz()
        leer = self._estado_leer()
        self._push("leer", leer)
        threading.Thread(target=self._escuchar, args=(proc,), daemon=True, name="motor-audiolector").start()
        return {"ok": True, "leer": leer}

    def _escuchar(self, proceso: Any) -> None:
        try:
            for linea in proceso.stdout:
                linea = linea.rstrip("\r\n")
                evento = None
                if linea.startswith("{"):
                    try:
                        evento = json.loads(linea)
                    except ValueError:
                        evento = None
                if not (isinstance(evento, dict) and "t" in evento):
                    evento = {"t": "texto", "v": linea}
                self._procesar_evento_motor(evento)
        except Exception:
            self._anotar("error leyendo salida del motor:\n" + traceback.format_exc())
        codigo = proceso.wait()
        self._al_fin_motor(proceso, codigo)

    def _procesar_evento_motor(self, evento: Dict[str, Any]) -> None:
        t = evento.get("t")
        if t == "texto":
            linea = str(evento.get("v", ""))
            if linea.strip():
                with self._lock:
                    self.registro.append(linea)
                self._push("registro_linea", {"linea": linea})
        elif t == "paso":
            with self._lock:
                self.pasos[evento["paso"]] = (evento["estado"], evento.get("detalle", ""))
            if self.estado == "trabajando":
                self._push("leer", self._estado_leer())
        elif t == "plan":
            with self._lock:
                self.plan = evento
            if self.estado == "trabajando":
                self._push("leer", self._estado_leer())
        elif t == "avance":
            ahora = time.perf_counter()
            with self._lock:
                self.avance = float(evento.get("v", 0))
                if self._inicio_avance is None:
                    self._inicio_avance = (time.time(), self.avance)
                debe_enviar = (ahora - self._ultimo_push_avance) >= 0.12 or self.avance >= 0.99
                if debe_enviar:
                    self._ultimo_push_avance = ahora
            if self.estado == "trabajando" and debe_enviar:
                self._push("leer", self._estado_leer())
        elif t == "listo":
            datos = dict(evento)
            for clave in ("visor", "mp3", "informe", "salida"):
                if datos.get(clave):
                    datos[clave] = Path(datos[clave])
            with self._lock:
                self.datos = datos
                self.estado = "listo"
            self._anotar(
                f"listo: {datos.get('duracion', 0):.0f} s de audio en {datos.get('tardo', 0):.0f} s"
            )
            self._push("leer", self._estado_leer())
            self._lanzar_refresco_lecturas(forzar=True)
            if self.abrir_al_terminar and datos.get("visor"):
                self.abrir_lectura(str(datos["visor"]))
        elif t == "problema":
            msg = str(evento.get("v", ""))
            with self._lock:
                self.problema = ("aviso", msg)
                self.estado = "problema"
            self._anotar("problema: " + msg)
            self._push("leer", self._estado_leer())
        elif t == "falla":
            traza = str(evento.get("v", ""))
            if traza.strip():
                with self._lock:
                    self.registro.append(traza)
                self._push("registro_linea", {"linea": traza})
            resumen = traza.strip().splitlines()[-1] if traza.strip() else "Error sin detalle."
            with self._lock:
                self.problema = ("falla", resumen)
                self.estado = "problema"
            self._anotar("falla:\n" + traza)
            self._push("leer", self._estado_leer())
        else:
            linea = json.dumps(evento, ensure_ascii=False, default=str)
            with self._lock:
                self.registro.append(linea)
            self._push("registro_linea", {"linea": linea})

    def _al_fin_motor(self, proceso: Any, codigo: int) -> None:
        with self._lock:
            if proceso is not self.proceso:
                return
            self.proceso = None
            if self.estado != "trabajando":
                return
            if self.cancelado:
                self.estado = "elegido"
                leer = self._estado_leer()
                leer["nota_pie"] = "Cancelado. Puedes volver a empezar cuando quieras."
                self._push("leer", leer)
                return
            self.problema = ("falla", f"El motor se cerró sin terminar (código {codigo}).")
            self.estado = "problema"
        self._anotar(f"el motor se cerró sin terminar: código {codigo}")
        self._push("leer", self._estado_leer())

    def cancelar(self) -> Dict[str, Any]:
        with self._lock:
            if self.estado != "trabajando" or self.cancelado:
                return {"ok": False}
            self.cancelado = True
            proc = self.proceso
        self._anotar("cancelado")
        leer = self._estado_leer()
        self._push("leer", leer)
        threading.Thread(target=N.matar, args=(proc,), daemon=True, name="cancelar-motor").start()
        return {"ok": True, "leer": leer}

    def esta_trabajando(self) -> bool:
        with self._lock:
            return self.estado == "trabajando"

    # ------------------------------------------------------------------
    #  Pestaña Mis lecturas (caché instantánea + refresco asíncrono)
    # ------------------------------------------------------------------
    def _lanzar_refresco_lecturas(self, forzar: bool = False) -> None:
        with self._lock:
            if self._refrescando_lecturas and not forzar:
                return
            self._refrescando_lecturas = True

        def trabajo():
            try:
                firma = N.firma_salidas(self._salidas)
                with self._lock:
                    cambio = forzar or (not self._lecturas_cargadas) or (firma != self._firma_lecturas)
                if not cambio:
                    return
                lecs = N.buscar_lecturas(self._salidas)
                firma_final = N.firma_salidas(self._salidas)
                with self._lock:
                    self.lecturas = lecs
                    self._lecturas_cargadas = True
                    self._firma_lecturas = firma_final
                self._push("lecturas", self._payload_lecturas())
            finally:
                with self._lock:
                    self._refrescando_lecturas = False

        threading.Thread(target=trabajo, daemon=True, name="refrescar-lecturas").start()

    def cargar_lecturas_sincrono(self) -> Dict[str, Any]:
        """Carga síncrona directa (útil en pruebas o tras una modificación local)."""
        lecs = N.buscar_lecturas(self._salidas)
        firma = N.firma_salidas(self._salidas)
        with self._lock:
            self.lecturas = lecs
            self._lecturas_cargadas = True
            self._firma_lecturas = firma
        return self._payload_lecturas()

    def obtener_lecturas(self, forzar: bool = False) -> Dict[str, Any]:
        """Devuelve de inmediato lo cacheado y comprueba disco + notas iPhone en segundo plano."""
        payload = self._payload_lecturas()
        self._lanzar_refresco_lecturas(forzar=forzar)
        self.intercambiar_notas_bg()
        return payload

    def al_volver_foco(self) -> Dict[str, Any]:
        """Llamado al volver del navegador: revisa notas y firma sin bloquear la UI."""
        ahora = time.time()
        with self._lock:
            if ahora - self._mirado_en < 2.0:
                return {"ok": True, "omitido": True}
            self._mirado_en = ahora
        self.intercambiar_notas_bg()
        self._lanzar_refresco_lecturas(forzar=False)
        return {"ok": True, "omitido": False}

    def intercambiar_notas_bg(self) -> None:
        """Sincroniza notas con el iPhone completamente en hilo de fondo (incluido Google Drive)."""
        with self._lock:
            carpeta = self.cfg.get("carpeta_celular")
            if self._notas_cel or not carpeta:
                return
            self._notas_cel = True

        def trabajo():
            try:
                destino = Path(carpeta)
                if not destino.is_dir():
                    return
                juntadas, escritas = N.intercambiar_notas(destino, salidas=self._salidas)
                if juntadas or escritas:
                    self._anotar(
                        f"notas del iPhone: {juntadas} juntadas; {escritas} archivos del PC al día"
                    )
                if juntadas:
                    self._lanzar_refresco_lecturas(forzar=True)
            except Exception:
                self._anotar(
                    "notas del iPhone: falló\n" + traceback.format_exc().replace(str(carpeta), "<carpeta>")
                )
            finally:
                with self._lock:
                    self._notas_cel = False

        threading.Thread(target=trabajo, daemon=True, name="notas-iphone").start()

    def _buscar_en_cache(self, carpeta_o_visor: str) -> Optional[Dict[str, Any]]:
        objetivo = Path(carpeta_o_visor).resolve()
        with self._lock:
            for d in self.lecturas:
                if Path(d["carpeta"]).resolve() == objetivo or Path(d["visor"]).resolve() == objetivo:
                    return d
        return None

    def abrir_lectura(self, ruta_visor_o_carpeta: str) -> Dict[str, Any]:
        """Abre el visor en el navegador (via servidor local) en un hilo sin congelar la UI."""
        p = Path(ruta_visor_o_carpeta)
        visor = p / "visor.html" if p.is_dir() else p
        if not visor.is_file():
            return {"ok": False, "error": f"No encontré {visor.name}."}

        def trabajo():
            try:
                if visor.parent.resolve().parent == self._salidas.resolve():
                    A.poner_al_dia(visor.parent)
                    base = N.asegurar_servidor(self._salidas)
                    if base and webbrowser.open(N.direccion_de_lectura(base, visor.parent)):
                        return
                N.abrir_en_sistema(visor)
            except OSError as e:
                self._push("aviso", {"titulo": N.TITULO, "mensaje": f"No pude abrir {visor.name}: {e}"})

        threading.Thread(target=trabajo, daemon=True, name="abrir-visor").start()
        return {"ok": True}

    def abrir_archivo(self, ruta: str) -> Dict[str, Any]:
        p = Path(ruta)
        try:
            N.abrir_en_sistema(p)
            return {"ok": True}
        except OSError as e:
            return {"ok": False, "error": f"No pude abrir {p.name}: {e}"}

    def mostrar_en_carpeta(self, ruta: str) -> Dict[str, Any]:
        p = Path(ruta)
        if p.is_dir():
            d = self._buscar_en_cache(ruta)
            objetivo = (d.get("mp3") or d["visor"]) if d else (p / "visor.html")
        else:
            objetivo = p
        ok = N.mostrar_en_carpeta(objetivo)
        return {"ok": ok}

    def abrir_salidas(self) -> Dict[str, Any]:
        try:
            self._salidas.mkdir(parents=True, exist_ok=True)
            N.abrir_en_sistema(self._salidas)
            return {"ok": True}
        except OSError as e:
            return {"ok": False, "error": str(e)}

    # --- etiquetas, renombrar, borrar ---
    def guardar_etiquetas_lectura(self, carpeta: str, etiquetas: List[str]) -> Dict[str, Any]:
        d = self._buscar_en_cache(carpeta)
        if d is None:
            return {"ok": False, "error": "No encontré esa lectura."}
        try:
            with self._io_lock:
                guardadas = N.guardar_etiquetas(d, etiquetas)
        except OSError as e:
            return {"ok": False, "error": f"No pude guardar las etiquetas: {e}"}
        with self._lock:
            self._firma_lecturas = N.firma_salidas(self._salidas)
        payload = self._payload_lecturas()
        return {"ok": True, "etiquetas": guardadas, "lecturas": payload}

    def renombrar_lectura(self, carpeta: str, nuevo_nombre: str) -> Dict[str, Any]:
        d = self._buscar_en_cache(carpeta)
        if d is None:
            return {"ok": False, "error": "No encontré esa lectura."}
        respaldo = {
            k: d[k]
            for k in (
                "titulo",
                "titulo_original",
                "documento",
                "voz",
                "idioma",
                "duracion",
                "tramo",
                "prueba",
                "fecha",
                "etiquetas",
                "saltos",
                "conversion",
            )
            if k in d
        }
        carpeta_path = Path(d["carpeta"])
        try:
            with self._io_lock:
                # 1. Guarda lectura.json al instante (< 2 ms) de forma atómica
                titulo_final = A.renombrar(
                    carpeta_path, nuevo_nombre, respaldo=respaldo, actualizar_visor=False
                )
        except OSError as e:
            return {"ok": False, "error": f"No pude cambiar el nombre: {e}"}
        # Re-lee únicamente esa lectura para actualizar titulo_original si aplica.
        actualizada = N.leer_lectura(carpeta_path)
        with self._lock:
            if actualizada is not None:
                for i, item in enumerate(self.lecturas):
                    if item is d:
                        self.lecturas[i] = actualizada
                        break
            else:
                d["titulo"] = titulo_final
            self._firma_lecturas = N.firma_salidas(self._salidas)
            # 2. Actualiza visor_datos.json y visor.html (puede pesar >100 MB) en segundo plano
            clave = str(carpeta_path.resolve())
            ya_pendiente = clave in self._visor_renombre_pend
            self._visor_renombre_pend[clave] = titulo_final
        if not ya_pendiente:
            threading.Thread(
                target=self._renombrar_visor_bg,
                args=(carpeta_path, clave),
                daemon=True,
                name="renombrar-visor",
            ).start()
        payload = self._payload_lecturas()
        return {"ok": True, "titulo": titulo_final, "lecturas": payload}

    def _renombrar_visor_bg(self, carpeta_path: Path, clave: str) -> None:
        while True:
            with self._lock:
                titulo = self._visor_renombre_pend.get(clave)
            if titulo is None:
                return
            try:
                with self._io_lock:
                    A.renombrar_visor(carpeta_path, titulo)
            except Exception as e:
                self._anotar(f"no se pudo actualizar el visor al renombrar: {e}")
            with self._lock:
                if self._visor_renombre_pend.get(clave) == titulo:
                    self._visor_renombre_pend.pop(clave, None)
                    return

    def plan_borrar_lectura(self, carpeta: str) -> Dict[str, Any]:
        if self.estado == "trabajando":
            return {"ok": False, "error": "Espera a que termine la lectura en curso para borrar."}
        d = self._buscar_en_cache(carpeta)
        if d is None:
            return {"ok": False, "error": "No encontré esa lectura."}
        plan = N.que_borrar(d, self.lecturas, salidas=self._salidas, convertidos=self._convertidos)
        if plan is None:
            return {
                "ok": False,
                "error": "Esta lectura no está en la carpeta de Audiolector, así que no se borra desde aquí.",
            }
        carpetas, nota = plan
        titulo = d.get("titulo") or d.get("documento") or Path(d["carpeta"]).name
        lineas = [
            f"La carpeta de la lectura, con el audio, el visor y el informe ({N.megas(N.peso_de(carpetas[0]))})."
        ]
        if len(carpetas) > 1:
            lineas.append(
                f"La conversión de MinerU ({N.megas(N.peso_de(carpetas[1]))}). Si vuelves a leer este "
                "documento, se convierte otra vez."
            )
        elif nota:
            lineas.append(nota)
        if d.get("notas"):
            lineas.append(
                f"Tus {d['notas']} notas de esta lectura."
                if d["notas"] > 1
                else "Tu nota de esta lectura."
            )
        lineas.append("Tu documento original no se toca.")
        return {
            "ok": True,
            "carpeta": str(d["carpeta"]),
            "titulo": titulo,
            "lineas": lineas,
            "aviso": "Se borra del computador de una vez, sin pasar por la papelera.",
        }

    def confirmar_borrar_lectura(self, carpeta: str) -> Dict[str, Any]:
        if self.estado == "trabajando":
            return {"ok": False, "error": "Espera a que termine la lectura en curso para borrar."}
        d = self._buscar_en_cache(carpeta)
        if d is None:
            return {"ok": False, "error": "No encontré esa lectura."}
        plan = N.que_borrar(d, self.lecturas, salidas=self._salidas, convertidos=self._convertidos)
        if plan is None:
            return {"ok": False, "error": "Esta lectura no se puede borrar desde aquí."}
        carpetas, _ = plan
        clave = str(Path(d["carpeta"]).resolve())
        with self._lock:
            self._visor_renombre_pend.pop(clave, None)
        with self._io_lock:
            fallas = [(c, e) for c in carpetas for e in [N.borrar_carpeta(c)] if e]
        self._anotar(
            "lectura borrada: "
            + ", ".join(c.name for c in carpetas)
            + ("" if not fallas else f" (fallas: {fallas})")
        )
        with self._lock:
            if self.datos and Path(self.datos.get("salida", "")).resolve() == carpetas[0]:
                self.datos = None
                self.estado = "elegido" if self.entrada else "vacio"
            if self.entrada:
                self.convertido = N.ya_convertido(self.entrada, convertidos=self._convertidos)
            if not fallas:
                self.lecturas = [x for x in self.lecturas if x is not d]
            else:
                self.lecturas = N.buscar_lecturas(self._salidas)
            self._firma_lecturas = N.firma_salidas(self._salidas)
        payload = self._payload_lecturas()
        leer = self._estado_leer()
        self._push("lecturas", payload)
        self._push("leer", leer)
        if fallas:
            return {
                "ok": False,
                "error": (
                    "No se pudo borrar todo. Puede que algún archivo siga abierto, por ejemplo el visor "
                    "en el navegador o el audio en un reproductor. Ciérralo y vuelve a intentarlo.\n\n"
                    + "\n".join(f"{c.name}: {e}" for c, e in fallas)
                ),
                "lecturas": payload,
                "leer": leer,
            }
        return {"ok": True, "lecturas": payload, "leer": leer}

    # ------------------------------------------------------------------
    #  Paquete para iPhone y carpeta de la nube
    # ------------------------------------------------------------------
    def elegir_carpeta_celular(self) -> Dict[str, Any]:
        if self._window is None:
            return {"ok": False, "error": "Sin ventana activa."}
        import webview

        mi_unidad = next(
            (
                str(Path(f"{u}:\\") / r)
                for u in "GHIJKLMNOPQRSTUVWXYZ"
                for r in ("Mi unidad", "My Drive")
                if (Path(f"{u}:\\") / r).is_dir()
            ),
            None,
        )
        inicial = (
            self.cfg.get("carpeta_celular")
            or mi_unidad
            or os.environ.get("OneDrive")
            or str(Path.home())
        )
        if inicial and not Path(inicial).is_dir():
            inicial = ""
        dlg = _dialog_constant(webview, "FOLDER", "FOLDER_DIALOG")
        res = self._window.create_file_dialog(dlg, directory=inicial)
        rutas = _normalize_dialog_result(res)
        if not rutas:
            return {"ok": True, "cancelado": True}
        elegida = Path(rutas[0])
        if not N.nube_de(elegida):
            return {
                "ok": True,
                "requiere_confirmacion_nube": True,
                "ruta": str(elegida),
            }
        return self.guardar_carpeta_celular(str(elegida))

    def guardar_carpeta_celular(self, ruta: str) -> Dict[str, Any]:
        p = Path(ruta)
        if not p.is_dir():
            return {"ok": False, "error": "Esa carpeta no existe."}
        with self._lock:
            self.cfg["carpeta_celular"] = str(p)
            N.guardar_cfg(self.cfg, self._config_path)
        ajustes = self._estado_ajustes()
        leer = self._estado_leer()
        self._push("ajustes", ajustes)
        self._push("leer", leer)
        return {"ok": True, "ajustes": ajustes, "leer": leer}

    def llevar_al_celular(self, carpeta: str, titulo: str = "") -> Dict[str, Any]:
        with self._lock:
            if self._paquete is not None:
                return {
                    "ok": False,
                    "error": "Espera a que termine la lectura que estoy preparando para el iPhone.",
                }
        destino_cfg = self.cfg.get("carpeta_celular")
        if not (destino_cfg and Path(destino_cfg).is_dir()):
            return {"ok": False, "necesita_carpeta": True, "carpeta": carpeta, "titulo": titulo}

        d = self._buscar_en_cache(carpeta)
        origen = Path(d["carpeta"]) if d else Path(carpeta)
        titulo_real = titulo or (d.get("titulo") or d.get("documento") if d else origen.name)
        destino = Path(destino_cfg)

        with self._lock:
            self._paquete = {"carpeta": str(origen), "titulo": titulo_real}
        self._anotar("paquete para el iPhone: empieza")
        self._push("lecturas", self._payload_lecturas())
        self._push("leer", self._estado_leer())

        def sin_nombres(texto):
            for r in (origen, destino):
                texto = texto.replace(str(r), "<carpeta>")
            return texto.replace(origen.name, "<lectura>")

        def trabajo():
            try:
                ruta_zip = Path(A.armar_paquete(origen, destino))
                peso = N.megas(ruta_zip.stat().st_size) if ruta_zip.is_file() else ""
                self._anotar(f"paquete para el iPhone: listo, {peso}")
                nube = N.nube_de(ruta_zip.parent) or self._nube()
                lineas = [
                    f"Quedó en {N.ruta_corta(ruta_zip.parent)}, en un solo archivo de {peso}.",
                    f"{nube} lo sube solo. Cuando termine, en el iPhone abre Audiolector, toca "
                    f"«Agregar lectura» y búscalo en Archivos › {nube}.",
                ]
                if not N.DIRECCION_CELULAR:
                    lineas.append(
                        "La app del iPhone todavía no está publicada: mira Ajustes › En el iPhone."
                    )
                evento = {
                    "ok": True,
                    "titulo": titulo_real,
                    "carpeta": str(origen),
                    "ruta": str(ruta_zip),
                    "peso": peso,
                    "lineas": lineas,
                }
            except A.Problema as e:
                reg = sin_nombres(str(e))
                self._anotar("paquete para el iPhone: falló\n" + reg)
                with self._lock:
                    self.registro.append("Paquete para el iPhone:\n" + reg)
                evento = {"ok": False, "titulo": titulo_real, "error": str(e)}
            except Exception as e:
                reg = sin_nombres(traceback.format_exc())
                self._anotar("paquete para el iPhone: falló\n" + reg)
                with self._lock:
                    self.registro.append("Paquete para el iPhone:\n" + reg)
                evento = {
                    "ok": False,
                    "titulo": titulo_real,
                    "error": f"Algo falló por dentro ({type(e).__name__}).",
                }
            finally:
                with self._lock:
                    self._paquete = None
            self._push("lecturas", self._payload_lecturas())
            self._push("leer", self._estado_leer())
            self._push("paquete", evento)

        threading.Thread(target=trabajo, daemon=True, name="paquete-iphone").start()
        return {"ok": True, "iniciado": True}

    # ------------------------------------------------------------------
    #  Transferencia directa por Wi-Fi local (QR + servidor HTTP efímero)
    # ------------------------------------------------------------------
    def detener_wifi_local(self) -> Dict[str, Any]:
        with self._lock:
            self._wifi_seq += 1
            srv = self._wifi
            self._wifi = None
        if srv is not None:
            try:
                srv.detener()
            except Exception:
                pass
        return {"ok": True}

    def iniciar_wifi_local(self, carpeta: str, titulo: str = "", ruta_zip: str = "") -> Dict[str, Any]:
        from ui_web import wifi as W

        d = self._buscar_en_cache(carpeta) if carpeta else None
        origen = Path(d["carpeta"]) if d else (Path(carpeta) if carpeta else None)
        titulo_real = titulo or (d.get("titulo") or d.get("documento") if d else (origen.name if origen else "Lectura"))

        self.detener_wifi_local()
        with self._lock:
            seq = self._wifi_seq

        def sigue_vigente() -> bool:
            with self._lock:
                return (not self._cerrando) and self._wifi_seq == seq

        def _buscar_zip_vigente() -> Optional[Path]:
            if ruta_zip and Path(ruta_zip).is_file():
                return Path(ruta_zip)
            destino_cfg = self.cfg.get("carpeta_celular")
            if not (origen and destino_cfg and Path(destino_cfg).is_dir()):
                return None
            try:
                tit, pru = A._titulo_y_prueba(origen)
                cand = Path(destino_cfg) / (A.nombre_del_paquete(tit, pru) + " (Audiolector).zip")
                if not cand.is_file():
                    return None
                mtime_zip = cand.stat().st_mtime
                for ref in ("lectura.json", "visor_datos.json", "notas.json"):
                    rf = origen / ref
                    if rf.is_file() and rf.stat().st_mtime > mtime_zip + 1.0:
                        return None
                return cand
            except OSError:
                return None

        def trabajo():
            try:
                zip_listo = _buscar_zip_vigente()
                es_temporal = False
                if zip_listo is None:
                    if origen is None or not origen.is_dir():
                        raise A.Problema("No encontré la carpeta de esa lectura.")
                    self._push(
                        "wifi",
                        {"estado": "preparando", "titulo": titulo_real, "detalle": "Empaquetando lectura…"},
                    )
                    tmp_dir = N.DATOS_USUARIO / "tmp_wifi"
                    tmp_dir.mkdir(parents=True, exist_ok=True)
                    zip_listo = Path(A.armar_paquete(origen, tmp_dir))
                    es_temporal = True

                if not sigue_vigente():
                    if es_temporal and zip_listo.is_file():
                        zip_listo.unlink(missing_ok=True)
                    return

                peso_bytes = zip_listo.stat().st_size
                peso_txt = N.megas(peso_bytes)

                def on_prog(ev: Dict[str, Any]) -> None:
                    if not sigue_vigente():
                        return
                    self._push(
                        "wifi",
                        {
                            "estado": ev.get("estado", "descargando"),
                            "titulo": titulo_real,
                            "progreso": ev.get("progreso", 0.0),
                            "enviados": N.megas(ev.get("enviados", 0)),
                            "total": N.megas(ev.get("total", peso_bytes)),
                            "descargas": ev.get("descargas", 0),
                        },
                    )

                srv = W.ServidorWifi(
                    zip_listo,
                    titulo=titulo_real,
                    peso_txt=peso_txt,
                    url_app=N.DIRECCION_CELULAR,
                    es_temporal=es_temporal,
                    al_progreso=on_prog,
                )
                with self._lock:
                    if self._cerrando or self._wifi_seq != seq:
                        srv.detener()
                        return
                    self._wifi = srv
                srv.iniciar()
                self._anotar(f"wifi local: listo ({peso_txt}, puerto {srv.puerto})")
                self._push(
                    "wifi",
                    {
                        "estado": "listo",
                        "titulo": titulo_real,
                        "url": srv.url,
                        "svg_qr": srv.svg_qr,
                        "peso": peso_txt,
                        "nombre": zip_listo.name,
                        "reutilizado": not es_temporal,
                    },
                )
            except A.Problema as e:
                if sigue_vigente():
                    self._push("wifi", {"estado": "error", "titulo": titulo_real, "error": str(e)})
            except Exception as e:
                self._anotar(f"wifi local falló: {type(e).__name__}")
                if sigue_vigente():
                    self._push(
                        "wifi",
                        {
                            "estado": "error",
                            "titulo": titulo_real,
                            "error": f"No se pudo abrir la transferencia Wi-Fi ({type(e).__name__}).",
                        },
                    )

        threading.Thread(target=trabajo, daemon=True, name="wifi-preparar").start()
        return {"ok": True, "iniciado": True}

    # ------------------------------------------------------------------
    #  Descarga inicial de modelos ONNX y licencias
    # ------------------------------------------------------------------
    def obtener_estado_modelos(self) -> Dict[str, Any]:
        return {"ok": True, "modelos": self._estado_modelos()}

    def descargar_modelos(self) -> Dict[str, Any]:
        if N.MO is None:
            return {"ok": False, "error": "Módulo ONNX no disponible en este entorno."}
        with self._lock:
            if self._descarga_modelos and self._descarga_modelos.get("activo"):
                return {"ok": True, "en_curso": True, "modelos": self._estado_modelos()}
            self._cancelar_descarga = False
            self._descarga_modelos = {"activo": True, "progreso": 0.0, "archivo": "Preparando...", "error": ""}
        self._push("ajustes", self._estado_ajustes())

        def trabajo():
            ultimo_push = [0.0]

            def on_prog(nombre: str, frac: float) -> None:
                ahora = time.monotonic()
                with self._lock:
                    if self._descarga_modelos:
                        self._descarga_modelos["archivo"] = nombre
                        self._descarga_modelos["progreso"] = float(frac)
                if ahora - ultimo_push[0] >= 0.2 or frac >= 1.0:
                    ultimo_push[0] = ahora
                    self._push("ajustes", self._estado_ajustes())

            try:
                N.MO.descargar_todos_modelos(
                    avisar=lambda t: self._anotar(f"modelos: {t}"),
                    progreso=on_prog,
                    cancelar=lambda: self._cancelar_descarga or self._cerrando,
                )
                with self._lock:
                    self._descarga_modelos = {"activo": False, "progreso": 1.0, "archivo": "", "error": ""}
            except Exception as e:
                self._anotar(f"descarga de modelos falló: {e}")
                with self._lock:
                    self._descarga_modelos = {"activo": False, "progreso": 0.0, "archivo": "", "error": str(e)}
            self._push("ajustes", self._estado_ajustes())

        threading.Thread(target=trabajo, daemon=True, name="descargar-modelos").start()
        return {"ok": True, "iniciado": True, "modelos": self._estado_modelos()}

    def cancelar_descarga_modelos(self) -> Dict[str, Any]:
        with self._lock:
            self._cancelar_descarga = True
        return {"ok": True}

    def obtener_licencias(self) -> Dict[str, Any]:
        return {"ok": True, "licencia": N.LICENCIA, "texto": N.leer_licencias_terceros()}

    # ------------------------------------------------------------------
    #  Ajustes, acceso directo, registro y portapapeles
    # ------------------------------------------------------------------
    def crear_acceso_directo(self) -> Dict[str, Any]:
        with self._lock:
            if self._creando_acceso:
                return {"ok": True, "en_curso": True}
            self._creando_acceso = True

        def trabajo():
            try:
                if N.FROZEN or not N.ACCESO.is_file():
                    exe = str(Path(sys.executable).resolve()).replace("'", "''")
                    ico = str(N.ICONO.resolve()).replace("'", "''") if N.ICONO.is_file() else exe
                    ps_cmd = (
                        "$w = New-Object -ComObject WScript.Shell; "
                        "$dests = @("
                        "[Environment]::GetFolderPath('Desktop') + '\\Audiolector.lnk', "
                        "[Environment]::GetFolderPath('Programs') + '\\Audiolector.lnk'); "
                        "foreach ($d in $dests) { "
                        "$s = $w.CreateShortcut($d); "
                        f"$s.TargetPath = '{exe}'; "
                        f"$s.IconLocation = '{ico},0'; "
                        "$s.Description = 'Audiolector'; "
                        "$s.Save() }"
                    )
                    cmd = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps_cmd]
                else:
                    cmd = [
                        "powershell.exe",
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-File",
                        str(N.ACCESO),
                        "-Callado",
                    ]
                r = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=N.SIN_CONSOLA,
                    timeout=120,
                )
                ok = r.returncode == 0
                salida = (r.stdout + r.stderr).strip()
            except (OSError, subprocess.SubprocessError) as e:
                ok, salida = False, str(e)
            finally:
                with self._lock:
                    self._creando_acceso = False
            self._anotar("crear el icono: " + ("listo" if ok else "falló") + "\n" + salida)
            with self._lock:
                self.registro.append("Crear el icono:\n" + salida)
            self._push(
                "acceso",
                {
                    "ok": ok,
                    "mensaje": (
                        "Listo: ya está en el escritorio y en el menú Inicio."
                        if ok
                        else "No se pudo. Mira «Ver registro»."
                    ),
                },
            )

        threading.Thread(target=trabajo, daemon=True, name="crear-acceso").start()
        return {"ok": True, "en_curso": True}

    def copiar_texto(self, texto: str) -> Dict[str, Any]:
        ok = N.copiar_al_portapapeles(texto)
        return {"ok": ok}

    def obtener_registro(self) -> Dict[str, Any]:
        with self._lock:
            texto = "\n".join(self.registro) + ("\n" if self.registro else "")
        return {"texto": texto, "ruta": str(self._registro_path)}

    def cerrar_limpio(self) -> None:
        self._cerrando = True
        self.detener_voz()
        self.detener_wifi_local()
        with self._lock:
            proc = self.proceso
            trabajando = self.estado == "trabajando"
            if trabajando and proc is not None:
                self.proceso = None
        if trabajando and proc is not None:
            self._anotar("cerrada a medio trabajo")
            N.matar(proc)
