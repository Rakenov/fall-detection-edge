
@echo off
title Sistema Edge AI - Deteccion de Caidas

:: Ir automaticamente a la carpeta del proyecto
cd /d "%~dp0"

echo ==========================================
echo       SISTEMA EDGE AI
echo       DETECCION DE CAIDAS
echo ==========================================
echo.

:: Comprobar entorno virtual
if not exist ".venv\Scripts\python.exe" (
    echo ERROR: No se encontro el entorno virtual.
    echo Ejecuta la configuracion inicial del proyecto.
    pause
    exit /b 1
)

:: Comprobar configuracion
if not exist "config\settings.ini" (
    echo ERROR: No existe config\settings.ini
    echo Copia settings.example.ini y configura el sistema.
    pause
    exit /b 1
)

:: Comprobar video
if not exist "data\kaggle\fall_0001.mp4" (
    echo ERROR: No se encontro el video de prueba.
    echo Comprueba la carpeta data\kaggle.
    pause
    exit /b 1
)

echo Iniciando entorno...
echo.

:: Ejecutar detector
".venv\Scripts\python.exe" main.py --source "data\kaggle\fall_0001.mp4"

echo.
echo ==========================================
echo       SISTEMA FINALIZADO
echo ==========================================
pause
