# GeoAntilles deployment consumers

**Before reconciling an older installation, pause automatic synchronization and pruning on the existing Applications and any parent that manages them.** The original examples followed moving branches and enabled automated pruning. They also attached cascading deletion finalizers. Replacing the files in this repository cannot switch those controls off in a running controller. A parent reconciling renamed Applications could delete the old ones and their resources.

Use this page and the [integrated Helm chart guide](../helm/aurora-nav/README.md) for the current workflow. The older quick starts in `K8S_DEPLOYMENT.md`, `CI_CD.md` and `CLOUD_DEPLOYMENT.md` predate these resource names, credentials and image requirements.

## Shared prerequisites

- Use one owner for each release. Keep Helm-managed and Argo CD-managed installations separate. Choose a fresh namespace and separate PostgreSQL database, Redis broker and upload storage for each environment.
- Provision the namespace, PostgreSQL, Redis and an Opaque Secret in advance. The Secret needs `database-url`, `redis-url` and a stable high-entropy `jwt-secret`. Use `postgresql://` with URL-encoded credentials. If the schema owner has a different DSN, put it under another key and set `migrations.databaseKey`. Keep credentials outside chart values, command arguments and Git. Increment the non-secret `credentials.revision` marker when rotating credentials.
- API and worker pods must share writable uploads as UID/GID 1000. Multi-node deployments need a compatible ReadWriteMany claim. The development preset permits a single-node ReadWriteOnce claim. The Argo examples always use pre-provisioned claims.
- Build the API and frontend from the reviewed revision. The worker and Alembic Job reuse the API image. Supply the browser-visible API origin as the frontend Docker **build argument** `NEXT_PUBLIC_API_URL`, with no trailing slash or `/api`. Set the repository variable `AURORA_PUBLIC_API_URL` to this origin before running either [GHCR](../.github/workflows/cd-microservices.yml) or [Docker Hub](../.github/workflows/deploy.yml) image publishing. Unset variables use `http://localhost:8000` for local development. Rebuild for each remote origin before pinning the digest. Supply registry pull Secrets via `global.imagePullSecrets` if needed.
- Configure `global.domain` and the allowed browser origins. External routing is off by default. Arrange DNS and TLS separately. The API documentation lives at `/api/v1/docs`. Check `/live`, `/ready` and `/health` directly on the API Service. Confirm a Celery job writes a result readable by the API.

## Local Helm helper

The repository-root [k8s-deploy.sh](../k8s-deploy.sh) defaults to offline rendering with Helm. It never creates or deletes a cluster, namespace or application Secret. It does not install Istio, use a host Docker socket mount or manage external services. Review rendered output locally. Applying the output directly would bypass the migration hook ordering.

```sh
./k8s-deploy.sh
./k8s-deploy.sh --render --cluster-name aurora-nav --namespace geoantilles
./k8s-deploy.sh --render --no-kind --namespace geoantilles-review \
  -f helm/aurora-nav/values-staging.yaml -f site.yaml \
  --backend-image "$BACKEND_IMAGE" --frontend-image "$FRONTEND_IMAGE"
```

- **A fresh install requires explicit `--install`.** This runs the chart's pre-install migration unless separately disabled in reviewed values. Use a prepared namespace. The helper checks for common old and new Deployment names or labels and uses `helm install` only. This guard cannot detect every custom installation, a shared database or the contents of the referenced Secret. Verify these before proceeding. Review failed installs and upgrades independently. There is no automatic cleanup, replacement or rollback.
- **Local kind** uses an existing single-node cluster and the `kind-<cluster-name>` context. Check that this context actually points at that cluster. The default cluster name remains `aurora-nav`. The helper uses `values-dev.yaml`, then any local override files. A preview uses the tag `local-preview`. An install builds only the two repository images with a fresh tag, loads them into kind and uses pull policy `Never`. The client defaults to `http://localhost:8000`. Override `--api-origin` at build time if needed. Port forwarding is manual. With default release and names, forward `geoantilles-backend-integrated` on 8000 and `geoantilles-frontend` on 3000.
- **Existing clusters** use `--no-kind`. For installation add `--context` with an explicit kubeconfig context. Supply one or more local `--values` files and both image references in the form `registry/repository@sha256:<64 lowercase hex digits>`. Pins override site image settings. There is no local build in this mode. The helper checks the digest format only. Verify image provenance and registry access separately.
- **Options** retain `--namespace`, `--cluster-name`, `--no-kind`, `--help` and the `NAMESPACE`, `CLUSTER_NAME` and `USE_KIND` environment defaults. The new default namespace and release name are both `geoantilles`. Select a different release with `--release`. The default Secret is `geoantilles-credentials`. Configure `credentials.existingSecret` in site values or use `--secret-name` to override it. Avoid optional service images unless you have built and verified them independently.

## Argo CD examples

[project.yaml](project.yaml) defines a separate `geoantilles` project. Its source is the application repository. Destinations are limited to the three listed namespaces in the controller's local cluster. The allowlist covers the integrated workloads and optional native Ingress. The project does not grant management of cluster-scoped resources, Secrets or PVCs. Assign site-specific RBAC and change windows separately. Old project groups, wildcard permissions and unrelated service operators are omitted.

[application.yaml](application.yaml) contains three **templates**. Copy the relevant document and replace every `REPLACE_WITH_…` field. An unedited example deliberately lacks a resolvable reviewed revision and valid image digests.

| Application and Helm release | Prepared namespace | Helm preset |
| --- | --- | --- |
| `geoantilles-production` | `geoantilles-prod` | `values-production.yaml` |
| `geoantilles-staging` | `geoantilles-staging` | `values-staging.yaml` |
| `geoantilles-development` | `geoantilles-dev` | `values-dev.yaml` |

1. Pin `targetRevision` to the full reviewed Git commit. Set each image digest to its exact registry digest, keeping one `sha256:` prefix. Verify repositories and domains. The development example uses localhost for browser port forwarding. It pulls by digest, overriding the kind preset's pull policy.
2. Confirm that each application has its own `<application>-credentials` Secret and `<application>-uploads` claim, or explicitly substitute their names. Keep the Helm release name equal to the Application name for matching selectors. If renaming resources, update the project destinations and targeted HPA exceptions.
3. Review the rendered resources and diff. The examples use manual synchronization without automated prune or cascading finalizers. Production and staging ignore replica drift only for the two HPA targets. Review the metrics provider and requested capacity. Worker counts remain managed.
4. Verify how the installed controller handles Helm's `pre-install,pre-upgrade` Job before the first full sync. Expect schema migrations to run on subsequent full syncs. Avoid selective syncs that bypass hooks. If another process owns schema changes, set `migrations.enabled=false` and complete the migration before starting application workloads.

## Moving existing data

Keep the original releases, signing keys, claims and services intact while rehearsing the transition with restored copies. Inventory Helm-managed databases, Redis queues, object files and any separate Kafka or TimescaleDB workloads. Transfer the existing signing key securely if sessions must survive. Rotate any previously exposed credentials. Coordinate the final data copy and worker cutover with a single schema writer. Verify application reads, queue processing and uploads before switching traffic. An application rollback cannot reverse schema changes.

Retire old Applications only after reviewing their ownership, finalizers, prune settings and retention policy. A Helm keep annotation cannot protect against every GitOps deletion path. Use a tested backup and a separate data recovery plan.

## Local checks

From the repository root, run `bash -n k8s-deploy.sh` and `python3 -B argocd/test_examples.py` with PyYAML available. These static checks do not contact a cluster, resolve images, verify credentials or test Argo CD's runtime behavior.
