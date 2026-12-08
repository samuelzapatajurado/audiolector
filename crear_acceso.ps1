# Crea el icono de Audiolector en el escritorio y en el menu Inicio.
# Lo corre "Crear acceso directo.bat" o el boton "Crear el icono" de Ajustes
# (este con -Callado, sin pausas).
#
# Dos detalles que no son obvios:
# - Abre la ventana con el pythonw.exe del Python BASE, no con el del entorno.
#   El del entorno lo hace uv y es un programa de consola: abre una ventana
#   negra que queda como segundo icono en la barra de tareas. ventana.py le
#   suma solo las bibliotecas del entorno.
# - Le pone al acceso el mismo nombre de app (AppUserModelID) que se pone
#   ventana.py al abrir. Sin eso, Windows no sabe que la ventana abierta y el
#   icono anclado son la misma app y muestra dos iconos.
param([switch]$Callado)
$ErrorActionPreference = 'Stop'

$appdir  = Split-Path -Parent $MyInvocation.MyCommand.Path
$entorno = 'C:\Herramientas\audiolector\.venv'
$idApp   = 'SamuelZapataJurado.Audiolector'

function Salir($texto, $codigo) {
    Write-Host $texto
    if (-not $Callado) { Read-Host 'Enter para salir' | Out-Null }
    exit $codigo
}

# 1. El pythonw.exe del Python base, que dice el pyvenv.cfg del entorno.
$cfg = Join-Path $entorno 'pyvenv.cfg'
if (-not (Test-Path $cfg)) { Salir "No encuentro el motor de voz en $entorno. Mira LEEME_Audiolector.md." 1 }
$base = ((Get-Content $cfg | Where-Object { $_ -match '^\s*home\s*=' }) -replace '^\s*home\s*=\s*', '').Trim()
$pw = Join-Path $base 'pythonw.exe'
if (-not (Test-Path $pw)) { Salir "No encuentro $pw" 1 }

# 2. El icono, copiado fuera de OneDrive: si OneDrive libera el archivo,
#    Windows ya no puede dibujarlo y el acceso sale en blanco.
$ico = Join-Path $appdir 'audiolector.ico'
if (-not (Test-Path $ico)) {
    & (Join-Path $entorno 'Scripts\python.exe') (Join-Path $appdir 'ventana.py') --icono $ico
}
$local = Join-Path $env:LOCALAPPDATA 'Audiolector'
New-Item -ItemType Directory -Force -Path $local | Out-Null
# El nombre de la copia lleva version: Windows guarda el dibujo del icono por la
# ruta del .ico y no lo vuelve a leer aunque el archivo cambie. Al cambiar el
# icono (COLOR_ICONO en ventana.py), subir este numero para que lo tome.
$icoLocal = Join-Path $local 'audiolector-2.ico'
Copy-Item $ico $icoLocal -Force

# 3. Un acceso directo con AppUserModelID. WScript.Shell no sabe ponerlo,
#    asi que se hace con las interfaces de Windows.
Add-Type -TypeDefinition @'
using System;
using System.Text;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

public static class AccesoDirecto {
    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    class CShellLink {}

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("000214F9-0000-0000-C000-000000000046")]
    interface IShellLinkW {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder f, int c, IntPtr fd, uint fl);
        void GetIDList(out IntPtr p);
        void SetIDList(IntPtr p);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int c);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int c);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int c);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string s);
        void GetHotkey(out short h);
        void SetHotkey(short h);
        void GetShowCmd(out int s);
        void SetShowCmd(int s);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder s, int c, out int i);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string s, int i);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string s, uint r);
        void Resolve(IntPtr h, uint f);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string s);
    }

    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct PROPERTYKEY { public Guid fmtid; public uint pid; }

    [StructLayout(LayoutKind.Explicit, Size = 24)]
    struct PROPVARIANT { [FieldOffset(0)] public ushort vt; [FieldOffset(8)] public IntPtr p; }

    [ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99")]
    interface IPropertyStore {
        void GetCount(out uint c);
        void GetAt(uint i, out PROPERTYKEY k);
        void GetValue(ref PROPERTYKEY k, out PROPVARIANT v);
        void SetValue(ref PROPERTYKEY k, ref PROPVARIANT v);
        void Commit();
    }

    public static void Crear(string lnk, string destino, string args, string carpeta,
                             string icono, string descripcion, string appId) {
        var link = (IShellLinkW)new CShellLink();
        link.SetPath(destino);
        link.SetArguments(args);
        link.SetWorkingDirectory(carpeta);
        link.SetIconLocation(icono, 0);
        link.SetDescription(descripcion);
        link.SetShowCmd(1);
        var store = (IPropertyStore)link;
        // PKEY_AppUserModel_ID
        var clave = new PROPERTYKEY { fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3"), pid = 5 };
        var valor = new PROPVARIANT { vt = 31, p = Marshal.StringToCoTaskMemUni(appId) };
        try {
            store.SetValue(ref clave, ref valor);
            store.Commit();
        } finally {
            Marshal.FreeCoTaskMem(valor.p);
        }
        ((IPersistFile)link).Save(lnk, true);
    }
}
'@

$args_  = '"' + (Join-Path $appdir 'ventana.py') + '"'
$desc   = 'Audiolector: escuchar documentos en voz alta'
$inicio = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
$hechos = @()
foreach ($carpeta in @([Environment]::GetFolderPath('Desktop'), $inicio)) {
    $lnk = Join-Path $carpeta 'Audiolector.lnk'
    [AccesoDirecto]::Crear($lnk, $pw, $args_, $appdir, $icoLocal, $desc, $idApp)
    $hechos += $lnk
}

# 4. Si ya habia uno anclado a la barra de tareas, se rehace igual. Un icono
#    anclado es otra copia del acceso y no se entera de los cambios.
$anclados = Join-Path $env:APPDATA 'Microsoft\Internet Explorer\Quick Launch\User Pinned'
if (Test-Path $anclados) {
    $ws = New-Object -ComObject WScript.Shell
    foreach ($f in Get-ChildItem $anclados -Recurse -Filter *.lnk) {
        $a = $ws.CreateShortcut($f.FullName)
        if (($a.Arguments -like '*ventana.py*' -and $a.Arguments -like '*Audiolector*') -or
            $a.TargetPath -like '*ABRIR_AUDIOLECTOR*') {
            [AccesoDirecto]::Crear($f.FullName, $pw, $args_, $appdir, $icoLocal, $desc, $idApp)
            $hechos += $f.FullName
        }
    }
}

try { ie4uinit.exe -show } catch {}

$hechos | ForEach-Object { Write-Host "Listo: $_" }
Write-Host "Abre con: $pw"
if (-not $Callado) {
    Write-Host ''
    Write-Host 'Para la barra de tareas: abre Audiolector desde el icono nuevo, clic derecho en su'
    Write-Host 'icono de la barra y "Anclar a la barra de tareas".'
    Read-Host 'Enter para salir' | Out-Null
}
