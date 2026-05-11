"""
ingestion/fetch_api.py
Responsible for one thing only: call the Open-Meteo API and return raw JSON.
No normalization, no validation, no storage — just HTTP and raw data.
"""

import time
import requests
from requests.exceptions import RequestException

from app.config import get_settings
from app.constants import (
    CITY_CONFIGS,
    OPEN_METEO_HOURLY_PARAMS,
    REQUEST_TIMEOUT_SECONDS,
    MAX_FETCH_RETRIES,
)
from app.logger import get_logger

logger = get_logger(__name__)
def _build_params(city_cfg: dict) -> dict:
    return {
        "latitude":      city_cfg["latitude"],
        "longitude":     city_cfg["longitude"],
        "hourly":        ",".join(OPEN_METEO_HOURLY_PARAMS),
        "timezone":      "UTC",
        "forecast_days": 1,   # today only — keeps response small
    }

def fetch_city(city_cfg: dict) -> dict | None:
    settings  = get_settings()
    base_url  = settings.api.open_meteo_base_url
    params    = _build_params(city_cfg)
    city_name = city_cfg["city"]

    logger.debug(
        f"Fetching Open-Meteo for {city_name} "
        f"(lat={city_cfg['latitude']}, lon={city_cfg['longitude']})"
    )

    last_error = None

    for attempt in range(1, MAX_FETCH_RETRIES + 1):
        try:
            response = requests.get(base_url, params=params, timeout=REQUEST_TIMEOUT_SECONDS)
            response.raise_for_status()
            data = response.json()

            # Open-Meteo signals API-level errors inside a 200 response
            if "error" in data:
                logger.error(
                    f"Open-Meteo returned error for {city_name}: "
                    f"{data.get('reason', data)}"
                )
                return None   # API error — retrying won't help

            if "hourly" not in data:
                logger.error(
                    f"Unexpected Open-Meteo response for {city_name} — "
                    f"missing 'hourly' key. Response keys: {list(data.keys())}"
                )
                return None   # Structural error — retrying won't help

            if attempt > 1:
                logger.info(f"Fetch succeeded for {city_name} on attempt {attempt}")
            else:
                logger.debug(f"Successfully fetched data for {city_name}")

            return data

        except requests.exceptions.Timeout as e:
            last_error = f"Timeout (>{REQUEST_TIMEOUT_SECONDS}s)"
        except requests.exceptions.HTTPError as e:
            # Guard against e.response being None in edge cases
            status = e.response.status_code if e.response is not None else "unknown"
            last_error = f"HTTP {status}: {e}"
            if e.response is not None and 400 <= e.response.status_code < 500:
                logger.error(f"Client error for {city_name}: {last_error} — not retrying")
                return None   # 4xx errors won't improve with retries
        except requests.exceptions.ConnectionError as e:
            last_error = f"Connection error: {e}"
        except RequestException as e:
            last_error = f"Request failed: {e}"

        if attempt < MAX_FETCH_RETRIES:
            wait = attempt * 2   # 2s, 4s backoff
            logger.warning(
                f"Fetch attempt {attempt}/{MAX_FETCH_RETRIES} failed for "
                f"{city_name}: {last_error} — retrying in {wait}s"
            )
            time.sleep(wait)

    logger.error(
        f"All {MAX_FETCH_RETRIES} fetch attempts failed for {city_name}: {last_error}"
    )
    return None


def fetch_all_cities() -> list[dict]:
    results: list[dict] = []
    failed:  list[str]  = []

    logger.info(f"Fetching Open-Meteo for {len(CITY_CONFIGS)} cities...")

    for city_cfg in CITY_CONFIGS:
        raw = fetch_city(city_cfg)

        if raw is None:
            failed.append(city_cfg["city"])
            continue

        results.append({
            "city_cfg": city_cfg,
            "raw":      raw,
        })

    if not results:
        logger.error(
            f"All {len(CITY_CONFIGS)} city fetches failed — pipeline will abort. "
            f"Failed: {failed}"
        )
    else:
        logger.info(
            f"Fetch complete — {len(results)} succeeded, {len(failed)} failed"
            + (f" | Failed: {failed}" if failed else "")
        )

    return results