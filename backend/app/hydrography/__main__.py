"""Use python -m app.hydrography --help from the backend directory."""

import argparse
import json
import os
from pathlib import Path

from .atlas import read_release
from .build import build
from .dataset import DEFAULT_DATA, Bounds
from .research import benchmark, export, verify


def main() -> None:
    parser = argparse.ArgumentParser(description="NOAA WOA23 hydrography research tools")
    commands = parser.add_subparsers(dest="command", required=True)
    builder = commands.add_parser("build", help="Download and publish a coherent data release")
    builder.add_argument("--output", required=True, type=Path, help="Data release directory")
    builder.add_argument("--bounds", nargs=4, type=int, metavar=("S", "W", "N", "E"))
    builder.add_argument("--annual-only", action="store_true")
    builder.add_argument("--no-history", action="store_true", help="Use 1991–2020 only")
    builder.add_argument("--raw-dir", type=Path, help="Local .csv.gz archives, disables network")
    builder.add_argument("--pin", type=Path, help="Require archive hashes in this manifest")
    for name in ("verify", "benchmark", "export-qa", "export-csv"):
        cmd = commands.add_parser(name)
        cmd.add_argument(
            "--data", type=Path, default=os.environ.get("AURORA_HYDROGRAPHY_DIR", DEFAULT_DATA)
        )
        if name == "benchmark":
            cmd.add_argument("--iterations", type=int, default=1000)
        elif name.startswith("export"):
            cmd.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.command == "build":
        build(
            args.output,
            Bounds(*args.bounds) if args.bounds else Bounds(),
            annual_only=args.annual_only,
            history=not args.no_history,
            local_dir=args.raw_dir,
            pinned_manifest=args.pin,
        )
        result = verify(read_release(args.output))
    else:
        release = read_release(args.data)
        if args.command == "verify":
            result = verify(release)
        elif args.command == "benchmark":
            result = benchmark(release, args.iterations)
        else:
            rows = export(release, args.output, qa=args.command == "export-qa")
            result = {"rows": rows, "output": str(args.output)}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
