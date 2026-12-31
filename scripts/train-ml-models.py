#!/usr/bin/env python3
"""Train one GeoAntilles research model offline in a new output directory."""

import argparse
import json
import os
import secrets
import shlex
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

BACKEND = Path(__file__).resolve().parents[1] / "backend"
ARCHIVE = BACKEND / "app" / "buoys" / "data"
TRAINERS = {
    "ocean": ("app.ocean_ai.train", "Train the compact decoder on the packaged ocean corpus"),
    "wave": ("app.wave_model.train", "Train the shared six-hour wave model on all NDBC sites"),
}


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        description=__doc__,
        epilog="Try 'stations', then 'ndbc --station 41043 --output runs/ridge'. "
        "Use --dry-run to inspect any training command without fitting or writing files.",
        allow_abbrev=False,
    )
    commands = cli.add_subparsers(dest="command")
    commands.add_parser("stations", help="List the bundled NOAA NDBC stations")

    def trainer(name: str, description: str) -> argparse.ArgumentParser:
        sub = commands.add_parser(
            name, help=description, description=description, allow_abbrev=False
        )
        sub.add_argument("--output", required=True, type=Path, help="New local directory")
        sub.add_argument("--dry-run", action="store_true", help="Show the plan without training")
        if name != "ndbc":
            sub.add_argument("--epochs", required=True, type=int, help="Explicit training budget")
        return sub

    ridge = trainer("ndbc", "Fit station-specific wave ridge models and score a later year")
    sites = ridge.add_mutually_exclusive_group(required=True)
    sites.add_argument("--station", "--stations", nargs="+", action="extend", metavar="ID")
    sites.add_argument("--all-stations", action="store_true", help="Fit every bundled station")
    ridge.add_argument("--start-year", type=int, help="First training year, inclusive")
    ridge.add_argument("--test-year", type=int, help="Holdout year, defaults to the archive split")

    for name, (_, description) in TRAINERS.items():
        neural = trainer(name, description)
        neural.add_argument("--seed", type=int, help="Override the native trainer's random seed")

    exercise = trainer("synthetic", "Run one optional TensorFlow exercise on synthetic samples")
    exercise.add_argument(
        "--model",
        choices=("channel_predictor", "ins_correction", "anomaly_detector"),
        required=True,
    )
    exercise.add_argument("--samples", type=int, default=100, help="Generated examples (100–50000)")
    exercise.add_argument("--batch-size", type=int, default=8, help="Examples per batch (8–256)")
    return cli


def new_output(path: Path) -> Path:
    path = path.expanduser()
    if path.exists() or path.is_symlink():
        raise ValueError(f"Choose a new output directory. Path already exists: {path}")
    path = path.resolve()
    if any(path.is_relative_to(data.resolve()) for data in (BACKEND / "app").glob("*/data")):
        raise ValueError("Choose an output directory outside packaged datasets")
    return path


def buoys(args: argparse.Namespace) -> None:
    index = json.loads((ARCHIVE / "index.json").read_text(encoding="utf-8"))
    inventory = {card["id"]: card for card in index["stations"]}
    if args.command == "stations":
        for station, card in sorted(inventory.items()):
            years = card["years"]
            print(f"{station}  {years[0]}–{years[-1]}  {len(years):2} years  {card['name']}")
        return

    stations = list(inventory) if args.all_stations else args.station
    if len(stations) != len(set(stations)):
        raise ValueError("Choose each station only once")
    unknown = set(stations) - inventory.keys()
    if unknown:
        raise ValueError(f"Unknown station(s) {', '.join(sorted(unknown))}. See 'stations'.")
    years = {site: inventory[site]["years"] for site in stations}
    start = args.start_year if args.start_year is not None else min(min(y) for y in years.values())
    test = args.test_year if args.test_year is not None else index["test_year"]
    if not 1970 <= start <= test - 2:
        raise ValueError(
            "Choose a start year with at least two later years for calibration and test"
        )
    for station, available in years.items():
        train = [year for year in available if start <= year < test - 1]
        if not train or test - 1 not in available or test not in available:
            raise ValueError(
                f"{station} needs training data, calibration in {test - 1} and test data in {test}"
            )
        print(
            f"{station}  train {train[0]}–{train[-1]} ({len(train)} years)  calibrate {test - 1}  test {test}"
        )
    if args.dry_run:
        return

    # Only archived() can supply inputs here. It checks each station-year
    # digest and returns observations, never the packaged model coefficients.
    from app.buoys.archive import archived
    from app.buoys.build import build

    report = build(
        args.output, stations, start, test, lambda site, year: archived(ARCHIVE, site, year), years
    )
    print(f"Held-out {test} significant wave height · paired target hours")
    for lead in report["horizons"]:
        score = report["benchmark"][str(lead)]
        if not score["n"]:
            print(f"{lead:2}h  no paired targets")
            continue
        skill = score["skill_pct"]
        gain = "undefined" if skill is None else f"{skill:+.3f}%"
        print(
            f"{lead:2}h  n={score['n']}  MAE {score['mae_m']:.6f} m  "
            f"persistence {score['persistence_mae_m']:.6f} m  skill {gain}"
        )
    print(f"Benchmark and model inventory: {args.output / 'index.json'}")


