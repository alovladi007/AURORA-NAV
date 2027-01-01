# Deployment and restore safeguards

These instructions cover `scripts/deploy-production.sh` with the plain Kubernetes manifests, `deploy/gcp/deploy.sh` with Cloud Run, and `scripts/restore-database.sh` with a PostgreSQL dump. Helm, Argo CD, CI, Terraform and local Compose have separate release paths. Applying the raw manifests skips the checks and leaves image and host placeholders intact.

## Before a release

1. Back up the database, record the current image digests and schema revision, and rehearse recovery in isolation. Serialize releases. Check that existing revisions can run during the migration.
2. Use a clean checkout without private files under `backend/` or `frontend/`. Inspect build contexts and logs. Keep shell tracing and provider debug logging off. Place `TMPDIR` on private storage outside the source tree. Temporary credentials use restricted permissions and an exit trap. A forced termination can leave files behind.
3. Audit existing accounts and sessions. Prior releases could create public demo logins. Disable any such accounts, review their activity and revoke exposed credentials before releasing. Isolate old revisions that can still seed data when they start. Use your own reviewed onboarding process for the first administrator.
4. Test in a disposable environment. Check database and Redis connectivity, API readiness, authentication, browser CORS, worker processing and recovery before exposing real data.

Both deployment scripts wait for an Alembic migration job and refuse to promote a database containing any active account at the three known development email addresses. This guard cannot detect renamed accounts. Neither script seeds data, changes existing passwords, revokes old sessions or rolls back previous revisions. Failures can leave migrated schemas, older public services, partially updated workloads and billable resources in place. Inspect the failed operation before retrying.

## Kubernetes

Set `DOMAIN` to the frontend DNS name and `DOCKER_USERNAME` to your registry namespace. `API_DOMAIN` defaults to `api.` followed by `DOMAIN`. `DOCKER_REGISTRY` defaults to Docker Hub. Supply a unique `VERSION` or accept a generated tag. Enforce tag immutability in your registry. The script uses the selected Kubernetes context and the fixed namespace `aurora-nav`. Check both before typing `yes`.

The driver needs Bash, Docker with push privileges, kubectl, OpenSSL and standard Unix utilities. Configure registry pulls, the `standard` storage class, resource metrics, an NGINX ingress controller, cert-manager with the `letsencrypt-prod` issuer and both DNS records. Permissions must cover Secret reads and creation, workload rollout, Jobs, and execution in the database pod.

On a clean installation the script creates `aurora-secrets` once from private files. Escrow it securely. Upgrades require nonempty `secret-key`, `postgres-password` and `database-url` entries. If the database volume or credentials disappear while workloads remain, stop and recover the original resources. The migration Job accepts only the bundled PostgreSQL endpoint and matching credentials. Failed Jobs can remain for up to an hour after completion for inspection.

The frontend receives its API origin at build time. The backend obtains the frontend origin from the rendered ConfigMap. Check the ingress addresses, valid TLS certificates, the API's `/ready` and the frontend root after rollout. The stock Redis manifest uses an unauthenticated in-cluster connection. Isolate it, restrict network access and plan authenticated, encrypted transport before sharing a cluster. These manifests do not provide redundant database storage or a shared upload volume.

## Cloud Run

This path **enables APIs, changes IAM, creates billable resources and exposes the API and frontend publicly**. Confirm the Google Cloud project by entering its ID. For noninteractive execution supply an independently configured `AURORA_CONFIRM_PROJECT` matching `PROJECT_ID` or the active gcloud project ID. The default region is `us-central1`. Use a dedicated project and review the compute service account's permissions. The script grants it Cloud SQL client access and access to the four application secrets. Existing custom service accounts need their own permissions.

Use a recent gcloud CLI, Python 3, Bash, OpenSSL, curl and standard Unix utilities. On initial setup, enter a managed `rediss://` URL at the hidden prompt or inject `REDIS_URL` through a protected runner. The bootstrap adds `ssl_cert_reqs=required` when absent. Verify the provider's trust chain and client compatibility in staging. Avoid entering credentials in shell history.

Upgrades preserve Secret Manager versions and the database user. The script checks the existing instance, database, user and enabled latest versions of `aurora-db-password`, `aurora-secret-key`, `aurora-database-url` and `aurora-redis-url`. It reads the managed Redis URL to check TLS settings. Supplying a different `REDIS_URL` on rerun has no effect. A partial bootstrap, credential mismatch or unavailable secret requires manual recovery. Coordinate any rotation separately since running revisions can retain earlier values.

A single-task Cloud Run Job checks the database connection settings, enables PostGIS, migrates and checks for demo accounts. Service startup runs the application only. The final HTTP checks cover API `/ready` and a successful frontend response. The internal worker and scheduler use an empty directory for the port probe. Test actual queue processing separately. Plan shared storage for durable files and consider a dedicated least-privilege runtime identity. Older instructions about seeded logins and automatic simulation smoke tests no longer apply to this script.

## Restore a trusted full database dump

Use only a trusted full plain-text `pg_dump --clean --if-exists` of the `aurora_nav` database, optionally gzip-compressed, such as the format from `scripts/backup-database.sh`. SQL dumps can execute commands. Keep an authenticated copy of the original SHA-256 digest separately and set `AURORA_BACKUP_SHA256` to the 64 lowercase hexadecimal characters before restoring. The optional check uses `sha256sum` on the exact file supplied, including its compression. The backup writer does not produce signed digests. Verify remote storage and retention independently.

The command form is `scripts/restore-database.sh BACKUP.sql.gz docker` or `scripts/restore-database.sh BACKUP.sql kubernetes`. Both targets accept either extension. You can also select the target through `AURORA_RESTORE_TARGET` or an interactive prompt. This script does not restore the Cloud SQL database.

1. Stop application writes and take a fresh backup of the target. Reserve private temporary space for the input copy and the full decompressed SQL. Check PostgreSQL and PostGIS version compatibility.
2. The script snapshots the file, checks any supplied digest, decompresses the whole gzip stream and checks for a dump header, completion marker, users and Alembic tables. CRC and marker checks catch common accidental damage. They cannot establish origin or logical completeness.
3. Verify the displayed target before typing `restore aurora_nav`. Docker targets the running `aurora-postgres` container. Kubernetes uses the selected context, `NAMESPACE` (default `aurora-nav`) and the `postgres` container in `aurora-postgres-0`.
4. The restore streams SQL into psql with one transaction and stops on the first SQL error. Dumps containing explicit transaction controls, database switches, custom commands or statements incompatible with a transaction are outside this procedure. Inspect failures and check schema revision, row counts, access controls, demo accounts and application reads before resuming traffic. Objects absent from a clean dump can persist in the target.

## Offline checks

Run `bash -n` on each script separately. From `backend/`, run `python -m pytest tests/test_deployment_hardening.py` for static checks and isolated URL validation. These checks do not contact cloud services, start containers or restore data. Deployment, IAM, storage, certificate issuance, migrations and recovery still need environment-specific validation.
