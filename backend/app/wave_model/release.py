"""Audit, reproduce and install a trained wave model offline.

Example: python -m app.wave_model.release --run /tmp/waves --output app/wave_model/data
"""

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np

from app.buoys.archive import DATA as ARCHIVE
from app.buoys.forecast import predict

from .compare import compare, paired
from .core import LEAD, initialize
from .train import benchmark, series, source_digest

DATA = Path(__file__).with_name("data")
FILES = ("predictions.npz", "weights.npz", "report.json")
APP = Path(__file__).resolve().parents[1]
SOURCES = (
    "wave_model/core.py",
    "wave_model/train.py",
    "wave_model/compare.py",
    "wave_model/release.py",
    "ocean_ai/language.py",
    "ocean_ai/train.py",
    "buoys/archive.py",
    "buoys/forecast.py",
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def archive_files():
    return sorted([*ARCHIVE.glob("*.json"), *ARCHIVE.glob("*.npz")])


def audit(run: Path):
    report = json.loads((run / "report.json").read_text())
    catalog = json.loads((ARCHIVE / "index.json").read_text())
    if (
        report["archive_sha256"] != source_digest()
        or report["train_through"] != catalog["train_through"]
        or report["validation_year"] != catalog["calibration_year"]
        or report["test_year"] != catalog["test_year"]
        or report["lead_hours"] != LEAD
        or report["best_epoch"]
        != min(report["history"], key=lambda row: row["validation_nll"])["epoch"]
    ):
        raise ValueError("Incompatible archive, lead, or validation selection")
    for name in FILES[:2]:
        if sha(run / name) != report["hashes"][name]:
            raise ValueError(f"Digest mismatch for {name}")
    model = initialize(report["seed"])
    with np.load(run / "weights.npz", allow_pickle=False) as saved:
        if set(saved.files) != set(model.params):
            raise ValueError("Wrong model structure")
        for name, shape in model.params.items():
            param = saved[name]
            if param.shape != shape.shape or not np.isfinite(param).all():
                raise ValueError("Invalid parameter array")
            model.params[name] = param
    stations, pooled_results, predictions = benchmark(model, catalog)
    if stations != report["stations"] or pooled_results != report["test"]:
        raise ValueError("Recomputed station or pooled metrics disagree")
    rows = {}
    with np.load(run / "predictions.npz", allow_pickle=False) as saved:
        if set(saved.files) != set(predictions):
            raise ValueError("Missing a station in predictions")
        for station, _, values in series(catalog, lambda year: year == report["test_year"]):
            neural = predictions[station]
            if not np.array_equal(neural, saved[station], equal_nan=True):
                raise ValueError(f"Prediction mismatch for {station}")
            metadata = json.loads((ARCHIVE / (station + ".json")).read_text())
            if str(LEAD) in metadata["models"]:
                ridge = predict(values, LEAD, metadata["models"][str(LEAD)])
                rows[station] = paired(values, neural.astype(float), ridge)
    comparison = compare(rows)
    if comparison["pooled"]["n"] != report["test"]["transformer"]["n"]:
        raise ValueError("Different counts of common evaluation targets")
    return {
        "schema": 1,
        "numpy_version": np.__version__,
        "archive": {p.name: sha(p) for p in archive_files()},
        "artifacts": {name: sha(run / name) for name in FILES},
        "implementation": {name: sha(APP / name) for name in SOURCES},
        "paired": comparison,
    }


def install(run: Path, output: Path):
    if output.exists():
        raise FileExistsError("Choose an unused output directory")
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        stage = Path(directory) / "data"
        stage.mkdir()
        for name in FILES:
            shutil.copyfile(run / name, stage / name)
        manifest = audit(stage)
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False) + "\n")
        stage.rename(output)
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--output", type=Path, default=DATA)
    args = parser.parse_args()
    print(json.dumps(install(args.run, args.output)["paired"]["pooled"], indent=2))
