"""Delivery time = the dish's prep time + travel time from the restaurant to the user.

Travel time is the straight-line distance at an average city speed, rounded up to whole minutes. There is no map
or live traffic behind it.
"""

import math
from dataclasses import dataclass
from enum import StrEnum

SPEED_KMH = 25
EARTH_RADIUS_KM = 6371


@dataclass(frozen=True)
class Point:
    lat: float
    lng: float


class City(StrEnum):
    BENGALURU = "Bengaluru"
    MUMBAI = "Mumbai"
    DELHI = "Delhi"
    HYDERABAD = "Hyderabad"
    CHENNAI = "Chennai"
    PUNE = "Pune"


# Where we deliver to: turning a typed address into a point on the map would need an outside service.
CITY_CENTRES = {
    City.BENGALURU: Point(12.968, 77.587),
    City.MUMBAI: Point(19.059, 72.878),
    City.DELHI: Point(28.622, 77.215),
    City.HYDERABAD: Point(17.389, 78.480),
    City.CHENNAI: Point(13.069, 80.275),
    City.PUNE: Point(18.512, 73.874),
}


def distance_km(a: Point, b: Point) -> float:
    """Straight-line distance over the Earth's surface (the haversine formula)."""
    lat1, lat2 = math.radians(a.lat), math.radians(b.lat)
    half_dlat = (lat2 - lat1) / 2
    half_dlng = math.radians(b.lng - a.lng) / 2
    h = math.sin(half_dlat) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(half_dlng) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def travel_minutes(km: float) -> int:
    return math.ceil(km / SPEED_KMH * 60)
