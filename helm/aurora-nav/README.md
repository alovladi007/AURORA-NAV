# AURORA-NAV Helm Chart

Production-grade Kubernetes deployment for AURORA-NAV platform.

## Features

- 🚀 **One-command deployment** - Deploy entire stack with `helm install`
- 📈 **Auto-scaling** - HPA for backend and microservices
- 🔒 **Security** - mTLS with Istio, network policies, secrets management
- 📊 **Observability** - Prometheus, Grafana, Jaeger distributed tracing
- 🤖 **MLOps** - Triton inference server, Feast feature store
- 💾 **Persistent storage** - StatefulSets for databases
- 🔄 **High availability** - Multi-replica deployments with health checks

## Prerequisites

- Kubernetes 1.25+
- Helm 3.10+
- kubectl configured
- Istio 1.18+ (optional, recommended)
- cert-manager (for TLS)
- GPU nodes (for ML inference)

## Quick Start

### 1. Add Helm dependencies

```bash
cd helm/aurora-nav
helm dependency update
```

### 2. Install the chart

```bash
# Create namespace
kubectl create namespace aurora-nav

# Install with default values
helm install aurora-nav . -n aurora-nav

# Or install with custom values
helm install aurora-nav . -n aurora-nav -f values-production.yaml
```

### 3. Verify deployment

```bash
# Check all pods
kubectl get pods -n aurora-nav

# Check services
kubectl get svc -n aurora-nav

# Get deployment status
helm status aurora-nav -n aurora-nav
```

### 4. Access the application

```bash
# Port-forward to access locally
kubectl port-forward -n aurora-nav svc/frontend 3000:3000 &
kubectl port-forward -n aurora-nav svc/backend-integrated 8000:8000 &

# Open browser
open http://localhost:3000
```

## Configuration

The chart is highly configurable via `values.yaml`. Key sections:

### Backend Configuration

```yaml
backend:
  replicaCount: 3
  image:
    repository: aurora-nav/backend
    tag: "1.0.0"
  autoscaling:
    enabled: true
    minReplicas: 3
    maxReplicas: 10
  resources:
    requests:
      memory: "512Mi"
      cpu: "500m"
```

### Microservices Configuration

```yaml
microservices:
  auth:
    enabled: true
    replicaCount: 2
  navigation:
    enabled: true
    replicaCount: 3
  simulation:
    enabled: true
    replicaCount: 2
  analytics:
    enabled: true
    replicaCount: 2
```

### Istio Service Mesh

```yaml
istio:
  enabled: true
  gateway:
    enabled: true
  mtls:
    mode: STRICT  # or PERMISSIVE
  telemetry:
    enabled: true
```

### MLOps Platform

```yaml
mlops:
  feast:
    enabled: true
  triton:
    enabled: true
    replicaCount: 2
    resources:
      limits:
        nvidia.com/gpu: 1
```

## Values Files

We provide several preset configurations:

### Development

```bash
helm install aurora-nav . -n aurora-nav -f values-dev.yaml
```

`values-dev.yaml`:
```yaml
global:
  environment: development

backend:
  replicaCount: 1
  autoscaling:
    enabled: false

microservices:
  auth:
    replicaCount: 1
  navigation:
    replicaCount: 1

istio:
  enabled: false

mlops:
  triton:
    enabled: false
```

### Production

```bash
helm install aurora-nav . -n aurora-nav -f values-production.yaml
```

`values-production.yaml`:
```yaml
global:
  environment: production
  domain: aurora-nav.company.com

backend:
  replicaCount: 5
  autoscaling:
    minReplicas: 5
    maxReplicas: 20

microservices:
  auth:
    replicaCount: 3
  navigation:
    replicaCount: 5

istio:
  enabled: true
  mtls:
    mode: STRICT

monitoring:
  prometheus:
    enabled: true
  grafana:
    enabled: true
```

## Upgrading

```bash
# Upgrade with new values
helm upgrade aurora-nav . -n aurora-nav -f values.yaml

# Upgrade with image tag
helm upgrade aurora-nav . -n aurora-nav --set backend.image.tag=1.1.0

# Rollback if needed
helm rollback aurora-nav -n aurora-nav
```

## Uninstalling

```bash
# Uninstall the release
helm uninstall aurora-nav -n aurora-nav

# Delete the namespace (optional)
kubectl delete namespace aurora-nav
```

## Architecture

