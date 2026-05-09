# Kubernetes Deployment Guide

This directory contains Kubernetes manifests for deploying AURORA-NAV to a production Kubernetes cluster.

## Prerequisites

- Kubernetes cluster (v1.24+)
- kubectl configured
- NGINX Ingress Controller
- cert-manager (for TLS certificates)
- Persistent storage provider

## Quick Start

### 1. Create Namespace

```bash
kubectl apply -f namespace.yaml
```

### 2. Create Secrets

```bash
# Generate secure random values
SECRET_KEY=$(openssl rand -hex 32)
POSTGRES_PASSWORD=$(openssl rand -base64 32)

# Create secrets
kubectl create secret generic aurora-secrets \
  --namespace=aurora-nav \
  --from-literal=secret-key="$SECRET_KEY" \
  --from-literal=postgres-password="$POSTGRES_PASSWORD" \
  --from-literal=database-url="postgresql://aurora:$POSTGRES_PASSWORD@aurora-postgres:5432/aurora_nav"
```

### 3. Apply Configuration

```bash
kubectl apply -f configmap.yaml
```

### 4. Deploy Database and Redis

```bash
kubectl apply -f statefulset-postgres.yaml
kubectl apply -f service.yaml
```

Wait for databases to be ready:

```bash
kubectl wait --for=condition=ready pod -l app=aurora-postgres -n aurora-nav --timeout=300s
kubectl wait --for=condition=ready pod -l app=aurora-redis -n aurora-nav --timeout=300s
```

### 5. Run Database Migrations

```bash
# Create a temporary job to run migrations
kubectl run -it --rm migrate \
  --namespace=aurora-nav \
  --image=aurora-backend:latest \
  --restart=Never \
  --env="DATABASE_URL=postgresql://aurora:PASSWORD@aurora-postgres:5432/aurora_nav" \
  -- alembic upgrade head
```

### 6. Deploy Application

```bash
kubectl apply -f deployment.yaml
kubectl apply -f hpa.yaml
kubectl apply -f ingress.yaml
```

### 7. Verify Deployment

```bash
# Check pod status
kubectl get pods -n aurora-nav

# Check services
kubectl get svc -n aurora-nav

# Check ingress
kubectl get ingress -n aurora-nav

# View logs
kubectl logs -f deployment/aurora-backend -n aurora-nav
```

## Scaling

### Manual Scaling

```bash
# Scale backend
kubectl scale deployment aurora-backend --replicas=5 -n aurora-nav

# Scale frontend
kubectl scale deployment aurora-frontend --replicas=3 -n aurora-nav

# Scale Celery workers
kubectl scale deployment aurora-celery-worker --replicas=10 -n aurora-nav
```

### Autoscaling

Horizontal Pod Autoscalers (HPA) are configured automatically:

- **Backend**: 3-10 replicas (70% CPU, 80% memory)
- **Frontend**: 2-6 replicas (70% CPU, 80% memory)
- **Celery Workers**: 4-20 replicas (75% CPU, 85% memory)

Monitor autoscaling:

```bash
kubectl get hpa -n aurora-nav
kubectl describe hpa aurora-backend-hpa -n aurora-nav
```

## Monitoring

### Health Checks

```bash
# Backend health
kubectl exec -it deployment/aurora-backend -n aurora-nav -- curl http://localhost:8000/health

# Frontend health
kubectl exec -it deployment/aurora-frontend -n aurora-nav -- curl http://localhost:3000
```

### Metrics

View resource usage:

```bash
kubectl top pods -n aurora-nav
kubectl top nodes
```

## Database Management

### Backup

```bash
# Create database backup
kubectl exec -it aurora-postgres-0 -n aurora-nav -- \
  pg_dump -U aurora aurora_nav > backup-$(date +%Y%m%d).sql
```

### Restore

```bash
# Restore from backup
kubectl exec -i aurora-postgres-0 -n aurora-nav -- \
  psql -U aurora aurora_nav < backup-20240509.sql
```

### Seed Sample Data

```bash
kubectl run -it --rm seed \
  --namespace=aurora-nav \
  --image=aurora-backend:latest \
  --restart=Never \
  -- python -m app.db.seed
```

## Troubleshooting

### View Logs

```bash
# Backend logs
kubectl logs -f deployment/aurora-backend -n aurora-nav

# Frontend logs
kubectl logs -f deployment/aurora-frontend -n aurora-nav

# Celery worker logs
kubectl logs -f deployment/aurora-celery-worker -n aurora-nav

# Postgres logs
kubectl logs -f aurora-postgres-0 -n aurora-nav
```

### Debug Pod

```bash
# Start debug session
kubectl exec -it deployment/aurora-backend -n aurora-nav -- /bin/bash

# Check environment
kubectl exec deployment/aurora-backend -n aurora-nav -- env

# Test database connection
kubectl exec deployment/aurora-backend -n aurora-nav -- \
  python -c "from app.db.session import engine; print(engine.connect())"
```

### Common Issues

**Pods not starting**: Check image pull secrets and container registry access

```bash
kubectl describe pod <pod-name> -n aurora-nav
```

**Database connection failed**: Verify secrets and service DNS

```bash
kubectl get secrets -n aurora-nav
kubectl get svc -n aurora-nav
```

**Ingress not accessible**: Check ingress controller and DNS

```bash
kubectl get ingress -n aurora-nav
kubectl describe ingress aurora-ingress -n aurora-nav
```

## Security

### Update Secrets

```bash
# Rotate secret key
NEW_SECRET_KEY=$(openssl rand -hex 32)
kubectl patch secret aurora-secrets -n aurora-nav \
  -p "{\"data\":{\"secret-key\":\"$(echo -n $NEW_SECRET_KEY | base64)\"}}"

# Restart deployments to pick up new secrets
kubectl rollout restart deployment/aurora-backend -n aurora-nav
kubectl rollout restart deployment/aurora-celery-worker -n aurora-nav
```

### Network Policies

Apply network policies to restrict pod communication (optional):

```bash
kubectl apply -f network-policy.yaml
```

## Cleanup

```bash
# Delete all resources
kubectl delete namespace aurora-nav

# Or delete individual components
kubectl delete -f deployment.yaml
kubectl delete -f statefulset-postgres.yaml
kubectl delete -f service.yaml
kubectl delete -f ingress.yaml
kubectl delete -f hpa.yaml
kubectl delete -f configmap.yaml
```

## Production Checklist

- [ ] Configure proper domain names in `ingress.yaml`
- [ ] Set up TLS certificates with cert-manager
- [ ] Configure backup strategy for PostgreSQL
- [ ] Set up monitoring (Prometheus + Grafana)
- [ ] Configure log aggregation (ELK/Loki)
- [ ] Review and adjust resource limits
- [ ] Configure network policies
- [ ] Set up disaster recovery plan
- [ ] Enable pod disruption budgets
- [ ] Configure node affinity/anti-affinity
- [ ] Set up CI/CD pipeline for deployments
