# -*- coding: utf-8 -*-
"""Ventana nativa de escritorio de Audiolector con Edge WebView2 (pywebview).

Arranca rápido sin cargar Tkinter, PIL ni mineru_piezas; usa GPU a 60 FPS para
desplazar «Mis lecturas» y cambiar de pestaña al instante.
"""
import ctypes
import sys
import traceback
from pathlib import Path
from typing import List, Optional

from ui_web import nucleo as N
from ui_web.bridge import AudiolectorBridge
from ui_web.instancia_unica import (
    CandadoInstanciaUnica,
    enfocar_ventana_existente,
    limpiar_ventana_activa,
    registrar_ventana_activa,
)

ASSETS_DIR = (
    (Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "ui_web" / "assets")
    if getattr(sys, "frozen", False)
    else (Path(__file__).resolve().parent / "assets")
)


def _confirmar_cierre_trabajando() -> bool:
    titulo = "¿Cerrar?"
    mensaje = (
        "Todavía estoy trabajando. Si cierras ahora, se pierde lo que va.\n\n"
        "¿Cerrar de todos modos?"
    )
    if sys.platform == "win32":
        try:
            # MB_YESNO (0x4) | MB_ICONWARNING (0x30) | MB_DEFBUTTON2 (0x100) | MB_TOPMOST (0x40000)
            IDYES = 6
            res = ctypes.windll.user32.MessageBoxW(0, mensaje, titulo, 0x4 | 0x30 | 0x100 | 0x40000)
            return res == IDYES
        except Exception:
            pass
    return True


def _mostrar_error_arranque(detalle: str) -> None:
    if sys.platform == "win32":
        try:
            ctypes.windll.user32.MessageBoxW(
                0,
                "Audiolector no pudo abrir.\n\n" + detalle[-900:],
                N.TITULO,
                0x10,  # MB_ICONERROR
            )
        except Exception:
            pass


def _obtener_hwnd(window) -> Optional[int]:
    if sys.platform != "win32" or window is None:
        return None
    try:
        native = getattr(window, "native", None)
        if native is not None and hasattr(native, "Handle"):
            h = int(native.Handle.ToInt64())
            if h:
                return h
    except Exception:
        pass
    try:
        h = ctypes.windll.user32.FindWindowW(None, N.TITULO)
        return int(h) if h else None
    except Exception:
        return None


def _aplicar_barra_titulo(window, oscura: bool) -> None:
    """Sincroniza la barra de título nativa de Windows con el tema claro u oscuro."""
    hwnd = _obtener_hwnd(window)
    if not hwnd:
        return
    try:
        valor = ctypes.c_int(1 if oscura else 0)
        for atributo in (20, 19):  # 20 en Windows 11/10 reciente; 19 en Windows 10 anterior
            if (
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, atributo, ctypes.byref(valor), ctypes.sizeof(valor)
                )
                == 0
            ):
                break
    except Exception:
        pass


def lanzar_web(
    entrada: Optional[str] = None,
    debug: bool = False,
    instancia_unica: bool = True,
) -> None:
    """Abre la ventana Edge WebView2 de Audiolector (solo una instancia a la vez)."""
    N.preparar_proceso()
    candado: Optional[CandadoInstanciaUnica] = None
    if instancia_unica:
        candado = CandadoInstanciaUnica()
        if not candado.adquirir():
            enfocar_ventana_existente()
            return

    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(N.ID_APP)
        except (AttributeError, OSError):
            pass

    try:
        import webview  # lanza ImportError si no está instalado (ventana.py hace fallback a Tkinter)
    except ImportError:
        if candado is not None:
            candado.liberar()
        raise

    cfg = N.cargar_cfg()
    tema_ini = N.tema_efectivo(cfg)
    fondo_ini = "#151412" if tema_ini == "oscuro" else "#F6F3EC"

    ventana_ref = {"win": None}

    def al_cambiar_tema(tema_eff: str) -> None:
        _aplicar_barra_titulo(ventana_ref["win"], tema_eff == "oscuro")

    bridge = AudiolectorBridge(
        entrada=entrada,
        abrir_al_terminar=True,
        precargar_lecturas=True,
        on_theme_change=al_cambiar_tema,
    )

    index_url = (ASSETS_DIR / "index.html").resolve().as_uri() + f"#tema={tema_ini}"
    window = webview.create_window(
        title=N.TITULO,
        url=index_url,
        js_api=bridge,
        width=1060,
        height=730,
        min_size=(680, 560),
        background_color=fondo_ini,
        text_select=True,
    )
    ventana_ref["win"] = window
    bridge.attach_window(window)

    def _on_closing():
        if bridge.esta_trabajando():
            if not _confirmar_cierre_trabajando():
                return False
        bridge.cerrar_limpio()
        return True

    def _on_loaded():
        hwnd = _obtener_hwnd(window)
        if hwnd:
            registrar_ventana_activa(hwnd)
        _aplicar_barra_titulo(window, N.tema_efectivo(bridge.cfg) == "oscuro")
        try:
            def _handle_drop(e):
                files = e.get("dataTransfer", {}).get("files", []) if isinstance(e, dict) else []
                rutas: List[str] = []
                for item in files:
                    ruta = item.get("pywebviewFullPath") if isinstance(item, dict) else None
                    if ruta:
                        rutas.append(ruta)
                if rutas:
                    bridge.soltar_rutas(rutas)

            window.dom.document.events.drop += _handle_drop
        except Exception as exc:
            N.anotar(f"drag & drop nativo no disponible: {exc}")

    window.events.closing += _on_closing
    window.events.loaded += _on_loaded

    start_kwargs = {"debug": debug}
    if N.ICONO.is_file():
        start_kwargs["icon"] = str(N.ICONO)
    if sys.platform == "win32":
        start_kwargs["gui"] = "edgechromium"

    try:
        webview.start(**start_kwargs)
    except Exception:
        if "gui" in start_kwargs:
            N.anotar("edgechromium falló, intentando backend por defecto de pywebview")
            fallback = {k: v for k, v in start_kwargs.items() if k != "gui"}
            webview.start(**fallback)
        else:
            raise
    finally:
        bridge.cerrar_limpio()
        limpiar_ventana_activa()
        if candado is not None:
            candado.liberar()


def main(argv: Optional[List[str]] = None) -> None:
    args = sys.argv[1:] if argv is None else list(argv)
    debug = "--debug" in args
    posicionales = [a for a in args if a and not a.startswith("-")]
    entrada = posicionales[0] if posicionales else None
    try:
        lanzar_web(entrada=entrada, debug=debug)
    except ImportError:
        raise
    except Exception:
        detalle = traceback.format_exc()
        N.anotar("no abrió (web):\n" + detalle)
        _mostrar_error_arranque(detalle)
