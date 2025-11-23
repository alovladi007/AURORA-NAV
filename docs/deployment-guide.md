# AURORA-NAV Enterprise Deployment Guide

## Table of Contents
1. [Overview](#overview)
2. [Prerequisites](#prerequisites)
3. [Docker Deployment](#docker-deployment)
4. [Kubernetes Deployment](#kubernetes-deployment)
5. [Database Setup](#database-setup)
6. [Environment Configuration](#environment-configuration)
7. [SSL/TLS Configuration](#ssltls-configuration)
8. [Monitoring & Logging](#monitoring--logging)
9. [Backup & Recovery](#backup--recovery)
10. [Security Hardening](#security-hardening)
11. [Performance Tuning](#performance-tuning)
12. [Scaling](#scaling)
13. [Troubleshooting](#troubleshooting)

## Overview

This guide covers production deployment of AURORA-NAV Enterprise. The platform supports multiple deployment models:

- **Docker Compose**: Single-server deployment (development/small teams)
- **Kubernetes**: Multi-server deployment (enterprise/high availability)
- **Hybrid**: Docker + managed database (AWS RDS, GCP Cloud SQL)

### Architecture Components

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Nginx     │────▶│  Frontend   │────▶│   Backend   │
│ (Reverse    │     │  (Next.js)  │     │  (FastAPI)  │
│  Proxy)     │     └─────────────┘     └─────────────┘
└─────────────┘                               │
                                              │
                    ┌─────────────┬───────────┴────────┬─────────────┐
                    │             │                    │             │
               ┌────▼────┐   ┌────▼────┐         ┌────▼────┐   ┌────▼────┐
               │PostgreSQL│  │  Redis  │         │ Celery  │   │ML Models│
               │  +PostGIS│  │(Cache)  │         │Workers  │   │ (TF)    │
               └─────────┘   └─────────┘         └─────────┘   └─────────┘
```

### System Requirements

**Minimum** (Development/Testing):
- CPU: 4 cores
- RAM: 8 GB
- Disk: 50 GB SSD
- OS: Ubuntu 20.04+ / RHEL 8+ / Debian 11+

**Recommended** (Production):
- CPU: 8+ cores
- RAM: 16+ GB
- Disk: 200+ GB NVMe SSD
- OS: Ubuntu 22.04 LTS

**High Availability** (Enterprise):
- CPU: 16+ cores per node, 3+ nodes
- RAM: 32+ GB per node
- Disk: 500+ GB NVMe SSD (RAID 10)
- Network: 10 Gbps

## Prerequisites

### Required Software

1. **Docker Engine** 24.0+
   ```bash
   curl -fsSL https://get.docker.com -o get-docker.sh
   sudo sh get-docker.sh
   sudo usermod -aG docker $USER
   ```

2. **Docker Compose** 2.20+
   ```bash
   sudo curl -L "https://github.com/docker/compose/releases/download/v2.20.0/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
   sudo chmod +x /usr/local/bin/docker-compose
   ```

3. **kubectl** (for Kubernetes):
   ```bash
   curl -LO "https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
   sudo install -o root -g root -m 0755 kubectl /usr/local/bin/kubectl
   ```

4. **Helm** 3.0+ (for Kubernetes):
   ```bash
   curl https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | bash
   ```

### Domain and DNS

For production, you need:
- Domain name (e.g., `aurora-nav.example.com`)
- DNS A/AAAA records pointing to your server IP
- Wildcard DNS (optional) for multi-tenant subdomains

### SSL Certificate

Option 1: **Let's Encrypt** (Free, automated)
```bash
sudo apt install certbot python3-certbot-nginx
sudo certbot --nginx -d aurora-nav.example.com -d api.aurora-nav.example.com
```

Option 2: **Commercial Certificate** (OV/EV validation)
- Purchase from CA (DigiCert, Sectigo, GlobalSign)
- Generate CSR and private key
- Install certificate chain

## Docker Deployment

### Production Docker Compose

Create `docker-compose.prod.yml`:

```yaml
version: '3.8'

services:
  postgres:
    image: postgis/postgis:15-3.3
    restart: always
    environment:
      POSTGRES_USER: aurora
      POSTGRES_PASSWORD_FILE: /run/secrets/postgres_password
      POSTGRES_DB: aurora_nav
      POSTGRES_INITDB_ARGS: "--encoding=UTF8 --locale=en_US.UTF-8"
    secrets:
      - postgres_password
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./backups:/backups
    networks:
      - aurora_internal
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U aurora"]
      interval: 10s
      timeout: 5s
      retries: 5
    deploy:
      resources:
        limits:
          cpus: '4'
          memory: 8G
        reservations:
          cpus: '2'
          memory: 4G

  redis:
    image: redis:7-alpine
    restart: always
    command: redis-server --requirepass ${REDIS_PASSWORD} --appendonly yes
    volumes:
      - redis_data:/data
    networks:
      - aurora_internal
    healthcheck:
      test: ["CMD", "redis-cli", "--raw", "incr", "ping"]
      interval: 10s
      timeout: 3s
      retries: 5
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 2G

  backend:
    build:
      context: ./backend
      dockerfile: Dockerfile.prod
    restart: always
    environment:
      DATABASE_URL: postgresql://aurora:${POSTGRES_PASSWORD}@postgres:5432/aurora_nav
      REDIS_URL: redis://:${REDIS_PASSWORD}@redis:6379/0
      SECRET_KEY_FILE: /run/secrets/jwt_secret
      ENVIRONMENT: production
      CORS_ORIGINS: https://aurora-nav.example.com
      LOG_LEVEL: INFO
    secrets:
      - jwt_secret
      - postgres_password
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    networks:
      - aurora_internal
      - aurora_public
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 3
    deploy:
      replicas: 3
      resources:
        limits:
          cpus: '4'
          memory: 8G

  celery-worker:
    build:
      context: ./backend
      dockerfile: Dockerfile.prod
    restart: always
    command: celery -A app.workers.celery_app worker --loglevel=info --concurrency=4
    environment:
      DATABASE_URL: postgresql://aurora:${POSTGRES_PASSWORD}@postgres:5432/aurora_nav
      REDIS_URL: redis://:${REDIS_PASSWORD}@redis:6379/0
    secrets:
      - postgres_password
    depends_on:
      - postgres
      - redis
    networks:
      - aurora_internal
    deploy:
      replicas: 2
      resources:
        limits:
          cpus: '8'
          memory: 16G

  celery-beat:
    build:
      context: ./backend
      dockerfile: Dockerfile.prod
    restart: always
    command: celery -A app.workers.celery_app beat --loglevel=info
    environment:
      DATABASE_URL: postgresql://aurora:${POSTGRES_PASSWORD}@postgres:5432/aurora_nav
      REDIS_URL: redis://:${REDIS_PASSWORD}@redis:6379/0
    secrets:
      - postgres_password
    depends_on:
      - postgres
      - redis
    networks:
      - aurora_internal

  frontend:
    build:
      context: ./frontend
      dockerfile: Dockerfile.prod
      args:
        NEXT_PUBLIC_API_URL: https://api.aurora-nav.example.com
    restart: always
    networks:
      - aurora_public
    deploy:
      replicas: 2
      resources:
        limits:
          cpus: '2'
          memory: 2G

  nginx:
    image: nginx:1.25-alpine
    restart: always
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
      - ./nginx/ssl:/etc/nginx/ssl:ro
      - nginx_cache:/var/cache/nginx
    depends_on:
      - frontend
      - backend
    networks:
      - aurora_public
    deploy:
      resources:
        limits:
          cpus: '2'
          memory: 1G

networks:
  aurora_internal:
    driver: bridge
    internal: true
  aurora_public:
    driver: bridge

volumes:
  postgres_data:
  redis_data:
  nginx_cache:

secrets:
  postgres_password:
    file: ./secrets/postgres_password.txt
  jwt_secret:
    file: ./secrets/jwt_secret.txt
```

### Production Dockerfiles

**backend/Dockerfile.prod**:
```dockerfile
FROM python:3.11-slim as builder

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    postgresql-client \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY pyproject.toml setup.py ./
RUN pip install --no-cache-dir build && \
    python -m build && \
    pip install --no-cache-dir dist/*.whl

FROM python:3.11-slim

WORKDIR /app

# Install runtime dependencies
RUN apt-get update && apt-get install -y \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy installed packages from builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application code
COPY . .

# Create non-root user
RUN useradd -m -u 1000 aurora && chown -R aurora:aurora /app
USER aurora

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
  CMD curl -f http://localhost:8000/health || exit 1

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
```

**frontend/Dockerfile.prod**:
```dockerfile
FROM node:18-alpine AS builder

WORKDIR /app

# Install dependencies
COPY package*.json ./
RUN npm ci --only=production

# Copy source and build
COPY . .
ARG NEXT_PUBLIC_API_URL
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
RUN npm run build

FROM node:18-alpine

WORKDIR /app

# Copy built application
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/package*.json ./
COPY --from=builder /app/public ./public

# Create non-root user
RUN addgroup -g 1000 aurora && adduser -D -u 1000 -G aurora aurora
RUN chown -R aurora:aurora /app
USER aurora

EXPOSE 3000

CMD ["npm", "start"]
```

### Nginx Configuration

**nginx/nginx.conf**:
```nginx
user nginx;
worker_processes auto;
error_log /var/log/nginx/error.log warn;
pid /var/run/nginx.pid;

events {
    worker_connections 4096;
    use epoll;
}

http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;

    log_format main '$remote_addr - $remote_user [$time_local] "$request" '
                    '$status $body_bytes_sent "$http_referer" '
                    '"$http_user_agent" "$http_x_forwarded_for"';

    access_log /var/log/nginx/access.log main;

    sendfile on;
    tcp_nopush on;
    tcp_nodelay on;
    keepalive_timeout 65;
    types_hash_max_size 2048;
    client_max_body_size 100M;

    # Gzip compression
    gzip on;
    gzip_vary on;
    gzip_proxied any;
    gzip_comp_level 6;
    gzip_types text/plain text/css text/xml text/javascript
               application/json application/javascript application/xml+rss
               application/rss+xml font/truetype font/opentype
               application/vnd.ms-fontobject image/svg+xml;

    # Security headers
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;

    # Rate limiting
    limit_req_zone $binary_remote_addr zone=api_limit:10m rate=10r/s;
    limit_req_zone $binary_remote_addr zone=login_limit:10m rate=5r/m;

    # SSL configuration
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers 'ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256:ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384';
    ssl_prefer_server_ciphers off;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 10m;
    ssl_stapling on;
    ssl_stapling_verify on;

    # Upstream backends
    upstream backend {
        least_conn;
        server backend:8000 max_fails=3 fail_timeout=30s;
    }

    upstream frontend {
        least_conn;
        server frontend:3000 max_fails=3 fail_timeout=30s;
    }

    # HTTP redirect to HTTPS
    server {
        listen 80;
        server_name aurora-nav.example.com api.aurora-nav.example.com;
        return 301 https://$server_name$request_uri;
    }

    # Main frontend
    server {
        listen 443 ssl http2;
        server_name aurora-nav.example.com;

        ssl_certificate /etc/nginx/ssl/fullchain.pem;
        ssl_certificate_key /etc/nginx/ssl/privkey.pem;

        location / {
            proxy_pass http://frontend;
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection 'upgrade';
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;
            proxy_cache_bypass $http_upgrade;
        }

        location /_next/static {
            proxy_pass http://frontend;
            proxy_cache nginx_cache;
            proxy_cache_valid 200 60m;
            proxy_cache_use_stale error timeout updating http_500 http_502 http_503 http_504;
            add_header Cache-Control "public, immutable";
        }
    }

    # API backend
    server {
        listen 443 ssl http2;
        server_name api.aurora-nav.example.com;

        ssl_certificate /etc/nginx/ssl/fullchain.pem;
        ssl_certificate_key /etc/nginx/ssl/privkey.pem;

        location / {
            limit_req zone=api_limit burst=20 nodelay;

            proxy_pass http://backend;
            proxy_http_version 1.1;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
            proxy_set_header X-Forwarded-Proto $scheme;

            # Timeouts for long-running simulations
            proxy_connect_timeout 60s;
            proxy_send_timeout 300s;
            proxy_read_timeout 300s;
        }

        location /api/v1/auth/login {
            limit_req zone=login_limit burst=5 nodelay;
            proxy_pass http://backend;
        }

        location /docs {
            proxy_pass http://backend;
        }

        location /health {
            proxy_pass http://backend;
            access_log off;
        }
    }

    # Cache configuration
    proxy_cache_path /var/cache/nginx levels=1:2 keys_zone=nginx_cache:10m max_size=1g
                     inactive=60m use_temp_path=off;
}
```

### Deployment Steps

1. **Clone repository on production server**:
   ```bash
   git clone https://github.com/yourorg/AURORA-NAV.git
   cd AURORA-NAV
   ```

2. **Create secrets directory**:
   ```bash
   mkdir -p secrets
   openssl rand -base64 32 > secrets/postgres_password.txt
   openssl rand -base64 64 > secrets/jwt_secret.txt
   chmod 600 secrets/*
   ```

3. **Create environment file**:
   ```bash
   cat > .env.prod <<EOF
   POSTGRES_PASSWORD=$(cat secrets/postgres_password.txt)
   REDIS_PASSWORD=$(openssl rand -base64 32)
   ENVIRONMENT=production
   EOF
   chmod 600 .env.prod
   ```

4. **Build and start services**:
   ```bash
   docker-compose -f docker-compose.prod.yml build
   docker-compose -f docker-compose.prod.yml up -d
   ```

5. **Run database migrations**:
   ```bash
   docker-compose -f docker-compose.prod.yml exec backend alembic upgrade head
   ```

6. **Create admin user**:
   ```bash
   docker-compose -f docker-compose.prod.yml exec backend python -m app.scripts.create_admin \
     --email admin@example.com \
     --password "$(openssl rand -base64 16)"
   ```

7. **Verify deployment**:
   ```bash
   curl https://api.aurora-nav.example.com/health
   curl https://aurora-nav.example.com
   ```

## Kubernetes Deployment

### Namespace and Secrets

```bash
# Create namespace
kubectl create namespace aurora-nav

# Create secrets
kubectl create secret generic aurora-postgres \
  --from-literal=password=$(openssl rand -base64 32) \
  -n aurora-nav

kubectl create secret generic aurora-jwt \
  --from-literal=secret=$(openssl rand -base64 64) \
  -n aurora-nav

kubectl create secret generic aurora-redis \
  --from-literal=password=$(openssl rand -base64 32) \
  -n aurora-nav
```

### PostgreSQL StatefulSet

**k8s/postgres-statefulset.yaml**:
```yaml
apiVersion: v1
kind: Service
metadata:
  name: postgres
  namespace: aurora-nav
spec:
  ports:
  - port: 5432
  clusterIP: None
  selector:
    app: postgres
---
apiVersion: apps/v1
kind: StatefulSet
metadata:
  name: postgres
  namespace: aurora-nav
spec:
  serviceName: postgres
  replicas: 1
  selector:
    matchLabels:
      app: postgres
  template:
    metadata:
      labels:
        app: postgres
    spec:
      containers:
      - name: postgres
        image: postgis/postgis:15-3.3
        ports:
        - containerPort: 5432
        env:
        - name: POSTGRES_DB
          value: aurora_nav
        - name: POSTGRES_USER
          value: aurora
        - name: POSTGRES_PASSWORD
          valueFrom:
            secretKeyRef:
              name: aurora-postgres
              key: password
        volumeMounts:
        - name: postgres-data
          mountPath: /var/lib/postgresql/data
        resources:
          requests:
            cpu: "2"
            memory: "4Gi"
          limits:
            cpu: "4"
            memory: "8Gi"
        livenessProbe:
          exec:
            command: ["pg_isready", "-U", "aurora"]
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          exec:
            command: ["pg_isready", "-U", "aurora"]
          initialDelaySeconds: 5
          periodSeconds: 5
  volumeClaimTemplates:
  - metadata:
      name: postgres-data
    spec:
      accessModes: [ "ReadWriteOnce" ]
      storageClassName: "fast-ssd"
      resources:
        requests:
          storage: 200Gi
```

### Backend Deployment

**k8s/backend-deployment.yaml**:
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: backend
  namespace: aurora-nav
spec:
  replicas: 3
  selector:
    matchLabels:
      app: backend
  template:
    metadata:
      labels:
        app: backend
    spec:
      containers:
      - name: backend
        image: your-registry/aurora-backend:latest
        ports:
        - containerPort: 8000
        env:
        - name: DATABASE_URL
          value: postgresql://aurora:$(POSTGRES_PASSWORD)@postgres:5432/aurora_nav
        - name: POSTGRES_PASSWORD
          valueFrom:
            secretKeyRef:
              name: aurora-postgres
              key: password
        - name: SECRET_KEY
          valueFrom:
            secretKeyRef:
              name: aurora-jwt
              key: secret
        - name: REDIS_URL
          value: redis://:$(REDIS_PASSWORD)@redis:6379/0
        - name: REDIS_PASSWORD
          valueFrom:
            secretKeyRef:
              name: aurora-redis
              key: password
        - name: ENVIRONMENT
          value: production
        resources:
          requests:
            cpu: "1"
            memory: "2Gi"
          limits:
            cpu: "4"
            memory: "8Gi"
        livenessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 5
          periodSeconds: 5
---
apiVersion: v1
kind: Service
metadata:
  name: backend
  namespace: aurora-nav
spec:
  selector:
    app: backend
  ports:
  - port: 8000
    targetPort: 8000
  type: ClusterIP
```

### Ingress Configuration

**k8s/ingress.yaml**:
```yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: aurora-ingress
  namespace: aurora-nav
  annotations:
    cert-manager.io/cluster-issuer: "letsencrypt-prod"
    nginx.ingress.kubernetes.io/ssl-redirect: "true"
    nginx.ingress.kubernetes.io/rate-limit: "100"
spec:
  ingressClassName: nginx
  tls:
  - hosts:
    - aurora-nav.example.com
    - api.aurora-nav.example.com
    secretName: aurora-tls
  rules:
  - host: aurora-nav.example.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: frontend
            port:
              number: 3000
  - host: api.aurora-nav.example.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: backend
            port:
              number: 8000
```

### Deploy to Kubernetes

```bash
# Apply all configurations
kubectl apply -f k8s/

# Check pod status
kubectl get pods -n aurora-nav

# Run migrations
kubectl exec -it deployment/backend -n aurora-nav -- alembic upgrade head

# View logs
kubectl logs -f deployment/backend -n aurora-nav
```

## Database Setup

### Initial Configuration

```bash
# Connect to PostgreSQL
docker exec -it aurora-postgres psql -U aurora -d aurora_nav

# Enable PostGIS extension
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;

# Verify extensions
\dx
```

### Performance Tuning

Add to PostgreSQL configuration:
```ini
# Memory
shared_buffers = 4GB
effective_cache_size = 12GB
maintenance_work_mem = 1GB
work_mem = 64MB

# Checkpoints
checkpoint_completion_target = 0.9
wal_buffers = 16MB
default_statistics_target = 100

# Query planner
random_page_cost = 1.1  # For SSD
effective_io_concurrency = 200

# Connections
max_connections = 200
```

### Automated Backups

**backup.sh**:
```bash
#!/bin/bash
BACKUP_DIR=/backups
DATE=$(date +%Y%m%d_%H%M%S)
DB_NAME=aurora_nav
RETENTION_DAYS=30

# Full backup
pg_dump -U aurora -Fc $DB_NAME > $BACKUP_DIR/aurora_${DATE}.dump

# Compress
gzip $BACKUP_DIR/aurora_${DATE}.dump

# Upload to S3
aws s3 cp $BACKUP_DIR/aurora_${DATE}.dump.gz s3://aurora-backups/db/

# Delete old backups
find $BACKUP_DIR -name "aurora_*.dump.gz" -mtime +$RETENTION_DAYS -delete

echo "Backup completed: aurora_${DATE}.dump.gz"
```

Schedule with cron:
```bash
# Daily at 2 AM
0 2 * * * /opt/aurora/backup.sh >> /var/log/aurora_backup.log 2>&1
```

## Environment Configuration

### Production Environment Variables

**Backend (.env.production)**:
```env
# Database
DATABASE_URL=postgresql://aurora:STRONG_PASSWORD@postgres:5432/aurora_nav
DATABASE_POOL_SIZE=20
DATABASE_MAX_OVERFLOW=40

# Security
SECRET_KEY=CHANGE_THIS_64_CHARACTER_SECRET_KEY_IN_PRODUCTION
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_DAYS=7

# CORS
CORS_ORIGINS=https://aurora-nav.example.com
CORS_CREDENTIALS=true

# Redis
REDIS_URL=redis://:REDIS_PASSWORD@redis:6379/0
REDIS_MAX_CONNECTIONS=50

# Celery
CELERY_BROKER_URL=redis://:REDIS_PASSWORD@redis:6379/1
CELERY_RESULT_BACKEND=redis://:REDIS_PASSWORD@redis:6379/2

# Logging
LOG_LEVEL=INFO
LOG_FORMAT=json
SENTRY_DSN=https://your-sentry-dsn@sentry.io/project

# Environment
ENVIRONMENT=production
DEBUG=false

# Email (for notifications)
SMTP_HOST=smtp.sendgrid.net
SMTP_PORT=587
SMTP_USER=apikey
SMTP_PASSWORD=YOUR_SENDGRID_API_KEY
SMTP_FROM=noreply@aurora-nav.example.com

# Storage
UPLOAD_DIR=/app/uploads
MAX_UPLOAD_SIZE=104857600  # 100MB

# ML Models
ML_MODEL_DIR=/app/models
TF_CPP_MIN_LOG_LEVEL=2
```

**Frontend (.env.production)**:
```env
NEXT_PUBLIC_API_URL=https://api.aurora-nav.example.com
NEXT_PUBLIC_APP_NAME=AURORA-NAV Enterprise
NEXT_PUBLIC_APP_VERSION=1.0.0
NEXT_TELEMETRY_DISABLED=1
NODE_ENV=production
```

## SSL/TLS Configuration

### Let's Encrypt (Recommended)

```bash
# Install certbot
sudo apt install certbot python3-certbot-nginx

# Obtain certificate
sudo certbot certonly --nginx \
  -d aurora-nav.example.com \
  -d api.aurora-nav.example.com \
  --email admin@example.com \
  --agree-tos \
  --non-interactive

# Copy certificates for Docker
sudo cp /etc/letsencrypt/live/aurora-nav.example.com/fullchain.pem nginx/ssl/
sudo cp /etc/letsencrypt/live/aurora-nav.example.com/privkey.pem nginx/ssl/

# Auto-renewal
sudo systemctl enable certbot.timer
```

### Commercial Certificate

```bash
# Generate private key
openssl genrsa -out privkey.pem 2048

# Generate CSR
openssl req -new -key privkey.pem -out request.csr \
  -subj "/C=US/ST=California/L=San Francisco/O=Your Org/CN=aurora-nav.example.com"

# Submit CSR to CA and receive certificate
# Install certificate chain
cat certificate.crt intermediate.crt root.crt > fullchain.pem
```

## Monitoring & Logging

### Prometheus + Grafana

**docker-compose.monitoring.yml**:
```yaml
version: '3.8'

services:
  prometheus:
    image: prom/prometheus:latest
    volumes:
      - ./prometheus/prometheus.yml:/etc/prometheus/prometheus.yml
      - prometheus_data:/prometheus
    command:
      - '--config.file=/etc/prometheus/prometheus.yml'
      - '--storage.tsdb.path=/prometheus'
      - '--web.console.libraries=/usr/share/prometheus/console_libraries'
      - '--web.console.templates=/usr/share/prometheus/consoles'
    ports:
      - "9090:9090"
    networks:
      - monitoring

  grafana:
    image: grafana/grafana:latest
    volumes:
      - grafana_data:/var/lib/grafana
      - ./grafana/dashboards:/etc/grafana/provisioning/dashboards
      - ./grafana/datasources:/etc/grafana/provisioning/datasources
    environment:
      - GF_SECURITY_ADMIN_PASSWORD=CHANGE_THIS
      - GF_USERS_ALLOW_SIGN_UP=false
    ports:
      - "3001:3000"
    networks:
      - monitoring

volumes:
  prometheus_data:
  grafana_data:

networks:
  monitoring:
```

### Centralized Logging with ELK

```bash
# Deploy ELK stack
docker run -d --name elasticsearch \
  -p 9200:9200 -p 9300:9300 \
  -e "discovery.type=single-node" \
  docker.elastic.co/elasticsearch/elasticsearch:8.10.0

docker run -d --name logstash \
  -p 5044:5044 \
  -v $(pwd)/logstash/pipeline:/usr/share/logstash/pipeline \
  docker.elastic.co/logstash/logstash:8.10.0

docker run -d --name kibana \
  -p 5601:5601 \
  -e "ELASTICSEARCH_HOSTS=http://elasticsearch:9200" \
  docker.elastic.co/kibana/kibana:8.10.0
```

## Backup & Recovery

### Automated Backup Strategy

**Full Backup** (Daily):
```bash
pg_dump -U aurora -Fc aurora_nav | gzip > full_backup_$(date +%Y%m%d).dump.gz
```

**Incremental Backup** (Hourly) - WAL archiving:
```ini
# postgresql.conf
wal_level = replica
archive_mode = on
archive_command = 'cp %p /backups/wal/%f'
```

### Point-in-Time Recovery

```bash
# Stop PostgreSQL
docker stop aurora-postgres

# Restore base backup
gunzip -c full_backup_20240101.dump.gz | pg_restore -U aurora -d aurora_nav

# Create recovery.conf
cat > recovery.conf <<EOF
restore_command = 'cp /backups/wal/%f %p'
recovery_target_time = '2024-01-01 12:00:00'
EOF

# Start PostgreSQL
docker start aurora-postgres
```

### Disaster Recovery Plan

1. **Offsite Backups**: Replicate to S3/GCS/Azure Blob
2. **Multi-Region**: Deploy to 2+ geographic regions
3. **RTO Target**: < 1 hour
4. **RPO Target**: < 15 minutes

## Security Hardening

### Application Security

1. **Environment Variables**: Never commit secrets
   ```bash
   # Use Docker secrets or Kubernetes secrets
   docker secret create jwt_secret secret.txt
   ```

2. **SQL Injection Protection**: Use parameterized queries (SQLAlchemy ORM)

3. **XSS Protection**: Content Security Policy headers
   ```nginx
   add_header Content-Security-Policy "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'";
   ```

4. **CSRF Protection**: FastAPI CSRF middleware

5. **Rate Limiting**: Nginx + Redis
   ```nginx
   limit_req_zone $binary_remote_addr zone=login:10m rate=5r/m;
   ```

### Infrastructure Security

1. **Firewall Rules**:
   ```bash
   # Allow only necessary ports
   ufw allow 22/tcp   # SSH
   ufw allow 80/tcp   # HTTP
   ufw allow 443/tcp  # HTTPS
   ufw enable
   ```

2. **SSH Hardening**:
   ```bash
   # /etc/ssh/sshd_config
   PermitRootLogin no
   PasswordAuthentication no
   PubkeyAuthentication yes
   ```

3. **Container Security**:
   - Run as non-root user
   - Use minimal base images (alpine)
   - Scan images for vulnerabilities

4. **Database Security**:
   - Strong passwords (32+ characters)
   - Network isolation (internal Docker network)
   - Encrypted connections (SSL/TLS)

### Compliance

- **GDPR**: Data encryption, right to erasure
- **SOC 2**: Audit logging, access controls
- **HIPAA**: PHI encryption (if applicable)

## Performance Tuning

### Backend Optimization

1. **Connection Pooling**:
   ```python
   engine = create_engine(
       DATABASE_URL,
       pool_size=20,
       max_overflow=40,
       pool_pre_ping=True
   )
   ```

2. **Async Workers**:
   ```bash
   uvicorn app.main:app --workers 4 --worker-class uvicorn.workers.UvicornWorker
   ```

3. **Caching**:
   ```python
   @cache(expire=3600)
   async def get_mission(mission_id: int):
       return await db.query(Mission).filter_by(id=mission_id).first()
   ```

### Frontend Optimization

1. **Code Splitting**:
   ```typescript
   const DemoPage = dynamic(() => import('./demos/page'), {
     loading: () => <Spinner />,
   })
   ```

2. **Image Optimization**:
   ```jsx
   <Image src="/logo.png" width={200} height={100} alt="Logo" />
   ```

3. **CDN**: CloudFlare, AWS CloudFront for static assets

### Database Optimization

1. **Indexes**:
   ```sql
   CREATE INDEX idx_mission_org ON missions(organization_id);
   CREATE INDEX idx_sim_mission ON simulation_runs(mission_id);
   ```

2. **Materialized Views**:
   ```sql
   CREATE MATERIALIZED VIEW dashboard_stats AS
   SELECT organization_id, COUNT(*) as mission_count
   FROM missions GROUP BY organization_id;
   ```

3. **Query Optimization**: Use EXPLAIN ANALYZE

## Scaling

### Horizontal Scaling

**Backend**:
```bash
docker-compose up --scale backend=5 --scale celery-worker=3
```

**Kubernetes**:
```bash
kubectl scale deployment backend --replicas=10 -n aurora-nav
kubectl autoscale deployment backend --cpu-percent=70 --min=3 --max=20
```

### Vertical Scaling

Increase resources per container:
```yaml
resources:
  limits:
    cpu: "8"
    memory: "16Gi"
```

### Database Scaling

1. **Read Replicas**:
   ```python
   # Write to primary
   primary_engine = create_engine(PRIMARY_DATABASE_URL)

   # Read from replicas
   replica_engine = create_engine(REPLICA_DATABASE_URL)
   ```

2. **Partitioning**:
   ```sql
   CREATE TABLE simulation_runs (
     ...
   ) PARTITION BY RANGE (created_at);
   ```

3. **Sharding**: Distribute by organization_id

## Troubleshooting

### Common Issues

**1. Database Connection Errors**:
```bash
# Check connectivity
docker exec backend nc -zv postgres 5432

# Check credentials
docker exec postgres psql -U aurora -d aurora_nav -c "SELECT 1"
```

**2. High Memory Usage**:
```bash
# Check container stats
docker stats

# Increase limits
docker update --memory=8g backend
```

**3. Slow Queries**:
```sql
-- Enable query logging
ALTER DATABASE aurora_nav SET log_min_duration_statement = 1000;

-- Find slow queries
SELECT query, mean_exec_time FROM pg_stat_statements
ORDER BY mean_exec_time DESC LIMIT 10;
```

**4. SSL Certificate Errors**:
```bash
# Verify certificate
openssl s_client -connect aurora-nav.example.com:443

# Check expiration
openssl x509 -in /etc/nginx/ssl/fullchain.pem -noout -dates
```

### Health Checks

```bash
# Backend health
curl https://api.aurora-nav.example.com/health

# Database health
docker exec postgres pg_isready -U aurora

# Redis health
docker exec redis redis-cli ping

# Celery workers
docker exec celery celery -A app.workers.celery_app inspect active
```

### Log Analysis

```bash
# Backend logs
docker logs -f --tail=100 backend

# Nginx access logs
docker logs nginx | grep "POST /api/v1/simulations"

# PostgreSQL logs
docker logs postgres | grep ERROR

# Filter by timestamp
docker logs backend --since 2024-01-01T10:00:00
```

## Conclusion

This deployment guide provides a production-ready configuration for AURORA-NAV Enterprise. Key takeaways:

- **Security First**: Use secrets management, SSL/TLS, and principle of least privilege
- **High Availability**: Deploy multiple replicas, use health checks, implement auto-recovery
- **Monitoring**: Track metrics, centralize logs, set up alerts
- **Performance**: Tune database, optimize queries, use caching strategically
- **Disaster Recovery**: Automated backups, offsite storage, tested recovery procedures

For questions or support, contact: devops@aurora-nav.example.com
