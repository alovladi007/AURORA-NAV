"""Build immutable station archives, fit wave models, and score their temporal holdout."""

import argparse
import json
import tempfile
from collections.abc import Callable
from pathlib import Path

import numpy as np

from .archive import (
    CATALOG,
    DATA,
    MISSING,
    SOURCE,
    STATION,
    VERSION,
    acquire,
    archived,
    check_key,
    decode,
    discover,
    month_slice,
)
from .forecast import (
    FEATURES,
    HORIZONS,
    MODEL,
    NOMINAL,
    RIDGE,
    calibrate,
    evaluate,
    fit,
    pooled,
    predict,
)

# Snapshot of available NDBC catalog years. Later years may be supplied explicitly.
START = {
    "41043": 2007,
    "41053": 2010,
    "41056": 2013,
    "42085": 2009,
    "41052": 2011,
    "42058": 2005,
    "42059": 2007,
    "42060": 2009,
    "42056": 2005,
    "42057": 2005,
    "41040": 2005,
    "41044": 2009,
    "41046": 2007,
    "41047": 2007,
    "41049": 2009,
}
GAPS = {"42058": (2010, 2022), "42057": (2021, 2022)}
PARTNERS = {"41053", "41056", "42085", "41052"}


def write_json(path: Path, value: dict) -> None:
    path.write_text(
        json.dumps(value, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def experiment(
    values: Callable[[int], np.ndarray], years: list[int], test_year: int
) -> tuple[dict, dict]:
    """All training features and labels precede both evaluation windows."""
    train = [year for year in years if year < test_year - 1]
    models = fit(values(year) for year in train)
    if not models:
        raise ValueError("Insufficient eligible training examples")
    calibrate(values(test_year - 1), models)
    test = values(test_year)
    scores = {h: evaluate(test[:, 0], predict(test, int(h), model)) for h, model in models.items()}
    return models, scores


def build_station(
    destination: Path,
    station: str,
    start_year: int,
    test_year: int,
    fetch: Callable[[str, int], tuple[np.ndarray, dict]],
    available: list[int] | None = None,
) -> dict:
    """One station in memory at a time. Only compressed hourly products go in the release."""
    years = [
        y
        for y in range(max(start_year, START.get(station, start_year)), test_year + 1)
        if y not in GAPS.get(station, ())
    ]
    if available is not None:
        years = sorted({year for year in available if start_year <= year <= test_year})
    if len(years) < 3 or years[-2:] != [test_year - 1, test_year]:
        raise ValueError(f"Need training years, calibration year and holdout for {station}")
    arrays = {}
    records = {}
    for year in years:
        packed, meta = fetch(station, year)
        arrays[str(year)] = packed
        records[str(year)] = meta
    latest = records[str(test_year)]
    card = {
        "id": station,
        "name": latest["name"],
        "lat": latest["lat"],
        "lon": latest["lon"],
        "station_url": STATION + station,
        "provider": "CARICOOS via NOAA NDBC" if station in PARTNERS else "NOAA NDBC",
        "first": records[str(years[0])]["first"],
        "last": latest["last"],
        "years": years,
        "wave_months": {
            str(y): [
                m for m in range(1, 13) if np.any(arrays[str(y)][month_slice(y, m), 0] != MISSING)
            ]
            for y in years
        },
        **{
            key: sum(meta[key] for meta in records.values())
            for key in ("raw_rows", "hourly_rows", "wave_hours", "source_bytes")
        },
    }
    models, scores = experiment(lambda y: decode(arrays[str(y)], y), years, test_year)
    np.savez_compressed(destination / f"{station}.npz", **arrays)
    write_json(
        destination / f"{station}.json",
        {"station": card, "years": records, "models": models, "scores": scores},
    )
    return card


def build(
    output: Path,
    stations: list[str],
    start_year: int,
    test_year: int,
    fetch: Callable[[str, int], tuple[np.ndarray, dict]],
    plan: dict[str, list[int]] | None = None,
) -> dict:
    if not stations or len(stations) != len(set(stations)):
        raise ValueError("Provide unique station IDs")
    for station in stations:
        check_key(station, start_year)
        check_key(station, test_year)
    if output.exists():
        raise FileExistsError(f"Choose a new output directory: {output}")
    output.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        stage = Path(temp)
        cards = []
        for station in stations:
            card = build_station(
                stage,
                station,
                start_year,
                test_year,
                fetch,
                plan[station] if plan is not None else None,
            )
            cards.append(card)
            print(
                f"{station}: {card['raw_rows']:,} source rows, {card['wave_hours']:,} wave hours",
                flush=True,
            )
        reported = [
            json.loads((stage / f"{station}.json").read_text(encoding="utf-8"))["scores"]
            for station in stations
        ]
        catalog = {
            "schema": VERSION,
            "source": SOURCE,
            "source_url": f"{CATALOG}/catalog.html",
            "test_year": test_year,
            "calibration_year": test_year - 1,
            "train_through": test_year - 2,
            "model": MODEL,
            "features": {
                "wave": FEATURES["wave"],
                "weather": FEATURES["wave"] + FEATURES["weather"],
            },
            "benchmark": {
                str(h): pooled([scores.get(str(h)) for scores in reported]) for h in HORIZONS
            },
            "ridge": RIDGE,
            "horizons": list(HORIZONS),
            "interval_pct": int(100 * NOMINAL),
            "stations": cards,
            "station_years": sum(len(c["years"]) for c in cards),
            **{
                key: sum(c[key] for c in cards)
                for key in ("raw_rows", "hourly_rows", "wave_hours", "source_bytes")
            },
        }
        write_json(stage / "index.json", catalog)
        stage.replace(output)
    return catalog


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New bundle directory")
    parser.add_argument("--stations", nargs="+")
    parser.add_argument(
        "--discover", action="store_true", help="Discover available station years via NDBC THREDDS"
    )
    parser.add_argument("--start-year", type=int, default=2005)
    parser.add_argument("--test-year", type=int, default=2025)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache/aurora-nav/ndbc")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="Require cached shards or local .nc")
    mode.add_argument("--refresh", action="store_true", help="Recompute each cached shard")
    mode.add_argument(
        "--retrain",
        type=Path,
        nargs="?",
        const=DATA,
        help="Refit from a packaged archive, without network requests",
    )
    args = parser.parse_args()

    def fetch(station: str, year: int) -> tuple[np.ndarray, dict]:
        if args.retrain is not None:
            return archived(args.retrain, station, year)
        return acquire(args.cache, station, year, offline=args.offline, refresh=args.refresh)

    plan = None
    stations = args.stations or list(START)
    if args.discover:
        if args.offline or args.retrain:
            parser.error("--discover requires a network connection")
        plan = {station: discover(station) for station in stations}
    if args.retrain:
        existing = json.loads((args.retrain / "index.json").read_text(encoding="utf-8"))
        plan = {s["id"]: s["years"] for s in existing["stations"]}
        stations = args.stations or list(plan)
        if set(stations) - set(plan):
            parser.error("Station is missing from the archived index")
    result = build(args.output, stations, args.start_year, args.test_year, fetch, plan)
    print(f"{result['station_years']} station years, {result['raw_rows']:,} source rows")


if __name__ == "__main__":
    main()
