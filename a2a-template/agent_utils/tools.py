from typing import Dict, Any, Optional
from langchain.tools import tool
import logging
import openmeteo_requests
import pandas as pd
import requests_cache
from retry_requests import retry

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Define a tool to get weather forecast
@tool(return_direct=True)
def get_weather_forecast(city: str) -> Dict[str, Any]:
    """Get the weather forecast for a given city."""

    logger.info(f"Fetching weather forecast for city: {city}")

    city_coordinates = {
        "Chicago": [41.85, -87.65],
        "New York": [40.71, -74.01],
        "Tokyo": [35.68, 139.76],
        "Los Angeles": [34.05, -118.24],
        "London": [51.51, -0.13],
        "Paris": [48.85, 2.35],
        "Sydney": [-33.87, 151.21],
        "Sao Paulo": [-23.55, -46.63],
        "Cape Town": [-33.93, 18.42],
        "New Delhi": [28.61, 77.20]
    }

    if city not in city_coordinates:
        return {"error": "City not found in coordinates list."}
    
    latitude, longitude = city_coordinates[city]
    logger.info(f"Coordinates for {city}: Latitude {latitude} °N, Longitude {longitude} °E")

    # Setup request session with caching and retries
    cache_session = requests_cache.CachedSession('.cache', expire_after = 3600)
    retry_session = retry(cache_session, retries = 5, backoff_factor = 0.2)
    openmeteo = openmeteo_requests.Client(session = retry_session)

    params = {
        "latitude": latitude,
        "longitude": longitude,
        "daily": ["weather_code", "temperature_2m_max", "temperature_2m_min", "temperature_2m_mean", "apparent_temperature_mean", "precipitation_probability_max"],
    }
    url = "https://api.open-meteo.com/v1/forecast"

    # Make the API request to Open-Meteo
    responses = openmeteo.weather_api(url, params=params)
    response = responses[0]
    
    # Process daily data. The order of variables needs to be the same as requested.
    daily = response.Daily()
    daily_weather_code = daily.Variables(0).ValuesAsNumpy()
    daily_temperature_2m_max = daily.Variables(1).ValuesAsNumpy()
    daily_temperature_2m_min = daily.Variables(2).ValuesAsNumpy()
    daily_temperature_2m_mean = daily.Variables(3).ValuesAsNumpy()
    daily_apparent_temperature_mean = daily.Variables(4).ValuesAsNumpy()
    daily_precipitation_probability_max = daily.Variables(5).ValuesAsNumpy()

    daily_data = {"date": pd.date_range(
        start = pd.to_datetime(daily.Time(), unit = "s", utc = True),
        end =  pd.to_datetime(daily.TimeEnd(), unit = "s", utc = True),
        freq = pd.Timedelta(seconds = daily.Interval()),
        inclusive = "left"
    )}
    
    weather_codes = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail"}

    daily_data["weather_code"] = daily_weather_code
    daily_data["weather_description"] = [weather_codes.get(code, "Unknown") for code in daily_weather_code]
    daily_data["max_temperature"] = daily_temperature_2m_max
    daily_data["min_temperature"] = daily_temperature_2m_min
    daily_data["avg_temperature"] = daily_temperature_2m_mean
    daily_data["avg_apparent_temperature"] = daily_apparent_temperature_mean
    daily_data["precipitation_probability"] = daily_precipitation_probability_max
    
    df = pd.DataFrame(daily_data)
    logger.info("Weather Data:")
    logger.info(df.head(10))

    return daily_data

weather_tools = [get_weather_forecast]

# if __name__ == "__main__":
#     city = "New York"
#     forecast = get_weather_forecast(city)
#     print(forecast)
