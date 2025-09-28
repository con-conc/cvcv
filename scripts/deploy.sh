#!/bin/bash
# Deployment script for Vibration Table Marker Tracking System

set -e

# Configuration
IMAGE_NAME="vibration-tracker"
VERSION=${1:-latest}
ENVIRONMENT=${2:-production}
REGISTRY=${3:-""}

echo "Deploying Vibration Table Marker Tracking System"
echo "Version: $VERSION"
echo "Environment: $ENVIRONMENT"

# Function to check if command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Function to wait for service to be healthy
wait_for_service() {
    local service=$1
    local max_attempts=30
    local attempt=1

    echo "Waiting for $service to be healthy..."

    while [ $attempt -le $max_attempts ]; do
        if docker-compose -f docker-compose.$ENVIRONMENT.yml ps $service | grep -q "healthy\|Up"; then
            echo "$service is healthy!"
            return 0
        fi

        echo "Attempt $attempt/$max_attempts: $service not ready yet..."
        sleep 10
        ((attempt++))
    done

    echo "ERROR: $service failed to become healthy within timeout"
    return 1
}

# Pre-deployment checks
echo ""
echo "=== Pre-deployment checks ==="

# Check Docker
if ! command_exists docker; then
    echo "ERROR: Docker is not installed"
    exit 1
fi

# Check Docker Compose
if ! command_exists docker-compose; then
    echo "ERROR: Docker Compose is not installed"
    exit 1
fi

# Check if compose file exists
COMPOSE_FILE="docker-compose.$ENVIRONMENT.yml"
if [ ! -f "$COMPOSE_FILE" ]; then
    echo "ERROR: Compose file $COMPOSE_FILE not found"
    exit 1
fi

echo "✓ Docker and Docker Compose are available"
echo "✓ Compose file $COMPOSE_FILE exists"

# Create necessary directories
echo ""
echo "=== Creating directories ==="
sudo mkdir -p /var/lib/vibration-tracker/{postgres,outputs,backups}
sudo chown -R $USER:$USER /var/lib/vibration-tracker/
echo "✓ Created system directories"

# Setup secrets for production
if [ "$ENVIRONMENT" = "production" ]; then
    echo ""
    echo "=== Setting up secrets ==="

    mkdir -p secrets

    # Generate random passwords if they don't exist
    if [ ! -f secrets/db_password.txt ]; then
        openssl rand -base64 32 > secrets/db_password.txt
        echo "✓ Generated database password"
    fi

    if [ ! -f secrets/grafana_password.txt ]; then
        openssl rand -base64 16 > secrets/grafana_password.txt
        echo "✓ Generated Grafana password"
    fi

    chmod 600 secrets/*.txt
    echo "✓ Secured secret files"
fi

# Pull/build images
echo ""
echo "=== Preparing images ==="

if [ -n "$REGISTRY" ]; then
    echo "Pulling images from registry: $REGISTRY"
    docker pull $REGISTRY/$IMAGE_NAME:$VERSION
    docker tag $REGISTRY/$IMAGE_NAME:$VERSION $IMAGE_NAME:$VERSION
else
    echo "Building images locally..."
    ./scripts/build.sh $VERSION
fi

# Stop existing services gracefully
echo ""
echo "=== Stopping existing services ==="
docker-compose -f $COMPOSE_FILE down --remove-orphans || true

# Start database first
echo ""
echo "=== Starting database ==="
if [ "$ENVIRONMENT" = "production" ]; then
    docker-compose -f $COMPOSE_FILE up -d postgres redis
    wait_for_service postgres
    wait_for_service redis
else
    docker-compose -f $COMPOSE_FILE up -d postgres-dev redis-dev
    wait_for_service postgres-dev
    wait_for_service redis-dev
fi

# Start application services
echo ""
echo "=== Starting application services ==="
export VERSION=$VERSION
docker-compose -f $COMPOSE_FILE up -d

# Wait for main application
echo ""
echo "=== Checking application health ==="
wait_for_service vibration-tracker

# Start monitoring (production only)
if [ "$ENVIRONMENT" = "production" ]; then
    echo ""
    echo "=== Starting monitoring stack ==="
    docker-compose -f $COMPOSE_FILE up -d prometheus grafana
    wait_for_service prometheus
    wait_for_service grafana
fi

# Show status
echo ""
echo "=== Deployment Status ==="
docker-compose -f $COMPOSE_FILE ps

# Show access information
echo ""
echo "=== Access Information ==="
if [ "$ENVIRONMENT" = "production" ]; then
    echo "🌐 Application: http://localhost"
    echo "📊 Grafana: http://localhost:3000"
    echo "📈 Prometheus: http://localhost:9090"
    echo "📁 File Server: http://localhost:8080"
    echo ""
    echo "🔐 Grafana admin password: $(cat secrets/grafana_password.txt)"
else
    echo "🚀 Development App: http://localhost:5000"
    echo "📓 Jupyter Lab: http://localhost:8888 (token: dev123)"
    echo "🗄️  PostgreSQL: localhost:5433"
    echo "💾 Redis: localhost:6380"
    echo "📦 MinIO: http://localhost:9001 (minioadmin/minioadmin123)"
fi

echo ""
echo "✅ Deployment completed successfully!"

# Show logs command
echo ""
echo "To view logs:"
echo "  docker-compose -f $COMPOSE_FILE logs -f"

# Show backup command for production
if [ "$ENVIRONMENT" = "production" ]; then
    echo ""
    echo "To create backup:"
    echo "  docker-compose -f $COMPOSE_FILE exec postgres pg_dump -U tracker_user vibration_tracking > backup.sql"
fi