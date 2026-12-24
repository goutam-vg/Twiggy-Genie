"""Delivery ETA calculation service using Haversine distance and deterministic fallbacks."""

import math
from typing import Dict, Tuple

from ..core.config import Settings
from ..models import RestaurantDocument, UserProfile
from ..schemas.commerce import ETAEstimate

EARTH_RADIUS_KM = 6371.0

# Deterministic city-centre coordinates for the six official Twiggy Genie cities.
CITY_CENTRE_COORDS: Dict[str, Tuple[str, float, float]] = {
    "bengaluru": ("Bengaluru", 12.9716, 77.5946),
    "bangalore": ("Bengaluru", 12.9716, 77.5946),
    "mumbai": ("Mumbai", 19.0760, 72.8777),
    "delhi": ("Delhi", 28.6139, 77.2090),
    "hyderabad": ("Hyderabad", 17.3850, 78.4867),
    "chennai": ("Chennai", 13.0827, 80.2707),
    "pune": ("Pune", 18.5204, 73.8567),
}


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 coordinates."""
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = (
        math.sin(d_lat / 2.0) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * (math.sin(d_lng / 2.0) ** 2)
    )
    c = 2.0 * math.asin(math.sqrt(min(1.0, a)))
    return EARTH_RADIUS_KM * c


class ETAService:
    """Calculates delivery ETA = dish prep_minutes + distance-based travel time."""

    def __init__(self, settings: Settings) -> None:
        self._speed_kmph = settings.delivery_avg_speed_kmph

    def resolve_delivery_coordinates(
        self,
        user_profile: UserProfile,
        *,
        fallback_city: str | None = None,
    ) -> Tuple[float, float, bool, str]:
        """Return (lat, lng, is_estimate, assumption_text) for delivery ETA calculation."""
        if (
            user_profile.has_exact_coordinates
            and user_profile.delivery_lat is not None
            and user_profile.delivery_lng is not None
        ):
            return (
                user_profile.delivery_lat,
                user_profile.delivery_lng,
                False,
                f"Calculated from user delivery coordinates at {self._speed_kmph:.1f} km/h average speed.",
            )

        if user_profile.delivery_lat is not None and user_profile.delivery_lng is not None:
            return (
                user_profile.delivery_lat,
                user_profile.delivery_lng,
                False,
                f"Calculated from user delivery coordinates at {self._speed_kmph:.1f} km/h average speed.",
            )

        for candidate in (user_profile.city, fallback_city):
            if candidate:
                key = candidate.strip().lower()
                if key in CITY_CENTRE_COORDS:
                    canonical_city, lat, lng = CITY_CENTRE_COORDS[key]
                    return (
                        lat,
                        lng,
                        True,
                        (
                            f"Estimate using deterministic {canonical_city} city-centre fallback "
                            f"({lat}, {lng}) at {self._speed_kmph:.1f} km/h average speed."
                        ),
                    )

        raise ValueError(
            f"Unable to determine delivery coordinates for city '{user_profile.city}'."
        )

    def estimate_eta(
        self,
        *,
        restaurant: RestaurantDocument,
        user_profile: UserProfile,
        prep_minutes: int,
    ) -> ETAEstimate:
        """Compute full ETA breakdown for a restaurant and preparation duration."""
        del_lat, del_lng, is_estimate, assumption = self.resolve_delivery_coordinates(
            user_profile,
            fallback_city=restaurant.city,
        )
        distance_km = haversine_km(restaurant.lat, restaurant.lng, del_lat, del_lng)
        travel_minutes = (distance_km / self._speed_kmph) * 60.0
        total_minutes = max(1, prep_minutes + math.ceil(travel_minutes)) if distance_km > 0 else max(1, prep_minutes)

        return ETAEstimate(
            eta_minutes=total_minutes,
            prep_minutes=prep_minutes,
            travel_minutes=round(travel_minutes, 2),
            distance_km=round(distance_km, 2),
            speed_kmph=self._speed_kmph,
            delivery_lat=del_lat,
            delivery_lng=del_lng,
            is_estimate=is_estimate,
            assumption=assumption,
        )
