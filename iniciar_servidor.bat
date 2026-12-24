@echo off
setlocal EnableDelayedExpansion
title Regional Planning S^&OP - Servidor Produccion
cd /d "%~dp0"

if exist ".git" (
    where git >nul 2>&1
    if not errorlevel 1 (
        for /f "delims=" %%r in ('git rev-parse --abbrev-ref HEAD 2^>nul') do set "CUR_BRANCH=%%r"
        if not "!CUR_BRANCH!"=="deploy/regional-planning" (
            echo [BLOQUEADO] Rama actual: "!CUR_BRANCH!".
            echo Los servicios solo pueden levantarse desde "deploy/regional-planning".
            echo Ejecuta: git checkout deploy/regional-planning ^&^& git pull origin deploy/regional-planning
            pause
            exit /b 1
        )
    )
)

if "%SOP_PORT%"=="" set SOP_PORT=8000

echo =======================================================
echo   Iniciando Regional Planning S^&OP (API + Frontend)
echo =======================================================

set "PY_EXE=%~dp0.venv\Scripts\python.exe"
if not exist "%PY_EXE%" (
    where python >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] Python no encontrado en PATH y no existe .venv.
        pause
        exit /b 1
    )
    echo [1/3] Creando entorno virtual .venv e instalando dependencias...
    python -m venv "%~dp0.venv"
    "%PY_EXE%" -m pip install --upgrade pip
    "%PY_EXE%" -m pip install -r "%~dp0requirements.txt"
)

if not exist "%~dp0frontend-angular\dist\frontend-angular\browser\index.html" (
    where npm >nul 2>&1
    if errorlevel 1 (
        echo [ERROR] No existe build de frontend en frontend-angular\dist y npm no esta instalado.
        pause
        exit /b 1
    )
    echo [2/3] Compilando frontend Angular para produccion...
    pushd "%~dp0frontend-angular"
    call npm ci && call npx ng build --configuration production
    popd
)

echo [3/3] Levantando servidor unificado en puerto %SOP_PORT%...
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /R /C:"IPv4"') do (
  for /f "tokens=1" %%b in ("%%a") do echo   Acceso en red: http://%%b:%SOP_PORT%
)
echo   Acceso local:  http://localhost:%SOP_PORT%
echo.

"%PY_EXE%" -m uvicorn api.main:app --host 0.0.0.0 --port %SOP_PORT%
pause
