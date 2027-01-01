"""Regional products from NOAA PSL NCEP/NCAR Reanalysis 1."""

from pathlib import Path

DATA = Path(__file__).parent / "data"
SOURCE = "https://psl.noaa.gov/data/gridded/data.ncep.reanalysis.html"
BASE = "https://downloads.psl.noaa.gov/Datasets/ncep.reanalysis/surface/"
FIRST = 1948
LAST = 2025
FIELDS = {
    "slp": ("slp", "Pascals", "Sea Level", "hPa", "Mean sea level pressure"),
    "air": ("air.sig995", "degK", "0.995 sigma", "°C", "Air temperature at sigma 0.995"),
}
STATS = ("mean", "min", "max", "sd")
SITES = (
    ("Western Hispaniola", 20.0, -72.5),
    ("South of Hispaniola", 17.5, -72.5),
    ("Mona Passage region", 17.5, -67.5),
    ("North of Puerto Rico", 20.0, -65.0),
    ("Central Caribbean", 15.0, -75.0),
    ("Western Caribbean", 17.5, -85.0),
)
