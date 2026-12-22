"""Read-only point weather using the existing validated seven-day weather contract.

User coordinates are not district identities. No persistence, geocoding, risk
classification or scientific dataset writes occur here.
"""
import httpx

from .weather import PARAMS, WeatherUnavailable, fetch_weather, number

KARNATAKA_BBOX = (11.31, 18.45, 74.05, 78.59)


def in_karnataka_bbox(latitude: float, longitude: float) -> bool:
    min_lat, max_lat, min_lon, max_lon = KARNATAKA_BBOX
    return min_lat <= latitude <= max_lat and min_lon <= longitude <= max_lon


class OutsideCoverageError(ValueError):
    pass


def outside_coverage_payload(latitude: float, longitude: float) -> dict:
    min_lat, max_lat, min_lon, max_lon = KARNATAKA_BBOX
    return {
        "status": "outside_coverage",
        "error": "outside_coverage",
        "message": "Weather is available only inside Karnataka. Choose a Karnataka district to see official warnings and shelters.",
        "next_action": "choose_district",
        "coverage_bbox": {"min_lat": min_lat, "max_lat": max_lat, "min_lon": min_lon, "max_lon": max_lon},
        "location": selected_location(latitude, longitude),
        "current": None,
        "forecast": [],
        "prediction_status": "not_available",
    }


def selected_location(latitude: float, longitude: float) -> dict:
    return {
        "name": "Selected coordinates",
        "latitude": latitude, "longitude": longitude,
        "source_url": None, "source": "user_selected_wgs84_coordinates",
        "administrative_identity_status": "not_verified",
    }


async def fetch_point_weather(client: httpx.AsyncClient, latitude: float, longitude: float) -> dict:
    """Use one bounded provider call; preserve requested and provider-grid positions."""
    try:
        latitude = number(latitude, minimum=-90, maximum=90)
        longitude = number(longitude, minimum=-180, maximum=180)
        if latitude is None or longitude is None:
            raise ValueError("Both coordinates required")
        if not in_karnataka_bbox(latitude, longitude):
            raise OutsideCoverageError("Point is outside Karnataka coverage")
        params = {**PARAMS, "latitude": latitude, "longitude": longitude}
        body = await fetch_weather(client, params)
        if any(value is None for value in body["grid_location"].values()):
            raise ValueError("Provider grid coordinates unavailable")
        return {**body, "location": selected_location(latitude, longitude),
                "prediction_status": "not_available",
                "prediction_message": "Flood prediction target and label methodology are not yet validated."}
    except OutsideCoverageError:
        raise
    except (ValueError, KeyError, TypeError, OverflowError) as exc:
        raise WeatherUnavailable(f"Weather provider returned incomplete or invalid data: {exc}", kind="invalid_response") from exc
