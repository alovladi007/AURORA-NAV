# AURORA-NAV: Multi-Session Implementation Prompts

**Purpose**: Copy-paste ready prompts for systematically implementing enterprise scaling features.

**How to Use**: 
1. Start a new Claude Code session
2. Copy the entire prompt for your target feature
3. Paste and run
4. Review, test, and commit the changes

---

## Table of Contents

1. [Microservices Architecture](#session-1-microservices-architecture)
2. [Apache Kafka Event Streaming](#session-2-apache-kafka-event-streaming)
3. [Istio Service Mesh](#session-3-istio-service-mesh)
4. [Kong API Gateway](#session-4-kong-api-gateway)
5. [TimescaleDB Integration](#session-5-timescaledb-integration)
6. [Data Lake with MinIO](#session-6-data-lake-with-minio--apache-iceberg)
7. [Apache Flink Stream Processing](#session-7-apache-flink-stream-processing)
8. [MLOps with Kubeflow](#session-8-mlops-with-kubeflow)
9. [Feature Store (Feast)](#session-9-feature-store-feast)
10. [NVIDIA Triton Inference](#session-10-nvidia-triton-inference-server)
11. [Enterprise SSO (Keycloak)](#session-11-enterprise-sso-keycloak)
12. [Multi-Tenancy & RLS](#session-12-multi-tenancy--row-level-security)
13. [GraphQL API](#session-13-graphql-api-implementation)
14. [WebSocket Cluster](#session-14-websocket-cluster-socketio)
15. [Redis Cluster Caching](#session-15-redis-cluster--distributed-caching)
16. [ClickHouse Analytics](#session-16-clickhouse-analytics-database)
17. [HashiCorp Vault Secrets](#session-17-hashicorp-vault-secrets-management)
18. [Multi-Region Deployment](#session-18-multi-region-deployment)
19. [Edge Computing (Cloudflare)](#session-19-edge-computing-cloudflare-workers)
20. [Advanced Observability](#session-20-advanced-observability-stack)

---

## Session 1: Microservices Architecture

### Prompt

```
I'm working on the AURORA-NAV platform (autonomous underwater vehicle simulation).

Current architecture: Monolithic FastAPI backend at backend/app/main.py with 25K+ lines of code.

Goal: Split into microservices architecture with the following services:

1. **API Gateway Service** (FastAPI)
   - Routes requests to appropriate microservices
   - Handles authentication/authorization
   - Rate limiting and request validation
   - Located at: services/api-gateway/

2. **Simulation Engine Service** (FastAPI or Go for performance)
   - Handles all simulation computations (INS, DVL, LBL, EKF, TAN)
   - Heavy compute operations
   - Located at: services/simulation-engine/

3. **Mission Planning Service** (FastAPI)
   - Mission CRUD operations
   - Waypoint management
   - Mission execution logic
   - Located at: services/mission-planning/

4. **Fleet Management Service** (FastAPI)
   - Vehicle/AUV management
   - Real-time telemetry handling
   - Located at: services/fleet-management/

5. **ML Inference Service** (FastAPI + TensorFlow Serving)
   - ML model inference (channel prediction, INS correction, anomaly detection)
   - Model management
   - Located at: services/ml-inference/

6. **Analytics Service** (FastAPI)
   - Data aggregation and reporting
   - Historical data queries
   - Located at: services/analytics/

Requirements:
- Each service should have its own Dockerfile
- Each service should have its own requirements.txt
- Use environment variables for inter-service communication
- Implement health check endpoints for each service
- Add docker-compose.microservices.yml for local development
- Create Kubernetes manifests for each service in k8s/services/
- Extract code from backend/app/ into appropriate services
- Maintain backward compatibility with existing API endpoints
- Add service-to-service authentication (JWT tokens)
- Implement circuit breakers for resilience

Please:
1. Create the directory structure for all services
2. Split the existing backend code into appropriate services
3. Create Dockerfiles and requirements.txt for each service
4. Update docker-compose to run all services
5. Create Kubernetes deployment manifests
6. Add documentation on running the microservices

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 2: Apache Kafka Event Streaming

### Prompt

```
I'm working on the AURORA-NAV platform (AUV simulation platform).

Current state: Microservices architecture with direct HTTP communication between services.

Goal: Implement Apache Kafka for event-driven communication between microservices.

Event Topics to Create:

1. **vehicle-telemetry** - Real-time position, sensor data from AUVs
   - Schema: {vehicle_id, timestamp, position, velocity, sensors, battery}
   - Producers: Fleet Management Service, Simulation Engine
   - Consumers: Analytics Service, ML Inference Service

2. **simulation-events** - Simulation lifecycle events
   - Schema: {simulation_id, event_type, timestamp, status, results}
   - Producers: Simulation Engine Service
   - Consumers: Mission Planning Service, Analytics Service

3. **mission-updates** - Mission state changes
   - Schema: {mission_id, event_type, timestamp, status, waypoints}
   - Producers: Mission Planning Service
   - Consumers: Fleet Management Service, Analytics Service

4. **anomaly-alerts** - ML-detected anomalies
   - Schema: {vehicle_id, timestamp, anomaly_type, severity, confidence}
   - Producers: ML Inference Service
   - Consumers: Fleet Management Service, Mission Planning Service

5. **audit-events** - Security and compliance audit trail
   - Schema: {user_id, action, resource, timestamp, ip_address, result}
   - Producers: All services
   - Consumers: Analytics Service

Requirements:
- Install Kafka and Zookeeper (or Kafka with KRaft mode)
- Create Python Kafka producer/consumer wrappers
- Implement Avro schemas for all event types
- Add Kafka to docker-compose and Kubernetes
- Create event producers in each service
- Create event consumers with proper error handling
- Implement dead letter queues for failed messages
- Add monitoring for Kafka (lag, throughput, errors)
- Create kafka-ui for development debugging
- Document event schemas and data flows

Please:
1. Add Kafka and Schema Registry to infrastructure
2. Create event schemas (Avro format)
3. Implement producer/consumer libraries
4. Update all services to publish events
5. Create consumer services for event processing
6. Add Kafka monitoring and alerting
7. Create event flow documentation

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 3: Istio Service Mesh

### Prompt

```
I'm working on the AURORA-NAV platform running on Kubernetes.

Current state: Microservices communicating directly via ClusterIP services.

Goal: Implement Istio service mesh for:
- Service discovery
- Load balancing
- Mutual TLS (mTLS) between services
- Traffic management (canary deployments, A/B testing)
- Distributed tracing
- Circuit breaking and retries
- Observability

Requirements:

1. **Install Istio**
   - Production profile
   - Enable sidecar injection for aurora-nav namespace
   - Configure ingress gateway

2. **Virtual Services**
   - Create for each microservice
   - Implement intelligent routing
   - Add retry policies
   - Configure timeouts

3. **Destination Rules**
   - Define service subsets (v1, v2)
   - Configure load balancing (round-robin, least-conn)
   - Implement circuit breakers

4. **Security**
   - Enable mTLS in STRICT mode
   - Create authorization policies
   - Implement peer authentication

5. **Traffic Management**
   - 90/10 canary deployment for simulation-engine
   - A/B testing for frontend (header-based routing)
   - Traffic mirroring for testing

6. **Observability**
   - Integrate with Prometheus
   - Enable Jaeger tracing
   - Configure Kiali dashboard

Please:
1. Create Istio installation manifest (istio-config.yaml)
2. Add sidecar injection to all deployments
3. Create VirtualServices for all services
4. Create DestinationRules with circuit breakers
5. Configure mTLS policies
6. Set up traffic management rules
7. Add Kiali, Jaeger, and Grafana dashboards
8. Create documentation on Istio features
9. Add monitoring for service mesh metrics

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 4: Kong API Gateway

### Prompt

```
I'm working on the AURORA-NAV platform.

Current state: Multiple microservices with direct client access.

Goal: Implement Kong API Gateway as the single entry point for all API requests.

Features to Implement:

1. **API Routes**
   - /api/v1/simulations/* → simulation-engine service
   - /api/v1/missions/* → mission-planning service
   - /api/v1/vehicles/* → fleet-management service
   - /api/v1/ml/* → ml-inference service
   - /api/v1/analytics/* → analytics service

2. **Kong Plugins**
   - **Rate Limiting**: Per-customer limits (100 req/min basic, 1000 req/min enterprise)
   - **JWT Authentication**: Validate tokens for all routes
   - **CORS**: Configure allowed origins
   - **Request Transformer**: Add headers (X-Organization-Id, X-User-Id)
   - **Response Transformer**: Remove internal headers
   - **IP Restriction**: Whitelist for admin routes
   - **Request Size Limiting**: Max 10MB
   - **Prometheus**: Export metrics

3. **API Keys**
   - Generate per-organization API keys
   - Different rate limits per tier (starter, pro, enterprise)
   - API key rotation support

4. **Developer Portal**
   - API documentation (OpenAPI/Swagger)
   - Try-it-out functionality
   - API key management UI

5. **Analytics**
   - Request/response times
   - Error rates by endpoint
   - Usage by customer
   - Traffic patterns

Requirements:
- Deploy Kong in DB-less mode (declarative config)
- Create kong.yaml declarative configuration
- Add Kong to Kubernetes (deployment + service)
- Configure Ingress to route through Kong
- Implement custom plugins if needed
- Add monitoring dashboards
- Create admin API for dynamic config updates

Please:
1. Add Kong to docker-compose and Kubernetes
2. Create declarative kong.yaml configuration
3. Configure all routes and plugins
4. Implement API key authentication
5. Set up developer portal
6. Add monitoring and analytics
7. Create documentation for API consumers

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 5: TimescaleDB Integration

### Prompt

```
I'm working on the AURORA-NAV platform.

Current state: PostgreSQL for all data storage.

Goal: Add TimescaleDB for time-series sensor data from AUVs.

Use Cases:
1. Store billions of sensor readings (IMU, DVL, depth, temperature, salinity)
2. Real-time analytics on sensor data
3. Continuous aggregates for dashboards
4. Retention policies for old data
5. Compression for storage efficiency

Schema Design:

1. **sensor_readings** (hypertable)
   - time (TIMESTAMPTZ) - timestamp of reading
   - vehicle_id (TEXT) - AUV identifier
   - sensor_type (TEXT) - imu, dvl, depth, temperature, etc.
   - reading (JSONB) - sensor-specific data
   - metadata (JSONB) - additional context
   - Partition by: time (1 day chunks)
   - Index on: vehicle_id, sensor_type

2. **vehicle_positions** (hypertable)
   - time (TIMESTAMPTZ)
   - vehicle_id (TEXT)
   - latitude (DOUBLE PRECISION)
   - longitude (DOUBLE PRECISION)
   - depth (DOUBLE PRECISION)
   - accuracy (DOUBLE PRECISION)
   - Partition by: time (1 hour chunks)

3. **mission_telemetry** (hypertable)
   - time (TIMESTAMPTZ)
   - mission_id (UUID)
   - vehicle_id (TEXT)
   - telemetry (JSONB) - full telemetry snapshot
   - Partition by: time (1 day chunks)

Continuous Aggregates:
- sensor_readings_1min - 1-minute averages
- sensor_readings_1hour - 1-hour statistics
- sensor_readings_1day - daily summaries
- vehicle_positions_1min - 1-minute position tracking

Requirements:
- Deploy TimescaleDB (extends PostgreSQL)
- Create hypertables for time-series data
- Implement continuous aggregates
- Set up retention policies (30 days full, 1 year aggregates)
- Enable compression (after 7 days)
- Create Python library for writing/querying
- Add to all relevant services (fleet-management, analytics)
- Create Grafana dashboards for time-series data
- Benchmark insert performance (target: 100K inserts/sec)

Please:
1. Add TimescaleDB to docker-compose and Kubernetes
2. Create migration scripts for hypertables
3. Implement continuous aggregates
4. Configure retention and compression policies
5. Create Python library (timescale_client.py)
6. Update services to use TimescaleDB
7. Add Grafana dashboards
8. Create performance benchmarks

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 6: Data Lake with MinIO + Apache Iceberg

### Prompt

```
I'm working on the AURORA-NAV platform.

Current state: File uploads stored in local filesystem or database.

Goal: Implement a data lake for storing:
- Raw mission data (sonar images, video, logs)
- Simulation results (large NumPy arrays)
- ML training datasets
- Backups and archives
- Analytics exports

Architecture:
- **MinIO**: S3-compatible object storage
- **Apache Iceberg**: Table format for data lake
- **PyIceberg**: Python library for Iceberg
- **Trino/Presto**: SQL query engine (optional)

Data Lake Tables:

1. **missions.raw_telemetry**
   - Partition by: vehicle_id, day
   - Columns: timestamp, vehicle_id, mission_id, sensor_data (struct), video_url, sonar_url
   - Retention: 2 years

2. **missions.processed_results**
   - Partition by: mission_id
   - Columns: mission_id, simulation_type, input_config, results (struct), created_at

3. **ml.training_datasets**
   - Partition by: model_name, version
   - Columns: dataset_id, model_name, version, features (array), labels (array), metadata

4. **analytics.exports**
   - Partition by: export_date
   - Columns: export_id, organization_id, data_type, format, s3_path

Features:
- Time travel queries (query historical versions)
- Schema evolution (add/remove columns without migration)
- ACID transactions
- Partition pruning for fast queries
- Snapshot management
- Compaction and optimization

Requirements:
- Deploy MinIO cluster (3+ nodes for HA)
- Install and configure Apache Iceberg
- Create catalog (REST or Hive metastore)
- Implement Python client for data lake operations
- Create ingestion pipeline from Kafka to Iceberg
- Set up Trino for SQL queries
- Implement data lifecycle policies
- Add monitoring for storage usage

Please:
1. Deploy MinIO cluster (docker-compose + K8s)
2. Set up Apache Iceberg catalog
3. Create data lake tables
4. Implement Python client library
5. Create ingestion pipelines
6. Add Trino for SQL queries
7. Implement lifecycle policies
8. Create documentation and examples

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 7: Apache Flink Stream Processing

### Prompt

```
I'm working on the AURORA-NAV platform.

Current state: Kafka for event streaming, but no real-time processing.

Goal: Implement Apache Flink for real-time stream processing of sensor data.

Use Cases:

1. **Real-time Anomaly Detection**
   - Detect sensor anomalies using sliding windows
   - Alert when readings exceed 3-sigma threshold
   - Detect vehicle drift from planned route

2. **Aggregation Pipelines**
   - Calculate moving averages for sensor readings
   - Aggregate telemetry per mission (count, duration, distance)
   - Compute real-time KPIs (missions completed, success rate)

3. **Event Enrichment**
   - Join vehicle events with mission data
   - Enrich telemetry with weather/ocean current data
   - Add calculated fields (speed, heading, battery drain rate)

4. **Complex Event Processing**
   - Detect patterns (vehicle stuck, communication lost, battery critical)
   - Multi-stage alerts (warning → critical → emergency)
   - Time-based correlations

Flink Jobs to Create:

1. **AnomalyDetectionJob**
   - Source: Kafka (vehicle-telemetry)
   - Window: Tumbling 1 minute
   - Logic: Calculate mean/stddev, detect outliers
   - Sink: Kafka (anomaly-alerts)

2. **TelemetryAggregationJob**
   - Source: Kafka (vehicle-telemetry)
   - Window: Sliding 5 minutes, slide 1 minute
   - Logic: Aggregate by vehicle_id (avg speed, max depth, battery drain)
   - Sink: TimescaleDB (continuous aggregates)

3. **MissionMetricsJob**
   - Source: Kafka (mission-updates, vehicle-telemetry)
   - Join: Mission and telemetry streams
   - Logic: Calculate mission progress, ETA, success probability
   - Sink: Redis (real-time dashboard cache)

4. **DataLakeIngestionJob**
   - Source: Kafka (all topics)
   - Transform: Schema evolution, data validation
   - Sink: Apache Iceberg (data lake)

Requirements:
- Deploy Flink cluster (JobManager + TaskManagers)
- PyFlink for Python jobs (or Flink Java for performance)
- Checkpointing to S3/MinIO for fault tolerance
- Savepoints for job updates without data loss
- Monitoring with Prometheus
- Flink Web UI for job management
- State backend (RocksDB) for large state

Please:
1. Deploy Flink cluster (docker-compose + K8s)
2. Create Flink job template (Python/Java)
3. Implement all 4 stream processing jobs
4. Configure checkpointing and state backend
5. Add monitoring and alerting
6. Create job submission scripts
7. Add Flink SQL for ad-hoc queries
8. Document stream processing architecture

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 8: MLOps with Kubeflow

### Prompt

```
I'm working on the AURORA-NAV platform.

Current state: Manual ML model training with scripts/train-ml-models.py

Goal: Implement Kubeflow for end-to-end MLOps pipeline.

Components to Deploy:

1. **Kubeflow Pipelines** - Workflow orchestration
2. **Katib** - Hyperparameter tuning
3. **KFServing** - Model serving
4. **MLflow** - Experiment tracking
5. **Feast** - Feature store (separate session)
6. **Kubeflow Notebooks** - Interactive development

ML Pipelines to Create:

1. **Channel Predictor Training Pipeline**
   - Step 1: Data ingestion from Kafka/Iceberg
   - Step 2: Feature engineering (frequency, range, depth → normalized features)
   - Step 3: Model training (LSTM with various architectures)
   - Step 4: Hyperparameter tuning with Katib
   - Step 5: Model evaluation (validation loss, accuracy)
   - Step 6: Model registration in MLflow
   - Step 7: Deploy to KFServing

2. **INS Corrector Training Pipeline**
   - Similar steps for INS error correction model
   - Use real telemetry data from data lake
   - Augment with synthetic data

3. **Anomaly Detector Training Pipeline**
   - Autoencoder architecture
   - Train on normal sensor patterns
   - Detect outliers with reconstruction error

4. **Model Retraining Pipeline**
   - Trigger: Weekly schedule or data drift detected
   - Validate new model against production model
   - A/B test before full deployment

Katib Experiments:

1. **LSTM Hyperparameter Tuning**
   - Search space: num_layers (1-5), hidden_size (32-256), learning_rate (0.0001-0.01)
   - Objective: Minimize validation loss
   - Algorithm: Bayesian optimization
   - Max trials: 50

2. **CNN Architecture Search**
   - Search for optimal CNN architecture for INS correction
   - NAS (Neural Architecture Search)

Requirements:
- Install Kubeflow on Kubernetes cluster
- Create pipeline components (Docker images)
- Define pipelines in Python (Kubeflow SDK)
- Integrate with MLflow for tracking
- Set up model registry
- Configure KFServing for inference
- Add monitoring for model performance
- Implement automated retraining

Please:
1. Deploy Kubeflow to Kubernetes
2. Create ML pipeline components
3. Define training pipelines (Kubeflow SDK)
4. Set up Katib experiments
5. Configure KFServing for model deployment
6. Integrate MLflow tracking
7. Add monitoring dashboards
8. Create documentation for ML workflows

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 9: Feature Store (Feast)

### Prompt

```
I'm working on the AURORA-NAV platform.

Current state: Features computed ad-hoc in ML training and inference code.

Goal: Implement Feast feature store for centralized feature management.

Benefits:
- Consistent features between training and serving
- Reusable feature definitions across models
- Point-in-time correct features for training
- Low-latency feature serving (<10ms)
- Feature versioning and lineage

Feature Groups to Define:

1. **vehicle_features**
   - Entity: vehicle_id
   - Features:
     - avg_speed_1h (rolling average over 1 hour)
     - max_depth_24h (max depth in last 24 hours)
     - battery_health_score (calculated metric)
     - mission_count_7d (missions in last 7 days)
     - last_maintenance_days (days since last maintenance)
   - Sources: TimescaleDB (batch), Redis (streaming)

2. **mission_features**
   - Entity: mission_id
   - Features:
     - planned_duration_minutes
     - waypoint_count
     - max_planned_depth
     - total_distance_km
     - complexity_score (calculated)
   - Source: PostgreSQL

3. **sensor_features**
   - Entity: vehicle_id, timestamp
   - Features:
     - imu_health_score
     - dvl_accuracy
     - depth_sensor_variance
     - temperature_gradient
   - Source: TimescaleDB

4. **environmental_features**
   - Entity: location (lat, lon), timestamp
   - Features:
     - water_temperature
     - salinity
     - current_speed
     - current_direction
     - wave_height
   - Source: External API + cache in Redis

5. **channel_features** (for ML model)
   - Entity: vehicle_id, timestamp
   - Features:
     - frequency
     - range_to_surface
     - depth
     - temperature
     - salinity
   - Derived from: sensor_features + environmental_features

Feature Transformations:
- On-demand: Calculate derived features at serving time
- Batch: Compute complex features offline (daily)
- Stream: Update features from Kafka in real-time

Requirements:
- Install Feast (feature store)
- Define all feature views
- Configure online store (Redis)
- Configure offline store (Parquet on S3/MinIO)
- Create materialization jobs (batch → online)
- Set up stream ingestion (Kafka → online store)
- Integrate with ML training pipelines
- Add feature serving API

Please:
1. Install Feast and configure stores
2. Define feature repository (feature_repo/)
3. Create all feature views
4. Implement batch materialization
5. Set up stream ingestion from Kafka
6. Create feature serving API
7. Update ML training to use Feast
8. Add monitoring for feature freshness
9. Document feature definitions

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 10: NVIDIA Triton Inference Server

### Prompt

```
I'm working on the AURORA-NAV platform.

Current state: ML models served via FastAPI with TensorFlow in-process.

Goal: Deploy NVIDIA Triton Inference Server for high-performance model serving.

Benefits:
- GPU acceleration for inference
- <5ms latency (vs 50-100ms currently)
- Concurrent model execution
- Dynamic batching
- Model versioning
- Multiple framework support (TensorFlow, PyTorch, ONNX)

Models to Deploy:

1. **channel_predictor** (TensorFlow/LSTM)
   - Input: [batch, 1, 5] - frequency, range, depth, temp, salinity
   - Output: [batch, 2] - path_loss, delay_spread
   - Optimization: Convert to TensorRT for 10x speedup

2. **ins_corrector** (TensorFlow/CNN)
   - Input: [batch, 10, 6] - 10 timesteps of IMU data (acc + gyro)
   - Output: [batch, 3] - position error correction (x, y, z)
   - Optimization: INT8 quantization

3. **anomaly_detector** (TensorFlow/Autoencoder)
   - Input: [batch, 8] - sensor readings
   - Output: [batch, 8] - reconstructed readings
   - Threshold reconstruction error for anomaly detection

4. **ensemble_model** (Triton Ensemble)
   - Combine all 3 models
   - Pre-processing → Models → Post-processing
   - Single API endpoint for all predictions

Triton Features to Use:

1. **Dynamic Batching**
   - Max batch size: 32
   - Max delay: 10ms
   - Combine requests for throughput

2. **Model Versioning**
   - Deploy multiple versions (v1, v2, v3)
   - A/B testing between versions
   - Canary deployments

3. **Model Warmup**
   - Pre-load models on startup
   - Run warmup inferences
   - Avoid cold start latency

4. **Metrics & Monitoring**
   - Prometheus metrics endpoint
   - Request count, latency, GPU utilization
   - Model-specific metrics

Requirements:
- Deploy Triton Inference Server (with GPU support)
- Convert models to optimized formats (TensorRT, ONNX)
- Create model repository structure
- Configure model configs (config.pbtxt)
- Implement client library (tritonclient)
- Set up model versioning
- Add monitoring dashboards
- Benchmark performance (throughput, latency)

Please:
1. Deploy Triton Server (docker-compose + K8s with GPU)
2. Convert and optimize ML models
3. Create model repository structure
4. Configure model settings (config.pbtxt)
5. Implement Python client library
6. Create ensemble model
7. Add Prometheus monitoring
8. Benchmark and document performance
9. Update ML inference service to use Triton

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 11: Enterprise SSO (Keycloak)

### Prompt

```
I'm working on the AURORA-NAV platform.

Current state: Simple JWT authentication with email/password.

Goal: Implement enterprise SSO with Keycloak supporting:
- SAML 2.0
- OAuth 2.0 / OIDC
- LDAP/Active Directory
- Social logins (Google, GitHub, Azure AD)
- Multi-factor authentication (MFA)

Keycloak Configuration:

1. **Realms**
   - aurora-master (admin realm)
   - aurora-enterprise (customer realm)

2. **Clients**
   - aurora-frontend (Public client, OIDC)
   - aurora-backend (Confidential client, service account)
   - aurora-api (Bearer-only for API)

3. **Identity Providers**
   - Google OAuth
   - Azure AD (SAML/OIDC)
   - Okta (SAML)
   - OneLogin (SAML)
   - Custom SAML providers

4. **User Federation**
   - LDAP/Active Directory sync
   - Sync schedule: every 1 hour
   - Attribute mapping

5. **Roles & Groups**
   - Realm roles: admin, operator, viewer, analyst
   - Client roles: simulation:run, mission:create, vehicle:control
   - Groups: /engineering, /operations, /management
   - Role-based access control (RBAC)

6. **Authentication Flows**
   - Username/password + MFA (TOTP)
   - Social login (Google, GitHub)
   - SAML SSO redirect
   - Client credentials (service-to-service)

7. **MFA Configuration**
   - TOTP (Google Authenticator, Authy)
   - SMS OTP (via Twilio)
   - Email OTP
   - WebAuthn (hardware keys)

Frontend Integration:

```typescript
// Keycloak initialization
import Keycloak from 'keycloak-js';

const keycloak = new Keycloak({
  url: 'https://auth.aurora-nav.com',
  realm: 'aurora-enterprise',
  clientId: 'aurora-frontend'
});

await keycloak.init({
  onLoad: 'login-required',
  checkLoginIframe: false,
  pkceMethod: 'S256'
});

// Protected API calls
const response = await fetch('/api/v1/missions', {
  headers: {
    'Authorization': `Bearer ${keycloak.token}`
  }
});
```

Backend Integration:

```python
# Validate Keycloak tokens
from keycloak import KeycloakOpenID

keycloak_openid = KeycloakOpenID(
    server_url="https://auth.aurora-nav.com",
    client_id="aurora-backend",
    realm_name="aurora-enterprise",
    client_secret_key="secret"
)

@app.get("/api/v1/missions")
async def get_missions(token: str = Depends(oauth2_scheme)):
    # Verify token
    user_info = keycloak_openid.decode_token(
        token,
        key=public_key,
        options={"verify_signature": True, "verify_aud": True}
    )
    
    # Check roles
    if "operator" not in user_info["realm_access"]["roles"]:
        raise HTTPException(403, "Insufficient permissions")
```

Requirements:
- Deploy Keycloak (HA with 2+ instances)
- Configure all realms and clients
- Set up identity providers
- Implement frontend login flow
- Update backend token validation
- Add MFA support
- Create user management UI
- Migrate existing users

Please:
1. Deploy Keycloak (docker-compose + K8s)
2. Configure realms, clients, and roles
3. Set up identity providers (SAML, OIDC)
4. Implement frontend integration
5. Update backend token validation
6. Add MFA configuration
7. Create user migration script
8. Document SSO setup for customers

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 12: Multi-Tenancy & Row-Level Security

### Prompt

```
I'm working on the AURORA-NAV platform.

Current state: Single organization, no data isolation.

Goal: Implement true multi-tenancy with row-level security (RLS) for enterprise SaaS.

Requirements:

1. **Database-Level Isolation** (PostgreSQL RLS)
   - Every query automatically filtered by organization_id
   - No code changes needed for data isolation
   - Protection against SQL injection showing other orgs' data

2. **Organization Hierarchy**
   - Organizations can have sub-organizations
   - Parent org can view child org data
   - Child org cannot view parent or sibling data

3. **Cross-Tenant Features** (Optional)
   - Shared vehicle templates (marketplace)
   - Shared simulation presets
   - Marked as "public" with explicit permissions

Schema Changes:

1. Add organization_id to all tables:
```sql
ALTER TABLE missions ADD COLUMN organization_id UUID REFERENCES organizations(id);
ALTER TABLE projects ADD COLUMN organization_id UUID;
ALTER TABLE vehicles ADD COLUMN organization_id UUID;
ALTER TABLE simulations ADD COLUMN organization_id UUID;
ALTER TABLE users ADD COLUMN organization_id UUID;
```

2. Implement RLS policies:
```sql
-- Enable RLS
ALTER TABLE missions ENABLE ROW LEVEL SECURITY;

-- Policy: Users can only see their org's missions
CREATE POLICY org_isolation_policy ON missions
    USING (organization_id = current_setting('app.current_org_id')::uuid);

-- Policy: Parent org can see child org data
CREATE POLICY org_hierarchy_policy ON missions
    USING (
        organization_id IN (
            WITH RECURSIVE org_tree AS (
                SELECT id FROM organizations 
                WHERE id = current_setting('app.current_org_id')::uuid
                UNION
                SELECT o.id FROM organizations o
                JOIN org_tree ot ON o.parent_org_id = ot.id
            )
            SELECT id FROM org_tree
        )
    );
```

Application Changes:

1. **Set Organization Context** (per request)
```python
from fastapi import Request, Depends

async def set_org_context(
    request: Request,
    current_user: User = Depends(get_current_user)
):
    # Get organization from JWT or user
    org_id = current_user.organization_id
    
    # Set PostgreSQL session variable
    await db.execute(
        "SET app.current_org_id = :org_id",
        {"org_id": str(org_id)}
    )
    
    return org_id

@app.get("/api/v1/missions")
async def get_missions(
    org_id: UUID = Depends(set_org_context)
):
    # All queries automatically filtered by org
    missions = await db.query(Mission).all()
    return missions
```

2. **Organization Switching** (for admins)
```python
@app.post("/api/v1/admin/switch-org")
async def switch_organization(
    target_org_id: UUID,
    current_user: User = Depends(get_current_admin)
):
    # Verify admin has access
    if not current_user.is_super_admin:
        raise HTTPException(403)
    
    # Switch context
    await db.execute(
        "SET app.current_org_id = :org_id",
        {"org_id": str(target_org_id)}
    )
```

3. **Shared Resources**
```python
# Allow specific resources to be cross-tenant
CREATE POLICY shared_templates_policy ON vehicle_templates
    USING (
        is_public = true OR
        organization_id = current_setting('app.current_org_id')::uuid
    );
```

Organization Management:

1. **Organization CRUD**
   - Create organization
   - Update settings
   - Invite users
   - Manage subscription/billing

2. **User-Organization Relationship**
   - User can belong to multiple orgs
   - Default organization
   - Switch between organizations

3. **Resource Quotas**
   - Max missions per org
   - Max simulations per month
   - Storage limits
   - API rate limits per org

Requirements:
- Add organization_id to all tables
- Implement RLS policies
- Update all queries to set context
- Create organization management API
- Add frontend org switcher
- Implement resource quotas
- Test data isolation
- Document multi-tenancy architecture

Please:
1. Create migration to add organization_id
2. Implement RLS policies for all tables
3. Update application to set org context
4. Create organization management API
5. Add frontend organization switcher
6. Implement resource quotas
7. Add tests for data isolation
8. Document multi-tenancy setup

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 13: GraphQL API Implementation

### Prompt

```
I'm working on the AURORA-NAV platform.

Current state: REST API with multiple endpoints.

Goal: Add GraphQL API for flexible data fetching and reduce over-fetching.

Benefits:
- Single endpoint for all data needs
- Client specifies exactly what data they need
- Reduce number of API calls (no N+1 queries)
- Real-time subscriptions for live updates
- Strongly typed schema

GraphQL Schema:

```graphql
# Core Types
type Organization {
  id: ID!
  name: String!
  description: String
  createdAt: DateTime!
  projects(limit: Int, offset: Int): [Project!]!
  vehicles: [Vehicle!]!
  users: [User!]!
  subscription: Subscription!
}

type Project {
  id: ID!
  name: String!
  description: String
  organization: Organization!
  missions: [Mission!]!
  createdAt: DateTime!
  updatedAt: DateTime!
}

type Mission {
  id: ID!
  name: String!
  project: Project!
  vehicle: Vehicle!
  status: MissionStatus!
  waypoints: [Waypoint!]!
  telemetry(from: DateTime, to: DateTime): [TelemetryPoint!]!
  simulations: [Simulation!]!
  startTime: DateTime
  endTime: DateTime
}

type Vehicle {
  id: ID!
  name: String!
  type: VehicleType!
  organization: Organization!
  currentMission: Mission
  currentPosition: Position
  battery: BatteryStatus!
  sensors: [Sensor!]!
}

type Simulation {
  id: ID!
  type: SimulationType!
  mission: Mission
  config: JSON!
  results: SimulationResults
  status: SimulationStatus!
  createdAt: DateTime!
  completedAt: DateTime
}

# Enums
enum MissionStatus {
  PLANNED
  IN_PROGRESS
  COMPLETED
  FAILED
  CANCELLED
}

enum SimulationType {
  INS_DRIFT
  DVL_AIDING
  LBL_POSITIONING
  EKF_FUSION
  TAN_CORRELATION
  MONTE_CARLO
}

# Queries
type Query {
  # Organization
  organization(id: ID!): Organization
  organizations(limit: Int, offset: Int): [Organization!]!
  
  # Missions
  mission(id: ID!): Mission
  missions(
    projectId: ID
    status: MissionStatus
    from: DateTime
    to: DateTime
    limit: Int
    offset: Int
  ): [Mission!]!
  
  # Vehicles
  vehicle(id: ID!): Vehicle
  vehicles(organizationId: ID!, active: Boolean): [Vehicle!]!
  
  # Simulations
  simulation(id: ID!): Simulation
  simulations(missionId: ID, type: SimulationType): [Simulation!]!
  
  # Analytics
  missionAnalytics(
    organizationId: ID!
    from: DateTime!
    to: DateTime!
  ): MissionAnalytics!
  
  vehicleAnalytics(vehicleId: ID!, from: DateTime!, to: DateTime!): VehicleAnalytics!
}

# Mutations
type Mutation {
  # Mission operations
  createMission(input: CreateMissionInput!): Mission!
  updateMission(id: ID!, input: UpdateMissionInput!): Mission!
  deleteMission(id: ID!): Boolean!
  startMission(id: ID!): Mission!
  stopMission(id: ID!): Mission!
  
  # Simulation operations
  runSimulation(input: RunSimulationInput!): Simulation!
  cancelSimulation(id: ID!): Boolean!
  
  # Vehicle operations
  updateVehicle(id: ID!, input: UpdateVehicleInput!): Vehicle!
  assignVehicleToMission(vehicleId: ID!, missionId: ID!): Mission!
}

# Subscriptions (Real-time)
type Subscription {
  # Mission updates
  missionUpdated(missionId: ID!): Mission!
  missionsUpdated(projectId: ID!): Mission!
  
  # Vehicle telemetry
  vehicleTelemetry(vehicleId: ID!): TelemetryPoint!
  vehiclePosition(vehicleId: ID!): Position!
  
  # Simulation progress
  simulationProgress(simulationId: ID!): SimulationProgress!
  
  # Anomaly alerts
  anomalyDetected(vehicleId: ID!): AnomalyAlert!
}
```

Implementation:

```python
# Using Strawberry GraphQL (async support)
import strawberry
from strawberry.fastapi import GraphQLRouter
from strawberry.subscriptions import GRAPHQL_TRANSPORT_WS_PROTOCOL

@strawberry.type
class Query:
    @strawberry.field
    async def mission(self, id: strawberry.ID) -> Mission:
        mission = await db.get(Mission, id)
        return mission
    
    @strawberry.field
    async def missions(
        self,
        project_id: Optional[strawberry.ID] = None,
        status: Optional[MissionStatus] = None,
        limit: int = 20
    ) -> List[Mission]:
        query = db.query(Mission)
        if project_id:
            query = query.filter(Mission.project_id == project_id)
        if status:
            query = query.filter(Mission.status == status)
        return await query.limit(limit).all()

@strawberry.type
class Mutation:
    @strawberry.mutation
    async def create_mission(self, input: CreateMissionInput) -> Mission:
        mission = Mission(**input.__dict__)
        db.add(mission)
        await db.commit()
        return mission

@strawberry.type
class Subscription:
    @strawberry.subscription
    async def vehicle_telemetry(
        self, 
        vehicle_id: strawberry.ID
    ) -> AsyncGenerator[TelemetryPoint, None]:
        # Subscribe to Kafka topic
        consumer = kafka_consumer.subscribe(f"vehicle-{vehicle_id}")
        async for message in consumer:
            telemetry = TelemetryPoint.from_kafka(message)
            yield telemetry

# Create schema
schema = strawberry.Schema(
    query=Query,
    mutation=Mutation,
    subscription=Subscription
)

# Add to FastAPI
graphql_app = GraphQLRouter(schema)
app.include_router(graphql_app, prefix="/graphql")
```

Advanced Features:

1. **DataLoader** (solve N+1 query problem)
```python
from strawberry.dataloader import DataLoader

async def load_projects(keys: List[str]) -> List[Project]:
    # Batch load projects
    projects = await db.query(Project).filter(
        Project.id.in_(keys)
    ).all()
    return projects

project_loader = DataLoader(load_fn=load_projects)

@strawberry.field
async def project(self, info) -> Project:
    return await info.context.project_loader.load(self.project_id)
```

2. **Permissions** (field-level authorization)
```python
from strawberry.permission import BasePermission

class IsAuthenticated(BasePermission):
    message = "User is not authenticated"
    
    async def has_permission(self, source, info, **kwargs):
        return info.context.user is not None

@strawberry.field(permission_classes=[IsAuthenticated])
async def missions(self) -> List[Mission]:
    return await db.query(Mission).all()
```

3. **Complexity Analysis** (prevent abuse)
```python
from strawberry.extensions import QueryDepthLimiter

schema = strawberry.Schema(
    query=Query,
    extensions=[
        QueryDepthLimiter(max_depth=10)
    ]
)
```

Requirements:
- Install Strawberry GraphQL
- Define complete schema
- Implement resolvers for all types
- Add DataLoaders for performance
- Implement subscriptions with Kafka/Redis
- Add authentication and permissions
- Create GraphQL Playground UI
- Document GraphQL API

Please:
1. Install and configure Strawberry GraphQL
2. Define complete GraphQL schema
3. Implement Query resolvers
4. Implement Mutation resolvers
5. Implement Subscription resolvers
6. Add DataLoaders for N+1 prevention
7. Implement authentication/permissions
8. Add GraphQL Playground
9. Create client examples (frontend)
10. Document GraphQL API

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 14: WebSocket Cluster (Socket.io)

### Prompt

```
I'm working on the AURORA-NAV platform.

Current state: Single WebSocket server, no scaling.

Goal: Implement Socket.io cluster with Redis adapter for horizontal scaling.

Use Cases:
- Real-time vehicle position updates
- Live mission telemetry streaming
- Collaborative mission planning (multi-user editing)
- Simulation progress notifications
- Alert broadcasting
- Chat/comments on missions

Architecture:

```
┌─────────────────────────────────────────┐
│       Load Balancer (sticky sessions)   │
└───────┬─────────────┬────────────┬──────┘
        │             │            │
   ┌────▼────┐   ┌────▼────┐  ┌────▼────┐
   │ WS Pod 1│   │ WS Pod 2│  │ WS Pod 3│
   └────┬────┘   └────┬────┘  └────┬────┘
        └─────────────┴────────────┘
                      │
              ┌───────▼────────┐
              │  Redis Pub/Sub │
              │  (message bus) │
              └────────────────┘
```

Features to Implement:

1. **Rooms & Namespaces**
   - `/telemetry` - Vehicle telemetry stream
   - `/missions` - Mission updates
   - `/simulations` - Simulation progress
   - `/chat` - Collaborative chat
   - Rooms: `mission:{id}`, `vehicle:{id}`, `org:{id}`

2. **Event Types**
   - `vehicle:position` - Position updates (1Hz)
   - `vehicle:telemetry` - Full telemetry (10Hz)
   - `mission:updated` - Mission state changes
   - `simulation:progress` - Progress percentage
   - `anomaly:detected` - Real-time alerts
   - `user:joined` - User presence
   - `waypoint:added` - Collaborative editing

3. **Authentication**
   - JWT token validation on connection
   - Organization-based room access
   - Permission checks for events

4. **Redis Adapter** (for scaling)
   - Pub/Sub for cross-server communication
   - Shared room membership
   - Sticky sessions in load balancer

Implementation:

```typescript
// Server (Node.js + TypeScript)
import { Server } from 'socket.io';
import { createAdapter } from '@socket.io/redis-adapter';
import { createClient } from 'redis';
import jwt from 'jsonwebtoken';

// Create Socket.io server
const io = new Server(8080, {
  cors: { origin: '*' },
  transports: ['websocket', 'polling']
});

// Redis adapter for scaling
const pubClient = createClient({ url: 'redis://redis-cluster:6379' });
const subClient = pubClient.duplicate();

await pubClient.connect();
await subClient.connect();

io.adapter(createAdapter(pubClient, subClient));

// Authentication middleware
io.use(async (socket, next) => {
  const token = socket.handshake.auth.token;
  try {
    const decoded = jwt.verify(token, process.env.JWT_SECRET);
    socket.data.user = decoded;
    next();
  } catch (err) {
    next(new Error('Authentication failed'));
  }
});

// Telemetry namespace
const telemetryNS = io.of('/telemetry');

telemetryNS.on('connection', (socket) => {
  console.log('Client connected:', socket.data.user.id);
  
  // Join vehicle room
  socket.on('subscribe:vehicle', async (vehicleId: string) => {
    // Check permissions
    const hasAccess = await checkVehicleAccess(
      socket.data.user.id,
      vehicleId
    );
    
    if (!hasAccess) {
      socket.emit('error', { message: 'Access denied' });
      return;
    }
    
    await socket.join(`vehicle:${vehicleId}`);
    socket.emit('subscribed', { vehicleId });
  });
  
  // Unsubscribe
  socket.on('unsubscribe:vehicle', (vehicleId: string) => {
    socket.leave(`vehicle:${vehicleId}`);
  });
  
  socket.on('disconnect', () => {
    console.log('Client disconnected');
  });
});

// Broadcast telemetry from Kafka
import { Kafka } from 'kafkajs';

const kafka = new Kafka({ brokers: ['kafka:9092'] });
const consumer = kafka.consumer({ groupId: 'websocket-broadcast' });

await consumer.connect();
await consumer.subscribe({ topic: 'vehicle-telemetry' });

await consumer.run({
  eachMessage: async ({ message }) => {
    const telemetry = JSON.parse(message.value.toString());
    
    // Broadcast to all clients in vehicle room
    telemetryNS.to(`vehicle:${telemetry.vehicle_id}`).emit(
      'vehicle:telemetry',
      telemetry
    );
  }
});

// Mission collaboration
const missionsNS = io.of('/missions');

missionsNS.on('connection', (socket) => {
  socket.on('join:mission', async (missionId: string) => {
    await socket.join(`mission:${missionId}`);
    
    // Notify others
    socket.to(`mission:${missionId}`).emit('user:joined', {
      userId: socket.data.user.id,
      userName: socket.data.user.name
    });
  });
  
  // Collaborative waypoint editing (CRDT-based)
  socket.on('waypoint:add', async (data) => {
    const { missionId, waypoint } = data;
    
    // Merge with existing waypoints (conflict-free)
    const merged = await mergeWaypoint(missionId, waypoint);
    
    // Broadcast to all users
    missionsNS.to(`mission:${missionId}`).emit('waypoints:updated', {
      waypoints: merged,
      updatedBy: socket.data.user.id
    });
  });
});
```

Client (React):

```typescript
import { io } from 'socket.io-client';

const telemetrySocket = io('wss://api.aurora-nav.com/telemetry', {
  auth: { token: getAuthToken() },
  transports: ['websocket']
});

telemetrySocket.on('connect', () => {
  console.log('Connected to telemetry stream');
  
  // Subscribe to vehicle
  telemetrySocket.emit('subscribe:vehicle', 'auv-001');
});

telemetrySocket.on('vehicle:telemetry', (data) => {
  // Update UI with real-time telemetry
  updateVehiclePosition(data.position);
  updateSensorReadings(data.sensors);
});

telemetrySocket.on('subscribed', ({ vehicleId }) => {
  console.log(`Subscribed to ${vehicleId}`);
});
```

Performance Optimizations:

1. **Message Throttling**
   - Limit high-frequency events (position updates to 1Hz)
   - Aggregate sensor readings

2. **Binary Protocol**
   - Use MessagePack instead of JSON
   - Reduce bandwidth by 50%

3. **Connection Pooling**
   - Reuse WebSocket connections
   - Multiplex multiple subscriptions

Requirements:
- Create Node.js WebSocket server
- Implement Redis adapter for clustering
- Add authentication middleware
- Create namespaces for different data types
- Implement room-based subscriptions
- Connect to Kafka for real-time events
- Add monitoring (connection count, message rate)
- Load test (100K concurrent connections)

Please:
1. Create WebSocket server (Node.js/TypeScript)
2. Implement Redis adapter
3. Add authentication
4. Create namespaces and rooms
5. Connect to Kafka consumers
6. Implement collaborative features (CRDT)
7. Add monitoring and metrics
8. Create client library for frontend
9. Deploy to Kubernetes (3+ pods)
10. Load test and benchmark

The current codebase is in /home/user/AURORA-NAV
```

---

## Session 15: Redis Cluster & Distributed Caching

### Prompt

```
I'm working on the AURORA-NAV platform.

Current state: Single Redis instance for caching and sessions.

Goal: Implement Redis Cluster for high availability and distributed caching.

Architecture:

```
┌─────────────────────────────────────┐
│         Redis Cluster               │
│  ┌─────────┬─────────┬─────────┐   │
│  │Master 1 │Master 2 │Master 3 │   │
│  │ (0-5460)│(5461-   │(10923-  │   │
│  │         │ 10922)  │ 16383)  │   │
│  └────┬────┴────┬────┴────┬────┘   │
│       │         │         │         │
│  ┌────▼────┐ ┌──▼─────┐ ┌▼────────┐│
│  │Replica 1│ │Replica2│ │Replica 3││
│  └─────────┘ └────────┘ └─────────┘│
└─────────────────────────────────────┘
```

Use Cases:

1. **API Response Caching**
   - Cache expensive simulation results (1 hour TTL)
   - Cache mission data (5 min TTL)
   - Cache user sessions (24 hour TTL)

2. **Rate Limiting**
   - Per-user request counters
   - Per-organization API quotas
   - Sliding window rate limiting

3. **Real-time Leaderboards**
   - Fastest mission completion times
   - Most accurate simulations
   - Organization rankings

4. **Distributed Locks**
   - Prevent duplicate simulation execution
   - Mission state transitions
   - Resource allocation

5. **Pub/Sub**
   - Real-time notifications
   - Cache invalidation
   - WebSocket message bus

Caching Strategy:

1. **L1: Application Cache** (in-memory)
```python
from functools import lru_cache

@lru_cache(maxsize=1000)
def get_vehicle_config(vehicle_id: str):
    # 1000 most recent vehicles cached in memory
    return db.query(Vehicle).filter_by(id=vehicle_id).first()
```

2. **L2: Redis Cluster** (distributed)
```python
import redis.asyncio as redis
from redis.cluster import RedisCluster

# Connect to cluster
redis_cluster = RedisCluster(
    host='redis-cluster',
    port=6379,
    decode_responses=True
)

async def get_simulation_results(simulation_id: str):
    # Try L2 cache
    cached = await redis_cluster.get(f"sim:{simulation_id}")
    if cached:
        return json.loads(cached)
    
    # L3: Database
    results = await db.query(Simulation).filter_by(id=simulation_id).first()
    
    # Cache for 1 hour
    await redis_cluster.setex(
        f"sim:{simulation_id}",
        3600,
        json.dumps(results.to_dict())
    )
    
    return results
```

3. **L3: Database** (source of truth)

Cache Patterns:

1. **Cache-Aside** (lazy loading)
```python
async def get_mission(mission_id: str):
    # Check cache
    cached = await redis_cluster.get(f"mission:{mission_id}")
    if cached:
        return Mission.from_json(cached)
    
    # Load from DB
    mission = await db.get(Mission, mission_id)
    
    # Store in cache
    await redis_cluster.setex(
        f"mission:{mission_id}",
        300,  # 5 minutes
        mission.to_json()
    )
    
    return mission
```

2. **Write-Through** (update cache on write)
```python
async def update_mission(mission_id: str, updates: dict):
    # Update database
    mission = await db.get(Mission, mission_id)
    mission.update(**updates)
    await db.commit()
    
    # Update cache immediately
    await redis_cluster.setex(
        f"mission:{mission_id}",
        300,
        mission.to_json()
    )
    
    # Invalidate related caches
    await redis_cluster.delete(f"project:{mission.project_id}:missions")
    
    return mission
```

3. **Write-Behind** (async cache update)
```python
from celery import shared_task

async def update_vehicle_position(vehicle_id: str, position: dict):
    # Update cache immediately (fast response)
    await redis_cluster.hset(
        f"vehicle:{vehicle_id}:position",
        mapping=position
    )
    
    # Queue database update (async)
    update_db_task.delay(vehicle_id, position)

@shared_task
def update_db_task(vehicle_id, position):
    db.query(Vehicle).filter_by(id=vehicle_id).update(position)
    db.commit()
```

Advanced Features:

1. **Distributed Locks** (prevent race conditions)
```python
import aioredlock

# Create lock manager
lock_manager = aioredlock.Aioredlock([
    {'host': 'redis-1', 'port': 6379},
    {'host': 'redis-2', 'port': 6379},
    {'host': 'redis-3', 'port': 6379}
])

async def run_simulation(mission_id: str, config: dict):
    lock_key = f"lock:simulation:{mission_id}"
    
    # Acquire distributed lock (10 second timeout)
    async with await lock_manager.lock(lock_key, lock_timeout=10):
        # Check if simulation already running
        existing = await db.query(Simulation).filter_by(
            mission_id=mission_id,
            status='running'
        ).first()
        
        if existing:
            raise Exception("Simulation already running")
        
        # Start simulation
        simulation = Simulation(mission_id=mission_id, config=config)
        db.add(simulation)
        await db.commit()
```

2. **Sliding Window Rate Limiting**
```python
async def check_rate_limit(user_id: str, limit: int = 100, window: int = 60):
    key = f"ratelimit:{user_id}"
    now = time.time()
    
    # Use sorted set for sliding window
    pipe = redis_cluster.pipeline()
    
    # Remove old entries
    pipe.zremrangebyscore(key, 0, now - window)
    
    # Add current request
    pipe.zadd(key, {str(now): now})
    
    # Count requests in window
    pipe.zcard(key)
    
    # Set expiration
    pipe.expire(key, window)
    
    results = await pipe.execute()
    request_count = results[2]
    
    if request_count > limit:
        raise RateLimitExceeded(f"Limit: {limit} req/{window}s")
```

3. **Real-time Leaderboard** (sorted sets)
```python
async def update_mission_leaderboard(mission_id: str, duration_seconds: int):
    # Add to sorted set (score = duration)
    await redis_cluster.zadd(
        "leaderboard:fastest_missions",
        {mission_id: duration_seconds}
    )
    
    # Keep only top 100
    await redis_cluster.zremrangebyrank("leaderboard:fastest_missions", 0, -101)

async def get_leaderboard(limit: int = 10):
    # Get top 10 fastest missions
    top_missions = await redis_cluster.zrange(
        "leaderboard:fastest_missions",
        0,
        limit - 1,
        withscores=True
    )
    
    return [(mission_id, score) for mission_id, score in top_missions]
```

4. **Cache Invalidation** (pub/sub)
```python
# Publisher (when data changes)
async def invalidate_cache(pattern: str):
    await redis_cluster.publish('cache:invalidate', pattern)

# Subscriber (in each application instance)
pubsub = redis_cluster.pubsub()
await pubsub.subscribe('cache:invalidate')

async for message in pubsub.listen():
    if message['type'] == 'message':
        pattern = message['data']
        # Clear matching keys from L1 cache
        clear_local_cache(pattern)
```

Monitoring:

```python
# Redis metrics
async def get_redis_stats():
    info = await redis_cluster.info()
    return {
        'total_commands': info['total_commands_processed'],
        'hit_rate': info['keyspace_hits'] / (info['keyspace_hits'] + info['keyspace_misses']),
        'connected_clients': info['connected_clients'],
        'used_memory': info['used_memory_human'],
        'evicted_keys': info['evicted_keys']
    }
```

Requirements:
- Deploy Redis Cluster (6 nodes: 3 masters + 3 replicas)
- Implement caching library with L1+L2 strategy
- Add distributed locking
- Implement rate limiting
- Create leaderboards
- Set up cache invalidation
- Add monitoring dashboards
- Benchmark performance (cache hit rate, latency)

Please:
1. Deploy Redis Cluster (docker-compose + K8s)
2. Create caching library (redis_cache.py)
3. Implement multi-layer caching (L1+L2)
4. Add distributed locks with Redlock
5. Implement sliding window rate limiting
6. Create leaderboard functionality
7. Set up pub/sub for cache invalidation
8. Add Prometheus monitoring
9. Update all services to use caching
10. Benchmark and document performance

The current codebase is in /home/user/AURORA-NAV
```

---

**(Continue with remaining 5 sessions in next message due to length...)**

Would you like me to continue with Sessions 16-20 (ClickHouse, Vault, Multi-Region, Edge Computing, and Observability)?
