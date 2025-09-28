@echo off
REM Build script for Vibration Table Marker Tracking System (Windows)

echo Building Vibration Table Marker Tracking System...

REM Set variables
set IMAGE_NAME=vibration-tracker
set VERSION=%1
if "%VERSION%"=="" set VERSION=latest

echo Building version: %VERSION%

REM Build development image
echo.
echo [1/4] Building development image...
docker build --target development -t %IMAGE_NAME%:dev-%VERSION% .
if errorlevel 1 (
    echo ERROR: Failed to build development image
    exit /b 1
)

REM Build production image
echo.
echo [2/4] Building production image...
docker build --target production -t %IMAGE_NAME%:%VERSION% .
if errorlevel 1 (
    echo ERROR: Failed to build production image
    exit /b 1
)

REM Build Jupyter image
echo.
echo [3/4] Building Jupyter image...
docker build --target jupyter -t %IMAGE_NAME%:jupyter-%VERSION% .
if errorlevel 1 (
    echo ERROR: Failed to build Jupyter image
    exit /b 1
)

REM Tag latest if this is the latest version
if "%VERSION%" neq "latest" (
    echo.
    echo [4/4] Tagging as latest...
    docker tag %IMAGE_NAME%:%VERSION% %IMAGE_NAME%:latest
    docker tag %IMAGE_NAME%:dev-%VERSION% %IMAGE_NAME%:dev-latest
    docker tag %IMAGE_NAME%:jupyter-%VERSION% %IMAGE_NAME%:jupyter-latest
)

echo.
echo Build completed successfully!
echo.
echo Available images:
docker images %IMAGE_NAME%

echo.
echo To run development environment:
echo   docker-compose -f docker-compose.dev.yml up
echo.
echo To run production environment:
echo   docker-compose -f docker-compose.prod.yml up -d
echo.
echo To run Jupyter notebook:
echo   docker run -p 8888:8888 %IMAGE_NAME%:jupyter-%VERSION%