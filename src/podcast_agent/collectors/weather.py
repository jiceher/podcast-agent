import httpx

from ..config import Config
from ..models import DayForecast, Location, Weather

URL = "https://api.open-meteo.com/v1/forecast"

WMO_FR = {
    0: "ciel dégagé", 1: "plutôt dégagé", 2: "partiellement nuageux", 3: "couvert",
    45: "brouillard", 48: "brouillard givrant",
    51: "bruine légère", 53: "bruine", 55: "bruine dense",
    56: "bruine verglaçante", 57: "bruine verglaçante dense",
    61: "pluie légère", 63: "pluie", 65: "pluie forte",
    66: "pluie verglaçante", 67: "pluie verglaçante forte",
    71: "neige légère", 73: "neige", 75: "neige forte", 77: "grains de neige",
    80: "averses légères", 81: "averses", 82: "averses violentes",
    85: "averses de neige", 86: "fortes averses de neige",
    95: "orage", 96: "orage avec grêle", 99: "orage violent avec grêle",
}


async def collect_weather(cfg: Config, loc: Location, client: httpx.AsyncClient) -> Weather:
    r = await client.get(
        URL,
        params={
            "latitude": loc.latitude,
            "longitude": loc.longitude,
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,"
            "precipitation_probability_max,wind_speed_10m_max",
            "timezone": cfg.timezone,
            "forecast_days": 7,
        },
    )
    r.raise_for_status()
    d = r.json()["daily"]
    days = [
        DayForecast(
            date=d["time"][i],
            weather_code=d["weather_code"][i],
            description=WMO_FR.get(d["weather_code"][i], "météo variable"),
            temp_min=d["temperature_2m_min"][i],
            temp_max=d["temperature_2m_max"][i],
            precipitation_mm=d["precipitation_sum"][i] or 0,
            precipitation_probability=d["precipitation_probability_max"][i] or 0,
            wind_max_kmh=d["wind_speed_10m_max"][i] or 0,
        )
        for i in range(len(d["time"]))
    ]
    return Weather(city=loc.city, days=days)
