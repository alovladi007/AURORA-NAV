# AURORA-NAV repository review

The starting point was [main at 874e1be](https://github.com/alovladi007/AURORA-NAV/tree/874e1be69b69e78907b2e3d771273d046f87e02b). At the initial comparison it contained the prior default branch’s work and twelve additional commits. The implementation branch is [codex/geoantilles-ocean-intelligence](https://github.com/alovladi007/AURORA-NAV/tree/codex/geoantilles-ocean-intelligence). This review separates executable services, research results, templates and work that still needs a deployment environment.

## Scope and evidence

The base tree had 323 tracked paths. The review inventoried every directory, followed the main user and data flows through code and configuration, and exercised selected workflows in disposable services. It did not run every combination of sensor, frontend input, external platform and deployment provider. A template or a passing test by itself cannot establish field accuracy or availability.

| Area at the base revision | Files | What the review covered |
| --- | ---: | --- |
| Backend | 122 | FastAPI routes, access checks, SQLAlchemy, migrations, numerical engines, device adapters, machine learning, background tasks, tests and containers |
| Frontend | 91 | 44 page entry points, shared navigation and components, client contracts, authentication, simulation controls, build and test configuration |
| Helm, Kubernetes, Istio and Argo CD | 35 | Chart rendering, storage, migration ordering, configuration and credentials, routing and rollout assumptions |
| Scripts, cloud deployment and Terraform | 16 | Setup, backup and restore, release scripts, Cloud Run, AWS modules, provisioning assumptions |
| Monitoring and TimescaleDB | 8 | Scrape targets, metrics, rules, alert routing, dashboards, SQL and service dependencies |
| MLOps, API prototypes and integrations | 11 | Feast, Kubeflow, Triton, GraphQL, standalone sockets, Redis and the Polytechnic bridge |
| GitHub workflows | 4 | Validation, container publication, manual Docker Hub workflow and release triggers |
| Documentation and top-level files | 36 | 9 files in docs, 27 root files, historical reports, entry points, environment and deployment claims |

Reproduce the scope with `git ls-tree -r --name-only 874e1be`. Use `git diff --stat 874e1be...HEAD` to see changes. Use the generated OpenAPI schema for current HTTP contracts. A route count includes multiple actions on one path and omits WebSocket traffic.

## What to run

The working architecture is a Next.js application, a FastAPI service, a PostgreSQL database, Redis and Celery. A one-shot Alembic job runs before the API and queue processes. The local API and workers share export storage. The ocean archives ship with the Python application and are read on demand. Their builders run separately, so interactive requests need no upstream account or file download.

The optional TensorFlow exercises, local language-model servers, monitoring components and separate infrastructure examples have their own prerequisites. No managed cluster is necessary to explore the archives or use the CPU models. The [main guide](../README.md) is the starting point. Earlier completion percentages, proposed service counts, valuations and operational assurances in historical planning files are unverified.

## Findings that changed the implementation

| Finding | Resolution and remaining boundary |
| --- | --- |
| Local startup referenced an absent integrated Compose file, stale ports and fixed sleeps. | [Local startup](../start-integrated.sh) uses the actual services, waits for health and reports the selected ports. [Host setup](../setup.sh) creates only missing development settings. Compose ports bind to loopback. Container startup still needs a Docker host. |
| Database enum labels and migration ordering could disagree with the ORM. A responding process did not establish database readiness. | Alembic handles schema and label changes. Readiness checks the expected schema and dependencies. The backend was exercised with a real disposable PostgreSQL instance, Redis and Celery. Verify upgrades against a restored copy of any existing installation. |
| Simulation controls and queued execution could disagree. Zero-valued parameters or metrics could be lost. | [Numerical controls](simulation-controls.md) preserve seed zero and synchronize timing and sensor options. The private result and export flow was exercised across the actual queue. The physical assumptions still need hardware validation. |
| Background artifacts could be inaccessible to the API process. | [Results and exports](worker-artifacts.md) use storage keys, recheck scope and offer explicit downloads. A multi-host deployment still requires persistent shared storage or a compatible object store. |
| The earlier research experience relied on simulation controls with little traceable environmental evidence. | [Relief and hurricanes](atlas.md), [climate profiles](hydrography.md) and [buoy measurements](buoys.md) identify upstream products and retain their digests. [Notes](research-notebooks.md) freeze the selected evidence. Different resolutions and observational periods remain visible. |
| Language generation, retrieval and model training had no common evaluation boundary. | [Ocean AI](ocean-ai.md) separates cited evidence, next-token experiments, optional local selection and adapter training. [The corpus audit](atlas-exercises.md) checks partitions. [The adapter evaluator](adapter-evaluation.md) exposes leakage from exact titles. The small studies cannot establish broad language understanding. |
| The legacy training entry point referenced modules that did not exist. | [The replacement CLI](training-cli.md) supports an offline station refit, explicit neural training budgets and separate, labeled simulation exercises. Synthetic exercises cannot validate field predictions. |
| The metrics endpoint registered counters without a reliable request lifecycle. | [Instrumentation](monitoring.md) records registered route templates and bounded labels. A provisioned dashboard and alert rules accompany the Compose overlay. Operational alert delivery, multiple-process aggregation and recovery drills remain separate tasks. |
| Deployment scripts could rotate or print credentials, seed demo users, or continue after failures. Restore paths could partially apply SQL. | [Release checks](deployment-hardening.md) use existing secrets, successful migration gates and staged restore validation. Static checks do not establish the security of a live installation. Inspect existing demo users and credentials independently. |
| The chart contained broken optional templates and omitted services required by the client. | The [new chart](../helm/aurora-nav/README.md) passed strict offline lint and rendering checks. **Upgrades require a migration plan.** Selectors, storage and secret expectations changed. No existing cluster was updated. |

### Follow-up checks

- [Hardware access](HARDWARE_INTEGRATION.md) distinguishes simulated drivers from sensitive controls for real equipment. The HTTP interface restricts access to shared hardware. A deployment still needs physical isolation and instrument testing.

- The [Atmosphere view](reanalysis.md) adds an independent calendar to the shared location. It preserves gaps in the historical record and distinguishes unavailable years from storm fixes recorded between analysis times. The [one-month study](atmospheric-outlook.md) keeps 2001–2025 out of model fitting. Its observations are model-assisted historical estimates. They are unsuitable for real-time warnings.
- [Wave-height comparisons](wave-model.md) use common observed targets for the neural, ridge and persistence methods. Aggregate accuracy does not describe errors on larger waves. The browser exposes separate results for waves at least three meters high.
- [Atmospheric exercises](atmosphere-exercises.md) are deterministic calculations from regional monthly summaries. A training record contains enough information to calculate its answer. Preparing these records does not train an LLM, and a good score on them would not demonstrate forecasting ability.
- The simulation catalog now links to the regional tools and describes the available exercises. Type checking runs during the production build, and CI runs the frontend component tests. A local pass does not establish a successful hosted build.

## Remaining engineering risks

1. **Field validation.** The INS, DVL, acoustic, terrain and environmental calculations are research models. For example, the [DVL adapter](../backend/app/drivers/dvl.py) explicitly describes simplified PD0 handling. Obtain recorded instrument data and protocol fixtures, quantify calibration and timestamp error, and validate trajectories against independent reference tracks. The gridded layers cannot establish water depth or safe vessel clearance.
2. **Language-model scale and quality.** The bundled decoders are small experiments. The Qwen base used for the unit study remained frozen. Model scale, GPU training, out-of-domain refusal, copyright and licensing checks on additional data, and independent French and Haitian Creole review remain open. Measure baselines on unseen material before replacing the default retrieval path.
3. **Production operation.** Validate identity and role enrollment, ingress configuration, storage isolation, worker restarts, backups, a real restore and subsequent schema upgrade. Keep monitoring private. The GCP path exposes public web endpoints and requires a separate storage decision. Production migrations and credential changes have not been executed.
4. **External infrastructure.** The [AWS entry point](../terraform/aws/main.tf) refers to VPC, RDS and ElastiCache modules absent from this checkout. The EKS module alone cannot supply a complete environment. Verify any Istio routing against actual service names. The [TimescaleDB SQL](../timescaledb/) is a separate prototype. The local application does not write into those hypertables.
5. **Alternative interfaces.** The [GraphQL schema](../apis/graphql/schema.py) contains empty resolvers. The [standalone socket server](../apis/websocket/server.py) is separate from the primary FastAPI application. Keep these prototypes out of public ingress until connected to the identity and project permission model.
6. **MLOps.** The [Feast definitions](../mlops/feast/) refer to independently supplied materialized inputs. The [Kubeflow](../mlops/kubeflow/) and [Triton](../mlops/triton/) files do not demonstrate a completed training or serving run. Verify data materialization, schema, model signatures and runtime versions before provisioning them.
7. **Release provenance.** The repository historically advertised an MIT license without a root license file in the reviewed tree. The owner should confirm the intended code license and contributors’ grant. Dataset terms, model weights and source attribution must be tracked separately.

## How to interpret verification

Browser checks use real API calls. A successful check of the regional interface in an isolated React build verifies its interactions at the tested widths. A full Next.js release, browser-to-cloud networking, infrastructure health and independent scientific validation are separate milestones. No real-world mission, organization or user data is needed for the included checks. All locally created test projects were confined to disposable services.
