# Istio Service Mesh for AURORA-NAV

Enterprise-grade service mesh providing mTLS, traffic management, and observability.

## Architecture

```
┌───────────────────────────────────────────────────────────────┐
│                    Istio Control Plane                         │
│  (istiod - service discovery, config, certificates)           │
└─────────────────────┬─────────────────────────────────────────┘
                      │
        ┌─────────────┴──────────────┬──────────────────┐
        │                            │                  │
┌───────▼────────┐         ┌─────────▼────────┐  ┌─────▼──────┐
│  Auth Service  │         │ Navigation Svc   │  │ Simulation │
│  + Envoy Proxy │◄───────►│  + Envoy Proxy   │  │  + Envoy   │
│  (mTLS)        │ (mTLS)  │  (mTLS)          │  │  (mTLS)    │
└────────────────┘         └──────────────────┘  └────────────┘
        │                            │                  │
        └─────────────┬──────────────┴──────────────────┘
                      │
              ┌───────▼────────┐
              │  Analytics Svc │
              │  + Envoy Proxy │
              │  (mTLS)        │
              └────────────────┘
```

## Features

### 1. Mutual TLS (mTLS)
- Automatic certificate rotation
- Zero-trust security model
- Encrypted service-to-service communication
- Identity-based access control

### 2. Traffic Management
- Intelligent load balancing (LEAST_REQUEST)
- Circuit breaking (5 consecutive errors → 30s ejection)
- Timeouts and retries
- Canary deployments
- Traffic splitting

### 3. Observability
- Distributed tracing (Jaeger)
- Service mesh metrics (Prometheus)
- Request/response logging
- Service dependency visualization

### 4. Security Policies
- Authorization policies
- Peer authentication
- Request authentication
- Ingress/egress rules

## Installation

### Prerequisites
- Kubernetes cluster (1.25+)
- kubectl configured
- Helm 3.x

### Install Istio

```bash
# Download Istio
curl -L https://istio.io/downloadIstio | sh -
cd istio-*
export PATH=$PWD/bin:$PATH

# Install Istio with demo profile (development)
istioctl install --set profile=demo -y

# For production:
# istioctl install --set profile=production -y

# Verify installation
kubectl get pods -n istio-system
```

### Deploy AURORA-NAV with Istio

```bash
# Create namespace with auto-injection
kubectl apply -f istio/base/namespace.yaml

# Deploy Gateway and VirtualService
kubectl apply -f istio/base/gateway.yaml

# Apply security policies
kubectl apply -f istio/policies/

# Deploy telemetry
kubectl apply -f istio/telemetry/

# Deploy services (they'll auto-inject Envoy sidecars)
kubectl apply -f k8s/

# Verify Envoy sidecars injected
kubectl get pods -n aurora-nav
# Each pod should have 2/2 containers (app + envoy)
```

## Configuration

### Gateway (istio/base/gateway.yaml)
- HTTP → HTTPS redirect
- TLS termination
- Route traffic to services based on URI

### Destination Rules (istio/policies/destination-rules.yaml)
- Connection pooling (100-200 max connections)
- Circuit breaking (5 errors → 30s ejection)
- Load balancing (LEAST_REQUEST)
- mTLS enforcement

### Peer Authentication (istio/policies/peer-authentication.yaml)
- STRICT mTLS mode (required for all service-to-service)
- Per-service authentication policies

### Authorization Policies (istio/policies/authorization.yaml)
- Allow ingress gateway → services
- Allow inter-service communication within namespace
- Deny external direct access (must go through gateway)
- Allow Prometheus scraping /metrics

## Traffic Management Examples

### Canary Deployment (10% traffic to canary)

```yaml
apiVersion: networking.istio.io/v1beta1
kind: VirtualService
metadata:
  name: auth-canary
  namespace: aurora-nav
spec:
  hosts:
    - auth-service
  http:
    - match:
        - headers:
            x-canary:
              exact: "true"
      route:
        - destination:
            host: auth-service
            subset: canary
    - route:
        - destination:
            host: auth-service
            subset: v1
          weight: 90
        - destination:
            host: auth-service
            subset: canary
          weight: 10
```

