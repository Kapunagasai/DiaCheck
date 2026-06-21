@echo off
echo ============================================================
echo   Women's Diabetes AI Portal — Microservices Launcher
echo ============================================================
echo.
echo [1/3] Starting ML Prediction Service on port 8001...
start "ML Service (Port 8001)" cmd /k "cd /d D:\Project\Diabetes_Final_System && .\venv\Scripts\python.exe ml_service.py"

timeout /t 3 /nobreak >nul

echo [2/3] Starting Chatbot Service on port 8002...
start "Chatbot Service (Port 8002)" cmd /k "cd /d D:\Project\Diabetes_Final_System && .\venv\Scripts\python.exe chatbot_service.py"

timeout /t 2 /nobreak >nul

echo [3/4] Starting Core API Service on port 8003...
start "Core API Service (Port 8003)" cmd /k "cd /d D:\Project\Diabetes_Final_System && .\venv\Scripts\python.exe core_service.py"

timeout /t 2 /nobreak >nul

echo [4/4] Starting Angular Frontend (ng serve)...
start "Angular Frontend (Port 4200)" cmd /k "cd /d D:\Project\Diabetes_Final_System\frontend && npm run start"

echo.
echo ============================================================
echo   All services launched!
echo   ML Service  : http://127.0.0.1:8001
echo   Chatbot     : http://127.0.0.1:8002
echo   Core API    : http://127.0.0.1:8003
echo   Angular     : http://localhost:4200
echo ============================================================
echo.
pause
