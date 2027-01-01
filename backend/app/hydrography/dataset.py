"""Storage contract for independently verifiable month / climate normal shards."""

from dataclasses import asdict, dataclass
from hashlib import file_digest
from pathlib import Path

DEFAULT_DATA = Path(__file__).with_name("data")
NORMALS = {"1991-2020": "decav91C0", "1981-2010": "decav81B0", "1971-2000": "decav71A0"}
DEFAULT_PERIOD = "1991-2020"
TITLE = "NOAA World Ocean Atlas 2023"
SOURCE = "https://www.ncei.noaa.gov/access/world-ocean-atlas-2023/"
ARCHIVE = "https://www.ncei.noaa.gov/data/oceans/woa/WOA23/DATA"
MISSING_VALUE = 65535
MISSING_COUNT = 4294967295
TEMP_OFFSET = 5000
VARIABLES = {
    "temperature": ("temperature", "an"),
    "salinity": ("salinity", "an"),
    "temperature_count": ("temperature", "dd"),
    "salinity_count": ("salinity", "dd"),
}


@dataclass(frozen=True)
class Bounds:
    south: int = 0
    west: int = -100
    north: int = 35
    east: int = -45

    def __post_init__(self):
        if not (-90 <= self.south < self.north <= 90 and -180 <= self.west < self.east <= 180):
            raise ValueError("Bounds must be ordered south, west, north, east without wrapping.")

    def contains(self, lat: float, lon: float) -> bool:
        return self.south <= lat <= self.north and self.west <= lon <= self.east

    @property
    def size(self) -> int:
        return (self.north - self.south) * (self.east - self.west)

    def as_dict(self) -> dict[str, int]:
        return asdict(self)


def url_for(period: str, month: int, name: str) -> str:
    """Use NOAA's original compressed, one-degree, comma-separated data."""
    normal = NORMALS[period]
    variable, code = VARIABLES[name]
    filename = f"woa23_{normal}_{variable[0]}{month:02d}{code}01.csv.gz"
    return f"{ARCHIVE}/{variable}/csv/{normal}/1.00/{filename}"


def sha256(path: Path) -> str:
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()
