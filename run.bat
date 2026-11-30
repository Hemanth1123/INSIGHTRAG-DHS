@echo off
title AI Dataset Explorer Launcher
echo Starting AI Dataset Explorer...

:: Add venv\Scripts to PATH so uvicorn resolves cleanly without nested quotes
set "PATH=%~dp0venv\Scripts;%PATH%"

:: Start FastAPI Backend
start "Dataset Explorer - Backend" /D "%~dp0backend" cmd /k "uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"

:: Start React/Vite Frontend
start "Dataset Explorer - Frontend" /D "%~dp0frontend" cmd /k "npm run dev"

:: Wait until frontend port 5173 is ready (max ~20 seconds) before opening browser
echo Waiting for servers to be ready...
set /a count=0
:waitloop
ping -n 2 127.0.0.1 > nul
set /a count+=1
netstat -ano | findstr ":5173 " | findstr "LISTENING" > nul
if %errorlevel%==0 goto openbrowser
if %count% lss 20 goto waitloop

:openbrowser
start "" http://localhost:5173
echo.
echo AI Dataset Explorer is running!
echo Close the Backend and Frontend terminal windows when you want to stop the app.
ping -n 3 127.0.0.1 > nul
