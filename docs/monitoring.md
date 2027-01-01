# Monitoring GeoAntilles

The API exposes Prometheus text at `GET /metrics`. A scrape reads the current process and SQLAlchemy pool counters without issuing database queries, running a simulation, checking the broker or making network calls. The optional Compose overlay adds a provisioned Grafana dashboard, Prometheus, Alertmanager and four internal metrics targets.

## Run locally

From the repository root, use Bash and Docker Compose v2. The main Compose file must come first so both files share the application network and the bind mounts resolve from the repository root. Use a unique local Grafana password.

```bash
read -r -s -p 'Local Grafana admin password ' GRAFANA_ADMIN_PASSWORD
echo
export GRAFANA_ADMIN_PASSWORD

aurora_monitoring_compose() {
  docker compose -f docker-compose.yml -f monitoring/docker-compose.monitoring.yml "$@"
}

aurora_monitoring_compose config --quiet
aurora_monitoring_compose up -d
aurora_monitoring_compose ps
```

Grafana provisions the **AURORA-NAV · Service overview** dashboard in the **GeoAntilles** folder. Sign in as `admin`. Grafana reads the bootstrap password on the first start with an empty data volume. Rotate an existing password from Grafana. Keep environment values and resolved Compose output private.

| Local service | Default link | Optional host port variable |
| --- | --- | --- |
| Grafana | [Service overview](http://127.0.0.1:3001/d/aurora-service) | `AURORA_GRAFANA_PORT` |
| Prometheus | [Targets](http://127.0.0.1:9090/targets) · [Alerts](http://127.0.0.1:9090/alerts) | `AURORA_PROMETHEUS_PORT` |
| Alertmanager | [Local alerts](http://127.0.0.1:9093/) | `AURORA_ALERTMANAGER_PORT` |

Verify all five Prometheus targets are up. The API target is `backend:8000` every 10 seconds. PostgreSQL, Redis, the Linux runtime and Flower are scraped every 15 seconds on the internal network. Use the application normally to populate route statistics. Rates need at least two samples. Traffic charts may be empty when only health probes are running.

```bash
curl --fail --silent --show-error http://127.0.0.1:8000/live
curl --fail --silent --show-error http://127.0.0.1:8000/metrics
aurora_monitoring_compose logs --tail 50 prometheus grafana alertmanager
```

Adjust `8000` for a custom `AURORA_API_PORT`. To stop just the overlay and keep both application services and metrics volumes intact, run the following in the same shell.

```bash
aurora_monitoring_compose stop prometheus grafana alertmanager node-exporter postgres-exporter redis-exporter flower
unset GRAFANA_ADMIN_PASSWORD
```

## Metric semantics

| Name | Interpretation |
| --- | --- |
| `http_requests_total` | Completed and interrupted HTTP requests by method, endpoint template and status. |
| `http_request_duration_seconds` | Histogram by method and endpoint. Measures through the last response body chunk or interruption. Includes streamed transfers and excludes work after the final send. |
| `http_responses_incomplete_total` | Responses that sent headers and ended before the final body chunk. The request retains its original HTTP status. |
| `http_requests_in_progress` | Requests being served by this process. |
| `active_simulations` | In-flight synchronous simulation POST requests, including legacy simulation routes. Use Flower for Celery activity. |
| `database_connections_total` | Gauge of open connections in this process, including idle and checked-out connections. |
| `database_connections_checked_out` and `database_pool_size` | Connections in use and the base pool capacity before overflow. Pool metrics require SQLAlchemy QueuePool counters. |
| `aurora_ready` and `aurora_ready_last_check_timestamp_seconds` | Result and Unix timestamp of the latest GET /ready. Before the first probe they report NaN and zero. A complete 200 response sets readiness to 1. Any other outcome sets it to 0. |

The middleware indexes routes once at startup. For example, requests for different project IDs share the same `{project_id}` template. Paths without a selected route use `unmatched`. The labels never include request bodies, query strings, credentials or raw path parameters. Unrecognized methods use `OTHER`. Before headers, an unhandled exception counts as 500 and a cancellation or closed send connection as `aborted`. Status codes outside 100–599 use `other`. Scrapes of `/metrics` and WebSocket traffic are excluded.

Each process owns an independent registry. Counters reset on restart. Use one serving process per scrape target, and scrape each replica separately if scaling out. Requests randomly balanced across multiple workers on a single metrics target would mix counters and readiness samples.

## Interpreting alerts

* **Scrape and readiness** — `BackendDown` fires after one minute without a successful scrape. `BackendNotReady` detects recent failing readiness responses for a minute. The Compose health check calls `GET /ready` every ten seconds. Elsewhere arrange a periodic probe per replica. A sample over two minutes old raises `ReadinessProbeStale` if that condition persists for two more minutes.
* **Traffic** — recording rules calculate a five-minute per-instance request rate, 5xx fraction and p95 latency. They exclude health checks and unmatched paths. The error and latency warnings require an estimated 50 or more requests per five minutes. A 5xx fraction above 5% for five minutes or a p95 above two seconds for ten minutes warrants inspection of individual routes. Synchronous simulations and large exports can affect these figures.
* **Dependencies** — `ExporterDown` means the exporter cannot be scraped. `DatabaseDown` and `RedisDown` indicate a reachable exporter reporting a failed dependency. PostgreSQL connection pool overflow tracks API checkouts above base capacity for five minutes. Redis memory alerts apply only if Redis has a positive configured memory limit.
* **Workers and resources** — `NoWorkerHeartbeats` means Flower responds but has reported no online workers for five minutes. Check Celery events and the broker. Prometheus keeps only worker presence and concurrency metrics from Flower. CPU and memory panels reflect the Linux runtime visible to node exporter, which may be a Docker VM.

To find server errors by registered route, run this query in Prometheus.

```promql
sum by (method, endpoint) (rate(http_requests_total{job="aurora-backend",status=~"5.."}[5m]))
```

## Boundaries

This overlay is for trusted local development. Its three published ports bind to loopback. The API's existing `/metrics` endpoint is unauthenticated and follows the main backend port binding. Restrict it to trusted scrapers at the network or ingress layer. Keep the Compose network private, especially Flower, which can process task events containing application data. The local Alertmanager receiver sends no external notifications. The overlay does not collect logs.

Prometheus uses 14 days or 2 GB of time series retention, whichever is reached first. Allow additional space for the write-ahead log and compaction. The PostgreSQL exporter defaults to the root Compose file's development credentials. For another environment provision a dedicated monitoring role and set `AURORA_PG_EXPORTER_USER` and `AURORA_PG_EXPORTER_PASSWORD`. Review the internal hostnames, TLS, access control and image versions before use beyond a development machine.

## Validate changes

Run the application tests with the backend development dependencies installed. The tests use local ASGI requests and in-memory SQLite and also check the repository's YAML and dashboard references.

```bash
(cd backend && python -m pytest -o addopts= -q tests/test_metrics.py)
```

For Prometheus rule evaluation and Alertmanager validation use the same shell function and password from setup. These one-off checks require the monitoring images and start no application dependencies.

```bash
aurora_monitoring_compose run --rm --no-deps --entrypoint promtool -w /etc/prometheus prometheus check config prometheus.yml
aurora_monitoring_compose run --rm --no-deps --entrypoint promtool -w /etc/prometheus prometheus test rules alerts.test.yml
aurora_monitoring_compose run --rm --no-deps --entrypoint amtool alertmanager check-config /etc/alertmanager/alertmanager.yml
```

The fixture tests cover error and latency thresholds, probe exclusion, low traffic, stale readiness and Redis without a memory limit. Restart Prometheus or Alertmanager after changing their mounted configuration.
