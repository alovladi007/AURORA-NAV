# AURORA-NAV GeoAntilles on Kubernetes

This chart runs the repository's FastAPI application, Next.js client and Celery worker. A single Helm hook runs Alembic before the application starts or upgrades. The default Services are internal to the cluster. The chart renders offline with Helm 3 and targets Kubernetes 1.23 or newer.

**Moving from the original chart requires a migration plan.** Resource names, selectors, storage and the credentials contract changed. Read [Upgrading an existing installation](#upgrading-an-existing-installation) before enabling an automated sync or pruning resources.

## Check the chart offline

Run these commands from the repository root. The test suite uses Python 3, PyYAML and the Helm executable. It never installs a release.

```sh
helm lint --strict helm/aurora-nav
helm template atlas helm/aurora-nav --namespace ocean
helm template atlas helm/aurora-nav --namespace ocean \
  -f helm/aurora-nav/values-production.yaml --set ingress.enabled=true
python3 -B helm/test_chart.py
```

The tests check all presets, hook wiring, selectors, image pinning, credentials, upload storage, routing, optional resource rendering, overlapping release names and invalid values. These checks cannot establish image availability, permissions, storage behavior, controller admission or application health in a cluster.

## What to prepare

The examples below use release `atlas` in namespace `ocean`. The chart has no dependency downloads. Supply PostgreSQL and Redis independently. Use a separate application database, broker and upload claim for each environment so Celery workers cannot consume another environment's jobs.

1. **Images.** Build the repository's `backend/Dockerfile` and `frontend/Dockerfile` from the same revision. Use the respective directories as Docker build contexts. Set the frontend **build argument** `NEXT_PUBLIC_API_URL` to the browser-visible API origin, for example `https://ocean.example.org`. Omit the trailing slash and `/api`. The browser appends API and WebSocket paths. A runtime environment override cannot change the compiled client. The Dockerfile's default targets localhost.
2. **Registry.** Override `backend.image` and `frontend.image` with images you have published or preloaded. The default `local` tag is a build convention. No published tag is assumed. Each image accepts a `repository` and `tag`, or a `repository` and `digest` such as `sha256:…`. A digest takes precedence over the tag. The worker and migration Job share the API image. Configure private registry credentials with `global.imagePullSecrets`, for example `[{name: registry-access}]`. Create those Secrets in advance.
3. **Application credentials.** Before installation, provision an Opaque Secret named `atlas-credentials` or set `credentials.existingSecret` to its name in the release namespace. Use your secret manager. Keep secret values out of Helm values files, flags and release history.
4. **Storage.** Supply a storage class supporting `ReadWriteMany` for a multi-node deployment, or set `storage.existingClaim` to a pre-provisioned claim. Both the API and worker must be able to write the same files as UID and GID 1000. With no existing claim the chart requests `atlas-uploads` using `global.storageClass` or the cluster default. The PVC has Helm's keep policy. Back it up independently.
5. **Cluster services.** The staging and production presets need a resource metrics provider for the HPAs. For external traffic, configure DNS, a routing controller, certificates and the correct CORS origins. Validate network policy, resource quotas, database connection capacity and backups for the target environment.

### Application Secret keys

| Key | Consumers | Required value |
|---|---|---|
| `database-url` | API, worker and by default the migration Job | PostgreSQL DSN using `postgresql://`. URL-encode credentials. The app selects its own sync and async drivers. |
| `redis-url` | API and worker | Redis URL with credentials and the intended database index. Redis supports the Celery broker, result backend and rate limiting. |
| `jwt-secret` | API, worker and migration settings | A stable, high-entropy signing key unique to this environment. Keep the same value across upgrades to preserve sessions. |
| An optional key chosen by `migrations.databaseKey` | Migration Job only | PostgreSQL DSN for a schema owner if the normal role lacks DDL privileges. Grant the application role access to the resulting tables and sequences. |

The chart only references Secret keys. It never reads credentials during rendering, generates a signing key or stores a Secret in the release manifest. Missing keys prevent affected containers from starting. Choose `credentials.revision` as a non-sensitive rollout marker and increment it after rotating external credentials. Rotating the signing key invalidates existing tokens.

## Choose values and inspect the rollout

| Values | Intended use |
|---|---|
| `values.yaml` | One API, one worker, one frontend, no external routing. |
| `values-dev.yaml` | Single-node development, images preloaded with pull policy `Never`, a 1 GiB `ReadWriteOnce` claim and localhost frontend origins. PostgreSQL, Redis and the external Secret are still required. |
| `values-staging.yaml` | API and web HPAs with lower capacity than the production example. |
| `values-production.yaml` | Example autoscaling and disruption budgets, two worker pods and a 100 GiB shared claim. Adjust limits to measured workloads. |

A representative **non-secret** override file for a site with an existing claim and TLS certificate might contain the following settings. Replace all example identifiers.

```yaml
global:
  domain: ocean.example.org
  imagePullSecrets:
    - name: registry-access
backend:
  image:
    repository: registry.example.org/aurora/backend
    tag: "build-42"
frontend:
  image:
    repository: registry.example.org/aurora/frontend
    tag: "build-42"
credentials:
  existingSecret: ocean-application
storage:
  existingClaim: ocean-results
ingress:
  enabled: true
  className: nginx
  tls:
    secretName: ocean-tls
```

Use the same files and release name for rendering and installation. Run the second command only after provisioning prerequisites and reviewing the manifests.

```sh
helm template atlas helm/aurora-nav --namespace ocean \
  -f helm/aurora-nav/values-production.yaml -f site.yaml
helm upgrade --install atlas helm/aurora-nav --namespace ocean \
  -f helm/aurora-nav/values-production.yaml -f site.yaml --wait --timeout 12m
```

The native Ingress directs `/api` to `atlas-backend-integrated:8000` and `/` to `atlas-frontend:3000`. Configure the controller for WebSocket upgrades, allowed upload sizes and timeouts. `backend.corsOrigins` defaults to `https://<global.domain>`. Set a comma-separated list of explicit frontend origins when using another scheme, host or port. To use port forwarding with the development values, build the client for `http://localhost:8000`, forward the API Service to 8000 and the frontend Service to 3000.

### Migrations, health and workers

- The `atlas-migration` Job runs `alembic upgrade head` as a `pre-install,pre-upgrade` hook. Helm waits for success before updating the Deployments. The Job needs its external Secret and registry access ahead of the release. Its default deadline is 240 seconds. Adjust `migrations.activeDeadlineSeconds` and the Helm timeout together for larger databases.
- Coordinate a single schema writer per database. Ensure migrations are compatible with the previous release while old pods are still serving, or schedule maintenance. A Helm rollback does not undo database changes. Successful Jobs are removed. Failed Jobs remain for inspection until the next attempt.
- Rendering YAML and applying it directly bypasses Helm's ordering. For GitOps, verify the controller's hook behavior and synchronization order. If another system performs migrations, set `migrations.enabled=false` and enforce completion there before starting pods.
- API startup and liveness use `/live`. `/ready` checks PostgreSQL schema availability and Redis. `/health` includes worker diagnostics. These routes and `/metrics` remain available directly on the API Service. The public chart routes expose only `/api` to FastAPI. `monitoring.enabled` adds Prometheus scrape annotations to API pods.
- Celery uses the application's configured queues and a targeted readiness ping. A broker outage does not trigger liveness restarts of busy workers. Worker shutdown allows 620 seconds for the application's 600-second task limit. Set `worker.enabled=false` only if supplying your own consumer or intentionally omitting background processing. Disabling the backend also disables its worker, hook and PVC.
- With autoscaling enabled the chart omits Deployment replica counts so upgrades do not reset the HPA. Tune `autoscaling.minReplicas` and `maxReplicas` for that component. With autoscaling disabled `replicaCount` applies.
- The API, worker, frontend and migration containers use numeric non-root identities with privileges restricted. All chart pods disable automatic service account token mounting. Cluster network policy, TLS enforcement, encryption at rest, registry verification and disaster recovery belong to the cluster operator.

## Upgrading an existing installation

The earlier chart used fixed names, bundled database dependency declarations and Helm-managed Secrets. **Do not blindly upgrade, reuse old values or let GitOps prune the old release.** A resource missing from the new manifests can be deleted during reconciliation. This includes prior credentials and data services.

1. Inventory existing releases and keep tested backups of the application database, Redis state, upload files and signing key. Plan an explicit transition for any PostgreSQL, Redis, Kafka or optional resources previously managed by Helm.
2. Prepare the external services and a new independently managed Secret. Transfer the prior `jwt-secret` securely if preserving sessions. Rotate any credentials previously stored in plaintext. Migrate the data and use an existing claim or restore into a new one.
3. Start with fresh values and a separate release name. Use isolated restored data for rehearsal. Check that the migration and service probes complete and a worker can publish a result readable by the API. Coordinate the final switchover to prevent duplicate workers and simultaneous schema updates.
4. Switch traffic only after verification. Retain old resources and rollback backups until acceptance. Review retained PVCs before reinstallation. Set `storage.existingClaim` to reuse a retained upload claim. A Helm keep annotation alone does not provide a backup or guarantee retention by other GitOps controllers.

## Optional integrations and limits

These templates are disabled by default. Their manifests are checked offline. Runtime compatibility, image versions and CRD support must be established in the intended environment.

- **Istio** requires a compatible control plane, gateway, workload mesh enrollment and a TLS credential in the gateway namespace. The chart scopes peer authentication to this release's web workloads. Use either its Istio gateway or the native Ingress. The migration Job requests no sidecar, so arrange direct access to PostgreSQL.
- **Microservices** are optional operator-supplied images. This repository builds only the integrated API and frontend. Each enabled service needs its own environment Secret (`<release>-<service.name>-env` or `existingSecret`) using environment variable names as keys. Images must support UID 1000 and `/health` and `/ready` on the configured port. The integrated application does not delegate to them automatically.
- **TimescaleDB** is an independent, single-instance sensor data example. Provision a separate password Secret (`atlas-timescaledb`, key `password`). The bootstrap SQL in `files/sensors.sql` runs only on initial database creation. It supplies neither the main application database nor upgrades, replication or backup automation.
- **Feast** requires a prepared repository claim (`atlas-feature-repo`) mounted at `/feature-repo` and a dedicated Secret (`atlas-feast-config`, key `feature_store.yaml`) with a valid registry and online store configuration.
- **Triton** requires a GPU-capable node, NVIDIA device plugin and a populated model repository claim (`atlas-models`). The model repository is mounted read-only. The files under `helm/examples` in the source tree illustrate feature and model schemas. No models are trained or loaded by the chart itself.
- The chart does not provision Kong, Kafka, Kubeflow, monitoring servers, service mesh controllers or backup operators. The repository's separate Argo CD examples require site-specific review, especially automated pruning, domain overrides, hook handling and external prerequisites.
