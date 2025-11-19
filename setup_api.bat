@echo off
echo ========================================
echo   BraTS DICOM API - Setup
echo ========================================
echo.

echo Installing Python dependencies...
cd api
pip install -r requirements.txt
cd ..

echo.
echo Creating cache directory...
mkdir dicom_cache 2>nul

echo.
echo Pulling Docker images...
cd pacs-bridge
docker-compose pull
cd ..

echo.
echo ========================================
echo   Setup Complete!
echo ========================================
echo.
echo Run start_viewer.bat to launch the system
echo.
pause
