@echo off
rem Abre la ventana de Audiolector.
rem Tambien sirve arrastrar un PDF (o una carpeta ya convertida) sobre este
rem archivo: la ventana abre con ese documento ya elegido.
rem Para tener un icono de verdad (escritorio, menu Inicio y barra de tareas),
rem usa "Crear acceso directo.bat".
setlocal
set "AQUI=%~dp0"
set "CFG=C:\Herramientas\audiolector\.venv\pyvenv.cfg"
if not exist "%CFG%" (
  echo No encuentro el motor de voz en C:\Herramientas\audiolector\.venv
  echo Mira en LEEME_Audiolector.md como instalarlo.
  pause
  exit /b 1
)
rem El pythonw del entorno (de uv) abre una consola negra aparte; el del
rem Python base no. ventana.py le suma las bibliotecas del entorno.
for /f "tokens=1,* delims==" %%a in ('findstr /b /c:"home" "%CFG%"') do set "BASE=%%b"
for /f "tokens=* delims= " %%c in ("%BASE%") do set "BASE=%%c"
start "" "%BASE%\pythonw.exe" "%AQUI%ventana.py" %*
