"""
ingestion/normalizer.py
Converts raw Open-Meteo API responses into InnoVista's internal event schema.
One normalized event is produced per city per pipeline run.
All downstream modules (validator, loader, drift detector) work only
against this schema — they never see raw API structure.
Internal event schema:
    {
        "event_id":        str   (UUID4),
        "source":          str   ("open_meteo"),
        "city":            str,
        "latitude":        float | None,
        "longitude":       float | None,
        "event_timestamp": str   (ISO 8601 UTC),
        "temperature":     float | None,
        "humidity":        float | None,
        "wind_speed":      float | None,
        "pressure":        float | None,
        "precipitation":   float | None,
        "ingestion_time":  str   (ISO 8601 UTC),
    }
"""

from datetime import datetime, timezone
from app.constants import SOURCE_NAME
from app.logger import get_logger
from app.utils import generate_event_id, utc_now_iso, safe_float, parse_iso_datetime

logger = get_logger(__name__)
# Open-Meteo API field names → InnoVista internal field names
_FIELD_MAP = {
    "temperature_2m":       "temperature",
    "relative_humidity_2m": "humidity",
    "wind_speed_10m":       "wind_speed",
    "surface_pressure":     "pressure",
    "precipitation":        "precipitation",
}

def _get_closest_hour_index(hourly: dict) -> int | None:
    times = hourly.get("time")
    if not times or not isinstance(times, list):
        logger.warning("No valid 'time' array in Open-Meteo hourly response")
        return None

    parsed_times: list[datetime | None] = []
    for raw_time in times:
        try:
            parsed_times.append(parse_iso_datetime(str(raw_time)))
        except (ValueError, TypeError) as e:
            logger.warning(f"Failed to parse hourly timestamp '{raw_time}': {e}")
            parsed_times.append(None)

    valid_indices = [i for i, dt in enumerate(parsed_times) if dt is not None]
    if not valid_indices:
        logger.warning("No parseable timestamps found in Open-Meteo hourly response")
        return None

    now_utc = datetime.now(timezone.utc)
    closest_idx = min(
        valid_indices,
        key=lambda i: abs((parsed_times[i] - now_utc).total_seconds())
    )
    return closest_idx

def _extract_hour_value(hourly: dict, api_field: str, idx: int | None) -> float | None:

    if idx is None:
        return None

    values = hourly.get(api_field)
    if not values or not isinstance(values, list):
        logger.debug(f"Field '{api_field}' missing or not a list in hourly response")
        return None

    if idx >= len(values):
        logger.warning(f"Index {idx} out of range for field '{api_field}' (len={len(values)})")
        return None

    return safe_float(values[idx])

def _extract_event_timestamp(times: list, idx: int | None) -> str | None:
    if idx is None or not times or idx >= len(times):
        return None

    raw_time = times[idx]
    try:
        dt = parse_iso_datetime(str(raw_time))
        return dt.isoformat()
    except (ValueError, TypeError) as e:
        logger.warning(f"Failed to parse event timestamp '{raw_time}': {e}")
        return None


def normalize(city_cfg: dict, raw: dict) -> dict:
    hourly       = raw.get("hourly", {})
    city_name    = city_cfg.get("city", "unknown")
    ingestion_ts = utc_now_iso()
    times        = hourly.get("time", [])

    closest_idx = _get_closest_hour_index(hourly)

    # Extract all weather fields at the closest hourly index
    weather_values: dict[str, float | None] = {}
    for api_field, internal_field in _FIELD_MAP.items():
        weather_values[internal_field] = _extract_hour_value(hourly, api_field, closest_idx)

    # Warn if all weather values came back None — likely an API structure issue
    all_none = all(v is None for v in weather_values.values())
    if all_none:
        logger.warning(
            f"All weather values are None for {city_name} at index {closest_idx}. "
            f"API response may be malformed or missing data for this hour."
        )

    event_timestamp = _extract_event_timestamp(times, closest_idx)

    event = {
        "event_id":        generate_event_id(),
        "source":          SOURCE_NAME,
        "city":            city_name,
        "latitude":        safe_float(city_cfg.get("latitude")),
        "longitude":       safe_float(city_cfg.get("longitude")),
        "event_timestamp": event_timestamp,
        "temperature":     weather_values.get("temperature"),
        "humidity":        weather_values.get("humidity"),
        "wind_speed":      weather_values.get("wind_speed"),
        "pressure":        weather_values.get("pressure"),
        "precipitation":   weather_values.get("precipitation"),
        "ingestion_time":  ingestion_ts,
    }

    logger.debug(
        f"Normalized event for {city_name} — "
        f"timestamp={event['event_timestamp']}, "
        f"temp={event['temperature']}°C, "
        f"humidity={event['humidity']}%, "
        f"wind={event['wind_speed']}km/h"
    )
    return event

def normalize_all(fetch_results: list[dict]) -> list[dict]:
    events: list[dict] = []

    for result in fetch_results:
        city_cfg = result.get("city_cfg", {})
        raw      = result.get("raw", {})
        city     = city_cfg.get("city", "unknown")

        try:
            event = normalize(city_cfg, raw)
            events.append(event)
        except Exception as e:
            logger.error(f"Normalization failed for {city}: {e}")

    logger.info(f"Normalized {len(events)}/{len(fetch_results)} events")
    return events