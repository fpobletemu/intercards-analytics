@echo off
REM Script para lanzar Intercards Analytics
REM Doble click en este archivo o ejecutar desde la carpeta intercards_app/

set SCRIPT_DIR=%~dp0
set VENV=%SCRIPT_DIR%..\. venv\Scripts\python.exe

REM Intentar encontrar el python del venv
set PYTHON=%SCRIPT_DIR%..\.venv\Scripts\python.exe
REM Si no existe el venv padre, usar el python del PATH
if not exist "%PYTHON%" set PYTHON=python

echo Iniciando Intercards Analytics...
echo Abre tu navegador en: http://localhost:8501
echo Para detener: presiona Ctrl+C en esta ventana
echo.

"%PYTHON%" -m streamlit run "%SCRIPT_DIR%app.py" --server.port 8501
pause
