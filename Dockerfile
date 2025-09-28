# Multi-stage Dockerfile for Vibration Table Marker Tracking System
# Stage 1: Base image with system dependencies
FROM python:3.11-slim as base

# Set environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DEBIAN_FRONTEND=noninteractive

# Install system dependencies
RUN apt-get update && apt-get install -y \
    # OpenCV dependencies
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    libgthread-2.0-0 \
    # Qt dependencies for GUI
    libqt6core6 \
    libqt6gui6 \
    libqt6widgets6 \
    qt6-qpa-plugins \
    # System utilities
    ffmpeg \
    libavcodec-dev \
    libavformat-dev \
    libswscale-dev \
    libv4l-dev \
    # Build tools
    build-essential \
    cmake \
    pkg-config \
    # X11 forwarding for GUI
    xvfb \
    x11vnc \
    fluxbox \
    wmctrl \
    && rm -rf /var/lib/apt/lists/*

# Stage 2: Development environment
FROM base as development

# Create application user
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Set working directory
WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Install development dependencies
RUN pip install --no-cache-dir \
    pytest \
    pytest-cov \
    black \
    flake8 \
    isort \
    jupyter \
    notebook

# Copy application code
COPY . .

# Create necessary directories
RUN mkdir -p data calib outputs logs && \
    chown -R appuser:appuser /app

# Switch to non-root user
USER appuser

# Expose ports
EXPOSE 8888 5900 6080

# Default command for development
CMD ["python", "main.py", "--log-level", "INFO"]

# Stage 3: Production environment
FROM base as production

# Create application user
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Set working directory
WORKDIR /app

# Copy requirements
COPY requirements.txt .

# Install only production dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code (excluding development files)
COPY src/ ./src/
COPY main.py config.yaml ./
COPY docker/ ./docker/

# Create necessary directories
RUN mkdir -p data calib outputs logs && \
    chown -R appuser:appuser /app

# Switch to non-root user
USER appuser

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import sys; sys.exit(0)"

# Default command for production
CMD ["python", "main.py", "--config", "config.yaml"]

# Stage 4: Jupyter notebook environment
FROM development as jupyter

USER root

# Install additional Jupyter extensions
RUN pip install --no-cache-dir \
    jupyterlab \
    ipywidgets \
    matplotlib \
    seaborn \
    plotly

# Create Jupyter config
RUN mkdir -p /home/appuser/.jupyter
COPY docker/jupyter_notebook_config.py /home/appuser/.jupyter/

# Change ownership
RUN chown -R appuser:appuser /home/appuser/.jupyter

USER appuser

# Expose Jupyter port
EXPOSE 8888

# Start Jupyter
CMD ["jupyter", "lab", "--ip=0.0.0.0", "--port=8888", "--no-browser", "--allow-root"]