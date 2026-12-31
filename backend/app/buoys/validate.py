"""Retrospective robustness checks with expanding years and a held-out coastal network."""

import argparse
import hashlib
import json
from functools import lru_cache
from pathlib import Path

from .archive import DATA, archived, decode
from .build import PARTNERS, experiment
from .forecast import HORIZONS, MODEL, evaluate, fit, pooled, predict


def _aggregate(records: dict) -> dict:
    return {
        str(lead): pooled([scores.get(str(lead)) for scores in records.values()])
        for lead in HORIZONS
    }


def validate(bundle: Path, first_year: int) -> dict:
    catalog = json.loads((bundle / "index.json").read_text(encoding="utf-8"))
    inventory = {card["id"]: card["years"] for card in catalog["stations"]}
    final = catalog["test_year"]
    if not min(min(years) for years in inventory.values()) + 2 <= first_year <= final:
        raise ValueError("First evaluation year needs at least two prior years")
    coastal = sorted(PARTNERS.intersection(inventory))
    offshore = sorted(set(inventory) - PARTNERS)
    if not coastal or not offshore:
        raise ValueError("Transfer requires both offshore and coastal stations")

    def values(station: str, year: int):
        packed, _ = archived(bundle, station, year)
        return decode(packed, year)

    rolling = {str(year): {} for year in range(first_year, final + 1)}
    fingerprint = hashlib.sha256()
    for station, years in sorted(inventory.items()):
        # Keep only the current site's annual matrices in memory between folds.
        @lru_cache(maxsize=24)
        def year_matrix(year: int, site: str = station):
            return values(site, year)

        details = json.loads((bundle / f"{station}.json").read_text(encoding="utf-8"))
        for year in years:
            year_matrix(year)
            digest = details["years"][str(year)]["hourly_sha256"]
            fingerprint.update(f"{station}/{year}/{digest}\n".encode("ascii"))
        for year in range(first_year, final + 1):
            eligible = [y for y in years if y <= year]
            if len(eligible) < 3 or eligible[-2:] != [year - 1, year]:
                continue
            _, scores = experiment(year_matrix, eligible, year)
            rolling[str(year)][station] = scores
        year_matrix.cache_clear()

    # This fit sees no coastal examples, including no station-specific calibration set.
    # Each score still uses local wave history observed by the forecast origin.
    external = fit(
        values(station, year)
        for station in offshore
        for year in inventory[station]
        if year <= catalog["train_through"]
    )
    if not external:
        raise ValueError("Insufficient offshore training observations")
    transfer = {}
    for station in coastal:
        test = values(station, final)
        transfer[station] = {
            h: evaluate(test[:, 0], predict(test, int(h), model)) for h, model in external.items()
        }

    return {
        "model": MODEL,
        "observations_sha256": fingerprint.hexdigest(),
        "rolling": {
            year: {
                "train_through": int(year) - 2,
                "calibration_year": int(year) - 1,
                "test_year": int(year),
                "stations": sorted(scores),
                "excluded_stations": sorted(set(inventory) - set(scores)),
                "pooled": _aggregate(scores),
            }
            for year, scores in rolling.items()
        },
        "coastal_transfer": {
            "train_stations": offshore,
            "train_through": catalog["train_through"],
            "test_stations": coastal,
            "test_year": final,
            "calibration_year": None,
            "models": external,
            "by_station": transfer,
            "pooled": _aggregate(transfer),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=DATA)
    parser.add_argument("--first-year", type=int, default=2021)
    parser.add_argument("--output", type=Path, required=True, help="New validation report (.json)")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output path")
    report = validate(args.bundle, args.first_year)
    with args.output.open("x", encoding="utf-8") as output:
        output.write(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n")
    print(f"Wrote {len(report['rolling'])} annual folds and a coastal transfer test")


if __name__ == "__main__":
    main()