### Circuit Breaking

```yaml
spec:
  trafficPolicy:
    outlierDetection:
      consecutiveErrors: 5
      interval: 30s
      baseEjectionTime: 30s
      maxEjectionPercent: 50
```

After 5 consecutive errors, unhealthy instance is ejected for 30s.

## Observability

### Jaeger (Distributed Tracing)
```bash
# Access Jaeger UI
kubectl port-forward -n istio-system svc/jaeger-query 16686:16686

# Open http://localhost:16686
```

View traces across services:
- Request flow visualization
- Latency breakdown per service
- Error tracking
- Performance bottlenecks

### Prometheus (Metrics)
```bash
# Access Prometheus UI
kubectl port-forward -n istio-system svc/prometheus 9090:9090

# Open http://localhost:9090
```

Available metrics:
- `istio_requests_total` - Request count
- `istio_request_duration_milliseconds` - Latency
- `istio_tcp_connections_opened_total` - TCP connections
- `istio_tcp_bytes_sent` - Bytes sent

### Kiali (Service Mesh Dashboard)
```bash
# Install Kiali
kubectl apply -f https://raw.githubusercontent.com/istio/istio/release-1.20/samples/addons/kiali.yaml

# Access dashboard
istioctl dashboard kiali
```

View:
- Service topology
- Traffic flow
- mTLS status
- Configuration validation

## Security

### mTLS Verification

```bash
# Verify mTLS is enabled
istioctl authn tls-check auth-service.aurora-nav

# Expected output:
# STATUS         SERVER         CLIENT         AUTHN POLICY
# OK             auth-service   navigation-    default/aurora-nav
```

### Certificate Rotation
- Automatic every 24 hours
- Managed by istiod
- Zero downtime

### Authorization

Services can only communicate if:
1. Both have Envoy sidecars (istio-injection=enabled)
2. mTLS is established
3. Authorization policy allows

## Performance

### Overhead
- CPU: ~1-2% per request (Envoy proxy)
- Memory: ~50MB per Envoy sidecar
- Latency: ~1-2ms added per hop

### Optimizations
- HTTP/2 multiplexing
- Connection pooling
- Request batching
- Compression

## Monitoring

### Health Checks

```bash
# Check Istio components
kubectl get pods -n istio-system

# Check gateway status
kubectl get gateway -n aurora-nav

# Check virtual services
kubectl get virtualservice -n aurora-nav

# Check destination rules
kubectl get destinationrule -n aurora-nav
```

### Metrics

```bash
# View Envoy stats
kubectl exec -it <pod-name> -c istio-proxy -n aurora-nav -- \
  curl localhost:15000/stats/prometheus

# View config
kubectl exec -it <pod-name> -c istio-proxy -n aurora-nav -- \
  curl localhost:15000/config_dump
```

## Troubleshooting

### Sidecar not injected
```bash
# Check namespace label
kubectl get namespace aurora-nav --show-labels

# Should have: istio-injection=enabled

# Re-label if needed
kubectl label namespace aurora-nav istio-injection=enabled --overwrite
```

### mTLS issues
```bash
# Check peer authentication
kubectl get peerauthentication -n aurora-nav

# Verify certificates
istioctl proxy-config secret <pod-name> -n aurora-nav
```

### Traffic not reaching service
```bash
# Check virtual service routes
kubectl describe virtualservice aurora-nav-routes -n aurora-nav

# View Envoy routes
istioctl proxy-config routes <pod-name> -n aurora-nav
```

## Next Steps

- **Session 4**: Kong API Gateway for centralized API management
- **Session 5**: TimescaleDB for time-series sensor data storage
- **Session 6**: MinIO Data Lake with Apache Iceberg
