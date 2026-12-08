@echo off
rem Pone el icono de Audiolector en el escritorio y en el menu Inicio.
rem Despues, para la barra de tareas: abrir Audiolector desde ese icono, clic
rem derecho en su icono de la barra y "Anclar a la barra de tareas".
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0crear_acceso.ps1"
