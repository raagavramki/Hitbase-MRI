@echo off
echo ========================================
echo   Clear Cache and Restart Services
echo ========================================
echo.
echo WARNING: This will delete all cached DICOM files
echo and clear Orthanc database.
echo.
pause

echo.
echo [1/6] Stopping all services...
cd pacs-bridge
docker-compose down
cd ..
taskkill /F /IM python.exe 2>nul

echo.
echo [2/6] Clearing DICOM cache...
if exist dicom_cache (
    echo Deleting dicom_cache directory...
    rmdir /S /Q dicom_cache
    echo ✓ Cache cleared
) else (
    echo No cache directory found
)

echo.
echo [3/6] Clearing Orthanc database...
if exist pacs-bridge\orthanc-db (
    echo Deleting orthanc-db directory...
    rmdir /S /Q pacs-bridge\orthanc-db
    echo ✓ Orthanc database cleared
) else (
    echo No Orthanc database found
)

echo.
echo [4/6] Starting Docker services...
cd pacs-bridge
docker-compose up -d
cd ..

echo.
echo Waiting 15 seconds for Orthanc to initialize...
timeout /t 15 /nobreak > nul

echo.
echo [5/6] Starting FastAPI Backend...
cd api
start cmd /k "python main.py"
cd ..

echo.
echo [6/6] Testing connections...
timeout /t 5 /nobreak > nul
curl -s http://localhost:8042/system > nul 2>&1
if %errorlevel% equ 0 (
    echo ✓ Orthanc is running
) else (
    echo ✗ Orthanc not responding
)

curl -s http://localhost:8080/dicom-web/studies > nul 2>&1
if %errorlevel% equ 0 (
    echo ✓ DICOMweb endpoint is working
) else (
    echo ✗ DICOMweb not responding
)

echo.
echo ========================================
echo   Cache cleared and services restarted!
echo ========================================
echo.
echo Next steps:
echo 1. Open: http://localhost:8000/static/index.html
echo 2. Select a patient
echo 3. Click "Load Study in OHIF"
echo 4. DICOM files will be regenerated with VALID UIDs
echo.
echo Press any key to exit...
pause > nul

