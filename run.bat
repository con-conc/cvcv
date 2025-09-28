@echo off
REM Quick start script for Windows

echo Vibration Table Marker Tracking System - Quick Start
echo.

set CHOICE=%1

if "%CHOICE%"=="dev" (
    echo Starting development environment...
    docker-compose -f docker-compose.dev.yml up
) else if "%CHOICE%"=="prod" (
    echo Starting production environment...
    docker-compose -f docker-compose.prod.yml up -d
) else if "%CHOICE%"=="build" (
    echo Building Docker images...
    call scripts\build.bat latest
) else if "%CHOICE%"=="jupyter" (
    echo Starting Jupyter Lab...
    docker-compose -f docker-compose.dev.yml up jupyter-dev
) else (
    echo Usage: run.bat [dev^|prod^|build^|jupyter]
    echo.
    echo Commands:
    echo   dev      - Start development environment
    echo   prod     - Start production environment
    echo   build    - Build Docker images
    echo   jupyter  - Start Jupyter Lab only
    echo.
    echo Example: run.bat dev
)