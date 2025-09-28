#!/bin/bash
# Quick start script for Linux/macOS

echo "Vibration Table Marker Tracking System - Quick Start"
echo ""

CHOICE=$1

case $CHOICE in
    dev)
        echo "Starting development environment..."
        docker-compose -f docker-compose.dev.yml up
        ;;
    prod)
        echo "Starting production environment..."
        ./scripts/deploy.sh latest production
        ;;
    build)
        echo "Building Docker images..."
        ./scripts/build.sh latest
        ;;
    jupyter)
        echo "Starting Jupyter Lab..."
        docker-compose -f docker-compose.dev.yml up jupyter-dev
        ;;
    stop)
        echo "Stopping all services..."
        docker-compose -f docker-compose.dev.yml down
        docker-compose -f docker-compose.prod.yml down
        ;;
    clean)
        echo "Cleaning up Docker resources..."
        docker-compose -f docker-compose.dev.yml down -v
        docker-compose -f docker-compose.prod.yml down -v
        docker system prune -f
        ;;
    *)
        echo "Usage: ./run.sh [dev|prod|build|jupyter|stop|clean]"
        echo ""
        echo "Commands:"
        echo "  dev      - Start development environment"
        echo "  prod     - Start production environment"
        echo "  build    - Build Docker images"
        echo "  jupyter  - Start Jupyter Lab only"
        echo "  stop     - Stop all services"
        echo "  clean    - Clean up all Docker resources"
        echo ""
        echo "Example: ./run.sh dev"
        ;;
esac