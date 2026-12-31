# Deploying AURORA-NAV to Cloud Run

Read [deployment and recovery safeguards](../../docs/deployment-hardening.md) before running the release script. It enables Google Cloud APIs, changes permissions, creates billable resources, and makes the frontend and backend public. Verify the identity, project, billing account, region and intended audience. Existing revisions may still contain old demo logins. Resolve those exposures and rehearse migrations and recovery in isolation first.

The script uses an authenticated gcloud session and the active project unless `PROJECT_ID` is set. The region defaults to `us-central1`. Set a private temporary directory and run from a clean checkout. The initial setup prompts for a managed Redis URL using TLS and for project confirmation. Keep credentials out of shell history.

```bash
gcloud config get-value project
gcloud auth list
./deploy/gcp/deploy.sh
```

An upgrade preserves existing database credentials and Secret Manager versions. A failed inventory or partial installation requires inspection before retrying. The script does not implement rollback, secret rotation or automatic recovery.

| Resource | Function |
| --- | --- |
| Artifact Registry `aurora-nav` | Versioned backend and frontend builds |
| Cloud SQL `aurora-nav-pg` | PostgreSQL 15 with database `aurora` and PostGIS |
| Secret Manager | Application key, database password, database URL and Redis URL |
| Cloud Run Job `aurora-db-init` | Check the database, enable PostGIS, migrate once and check for known active demo accounts |
| Cloud Run `aurora-backend` | Public API with the frontend origin in its CORS settings |
| Cloud Run `aurora-frontend` | Public Next.js service with the API URL embedded at build time |
| Cloud Run `aurora-worker` and `aurora-beat` | Internal Celery services, each configured for one always-on instance |

The script waits for migration success. It neither creates demo credentials nor provisions the first administrator. Complete account onboarding through a separately reviewed process. The readiness check verifies the API reports ready and the frontend returns HTTP 200. Also verify login, authorization, CORS, queue execution, export downloads and database recovery in staging.

The worker and scheduler each use a probe server rooted at an empty directory. A successful port check cannot establish that Celery is processing messages. Cloud Run instances have separate local storage. File-based worker exports require a shared persistent storage configuration before use across services. Review the always-on workers, database, logs, network and image storage charges before deployment. Removing a web service alone leaves other resources running.