def neural(args: argparse.Namespace) -> int:
    module, _ = TRAINERS[args.command]
    command = [
        sys.executable,
        "-m",
        module,
        "--output",
        str(args.output),
        "--epochs",
        str(args.epochs),
    ]
    if args.seed is not None:
        if args.seed < 0:
            raise ValueError("Seed must be nonnegative")
        command += ["--seed", str(args.seed)]
    print(f"From {BACKEND} run {shlex.join(command)}", flush=True)
    if args.dry_run:
        return 0
    return subprocess.run(command, cwd=BACKEND, check=False).returncode


def synthetic(args: argparse.Namespace) -> None:
    if not 100 <= args.samples <= 50000 or not 8 <= args.batch_size <= 256:
        raise ValueError("Use 100–50000 synthetic samples and a batch size of 8–256")
    print(
        f"Synthetic exercise only · {args.model} · {args.samples} generated examples · {args.epochs} epochs"
    )
    if args.dry_run:
        return

    # The worker adapter imports application settings. No database, queue or
    # server credentials are needed for a standalone local training bundle.
    if find_spec("tensorflow") is None:
        raise RuntimeError("Synthetic exercises require TensorFlow from the backend 'ml' extra")
    os.environ.setdefault("DATABASE_URL", "postgresql://localhost/unused")
    os.environ.setdefault("SECRET_KEY", secrets.token_urlsafe())
    from app.core.storage import StorageConfig, init_storage_service
    from app.ml.training import bundle_key, new_training_id, train_and_store

    config = {"num_samples": args.samples, "epochs": args.epochs, "batch_size": args.batch_size}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=args.output.parent) as scratch:
        # Always bind the standalone adapter to temporary local storage, even
        # when an API deployment has configured a remote object store.
        init_storage_service(StorageConfig(backend="local", local_path=scratch))
        job = new_training_id(0, 0)
        result = train_and_store(args.model, config, 0, 0, job)
        args.output.mkdir()
        target = args.output / f"synthetic-{args.model}.zip"
        (Path(scratch) / bundle_key(job, 0)).rename(target)
    print(json.dumps(result["training_history"], allow_nan=False))
    print(f"Synthetic training bundle: {target}")


def main(argv: list[str] | None = None) -> int:
    cli = parser()
    args = cli.parse_args(argv)
    if args.command is None:
        cli.print_help()
        return 0
    try:
        if args.command != "stations":
            args.output = new_output(args.output)
            print(f"{'Dry run' if args.dry_run else 'Output'} · {args.output}", flush=True)
        if args.command in ("stations", "ndbc"):
            buoys(args)
            return 0
        if args.epochs < 1:
            raise ValueError("Epochs must be positive")
        if args.command in TRAINERS:
            return neural(args)
        synthetic(args)
        return 0
    except (ImportError, KeyError, OSError, RuntimeError, ValueError) as error:
        cli.error(str(error))


if __name__ == "__main__":
    sys.path.insert(0, str(BACKEND))
    for variable in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
        os.environ.setdefault(variable, "1")
    raise SystemExit(main())
