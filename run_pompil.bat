@echo off
title POMpil Launcher
echo ========================================================
echo               POMpil AI Personal Agent
echo ========================================================
echo.

:: 1. Start the FastAPI Python Backend in a new command window
echo [*] Launching local FastAPI backend...
start "POMpil Backend" cmd /k "cd backend && python run.py"

:: 2. Wait for the backend and local models to warm up (5 seconds)
echo [*] Waiting 5 seconds for local models and vector stores to initialize...
timeout /t 5 /nobreak > null

:: 3. Launch the Electron Desktop frontend
echo [*] Starting React dev server and Electron app...
cd frontend
npm run electron:dev

echo.
echo [!] Electron app has closed. Closing launcher...
pause
