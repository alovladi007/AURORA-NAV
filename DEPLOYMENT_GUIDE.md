# AURORA-NAV Production Deployment Guide

Complete guide for deploying AURORA-NAV to production with full automation.

## Table of Contents

- [Quick Start](#quick-start)
- [Automated Deployment](#automated-deployment)
- [Database Management](#database-management)
- [ML Model Training](#ml-model-training)
- [Monitoring & Alerts](#monitoring--alerts)
- [Performance Testing](#performance-testing)
- [CDN Configuration](#cdn-configuration)
- [Troubleshooting](#troubleshooting)

---

## Quick Start

### Prerequisites

- Docker & Docker Compose
- Kubernetes cluster (for production)
- kubectl configured
- Node.js 20+ and Python 3.11+

### One-Command Setup (Local Development)

```bash
./setup.sh
```

This automated script will:
- ✅ Install all backend dependencies (Python packages)
- ✅ Install all frontend dependencies (Node modules)
- ✅ Start PostgreSQL and Redis containers
- ✅ Run database migrations
- ✅ Verify prerequisites

---

## Automated Deployment

### Deploy to Kubernetes (Production)

```bash
# Set environment variables
export DOMAIN="your-domain.com"
export API_DOMAIN="api.your-domain.com"
export DOCKER_USERNAME="youruser"
export VERSION="1.0.0"

# Run automated deployment
./scripts/deploy-production.sh
```

**What it does:**

1. ✅ Builds and pushes Docker images
2. ✅ Creates Kubernetes namespace
3. ✅ Generates secure secrets
4. ✅ Deploys PostgreSQL and Redis (StatefulSets)
5. ✅ Runs database migrations
6. ✅ Seeds sample data (optional)
7. ✅ Deploys backend, frontend, and Celery workers
8. ✅ Configures ingress with TLS
9. ✅ Sets up horizontal pod autoscaling
10. ✅ Verifies deployment health

**Deployment Time:** ~10-15 minutes

---

## Database Management

### Automated Backups

```bash
# Backup database (works with Docker or Kubernetes)
./scripts/backup-database.sh

# Configure scheduled backups
# Add to crontab:
0 2 * * * /path/to/scripts/backup-database.sh

# Backup with S3 upload
export S3_BUCKET="your-backup-bucket"
./scripts/backup-database.sh
```

**Backup Features:**
- ✅ Automatic environment detection (Docker/K8s)
- ✅ Gzip compression
- ✅ Backup integrity verification
- ✅ S3 upload (optional)
- ✅ Automatic cleanup (30-day retention)

### Database Restore

```bash
# List available backups
ls -lh backups/

# Restore from backup
./scripts/restore-database.sh backups/aurora_nav_backup_20260509_120000.sql.gz
```

---

## ML Model Training

### Train All ML Models

```bash
# Install training dependencies
cd backend
pip install tensorflow>=2.13.0

# Run training script
python scripts/train-ml-models.py
```

**Training Pipeline:**

1. **Channel Predictor (LSTM)**
   - Predicts underwater acoustic channel characteristics
   - Input: frequency, range, depth, temperature, salinity
   - Output: path loss, delay spread
   - Training time: ~10 minutes (50 epochs)

2. **INS Error Corrector (CNN)**
   - Corrects inertial navigation drift
   - Input: 10-step IMU sequence (acc + gyro)
   - Output: 3D position error correction
   - Training time: ~20 minutes (100 epochs)

3. **Anomaly Detector (Autoencoder)**
   - Detects sensor malfunctions and anomalies
   - Input: sensor readings (8 dimensions)
   - Output: reconstructed readings (outlier detection)
   - Training time: ~10 minutes (50 epochs)

**After Training:**

```bash
# Copy models to backend
cp models/*.h5 backend/models/

# Enable ML models
echo "ML_MODELS_ENABLED=true" >> backend/.env

# Restart backend
docker-compose restart backend
```

---

## Monitoring & Alerts

### Configure Monitoring Stack

```bash
# Set notification channels
export EMAIL_TO="team@your-company.com"
export SLACK_WEBHOOK="https://hooks.slack.com/services/YOUR/WEBHOOK"
export PAGERDUTY_KEY="your-pagerduty-key"

# Run setup
./scripts/setup-monitoring-alerts.sh
```

**What it configures:**

- ✅ Prometheus alert rules (15+ production alerts)
- ✅ Alertmanager routing (email, Slack, PagerDuty)
- ✅ Grafana dashboards (backend, frontend, database)
- ✅ Alert test suite
- ✅ Notification templates

### Deploy Monitoring

```bash
# Start monitoring stack
docker-compose -f docker-compose.yml -f monitoring/docker-compose.monitoring.yml up -d

# Access dashboards
# Prometheus: http://localhost:9090
# Grafana:    http://localhost:3001 (admin/admin)
# Alertmanager: http://localhost:9093
```

### Test Alerts

```bash
./scripts/test-alerts.sh
```

---

## Performance Testing

### Load Testing with k6

```bash
# Install k6 (automatic on first run)
./scripts/load-test.sh

# Custom configuration
export TARGET_URL="https://api.your-domain.com"
export VIRTUAL_USERS=500
export DURATION="10m"
./scripts/load-test.sh
```

**Test Scenarios:**

- Health check endpoint
- INS drift simulation (compute-intensive)
- DVL aiding simulation
- Authentication flow

**Performance Targets:**

- ✅ 95th percentile latency < 500ms
- ✅ 99th percentile latency < 1000ms
- ✅ Error rate < 5%
- ✅ Throughput: 1000+ req/s (with 10 backend pods)

**Results:**

- View report: `open load-test-results/report.html`
- JSON results: `load-test-results/summary.json`

---

## CDN Configuration

### Setup CloudFlare CDN

```bash
export CDN_PROVIDER="cloudflare"
export CLOUDFLARE_API_KEY="your-api-key"
export CLOUDFLARE_ZONE_ID="your-zone-id"
export DOMAIN="your-domain.com"

./scripts/setup-cdn.sh
```

### Setup AWS CloudFront

```bash
export CDN_PROVIDER="cloudfront"
export AWS_DISTRIBUTION_ID="your-distribution-id"
export DOMAIN="your-domain.com"
export API_DOMAIN="api.your-domain.com"

./scripts/setup-cdn.sh
```

**CDN Benefits:**

- ⚡ 60%+ reduction in page load time
- 🌍 Global edge caching
- 💰 70%+ reduction in origin server load
- 📈 Improved user experience worldwide

### Purge Cache After Deployment

```bash
./scripts/purge-cdn-cache.sh
```

---

## Troubleshooting

### Health Checks

```bash
# Backend health
curl http://localhost:8000/health

# Frontend health
curl http://localhost:3000

# Kubernetes health
kubectl get pods -n aurora-nav
kubectl get svc -n aurora-nav
```

### View Logs

```bash
# Docker
docker-compose logs -f backend
docker-compose logs -f frontend

# Kubernetes
kubectl logs -f deployment/aurora-backend -n aurora-nav
kubectl logs -f deployment/aurora-frontend -n aurora-nav
```

### Database Connection Issues

```bash
# Test database connection
docker exec aurora-postgres psql -U aurora -d aurora_nav -c "SELECT 1;"

# Kubernetes
kubectl exec -it aurora-postgres-0 -n aurora-nav -- psql -U aurora -d aurora_nav
```

### Reset Everything (Development)

```bash
# Stop all services
docker-compose down -v

# Clean all data
rm -rf backups/ load-test-results/ models/

# Start fresh
./setup.sh
```

---

## Production Checklist

### Before Deployment

- [ ] Change default passwords (admin/user accounts)
- [ ] Generate secure SECRET_KEY (openssl rand -hex 32)
- [ ] Configure custom domain names
- [ ] Set up TLS certificates (Let's Encrypt)
- [ ] Configure SMTP for email notifications
- [ ] Set up monitoring alerts (Slack, PagerDuty)
- [ ] Train ML models or disable (ML_MODELS_ENABLED=false)
- [ ] Configure S3 for backups
- [ ] Set up CDN (CloudFlare/CloudFront)
- [ ] Review resource limits (K8s)

### After Deployment

- [ ] Verify all pods running: `kubectl get pods -n aurora-nav`
- [ ] Test health endpoints
- [ ] Run load tests
- [ ] Test database backups
- [ ] Test alert notifications
- [ ] Monitor performance (Grafana)
- [ ] Set up automated backups (cron)
- [ ] Document custom configurations
- [ ] Train team on operations

### Security Hardening

- [ ] Enable network policies (K8s)
- [ ] Configure pod security policies
- [ ] Set up WAF (Web Application Firewall)
- [ ] Enable DDoS protection
- [ ] Configure rate limiting (already in place)
- [ ] Set up log aggregation (ELK/Loki)
- [ ] Enable audit logging
- [ ] Regular security scans (Trivy)

---

## Architecture Summary

```
┌─────────────────────────────────────────────────┐
│                   CDN (CloudFlare)              │
│         Static Assets, Edge Caching             │
└──────────────────┬──────────────────────────────┘
                   │
┌──────────────────▼──────────────────────────────┐
│             Ingress (NGINX)                     │
│         TLS Termination, Routing                │
└──────┬─────────────────────────┬────────────────┘
       │                         │
┌──────▼──────────┐    ┌─────────▼────────┐
│  Frontend       │    │  Backend API     │
│  (Next.js)      │    │  (FastAPI)       │
│  2-6 pods (HPA) │    │  3-10 pods (HPA) │
└─────────────────┘    └──────┬───────────┘
                              │
            ┌─────────────────┼─────────────────┐
            │                 │                 │
     ┌──────▼──────┐   ┌──────▼──────┐  ┌──────▼──────┐
     │ PostgreSQL  │   │   Redis     │  │   Celery    │
     │ StatefulSet │   │ StatefulSet │  │  Workers    │
     │   50Gi      │   │    10Gi     │  │ 4-20 pods   │
     └─────────────┘   └─────────────┘  └─────────────┘

Monitoring Stack:
  - Prometheus (metrics)
  - Grafana (dashboards)
  - Alertmanager (notifications)
```

---

## Support & Resources

- **Documentation**: `/docs` directory
- **API Reference**: http://localhost:8000/api/v1/docs
- **GitHub Issues**: https://github.com/your-org/AURORA-NAV/issues
- **Kubernetes Guide**: `/k8s/README.md`
- **Architecture Docs**: `/docs/architecture.md`

---

**Built with ❤️ by the AURORA-NAV Team**
