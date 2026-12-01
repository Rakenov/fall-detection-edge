
@echo off
title Sistema Edge AI - Camara en Vivo

cd /d "%~dp0"

echo ==========================================
echo       SISTEMA EDGE AI
echo       MONITOREO EN VIVO
echo ==========================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: No se encontro el entorno virtual.
    pause
    exit /b 1
)

if not exist "config\settings.ini" (
    echo ERROR: No existe config\settings.ini
    pause
    exit /b 1
)

echo Iniciando camara...
echo.

".venv\Scripts\python.exe" main.py --source 0

echo.
echo Sistema finalizado.
pause
