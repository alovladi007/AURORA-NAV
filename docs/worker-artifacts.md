# Simulation exports and private training artifacts

The run page polls until the simulation finishes. Choose a format on a completed run to queue a file. The page checks the job, then downloads the file using the signed-in session. The worker and API need the same database, Redis result backend and storage. The local Compose configuration shares `/app/uploads` between the two processes. A worker must consume the `simulations`, `exports` and `ml_training` queues to support all three workflows.

## Simulation API

Authenticate each request with the signed-in user’s bearer token. The run prefix below includes the full organization, project and mission hierarchy.

```text
/api/v1/organizations/{org_id}/projects/{project_id}/missions/{mission_id}/runs/{run_id}
```

| Request under the run prefix | Behavior |
| --- | --- |
| `GET /results` | Returns status, parameters, summary metrics, detailed results and supported `export_formats`. If storage is unavailable, the summary remains available with `results_error`. |
| `POST /cancel` | Request cancellation of a pending or running job as an engineer or admin. A run that already finished returns HTTP 409. |
| `POST /export` | Send `{"export_format":"csv"}`. The original `?export_format=csv` query also works. Conflicting formats produce HTTP 400. With no format, JSON is the default. |
| `GET /exports/{task_id}` | Use the ID returned by the POST. Status is `pending`, `completed` or `failed`. On completion, the response includes format and byte length. |
| `GET /exports/{task_id}/download` | Returns an attachment with private, no-store caching. A pending or failed export returns HTTP 409. |

Members with view permission can retrieve results and export a run. Each request rechecks the organization, project, mission and run. An export ID only works in its original organization and run. Celery retains task metadata for one hour by default. After expiration the result backend may return `pending` again. Request a fresh export if the earlier one expired.

| Format | Contents |
| --- | --- |
| `json` | Complete results document. Undefined floating-point values are represented as `null`. |
| `csv` | A rectangular time-series table. True position is `north`, `east`, `down` in metres. Other trajectories have source prefixes and their own timestamps. Rows align by sample index. Empty cells denote unavailable samples. Summary-only runs have `metric` and `value` columns. |
| `matlab` | A MAT file with numeric arrays, scalar metrics and a `results_json` copy of the document. |
| `hdf5` | Equivalent datasets in an HDF5 file. Install `h5py` in both the API and worker environments for this option. |

Both single simulations and queued Monte Carlo batches publish through the configured storage service. The worker stores a portable key under `results/simulations/{run_id}/`. Local files from earlier workers must remain under the configured upload root. Older `results/mc_run_{run_id}_YYYYMMDD_HHMMSS.json` records are also supported. S3 receipts must refer to the configured bucket. The API rejects attempts to set `results_location` using a run PATCH. Export artifacts use unique keys under `exports/simulation/{run_id}/`.

## Monte Carlo and cancellation

For a short reproducible batch, post the following body to the mission’s `/runs` collection. The outer type selects a batch. The inner type selects the simulation engine.

```json
{
  "simulation_type": "monte_carlo",
  "parameters": {
    "simulation_type": "dvl_aiding",
    "n_runs": 3,
    "seed": 0,
    "duration_s": 10,
    "dt": 0.5,
    "randomize_biases": false,
    "randomize_noise": true
  }
}
```

The queued worker uses the same validated engine controls as the simulation API, including a zero seed. It runs sequentially and retains aggregate statistics. The export includes the actual trial count, horizontal error percentiles, mean and standard deviation, and nested summary metrics.

The run page displays **Cancel run** when `GET /results` reports `can_cancel`. The server rechecks the role and run hierarchy on cancellation. It commits the cancellation before asking Celery to revoke queued work. A broker failure cannot undo the database decision. Each Monte Carlo trial checks for cancellation before starting the next one. A single simulation may finish its current numerical computation, but the worker discards late results. If cancellation wins during a storage upload, the worker removes the unpublished object. If completion wins first, cancellation returns HTTP 409 and the results remain available.

The database tracks the final status and completion timestamp. Workers ignore late deliveries of terminal jobs. Progress patches cannot overwrite a terminal state. Only task IDs issued for the matching organization and run are polled or revoked through the broker. Earlier records still expose the persisted database status.

## Synthetic training exercises

These legacy exercises use generated channel, IMU or normal sensor readings. Their validation losses measure performance on held-out synthetic samples. For observations and time-forward buoy experiments, see [NDBC buoy archive](buoys.md).

TensorFlow is required for these three training endpoints. It is included in the backend `ml` extra. The Compose build option `AURORA_INSTALL_ML=true` enables the optional ML environment. An unavailable training runtime returns HTTP 503. Public prediction routes retain their analytic fallback.

1. Send `POST /api/v1/ml/channel/train`, `/api/v1/ml/ins/train` or `/api/v1/ml/anomaly/train`. A small example body is `{"num_samples":100,"epochs":10,"batch_size":8,"async_training":true}`. Omit `organization_id` for a personal job. Organization jobs require engineer or admin permission.
2. For a queued job, poll `GET /api/v1/ml/training/{task_id}/status`. A Celery `SUCCESS` includes the model family, data source, final metrics and actual epoch count. For synchronous training, use the returned `training_id` directly.
3. Send `GET /api/v1/ml/training/{task_id}/download` with the same user's credentials. The ZIP contains the Keras checkpoint, any configuration sidecar and `manifest.json`. The manifest records the training configuration, validation split and metrics. Organization jobs recheck the caller's current role.

Training produces a private artifact. It never replaces the shared prediction model. A failed task returns a generic error through the status API. Inspect the worker logs for diagnostics. Expiration of task metadata does not clean up stored files. Plan retention separately for local directories or object storage. The current export and download paths buffer the file in memory.

## Verification

Run from `backend/` with development dependencies installed.

```sh
OPENBLAS_NUM_THREADS=1 python -m pytest -o addopts='' -q tests/test_workflow_artifacts.py tests/test_api_integration.py
```

The workflow tests use a disposable SQLite database, authenticated FastAPI requests, Celery's eager execution with a memory result backend and temporary local storage. S3 tests use an in-memory object client. Training adapter tests exercise the real synthetic generators and model wrappers with a test graph. On installations with TensorFlow, three additional tests train one epoch and reopen a native checkpoint for each family.
