#!/bin/bash
# Build script for Vibration Table Marker Tracking System (Linux/macOS)

set -e  # Exit on any error

echo "Building Vibration Table Marker Tracking System..."

# Set variables
IMAGE_NAME="vibration-tracker"
VERSION=${1:-latest}

echo "Building version: $VERSION"

# Build development image
echo ""
echo "[1/4] Building development image..."
docker build --target development -t $IMAGE_NAME:dev-$VERSION .

# Build production image
echo ""
echo "[2/4] Building production image..."
docker build --target production -t $IMAGE_NAME:$VERSION .

# Build Jupyter image
echo ""
echo "[3/4] Building Jupyter image..."
docker build --target jupyter -t $IMAGE_NAME:jupyter-$VERSION .

# Tag latest if this is not already latest
if [ "$VERSION" != "latest" ]; then
    echo ""
    echo "[4/4] Tagging as latest..."
    docker tag $IMAGE_NAME:$VERSION $IMAGE_NAME:latest
    docker tag $IMAGE_NAME:dev-$VERSION $IMAGE_NAME:dev-latest
    docker tag $IMAGE_NAME:jupyter-$VERSION $IMAGE_NAME:jupyter-latest
fi

echo ""
echo "Build completed successfully!"
echo ""
echo "Available images:"
docker images $IMAGE_NAME

echo ""
echo "To run development environment:"
echo "  docker-compose -f docker-compose.dev.yml up"
echo ""
echo "To run production environment:"
echo "  docker-compose -f docker-compose.prod.yml up -d"
echo ""
echo "To run Jupyter notebook:"
echo "  docker run -p 8888:8888 $IMAGE_NAME:jupyter-$VERSION"