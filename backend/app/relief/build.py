"""Reduce the NOAA ETOPO 2022 surface model without retaining the source rasters."""

import argparse
import hashlib
import json
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

import numpy as np
from PIL import Image

URL = "https://www.ngdc.noaa.gov/mgg/global/relief/ETOPO2022/data/15s/15s_surface_elev_gtif/"
DATA = Path(__file__).with_name("data")
TILES = [(n, w) for n in range(90, -90, -15) for w in range(-180, 180, 15)]
ANTILLES = [(n, w) for n in (30, 15) for w in (-75, -90, -60)]
SIZE = 3600
MISSING = -32768


def name(n, w):
    return f"{'N' if n >= 0 else 'S'}{abs(n):02}{'E' if w >= 0 else 'W'}{abs(w):03}"


def aggregate(grid, k):
    """Return grid-cell statistics, rounded only after aggregation (metres)."""
    if grid.ndim != 2 or grid.shape[0] % k or grid.shape[1] % k:
        raise ValueError("grid dimensions must be divisible by block size")
    blocks = grid.reshape(grid.shape[0] // k, k, grid.shape[1] // k, k)
    axes = (1, 3)
    mean = blocks.mean(axis=axes, dtype=np.float64)
    # Work a stripe at a time to avoid allocating a second full-size Float64 raster.
    sd = np.vstack([x.std(axis=(0, 2), dtype=np.float64) for x in blocks])
    return dict(
        mean=np.rint(mean).astype("<i2"),
        low=np.floor(blocks.min(axis=axes)).astype("<i2"),
        high=np.ceil(blocks.max(axis=axes)).astype("<i2"),
        sd=np.rint(sd).astype("<i2"),
        negative=(blocks < 0).sum(axis=axes, dtype=np.uint16),
    )


def reduce_tile(n, w, cache):
    key = name(n, w)
    destination = cache / f"{key}.npz"
    if destination.is_file():
        with np.load(destination, allow_pickle=False) as saved:
            info = json.loads(saved["info"].item())
            if info["tile"] == key and info["cells"] == SIZE**2:
                return info
    filename = f"ETOPO_2022_v1_15s_{key}_surface.tif"
    sha = hashlib.sha256()
    with tempfile.TemporaryFile() as tmp:
        with urlopen(URL + filename, timeout=100) as response:
            while chunk := response.read(256 * 1024):
                tmp.write(chunk)
                sha.update(chunk)
                if tmp.tell() > 70_000_000:
                    raise ValueError("oversized source")
        total = tmp.tell()
        tmp.seek(0)
        with Image.open(tmp) as im:
            if im.format != "TIFF" or im.size != (SIZE, SIZE) or im.mode != "F":
                raise ValueError("unexpected raster type")
            if not np.allclose(im.tag_v2[33922], [0, 0, 0, w, n, 0], rtol=0, atol=1e-7):
                raise ValueError("tile origin mismatch")
            if not np.allclose(im.tag_v2[33550], [1 / 240, 1 / 240, 1]):
                raise ValueError("incorrect scale")
            grid = np.asarray(im)
    if not (-12000 < grid.min() <= grid.max() < 10000):
        raise ValueError("invalid or missing elevation")
    info = dict(
        tile=key,
        file=filename,
        cells=grid.size,
        bytes=total,
        sha256=sha.hexdigest(),
        retrieved_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        min_m=float(grid.min()),
        max_m=float(grid.max()),
        mean_m=float(grid.mean(dtype=np.float64)),
        negative_cells=int((grid < 0).sum()),
    )
    arrays = aggregate(grid, 60)
    if (n, w) in ANTILLES:
        arrays.update({f"regional_{key}": value for key, value in aggregate(grid, 8).items()})
    with destination.with_suffix(".tmp").open("wb") as out:
        np.savez_compressed(out, info=json.dumps(info), **arrays)
    destination.with_suffix(".tmp").replace(destination)
    return info


def publish(cache, output, *, allow_partial=False):
    output.mkdir(parents=True, exist_ok=True)
    manifest = dict(
        title="NOAA NCEI ETOPO 2022 surface elevation",
        doi="10.25921/fd45-gt74",
        url=URL,
        units="m",
        tiles=[],
        grids={},
    )
    for key, tiles, prefix, block in [
        ("global", TILES, "", 60),
        ("antilles", ANTILLES, "regional_", 8),
    ]:
        north, west = max(n for n, w in tiles), min(w for n, w in tiles)
        south, east = min(n for n, w in tiles) - 15, max(w for n, w in tiles) + 15
        scale = 240 // block
        shape = ((north - south) * scale, (east - west) * scale)
        layers = {
            k: np.full(shape, MISSING, "<i2") for k in ("mean", "low", "high", "sd", "negative")
        }
        found = 0
        for n, w in tiles:
            dest = cache / (name(n, w) + ".npz")
            if not dest.exists():
                if allow_partial:
                    continue
                raise FileNotFoundError(dest)
            y, x = (north - n) * scale, (w - west) * scale
            with np.load(dest, allow_pickle=False) as saved:
                info = json.loads(saved["info"].item())
                if info["tile"] != name(n, w):
                    raise ValueError("wrong cache entry")
                if key == "global":
                    manifest["tiles"].append(info)
                for layer, a in layers.items():
                    a[y : y + 15 * scale, x : x + 15 * scale] = saved[prefix + layer]
                found += 1
        if not found:
            continue
        grid = dict(
            north=north,
            west=west,
            south=south,
            east=east,
            rows=shape[0],
            cols=shape[1],
            samples_per_bin=block**2,
            bins_per_degree=scale,
            tiles=found,
            available=found == len(tiles),
        )
        path = output / f"{key}.npz"
        with path.with_suffix(".tmp").open("wb") as fp:
            np.savez_compressed(fp, **layers)
        path.with_suffix(".tmp").replace(path)
        grid["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest["grids"][key] = grid
    if not manifest["tiles"]:
        raise ValueError("empty archive")
    manifest["cells"] = sum(t["cells"] for t in manifest["tiles"])
    manifest["negative_cells"] = sum(t["negative_cells"] for t in manifest["tiles"])
    (output / "manifest.tmp").write_text(json.dumps(manifest, indent=2) + "\n")
    (output / "manifest.tmp").replace(output / "manifest.json")
    print(f"Published {len(manifest['tiles'])} unique tiles, {manifest['cells']:,} cells.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=DATA)
    parser.add_argument("--scope", choices=["global", "antilles", "cached"], default="antilles")
    parser.add_argument("--pause", type=float, default=2, help="minimum seconds between downloads")
    parser.add_argument(
        "--allow-partial", action="store_true", help="mark missing tiles as unavailable"
    )
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    # Raw files use one temporary file at a time. Keep space for array exports
    # and other services even if a mirror returns poorly compressible rasters.
    args.output.mkdir(parents=True, exist_ok=True)
    for path, reserve in [
        (Path(tempfile.gettempdir()), 200),
        (args.cache, 128),
        (args.output, 128),
    ]:
        if shutil.disk_usage(path).free < reserve * 1024**2:
            raise SystemExit(f"Need at least {reserve} MiB free on {path}")
    if args.scope == "global" and shutil.disk_usage(args.cache).free < 2 * 1024**3:
        raise SystemExit("Global import requires a dedicated cache volume with 2 GiB free")
    tiles = [] if args.scope == "cached" else list(ANTILLES)
    if args.scope == "global":
        tiles.extend(sorted(set(TILES) - set(ANTILLES), key=lambda t: (abs(t[0] - 15), t[1])))
    for i, (n, w) in enumerate(tiles, 1):
        if (
            min(shutil.disk_usage(d).free for d in [args.cache, args.output, tempfile.gettempdir()])
            < 128 * 1024**2
        ):
            raise SystemExit("Storage reserve reached. Resume after provisioning space.")
        start = time.monotonic()
        exists = (args.cache / (name(n, w) + ".npz")).is_file()
        for attempt in range(3):
            try:
                meta = reduce_tile(n, w, args.cache)
                print(
                    f"{i}/{len(tiles)} {meta['tile']} {meta['cells']} cells {meta['bytes']} bytes",
                    flush=True,
                )
                break
            except (OSError, ValueError, TimeoutError) as e:
                print(f"{name(n, w)} {e}", flush=True)
                if attempt < 2:
                    time.sleep(3 * 2**attempt)
        if not exists:
            time.sleep(max(0, args.pause - (time.monotonic() - start)))
    if args.scope == "antilles" and not args.allow_partial:
        if any(not (args.cache / f"{name(n, w)}.npz").exists() for n, w in ANTILLES):
            raise SystemExit(
                "Regional coverage incomplete. Resolve download failures before publication."
            )
    publish(args.cache, args.output, allow_partial=args.allow_partial or args.scope == "antilles")


if __name__ == "__main__":
    main()
