@echo off
echo ========================================
echo   Restarting All Services (Fixed Ports)
echo ========================================
echo.

echo [1/4] Stopping existing services...
cd pacs-bridge
docker-compose down
cd ..

echo.
echo [2/4] Killing any running Python processes...
taskkill /F /IM python.exe 2>nul
timeout /t 2 /nobreak > nul

echo.
echo [3/4] Starting Docker services (Orthanc + OHIF)...
cd pacs-bridge
docker-compose up -d
cd ..

echo.
echo Waiting 10 seconds for Orthanc to initialize...
timeout /t 10 /nobreak > nul

echo.
echo [4/4] Starting FastAPI Backend...
cd api
start cmd /k "python main.py"
cd ..

echo.
echo ========================================
echo   All services restarted!
echo ========================================
echo.
echo   Orthanc PACS:     http://localhost:8042
echo   OHIF Viewer:      http://localhost:8042/ohif/
echo   Patient Selector: http://localhost:8000/static/index.html
echo   API Docs:         http://localhost:8000/docs
echo.
echo Testing DICOMweb endpoint...
timeout /t 3 /nobreak > nul
curl -s http://localhost:8080/dicom-web/studies > nul 2>&1
if %errorlevel% equ 0 (
    echo ✓ DICOMweb endpoint is working!
) else (
    echo ✗ Warning: DICOMweb endpoint not responding yet
    echo   Wait a few more seconds and try again
)
echo.
echo Opening patient selector in 5 seconds...
timeout /t 5 /nobreak > nul
start http://localhost:8000/static/index.html
echo.
echo Press any key to exit...
pause > nul

