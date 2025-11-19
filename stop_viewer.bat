@echo off
echo ========================================
echo   Stopping BraTS DICOM Viewer
echo ========================================
echo.

echo Stopping Docker containers...
cd pacs-bridge
docker-compose down
cd ..

echo.
echo Stopping FastAPI (close the window manually)
echo.
echo ========================================
echo   Services stopped
echo ========================================
pause
