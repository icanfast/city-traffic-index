import gzip
import json
from datetime import datetime, timezone

import requests
from botocore.exceptions import ClientError
from requests.adapters import HTTPAdapter
from urllib3.util import Retry


FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CURRENT_FIELDS = "temperature_2m,precipitation,snowfall"
FORECAST_FIELDS = f"{CURRENT_FIELDS},precipitation_probability"
REQUEST_PARAMS = {
    "latitude": 44.82,
    "longitude": 20.45,
    "timezone": "GMT",
    "timeformat": "unixtime",
    "current": CURRENT_FIELDS,
    "hourly": FORECAST_FIELDS,
    "past_hours": 2,
    "forecast_hours": 6,
}
PROBES = {
    "centre": (44.82, 20.45),
    "bezanijska-kosa": (44.819, 20.374),
    "borca": (44.873, 20.455),
    "kumodraz": (44.758, 20.501),
}
PROBE_REQUEST_PARAMS = {
    **REQUEST_PARAMS,
    "latitude": ",".join(str(latitude) for latitude, _ in PROBES.values()),
    "longitude": ",".join(str(longitude) for _, longitude in PROBES.values()),
    "current": f"{CURRENT_FIELDS},snow_depth",
    "hourly": f"{FORECAST_FIELDS},snow_depth",
}


def archived(s3, bucket, key):
    try:
        s3.head_object(Bucket=bucket, Key=key)
    except ClientError as error:
        if error.response["ResponseMetadata"]["HTTPStatusCode"] != 404:
            raise
        return False
    return True


def fetch_weather(params):
    with requests.Session() as session:
        retries = Retry(total=1, connect=1, read=1, status=0)
        session.mount("https://", HTTPAdapter(max_retries=retries))
        response = session.get(FORECAST_URL, params=params, timeout=(5, 20))
        fetched_at = datetime.now(timezone.utc)
        response.raise_for_status()
        return response.json(), fetched_at


def validate_weather(weather, params):
    if not isinstance(weather, dict):
        raise ValueError("Expected an Open-Meteo forecast object.")
    current = weather.get("current")
    hourly = weather.get("hourly")
    if not isinstance(current, dict) or not isinstance(hourly, dict):
        raise ValueError("Open-Meteo response is missing current or hourly weather.")
    times = hourly.get("time")
    if not isinstance(times, list) or not times or not isinstance(current.get("time"), int):
        raise ValueError("Open-Meteo response is missing weather timestamps.")
    if any(field not in current for field in params["current"].split(",")) or any(
        not isinstance(hourly.get(field), list) or len(hourly[field]) != len(times)
        for field in params["hourly"].split(",")
    ):
        raise ValueError("Open-Meteo response is missing weather fields or timestamps.")


def save_weather(s3, bucket, key, capture):
    try:
        s3.put_object(
            Bucket=bucket,
            Key=key,
            Body=gzip.compress(json.dumps(capture, separators=(",", ":")).encode("utf-8")),
            ContentType="application/json",
            ContentEncoding="gzip",
            IfNoneMatch="*",
        )
    except ClientError as error:
        if error.response["ResponseMetadata"]["HTTPStatusCode"] != 412:
            raise
        print(f"Already archived by another run: {key}")
    else:
        print(f"Uploaded: {key}")


def collect_belgrade_weather(s3, bucket):
    """Archive the first successful forecast fetched in each UTC hour."""
    hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    key = f"weather/open-meteo/belgrade/{hour:%Y-%m-%d}/{hour:%Y-%m-%dT%H-00-00Z}.json.gz"
    if archived(s3, bucket, key):
        print("Belgrade weather is already archived for this hour.")
        return
    weather, fetched_at = fetch_weather(REQUEST_PARAMS)
    validate_weather(weather, REQUEST_PARAMS)
    save_weather(s3, bucket, key, {
        "schema_version": 1,
        "provider": "open-meteo",
        "city": "belgrade",
        "fetched_at_utc": fetched_at.isoformat(),
        "request": REQUEST_PARAMS,
        "response": weather,
    })


def collect_belgrade_probes(s3, bucket):
    """Archive snow and other weather for review, in one batch per UTC hour."""
    hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    key = f"weather/open-meteo/belgrade-probes/v1/{hour:%Y-%m-%d}/{hour:%Y-%m-%dT%H-00-00Z}.json.gz"
    if archived(s3, bucket, key):
        print("Belgrade weather probes are already archived for this hour.")
        return
    readings, fetched_at = fetch_weather(PROBE_REQUEST_PARAMS)
    if not isinstance(readings, list) or len(readings) != len(PROBES):
        raise ValueError("Open-Meteo response is missing probe locations.")
    probes = {}
    for index, ((name, (latitude, longitude)), weather) in enumerate(zip(PROBES.items(), readings)):
        validate_weather(weather, PROBE_REQUEST_PARAMS)
        if weather.get("location_id", 0) != index:
            raise ValueError("Unexpected Open-Meteo probe ordering.")
        probes[name] = {"latitude": latitude, "longitude": longitude, "response": weather}
    save_weather(s3, bucket, key, {
        "schema_version": 1,
        "provider": "open-meteo",
        "city": "belgrade",
        "fetched_at_utc": fetched_at.isoformat(),
        "request": PROBE_REQUEST_PARAMS,
        "probes": probes,
    })
