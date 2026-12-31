# AURORA-NAV · GeoAntilles

An [ATLAS Robotics & Sensors](https://alovladi007.github.io/ATLAS-Advanced-Technology-Labs-for-Applied-Sciences/platform/) product, part of ATLAS Corporation.

AURORA-NAV is a self-hosted research platform for underwater navigation simulation and Caribbean ocean science. Explore a position near Haiti, inspect a water column, compare buoy records with historical hurricane tracks, then save the evidence in a project notebook. Numerical experiments run locally. Cite the original data when using results.

**Research use only.** The archive contains historical measurements, gridded models and climate averages. The application provides no real-time warnings, certified charts, vessel control or verified operating limits. See the [repository review](docs/platform-review.md) for implementation status, validation coverage and unresolved risks.

![GeoAntilles relief map with a selected point in western Haiti, buoy locations and source measurements](docs/media/geoantilles.png)

*Desktop browser check of the regional React interface with the local research API.*

## Run locally

Use Docker Desktop or a Docker engine with Compose v2. Run this from the root of the checkout that contains this guide.

```bash
./start-integrated.sh
```

The script validates the Compose file, builds the services, applies migrations and waits for readiness. The first build downloads software dependencies. The bundled science archives do not require a separate data download.

| Open after startup | Purpose |
| --- | --- |
| [GeoAntilles](http://localhost:3005/geoantilles) | Ocean atlas and research tools |
| [Simulation center](http://localhost:3005/simulations) | Navigation, communications and machine-learning exercises |
| [Organizations](http://localhost:3005/orgs) | Signed-in projects, notebooks, missions and runs |
| [API docs](http://localhost:8000/api/v1/docs) | Generated endpoint definitions |
| [Readiness](http://localhost:8000/ready) | Database and service checks |

The default ports are 3005 for the web app, 8000 for the API, 5434 for PostgreSQL and 6381 for Redis. To change them, copy [.env.example](.env.example) to a local `.env` and edit the relevant values before building. The client API origin is embedded during the frontend build. Compose binds published ports to loopback. Keep secrets private. Never reuse development credentials on a shared deployment.

The archive is public within the running application. To use a notebook, sign in with an account belonging to an organization with a project, then open **Notebook** in GeoAntilles. A note can retain the coordinates, station month, active storm and SHA-256 digests of the evidence. The shareable atlas link contains view parameters only. See [notebook details and the signed-in browser check](docs/research-notebooks.md).

```bash
docker compose ps
docker compose logs --tail 100 backend celery-worker
docker compose down
```

Stopping the stack keeps the data volumes. **`make clean` deletes local data volumes.** For Python 3.11 or later and Node 20 or later on the host, use [setup.sh](setup.sh). It installs dependencies, starts the local database and broker in containers and prints commands for separate terminals.

## Take the atmospheric explorer offline

From a Python environment with the backend installed, create an interactive file that opens without a running database, API or internet connection.

```bash
cd backend
python -m app.reanalysis.desk --output GeoAntilles-Explorer.html
```

Open the saved file in a browser. Choose a map node, inspect a monthly anomaly, compare the regional models at a reference site and export the data to CSV. The [offline guide](docs/offline-explorer.md) explains what is embedded, how the date controls work and how to verify a release.

## Explore western Haiti

1. Open the [atlas at 18.5° N, 74.5° W](http://localhost:3005/geoantilles?view=atlas&lat=18.5&lon=-74.5). Inspect the elevation range, zoom and switch to a cross-section. The 2-arc-minute bin has mean elevation −17 m.
2. Open **Hydrography**. The 1° climate field has paired levels as deep as 1,900 m here. This much larger area can include deep water far from the selected bin. The profile cannot establish local depth. Change the uniform sound speed in the [travel-time lab](docs/acoustic-travel.md) to see how a constant-speed assumption affects inferred depth.
3. Open [Matthew’s 2016 track](http://localhost:3005/geoantilles?view=storms&lat=18.5&lon=-74.5&storm=AL142016). Inspect the nearest recorded fix, move the replay by time and open a nearby buoy month. Missing measurements remain gaps.
4. Inspect [July 2024 pressure south of Hispaniola](http://localhost:3005/geoantilles?view=air&lat=17.5&lon=-72.5&air_year=2024&air_month=7&air_field=slp&air_site=1). Compare the selected grid node with the six-hourly reference series. You can include this month when saving evidence to a notebook.
5. In the [field guide](http://localhost:3005/geoantilles?view=library&lat=18.5&lon=-74.5&station=42058&year=2016&month=10&storm=AL142016), select English, French or Haitian Creole. Check the location and times on every answer. Station 42058 was about 400 km from the selected position in October 2016.

## Data and provenance

These quantities use different units. Adding them would give a misleading count of independent observations or language-model training tokens.

| Collection | Bundled coverage | Methods and upstream data |
| --- | --- | --- |
| Regional relief | 77,760,000 source cells reduced to 1,215,000 bins over 0–30° N, 90–45° W | [Atlas](docs/atlas.md) · [NOAA ETOPO 2022](https://doi.org/10.25921/fd45-gt74) |
| Hydrography | 15 climate fields, 20,235 profiles and 1,184,262 paired temperature and salinity levels | [Methods](docs/hydrography.md) · [World Ocean Atlas 2023](https://doi.org/10.25921/va26-hv25) |
| Atlantic hurricanes | 1,988 systems and 55,524 best-track positions from 1851–2025 | [Replay and format](docs/atlas.md) · [NHC HURDAT2](https://www.nhc.noaa.gov/data/#hurdat) |
| Buoy observations | 15 stations, 268 station-years, 8,015,556 input records and 2,029,251 hourly rows during 2005–2025 | [Quality checks](docs/buoys.md) · [NOAA NDBC](https://www.ndbc.noaa.gov/) |
| Atmospheric context | 2,395,895,040 global grid values processed into 78 complete years of paired regional pressure and air temperature, 33,574 matched storm fixes | [Results and calendar coverage](docs/atmosphere-results.md) · [NOAA PSL](https://psl.noaa.gov/data/gridded/data.ncep.reanalysis.html) |
| Ocean references | 198 NOAA articles and 1,248 marine definitions indexed as 5,455 passages | [Corpus and rights](docs/ocean-ai.md) · [NOAA Ocean Facts](https://oceanservice.noaa.gov/facts/) · [CF v96](https://cfconventions.org/Data/cf-standard-names/96/build/cf-standard-name-table.html) |

## Models and evidence

- **Search and language.** [Ocean AI](docs/ocean-ai.md) returns cited text and can decline unsupported questions. The compact 249,856-parameter decoder and a 2,359,296-parameter alternative support next-token experiments. The smaller model achieved lower validation and test perplexity. The app includes [52 trilingual terms](docs/terminology.md) and [archive-based question cards](docs/field-guide.md).
- **External model integration.** [The Qwen unit experiment](docs/ocean-units.md) fits an output layer on frozen Qwen2.5-0.5B features. First-choice accuracy was 112 of 131 test names versus 111 for the lexical model. After retries, the local selector and lexical search each chose the correct document for 41 of 42 supported questions. Fourteen first attempts fell back to search. The retrieval filter stopped all 22 unsupported questions before model selection, leaving model refusal behavior untested. The base language model is external. These experiments do not establish general scientific reasoning accuracy.
- **Training data.** The [exercise builder and audit](docs/atlas-exercises.md) produced 158,914 tasks partitioned by source groups. The [adapter evaluation guide](docs/adapter-evaluation.md) explains model preparation, validation and held-out comparison. No billion-parameter foundation model has been trained from scratch in this repository.
- **Wave estimates.** The [buoy lab](docs/buoys.md) compares station-specific ridge models to persistence on matching observed hours. The [wave Transformer](docs/wave-model.md) achieved 12.47 cm mean absolute error on 111,273 matched six-hour targets in 2025. Ridge achieved 12.58 cm and persistence 13.34 cm. Ridge performed best for waves of at least three meters.
- **Monthly atmospheric estimates.** The [retrospective study](docs/atmosphere-results.md) compares two fitted models with climatology and persistence on 74,100 held-out node-months each. A separate [exercise audit](docs/atmosphere-exercises.md) verified 462,384 date-partitioned questions.
- **Numerical experiments.** [Simulation controls](docs/simulation-controls.md) cover INS drift, DVL aiding and seeded Monte Carlo runs. [Worker artifacts](docs/worker-artifacts.md) describes access checks, cancellation and downloads. Some exercises use simulated sensor data. Field validation remains necessary.

Use the [training CLI](docs/training-cli.md) to refit a buoy model offline. The default container omits TensorFlow and PyTorch. Build with `AURORA_INSTALL_ML=true ./start-integrated.sh` for the separate legacy neural exercises. Local language model serving and adapter training require their own dependencies and compatible weights.

## Verify and operate

```bash
make test
node --test integrations/polytechnic/experiment.test.mjs
```

The test image runs offline checks without access to the host database. For a local Python environment with development dependencies installed, run `python -m pytest -o addopts= -q tests` inside `backend/` with test settings. The connected tests require explicitly selected disposable services. See the [CI workflow](.github/workflows/ci.yml) for the worker, migration and broker setup. The [Polytechnic bridge](integrations/polytechnic/README.md) is a separate integration.

| Topic | Current reference |
| --- | --- |
| Metrics, dashboards and local alerts | [Monitoring](docs/monitoring.md) |
| Kubernetes, Cloud Run and recovery | [Deployment safeguards](docs/deployment-hardening.md) |
| Helm and upgrades | [Chart guide](helm/aurora-nav/README.md) |
| Platform boundaries and legacy templates | [Repository review](docs/platform-review.md) |

The deployment examples require site-specific credentials, storage, identity configuration and validation. No live deployment is implied. For changes, see [CONTRIBUTING.md](CONTRIBUTING.md) and the [issue tracker](https://github.com/alovladi007/AURORA-NAV/issues). The reviewed tree has no root license file. Confirm redistribution rights with the owner. Data and third-party model terms are documented separately.
