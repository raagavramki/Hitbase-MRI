@echo off
echo ========================================
echo   Testing All Service Connections
echo ========================================
echo.

echo [1/6] Testing Orthanc PACS (port 8042)...
curl -s http://localhost:8042/system > nul 2>&1
if %errorlevel% equ 0 (
    echo ✓ Orthanc is running
) else (
    echo ✗ Orthanc is NOT responding
    echo   Run: cd pacs-bridge ^&^& docker-compose up -d
)
echo.

echo [2/6] Testing Orthanc DICOMweb endpoint...
curl -s http://localhost:8042/dicom-web/studies > nul 2>&1
if %errorlevel% equ 0 (
    echo ✓ DICOMweb is enabled on Orthanc
) else (
    echo ✗ DICOMweb endpoint not found
    echo   Check pacs-bridge/orthanc.json configuration
)
echo.

echo [3/6] Testing nginx CORS proxy (port 8080)...
curl -s http://localhost:8080/dicom-web/studies > nul 2>&1
if %errorlevel% equ 0 (
    echo ✓ nginx proxy is working
) else (
    echo ✗ nginx proxy is NOT responding
    echo   Run: cd pacs-bridge ^&^& docker-compose restart orthanc-nginx
)
echo.

echo [4/6] Testing OHIF Viewer (Orthanc built-in, port 8042)...
curl -s http://localhost:8042/ohif/ > nul 2>&1
if %errorlevel% equ 0 (
    echo ✓ OHIF is running
) else (
    echo ✗ OHIF is NOT responding
    echo   Run: cd pacs-bridge ^&^& docker-compose restart ohif
)
echo.

echo [5/6] Testing FastAPI Backend (port 8000)...
curl -s http://localhost:8000/health > nul 2>&1
if %errorlevel% equ 0 (
    echo ✓ FastAPI is running
) else (
    echo ✗ FastAPI is NOT responding
    echo   Run: cd api ^&^& python main.py
)
echo.

echo [6/6] Checking Docker containers...
docker ps --format "table {{.Names}}\t{{.Status}}" | findstr /C:"orthanc" /C:"ohif" /C:"nginx"
echo.

echo ========================================
echo   Service URLs
echo ========================================
echo   Orthanc Explorer: http://localhost:8042/app/explorer.html
echo   OHIF Viewer:      http://localhost:8042/ohif/
echo   Patient Selector: http://localhost:8000/static/index.html
echo   API Docs:         http://localhost:8000/docs
echo.
echo Press any key to exit...
pause > nul

