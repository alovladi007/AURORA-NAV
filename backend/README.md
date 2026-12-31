# AURORA-NAV backend

This directory contains the FastAPI application, Alembic migrations, Celery workers, simulation libraries and GeoAntilles archives. Python 3.11 or 3.12 is recommended. For a local installation of the complete development stack, run `docker compose up -d --build` from the repository root. Check `docker compose logs migrate` before debugging a missing schema. The default credentials are for local development only.

For a Python environment, install `python -m pip install -e ".[dev]"`, copy `.env.example` to `.env`, and set the connection strings and a private signing key. Start PostgreSQL and Redis first. Run `alembic upgrade head` once before starting `uvicorn app.main:app --port 8000`. The data APIs under `/api/v1` run with the packaged archives. The organization and mission APIs require the database, and asynchronous jobs require a Celery worker with the same storage root.

The built-in text and wave research models use NumPy. Activate the optional TensorFlow and PyTorch runtimes with `python -m pip install -e ".[dev,ml]"` or `AURORA_INSTALL_ML=true docker compose up -d --build` from the repository root. Large-model adaptation uses a separate environment described in [the Ocean AI guide](../docs/ocean-ai.md). These installations can require multiple gigabytes.

For PostgreSQL installations, back up the database before migration. Revision `enum_labels_20261230` renames legacy audit and communications enum labels in place to match the names SQLAlchemy stores. External SQL readers need to use the updated labels. The REST representations remain lowercase. Databases created outside Alembic require a schema comparison before migration. No automatic stamping or table replacement is performed.

- `GET /live` checks the HTTP process.
- `GET /ready` returns HTTP 503 until PostgreSQL has the required tables and audit enum and Redis responds.
- `GET /health` reports dependency and worker health. A missing worker degrades this diagnostic without preventing synchronous requests.
- `GET /api/v1/docs` opens the API reference.

Run `OPENBLAS_NUM_THREADS=1 python -m pytest -q -o addopts=` for the local suite. To exercise migrated PostgreSQL and Redis, set `DATABASE_URL`, `REDIS_URL` and `AURORA_TEST_SERVICES=1` against an isolated test environment after migration. These tests check the live schema and roll back their sample audit write.
