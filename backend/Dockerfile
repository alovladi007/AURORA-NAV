# Multi-stage Dockerfile for AURORA-NAV Backend
# Optimized for production with layer caching and minimal image size

# Stage 1: Builder
FROM python:3.11-slim AS builder

WORKDIR /app

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    make \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Copy dependency files
COPY pyproject.toml README.md ./

# Create virtual environment and install dependencies
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

ARG AURORA_INSTALL_ML=false
RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
    if [ "$AURORA_INSTALL_ML" = "true" ]; then \
      pip install --no-cache-dir -e ".[ml]"; \
    else pip install --no-cache-dir -e "."; fi

# Stage 2: Runtime
FROM python:3.11-slim

WORKDIR /app

# Install runtime dependencies only
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    postgresql-client \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH=/app

# Create non-root user
RUN useradd -m -u 1000 aurora && \
    mkdir -p /app/uploads /app/models && \
    chown -R aurora:aurora /app

# Copy application code
COPY --chown=aurora:aurora . .

# Switch to non-root user
USER aurora

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/live || exit 1

# Run with production-optimized settings
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4", "--loop", "uvloop", "--http", "httptools"]
