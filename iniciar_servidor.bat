@echo off
title Servidor Planning S&OP
cd /d "c:\Users\oscar.robayo\Proyecto_planeacion"

echo =======================================================
echo   Iniciando Planning S^&OP (Backend + Frontend en Red)
echo =======================================================

start "SOP Backend (Puerto 8000)" /min cmd /k ""C:\Users\oscar.robayo\AppData\Local\Programs\Python\Python313\python.exe" -m uvicorn api.main:app --host 0.0.0.0 --port 8000"

timeout /t 3 /nobreak > nul

start "SOP Frontend (Puerto 4200)" /min cmd /k "cd /d c:\Users\oscar.robayo\Proyecto_planeacion\frontend-angular && npm start -- --host 0.0.0.0 --port 4200"

echo.
echo Servidores iniciados en segundo plano (ventanas minimizadas).
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /R /C:"IPv4"') do (
  for /f "tokens=1" %%b in ("%%a") do echo   Acceso en red: http://%%b:4200
)
echo   Acceso local:  http://localhost:4200
echo.
echo Puedes cerrar esta ventana; los servidores seguiran activos.
pause
