@echo off
echo ========================================
echo   BraTS DICOM Viewer - Quick Start
echo ========================================
echo.

echo [1/3] Starting Orthanc + OHIF...
cd pacs-bridge
docker-compose up -d
cd ..

echo.
echo [2/3] Starting FastAPI Backend...
cd api
start cmd /k "python main.py"
cd ..

echo.
echo [3/3] Opening Patient Selector...
timeout /t 5 /nobreak > nul
start http://localhost:8000/static/index.html

echo.
echo ========================================
echo   All services started!
echo ========================================
echo.
echo   Orthanc Explorer: http://localhost:8042
echo   OHIF Viewer:      http://localhost:8042/ohif/
echo   Patient Selector: http://localhost:8000/static/index.html
echo   API Docs:         http://localhost:8000/docs
echo.
echo Press any key to exit...
pause > nul
