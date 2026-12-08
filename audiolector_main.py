# -*- coding: utf-8 -*-
"""Punto de entrada unificado de Audiolector (GUI + workers internos para `.exe`).

Cuando Audiolector corre empaquetado con PyInstaller (`Audiolector.exe`), no
existe un `python.exe` aparte: este despachador atiende en el mismo ejecutable
los subprocesos internos del motor de lectura y del servidor local de notas:

    Audiolector.exe --worker-leer <args de audiolector.py>
    Audiolector.exe --worker-servidor <args de servidor.py>
    Audiolector.exe [ruta_pdf]       (abre la ventana Edge WebView2)
"""
import multiprocessing
import os
import sys
from pathlib import Path


def _preparar_rutas() -> None:
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    else:
        base = Path(__file__).resolve().parent
    if str(base) not in sys.path:
        sys.path.insert(0, str(base))


def main(argv=None) -> int:
    multiprocessing.freeze_support()
    _preparar_rutas()
    args = list(sys.argv[1:] if argv is None else argv)

    if args and args[0] == "--worker-leer":
        if hasattr(sys.stdout, "reconfigure"):
            try:
                sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
        if hasattr(sys.stderr, "reconfigure"):
            try:
                sys.stderr.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
        import audiolector

        audiolector.main(args[1:])
        return 0

    if args and args[0] == "--worker-servidor":
        import servidor

        return int(servidor.main(args[1:]) or 0)

    if args and args[0] == "--descargar-modelos":
        import motor_onnx

        motor_onnx.descargar_todos_modelos(avisar=print)
        return 0

    # Soporte para doble clic / menú contextual "--abrir RUTA" o ruta posicional.
    limpios = [a for a in args if a != "--abrir"]
    from ui_web.app import main as lanzar_app

    lanzar_app(limpios)
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    raise SystemExit(main())
