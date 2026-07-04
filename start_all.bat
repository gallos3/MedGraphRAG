@echo off
echo ============================================
echo     MedGraphRAG - Medical Education Tool
echo ============================================
echo.

echo [1/3] Starting Backend (Flask API)...
start cmd /k "cd backend && python server.py"

timeout /t 3 >nul

echo [2/3] Starting Frontend (React)...
start cmd /k "cd frontend && npm run dev"

timeout /t 3 >nul

echo [3/3] Opening browser...
start http://localhost:5173

echo.
echo ============================================
echo     All services started!
echo     Frontend: http://localhost:5173
echo     Backend:  http://localhost:5050
echo     Neo4j:    http://localhost:7474
echo ============================================

exit
