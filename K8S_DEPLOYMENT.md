# 🚢 Kubernetes Deployment Guide

Complete guide for deploying AURORA-NAV to Kubernetes with advanced features.

## 📋 Table of Contents

- [Quick Start](#quick-start)
- [Prerequisites](#prerequisites)
- [Deployment Options](#deployment-options)
- [Advanced Features](#advanced-features)
- [ML Operations (MLOps)](#ml-operations-mlops)
- [Data Migration](#data-migration)
- [Monitoring & Observability](#monitoring--observability)
- [Scaling & Performance](#scaling--performance)
- [Troubleshooting](#troubleshooting)

---

## 🚀 Quick Start

### Option 1: Local Kubernetes with kind

**One-command deployment:**

```bash
./k8s-deploy.sh
```

This will:
1. ✅ Create a local kind cluster
2. ✅ Install Istio service mesh
3. ✅ Build and load Docker images
4. ✅ Deploy AURORA-NAV with Helm
5. ✅ Configure port forwarding

**Access:**
- Frontend: `http://localhost:3000`
- Backend API: `http://localhost:8000/docs`
- Kafka UI: `http://localhost:8080`

### Option 2: Existing Kubernetes Cluster

```bash
# Use your existing cluster
./k8s-deploy.sh --no-kind

# Or manually with Helm
cd helm/aurora-nav
helm dependency update
helm install aurora-nav . -n aurora-nav --create-namespace
```

---

## 📦 Prerequisites

### Required Tools

| Tool | Version | Installation |
|------|---------|--------------|
| kubectl | 1.25+ | https://kubernetes.io/docs/tasks/tools/ |
| Helm | 3.10+ | https://helm.sh/docs/intro/install/ |
| kind | 0.20+ | https://kind.sigs.k8s.io/docs/user/quick-start/ |
| Docker | 20.10+ | https://docs.docker.com/get-docker/ |

### Optional Tools

| Tool | Purpose |
|------|---------|
| istioctl | Service mesh management |
| kustomize | Kubernetes customization |
| kubectx/kubens | Context/namespace switching |
| k9s | Terminal UI for K8s |

### Cluster Requirements

**Minimum (Development):**
- 3 nodes
- 8 GB RAM per node
- 4 CPUs per node
- 50 GB disk space

**Recommended (Production):**
- 5+ nodes
- 16 GB RAM per node
- 8 CPUs per node
- 200 GB disk space
- GPU nodes for ML inference (NVIDIA T4 or better)

---

## 🎯 Deployment Options

### 1. Development Deployment

**Minimal resources, fast iteration:**

```bash
helm install aurora-nav ./helm/aurora-nav \
  -n aurora-nav \
  --create-namespace \
  -f helm/aurora-nav/values-dev.yaml
```

**Features:**
- Single replica for all services
- No autoscaling
- Local storage
- Istio disabled
- ML features disabled

### 2. Staging Deployment

**Production-like with cost optimization:**

```bash
helm install aurora-nav ./helm/aurora-nav \
  -n aurora-nav-staging \
  --create-namespace \
  -f helm/aurora-nav/values-staging.yaml
```

**Features:**
- 2 replicas per service
- Autoscaling enabled (conservative)
- Persistent storage
- Istio enabled
- Monitoring enabled

### 3. Production Deployment

**Full features, high availability:**

```bash
helm install aurora-nav ./helm/aurora-nav \
  -n aurora-nav-prod \
  --create-namespace \
  -f helm/aurora-nav/values-production.yaml \
  --set global.domain=aurora-nav.company.com \
  --set ingress.tls.enabled=true
```

**Features:**
- 3-5 replicas per service
- Aggressive autoscaling
- Multi-zone persistent storage
- Istio with mTLS
- Full monitoring stack
- ML inference servers
- Feature store

---

## 🔧 Advanced Features

### Istio Service Mesh

**Why Istio?**
- mTLS encryption between all services
- Circuit breaking and retry logic
- Distributed tracing with Jaeger
- Traffic management (canary, blue/green)
- Service metrics and observability

**Deploy Istio:**

```bash
# Install Istio
istioctl install --set profile=production -y

# Enable sidecar injection
kubectl label namespace aurora-nav istio-injection=enabled

# Verify
kubectl get pods -n aurora-nav -o jsonpath='{.items[*].spec.containers[*].name}'
# Should see: app-container, istio-proxy
```

**Access Istio Dashboard (Kiali):**

```bash
kubectl port-forward -n istio-system svc/kiali 20001:20001
# Open: http://localhost:20001
```

**Visualize service mesh topology, traffic flow, and health**

### Kong API Gateway

**Features:**
- Rate limiting
- Authentication (JWT, OAuth2, API keys)
- Request/response transformation
- Load balancing
- Caching

**Deploy Kong:**

```bash
helm install kong kong/kong \
  -n aurora-nav \
  --set ingressController.enabled=true \
  --set admin.enabled=true
```

**Configure routes:**

```yaml
# kong-ingress.yaml
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: aurora-nav-ingress
  annotations:
    konghq.com/strip-path: "true"
    konghq.com/plugins: rate-limiting, jwt
spec:
  ingressClassName: kong
  rules:
  - host: api.aurora-nav.com
    http:
      paths:
      - path: /v1
        pathType: Prefix
        backend:
          service:
            name: backend-integrated
            port:
              number: 8000
```

### Network Policies

**Secure pod-to-pod communication:**

```yaml
# network-policy.yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: backend-policy
spec:
  podSelector:
    matchLabels:
      app: backend-integrated
  policyTypes:
  - Ingress
  - Egress
  ingress:
  - from:
    - podSelector:
        matchLabels:
          app: frontend
    - podSelector:
        matchLabels:
          app: istio-ingressgateway
  egress:
  - to:
    - podSelector:
        matchLabels:
          app: postgresql
    - podSelector:
        matchLabels:
          service: auth
```

---

## 🤖 ML Operations (MLOps)

### Kubeflow Deployment

**Deploy full MLOps platform:**

```bash
./scripts/deploy-kubeflow.sh
```

**What you get:**
- Jupyter notebooks for model development
- Kubeflow Pipelines for training workflows
- Experiment tracking with MLflow
- Model registry
- Hyperparameter tuning (Katib)

**Access Kubeflow:**

```bash
kubectl port-forward -n kubeflow svc/ml-pipeline-ui 8080:80
# Open: http://localhost:8080
```

### NVIDIA Triton Inference Server

**Deploy ML models for inference:**

```bash
helm upgrade aurora-nav ./helm/aurora-nav \
  -n aurora-nav \
  --set mlops.triton.enabled=true \
  --set mlops.triton.replicaCount=2
```

**Model repository structure:**

```
/models/
├── channel_prediction/
│   ├── config.pbtxt
│   └── 1/
│       └── model.savedmodel/
├── ins_correction/
│   ├── config.pbtxt
│   └── 1/
│       └── model.savedmodel/
└── anomaly_detection/
    ├── config.pbtxt
    └── 1/
        └── model.savedmodel/
```

**Test inference:**

```bash
# Get Triton endpoint
kubectl port-forward -n aurora-nav svc/triton-inference-server 8000:8000

# Check model status
curl http://localhost:8000/v2/models/channel_prediction

# Run inference
curl -X POST http://localhost:8000/v2/models/channel_prediction/infer \
  -H "Content-Type: application/json" \
  -d @inference_request.json
```

### Feast Feature Store

**Deploy feature store:**

```bash
helm upgrade aurora-nav ./helm/aurora-nav \
  -n aurora-nav \
  --set mlops.feast.enabled=true
```

**Define features:**

```python
from feast import FeatureStore

fs = FeatureStore(repo_path="feature_repo")

# Get online features for real-time inference
features = fs.get_online_features(
    features=[
        "navigation_features:position_x",
        "navigation_features:drift_estimate",
        "sensor_features:imu_accel_x"
    ],
    entity_rows=[{"mission_id": 123}]
).to_dict()
```

### ML Training Pipelines

**Submit training pipeline:**

```bash
# Compile pipeline
python mlops/kubeflow/pipelines/channel_prediction_pipeline.py

# Upload to Kubeflow
kubectl apply -f channel_prediction_pipeline.yaml -n aurora-ml

# Monitor training
kubectl logs -n aurora-ml -l pipeline=channel-prediction -f
```

---

## 💾 Data Migration

### Full Migration to Microservices

**Migrate data from monolith to microservices databases:**

```bash
./scripts/migrate-data.sh
```

**What gets migrated:**
- Users → auth-service database
- Missions → simulation-service database
- Navigation data → TimescaleDB
- Analytics → analytics-service database

**Verify migration:**

```bash
./scripts/migrate-data.sh --verify
```

**Rollback (if needed):**

```bash
./scripts/migrate-data.sh --rollback
```

### Gradual Migration Strategy

**Recommended approach:**

1. **Phase 1: Read-only migration**
   - Copy data to microservices
   - Keep writing to monolith
   - Microservices read from their DBs

2. **Phase 2: Dual writes**
   - Write to both monolith and microservices
   - Compare for consistency
   - Fix any discrepancies

3. **Phase 3: Full cutover**
   - Switch writes to microservices
   - Monolith becomes read-only
   - Eventually decommission monolith

---

## 📊 Monitoring & Observability

### Prometheus + Grafana

**Deploy monitoring stack:**

```bash
# Add Prometheus community Helm repo
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts

# Install kube-prometheus-stack
helm install prometheus prometheus-community/kube-prometheus-stack \
  -n monitoring \
  --create-namespace
```

**Access Grafana:**

```bash
kubectl port-forward -n monitoring svc/prometheus-grafana 3001:80
# Open: http://localhost:3001
# Login: admin / prom-operator
```

**AURORA-NAV Dashboards:**

1. **System Overview**
   - Request rates, error rates
   - Latency percentiles (p50, p95, p99)
   - Pod CPU/memory usage

2. **Navigation Analytics**
   - Navigation solutions per second
   - Algorithm performance comparison
   - Drift estimation accuracy

3. **ML Inference**
   - Model inference latency
   - Batch sizes
   - GPU utilization

### Distributed Tracing

**View request traces:**

```bash
kubectl port-forward -n istio-system svc/jaeger-query 16686:16686
# Open: http://localhost:16686
```

**Trace a request through:**
- Frontend → Backend → Auth Service → Database
- See exact timing for each hop
- Identify bottlenecks

### Logging with Loki

**Deploy Loki stack:**

```bash
helm install loki grafana/loki-stack \
  -n monitoring \
  --set grafana.enabled=false \
  --set prometheus.enabled=false
```

**Query logs in Grafana:**

```logql
{namespace="aurora-nav", app="backend-integrated"} |= "ERROR"
```

---

## ⚡ Scaling & Performance

### Horizontal Pod Autoscaling (HPA)

**HPA is configured automatically. View status:**

```bash
kubectl get hpa -n aurora-nav
```

**Customize scaling:**

```yaml
autoscaling:
  enabled: true
  minReplicas: 3
  maxReplicas: 20
  targetCPUUtilizationPercentage: 60
  targetMemoryUtilizationPercentage: 75
```

### Vertical Pod Autoscaling (VPA)

**Install VPA:**

```bash
git clone https://github.com/kubernetes/autoscaler.git
cd autoscaler/vertical-pod-autoscaler
./hack/vpa-up.sh
```

**Enable for backend:**

```yaml
apiVersion: autoscaling.k8s.io/v1
kind: VerticalPodAutoscaler
metadata:
  name: backend-integrated-vpa
spec:
  targetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: backend-integrated
  updatePolicy:
    updateMode: "Auto"
```

### Cluster Autoscaling

**For cloud providers (GKE, EKS, AKS):**

```bash
# GKE example
gcloud container clusters update aurora-nav \
  --enable-autoscaling \
  --min-nodes 3 \
  --max-nodes 10 \
  --zone us-central1-a
```

### Performance Tuning

**Database connection pooling:**

```yaml
backend:
  env:
    DB_POOL_SIZE: 20
    DB_MAX_OVERFLOW: 10
    DB_POOL_TIMEOUT: 30
```

**Redis optimization:**

```yaml
redis:
  master:
    resources:
      limits:
        memory: 4Gi
  replica:
    replicaCount: 3
```

**Kafka performance:**

```yaml
kafka:
  replicaCount: 3
  persistence:
    size: 100Gi
  resources:
    limits:
      memory: 8Gi
      cpu: 4
```

---

## 🔍 Troubleshooting

### Common Issues

#### Pods stuck in Pending

```bash
# Check events
kubectl describe pod <pod-name> -n aurora-nav

# Common causes:
# 1. Insufficient resources
kubectl top nodes

# 2. PVC not bound
kubectl get pvc -n aurora-nav

# 3. Node selector mismatch
kubectl get nodes --show-labels
```

#### ImagePullBackOff

```bash
# Check image name
kubectl describe pod <pod-name> -n aurora-nav | grep Image

# For kind, load image:
kind load docker-image aurora-nav/backend:1.0.0 --name aurora-nav
```

#### CrashLoopBackOff

```bash
# Check logs
kubectl logs <pod-name> -n aurora-nav --previous

# Common causes:
# 1. Database connection failure
# 2. Missing environment variables
# 3. Application code errors
```

#### Service not accessible

```bash
# Check service
kubectl get svc -n aurora-nav

# Check endpoints
kubectl get endpoints -n aurora-nav

# Test from another pod
kubectl run -it --rm debug --image=busybox -n aurora-nav -- \
  wget -O- http://backend-integrated:8000/health
```

### Debug Commands

```bash
# Exec into pod
kubectl exec -it <pod-name> -n aurora-nav -- /bin/bash

# Port forward to service
kubectl port-forward svc/backend-integrated 8000:8000 -n aurora-nav

# View all resources
kubectl get all -n aurora-nav

# Describe deployment
kubectl describe deployment backend-integrated -n aurora-nav

# View resource usage
kubectl top pods -n aurora-nav

# Check Istio sidecar
istioctl proxy-status

# Analyze Istio configuration
istioctl analyze -n aurora-nav
```

### Logs Collection

```bash
# Backend logs
kubectl logs -l app=backend-integrated -n aurora-nav --tail=100 -f

# All microservice logs
kubectl logs -l 'service in (auth,navigation,simulation,analytics)' \
  -n aurora-nav --tail=50

# Istio sidecar logs
kubectl logs <pod-name> -c istio-proxy -n aurora-nav
```

---

## 📚 Additional Resources

### Documentation
- [Helm Chart README](helm/aurora-nav/README.md)
- [Integration Layer](integration/README.md)
- [Deep Platform Analysis](DEEP_PLATFORM_ANALYSIS.md)

### External Resources
- [Kubernetes Documentation](https://kubernetes.io/docs/)
- [Istio Documentation](https://istio.io/latest/docs/)
- [Kubeflow Documentation](https://www.kubeflow.org/docs/)
- [NVIDIA Triton](https://github.com/triton-inference-server/server)

---

## 🆘 Support

**Issues:**
- GitHub: https://github.com/aurora-nav/aurora-nav/issues

**Community:**
- Discussions: https://github.com/aurora-nav/aurora-nav/discussions

---

**Deployed with Kubernetes - Production Ready! 🚀**