```
┌─────────────────────────────────────────┐
│         Istio Ingress Gateway           │
│       (Load Balancer + mTLS)            │
└──────────────┬──────────────────────────┘
               │
    ┌──────────┴──────────┐
    │  Virtual Service    │
    │   (Routing Rules)   │
    └──────────┬──────────┘
               │
       ┌───────┴────────┐
       │                │
  ┌────▼─────┐    ┌────▼──────────┐
  │ Frontend │    │ Backend (HPA) │
  │  (pods)  │    │  Integration  │
  └──────────┘    └────┬──────────┘
                       │
            ┌──────────┼──────────┬──────────┐
            │          │          │          │
       ┌────▼───┐ ┌───▼────┐ ┌──▼─────┐ ┌──▼────────┐
       │  Auth  │ │  Nav   │ │  Sim   │ │ Analytics │
       │Service │ │Service │ │Service │ │  Service  │
       └────┬───┘ └───┬────┘ └──┬─────┘ └──┬────────┘
            │         │         │           │
       ┌────▼─────────▼─────────▼───────────▼────┐
       │           Kafka (3 brokers)              │
       └──────────────────────────────────────────┘
                       │
            ┌──────────┼──────────┐
            │          │          │
       ┌────▼───┐ ┌───▼──────┐ ┌─▼─────────┐
       │Postgres│ │TimescaleDB│ │  Redis    │
       │ (RW)  │ │  (sensors) │ │ Cluster   │
       └────────┘ └───────────┘ └───────────┘
```

## Monitoring

### Prometheus Metrics

Access Prometheus:
```bash
kubectl port-forward -n aurora-nav svc/prometheus 9090:9090
```

Custom metrics:
- `aurora_requests_total` - Total API requests
- `aurora_request_duration_seconds` - Request latency
- `aurora_navigation_computations_total` - Navigation solutions computed
- `aurora_simulation_runs_total` - Simulations executed

### Grafana Dashboards

Access Grafana:
```bash
kubectl port-forward -n aurora-nav svc/grafana 3001:3000
```

Pre-configured dashboards:
- **System Overview** - Overall health, request rates, errors
- **Navigation Performance** - Algorithm performance, accuracy metrics
- **Microservices** - Per-service metrics, dependencies
- **Infrastructure** - Resource usage, scaling events

### Distributed Tracing

Access Jaeger:
```bash
kubectl port-forward -n istio-system svc/jaeger-query 16686:16686
```

## Troubleshooting

### Pods not starting

```bash
# Check pod events
kubectl describe pod <pod-name> -n aurora-nav

# Check logs
kubectl logs <pod-name> -n aurora-nav -f

# Common issues:
# - ImagePullBackOff: Check image name/tag
# - CrashLoopBackOff: Check application logs
# - Pending: Check resource requests vs available nodes
```

### Database connection issues

```bash
# Test database connectivity
kubectl run -it --rm debug --image=postgres:15 -n aurora-nav -- \
  psql postgresql://aurora:aurora123@postgres:5432/aurora_nav -c "SELECT 1"

# Check database pod
kubectl logs -n aurora-nav -l app=postgresql -f
```

### Istio issues

```bash
# Check if Istio is injecting sidecars
kubectl get pods -n aurora-nav -o jsonpath='{.items[*].spec.containers[*].name}'

# Should see "istio-proxy" container

# Check mTLS status
istioctl authn tls-check <pod-name>.<namespace>

# View Istio config
istioctl proxy-config routes <pod-name> -n aurora-nav
```

### Scaling issues

```bash
# Check HPA status
kubectl get hpa -n aurora-nav

# HPA events
kubectl describe hpa backend-integrated -n aurora-nav

# Metrics server (required for HPA)
kubectl top nodes
kubectl top pods -n aurora-nav
```

## Security

### Secrets Management

All sensitive data stored in Kubernetes secrets:

```bash
# View secrets (base64 encoded)
kubectl get secrets -n aurora-nav

# Create custom secret
kubectl create secret generic custom-secret \
  --from-literal=key=value \
  -n aurora-nav
```

### Network Policies

Network policies restrict pod-to-pod communication:

```bash
# View network policies
kubectl get networkpolicies -n aurora-nav

# Test connectivity
kubectl run -it --rm debug --image=busybox -n aurora-nav -- \
  wget -O- http://backend-integrated:8000/health
```

### RBAC

Role-Based Access Control configured per service:

```bash
# View service accounts
kubectl get sa -n aurora-nav

# View roles
kubectl get roles,rolebindings -n aurora-nav
```

## Performance Tuning

### Resource Limits

Adjust based on workload:

```yaml
resources:
  requests:
    memory: "512Mi"  # Guaranteed
    cpu: "500m"
  limits:
    memory: "2Gi"    # Maximum
    cpu: "2000m"
```

### Connection Pooling

Configure in values.yaml:

```yaml
backend:
  env:
    DB_POOL_SIZE: 20
    DB_MAX_OVERFLOW: 10
```

### Caching

Redis cluster for distributed caching:

```yaml
redis:
  replica:
    replicaCount: 3  # Read replicas
```

## Cost Optimization

### Development (Low Cost)

```yaml
# Minimal replicas
backend:
  replicaCount: 1
  autoscaling:
    enabled: false

# Disable expensive features
istio:
  enabled: false
mlops:
  triton:
    enabled: false
```

### Production (Optimized)

```yaml
# Use spot instances for non-critical services
simulation:
  nodeSelector:
    node-type: spot
  tolerations:
  - key: spot
    operator: Exists
```

## License

MIT License - see LICENSE file

## Support

- 📖 Documentation: https://github.com/aurora-nav/aurora-nav
- 🐛 Issues: https://github.com/aurora-nav/aurora-nav/issues
- 💬 Discussions: https://github.com/aurora-nav/aurora-nav/discussions
