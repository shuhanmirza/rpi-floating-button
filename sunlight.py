"""Offline city search and daylight phases for automatic brightness."""

from calendar import isleap
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import gzip
from math import cos, radians, sin, tau
from pathlib import Path
import re
import unicodedata

CITIES = Path(__file__).resolve().parent / "assets" / "cities.tsv.gz"


@dataclass(frozen=True)
class City:
    name: str
    latitude: float
    longitude: float

    def __post_init__(self):
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("missing city name")
        for value, bound in ((self.latitude, 90), (self.longitude, 180)):
            if type(value) not in (int, float) or not -bound <= value <= bound:
                raise ValueError("invalid city coordinates")


def saved_settings(data):
    """Damaged or incomplete preferences must never turn on Auto."""
    if not isinstance(data, dict) or not isinstance(data.get("city"), dict):
        return None, False
    try:
        return City(**data["city"]), data.get("auto") is True
    except (TypeError, ValueError):
        return None, False


def search_key(text):
    return re.sub("[^a-z0-9]", "", unicodedata.normalize("NFKD", text).casefold())


def city_index():
    # The file is ordered by population. Only load it while choosing a city.
    with gzip.open(CITIES, "rt", encoding="utf-8") as source:
        for line in source:
            name, lat, lon = line.split("\t")
            yield search_key(name), City(name, float(lat), float(lon))


def search(index, text):
    prefix = search_key(text)
    if not prefix:
        return
    for key, city in index:
        if key.startswith(prefix):
            yield city


def daylight(city, utc):
    """NOAA solar position approximation, using UTC and east-positive longitude."""
    minutes = utc.hour * 60 + utc.minute + utc.second / 60
    day = utc.timetuple().tm_yday - 1
    gamma = tau * (day + minutes / 1440 - 0.5) / (366 if isleap(utc.year) else 365)
    equation = 229.18 * (0.000075 + 0.001868 * cos(gamma) - 0.032077 * sin(gamma)
                         - 0.014615 * cos(2 * gamma) - 0.040849 * sin(2 * gamma))
    declination = (0.006918 - 0.399912 * cos(gamma) + 0.070257 * sin(gamma)
                   - 0.006758 * cos(2 * gamma) + 0.000907 * sin(2 * gamma)
                   - 0.002697 * cos(3 * gamma) + 0.001480 * sin(3 * gamma))
    latitude = radians(city.latitude)
    hour_angle = radians((minutes + equation) / 4 + city.longitude - 180)
    zenith_cos = (sin(latitude) * sin(declination)
                  + cos(latitude) * cos(declination) * cos(hour_angle))
    return zenith_cos >= cos(radians(90.833))  # Apparent sunrise/sunset at sea level.


def phase(city, now=None):
    """Compare daylight now and in 30 minutes, even across midnight or a DST change."""
    utc = datetime.now(timezone.utc) if now is None else now.astimezone(timezone.utc)
    light = daylight(city, utc)
    later = daylight(city, utc + timedelta(minutes=30))
    if light:
        return "day" if later else "evening"
    return "dawn" if later else "night"
