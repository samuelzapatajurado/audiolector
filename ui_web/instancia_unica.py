# -*- coding: utf-8 -*-
"""Candado de instancia única para Audiolector.

Usa un mutex nativo de Windows (`Local\\Audiolector_SingleInstance_v1`) que el
sistema operativo libera automáticamente al cerrarse el proceso (incluso si se
cierra de golpe), sin dejar archivos de bloqueo huérfanos. Si ya hay una
ventana abierta, la restaura y la trae al frente antes de salir.
"""
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Optional

MUTEX_POR_DEFECTO = "Local\\Audiolector_SingleInstance_v1"
TITULO_VENTANA = "Audiolector"
ESTADO_VENTANA = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "Audiolector" / "instancia.json"
ERROR_ALREADY_EXISTS = 183
SW_SHOW = 5
SW_RESTORE = 9


def registrar_ventana_activa(hwnd: Optional[int], ruta: Path = ESTADO_VENTANA) -> None:
    """Guarda (pid, hwnd) de la ventana activa como pista para enfocarla con precisión."""
    if not hwnd:
        return
    try:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps({"pid": os.getpid(), "hwnd": int(hwnd)}), encoding="utf-8")
    except OSError:
        pass


def limpiar_ventana_activa(ruta: Path = ESTADO_VENTANA) -> None:
    """Borra la pista de ventana si corresponde a este proceso."""
    try:
        if not ruta.is_file():
            return
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        if datos.get("pid") == os.getpid():
            ruta.unlink(missing_ok=True)
    except (OSError, ValueError, AttributeError):
        pass


def _enfocar_hwnd(user32, hwnd: int) -> bool:
    if not user32.IsWindow(hwnd):
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, SW_RESTORE)
    else:
        user32.ShowWindow(hwnd, SW_SHOW)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    return True


def enfocar_ventana_existente(
    titulo: str = TITULO_VENTANA,
    ruta_estado: Path = ESTADO_VENTANA,
) -> bool:
    """Restaura y trae al frente la ventana de Audiolector ya abierta en Windows."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.IsWindow.argtypes = [wintypes.HWND]
        user32.IsWindow.restype = wintypes.BOOL
        user32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
        user32.EnumWindows.restype = wintypes.BOOL
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.IsWindowVisible.restype = wintypes.BOOL
        user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        user32.GetWindowTextLengthW.restype = ctypes.c_int
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowTextW.restype = ctypes.c_int
        user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetClassNameW.restype = ctypes.c_int
        user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        user32.GetWindowThreadProcessId.restype = wintypes.DWORD
        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.IsIconic.restype = wintypes.BOOL
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        user32.ShowWindow.restype = wintypes.BOOL
        user32.SetForegroundWindow.argtypes = [wintypes.HWND]
        user32.SetForegroundWindow.restype = wintypes.BOOL
        user32.BringWindowToTop.argtypes = [wintypes.HWND]
        user32.BringWindowToTop.restype = wintypes.BOOL

        mi_pid = os.getpid()

        # 1. Pista exacta (pid + hwnd) registrada por la instancia abierta: evita
        #    confundir la ventana con el Explorador de Windows abierto en "Audiolector".
        try:
            if ruta_estado.is_file():
                datos = json.loads(ruta_estado.read_text(encoding="utf-8"))
                hwnd_guardado = int(datos.get("hwnd") or 0)
                pid_guardado = int(datos.get("pid") or 0)
                if hwnd_guardado and pid_guardado and pid_guardado != mi_pid and user32.IsWindow(hwnd_guardado):
                    pid_real = wintypes.DWORD()
                    user32.GetWindowThreadProcessId(hwnd_guardado, ctypes.byref(pid_real))
                    if pid_real.value == pid_guardado:
                        return _enfocar_hwnd(user32, hwnd_guardado)
        except (OSError, ValueError, TypeError):
            pass

        # 2. Respaldo: buscar una ventana visible titulada exactamente "Audiolector"
        #    que no sea del Explorador de Windows (CabinetWClass).
        objetivo = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _cb(hwnd, _lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == mi_pid:
                return True
            largo = user32.GetWindowTextLengthW(hwnd)
            if largo <= 0:
                return True
            buf = ctypes.create_unicode_buffer(largo + 1)
            user32.GetWindowTextW(hwnd, buf, largo + 1)
            if buf.value != titulo:
                return True
            clase = ctypes.create_unicode_buffer(128)
            user32.GetClassNameW(hwnd, clase, 128)
            if clase.value == "CabinetWClass":
                return True
            objetivo.append(int(hwnd))
            return False

        user32.EnumWindows(_cb, 0)
        if not objetivo:
            return False
        return _enfocar_hwnd(user32, objetivo[0])
    except Exception:
        return False


class CandadoInstanciaUnica:
    """Garantiza que solo exista una ventana activa de Audiolector por usuario."""

    def __init__(self, nombre: str = MUTEX_POR_DEFECTO):
        self.nombre = nombre
        self._handle: Optional[int] = None
        self._lock_file = None
        self.adquirido = False

    def adquirir(self) -> bool:
        """Toma el candado. Devuelve False si ya hay otra instancia abierta."""
        if self.adquirido:
            return True
        if sys.platform == "win32":
            return self._adquirir_windows()
        return self._adquirir_posix()

    def _adquirir_windows(self) -> bool:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        kernel32.CloseHandle.restype = wintypes.BOOL

        handle = kernel32.CreateMutexW(None, True, self.nombre)
        err = ctypes.get_last_error()
        if not handle:
            return True
        if err == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            self._handle = None
            self.adquirido = False
            return False

        self._handle = int(handle)
        self.adquirido = True
        return True

    def _adquirir_posix(self) -> bool:
        import fcntl

        seguro = "".join(c if c.isalnum() or c in "._-" else "_" for c in self.nombre)
        ruta = Path(tempfile.gettempdir()) / f"{seguro}.lock"
        fh = open(ruta, "w", encoding="utf-8")
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            fh.write(str(os.getpid()))
            fh.flush()
            self._lock_file = fh
            self.adquirido = True
            return True
        except OSError:
            fh.close()
            self.adquirido = False
            return False

    def liberar(self) -> None:
        if not self.adquirido:
            return
        self.adquirido = False
        if sys.platform == "win32" and self._handle is not None:
            try:
                import ctypes
                from ctypes import wintypes

                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel32.ReleaseMutex.argtypes = [wintypes.HANDLE]
                kernel32.ReleaseMutex.restype = wintypes.BOOL
                kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
                kernel32.CloseHandle.restype = wintypes.BOOL

                kernel32.ReleaseMutex(self._handle)
                kernel32.CloseHandle(self._handle)
            except Exception:
                pass
            finally:
                self._handle = None
        elif self._lock_file is not None:
            try:
                self._lock_file.close()
            except Exception:
                pass
            finally:
                self._lock_file = None

    def __enter__(self) -> "CandadoInstanciaUnica":
        self.adquirir()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.liberar()
