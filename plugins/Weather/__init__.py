import asyncio
from datetime import datetime

import aiohttp
from pyrogram.types import Message as M

from utils import *


GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

WEATHER_CODES = {
    0: "ясно", 1: "преимущественно ясно", 2: "переменная облачность", 3: "пасмурно",
    45: "туман", 48: "изморозь", 51: "слабая морось", 53: "морось", 55: "сильная морось",
    56: "слабая ледяная морось", 57: "сильная ледяная морось", 61: "небольшой дождь",
    63: "дождь", 65: "сильный дождь", 66: "слабый ледяной дождь", 67: "сильный ледяной дождь",
    71: "небольшой снег", 73: "снег", 75: "сильный снег", 77: "снежные зёрна",
    80: "небольшие ливни", 81: "ливни", 82: "сильные ливни", 85: "небольшой снегопад",
    86: "сильный снегопад", 95: "гроза", 96: "гроза с небольшим градом", 99: "гроза с сильным градом",
}


def _value(value, suffix=""):
    return "—" if value is None else f"{value}{suffix}"


def _wind_direction(degrees):
    if degrees is None:
        return "—"
    directions = ("С", "СВ", "В", "ЮВ", "Ю", "ЮЗ", "З", "СЗ")
    return directions[round(degrees / 45) % 8]


async def _get_json(session, url, params):
    async with session.get(url, params=params) as response:
        response.raise_for_status()
        return await response.json()


async def _find_city(session, query):
    data = await _get_json(session, GEOCODING_URL, {
        "name": query, "count": 10, "language": "ru", "format": "json"
    })
    results = data.get("results") or []
    if not results:
        return None

    query_normalized = query.casefold().strip()
    return next(
        (result for result in results
         if result.get("name", "").casefold() == query_normalized),
        results[0],
    )


async def _get_weather(session, location):
    return await _get_json(session, FORECAST_URL, {
        "latitude": location["latitude"],
        "longitude": location["longitude"],
        "current": (
            "temperature_2m,relative_humidity_2m,apparent_temperature,"
            "precipitation,weather_code,wind_speed_10m,wind_direction_10m,"
            "surface_pressure"
        ),
        "timezone": "auto",
        "temperature_unit": "celsius",
        "wind_speed_unit": "kmh",
        "precipitation_unit": "mm",
    })


def _location_name(location):
    parts = [location.get("name")]
    for key in ("admin1", "country"):
        value = location.get(key)
        if value and value not in parts:
            parts.append(value)
    return ", ".join(filter(None, parts))


def _format_local_time(value):
    if not value:
        return "—"
    try:
        return datetime.fromisoformat(value).strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return value


async def main(app: Client, mod: Module):
    cmd = mod.cmd

    @cmd("wt")
    async def _wt(_, msg: M):
        query = " ".join(msg.command[1:]).strip()
        if not query:
            return await msg.edit(
                f"{emoji(5465665476971471368, '❌')} Укажи город: "
                f"{code(f'{Config.PREFIX}wt Москва')}"
            )

        await msg.edit(f"{emoji(5821116867309210830, '⏳')} Ищу город и погоду...")

        try:
            timeout = aiohttp.ClientTimeout(total=15)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                location = await _find_city(session, query)
                if location is None:
                    return await msg.edit(
                        f"{emoji(5465665476971471368, '❌')} Город не найден: {b(query)}"
                    )
                weather = await _get_weather(session, location)

            current = weather.get("current") or {}
            units = weather.get("current_units") or {}
            condition = WEATHER_CODES.get(current.get("weather_code"), "неизвестные условия")
            temperature_unit = units.get("temperature_2m", "°C")
            text = (
                f"🌤 <b>Погода в {_location_name(location)}</b>\n"
                f"🕒 Местное время: {b(_format_local_time(current.get('time')))}\n\n"
                f"{condition.capitalize()}\n"
                f"🌡 Температура: {b(_value(current.get('temperature_2m'), temperature_unit))}\n"
                f"🤝 Ощущается как: {b(_value(current.get('apparent_temperature'), temperature_unit))}\n"
                f"💧 Влажность: {b(_value(current.get('relative_humidity_2m'), '%'))}\n"
                f"🌧 Осадки: {b(_value(current.get('precipitation'), ' мм'))}\n"
                f"💨 Ветер: {b(_wind_direction(current.get('wind_direction_10m')))}, "
                f"{b(_value(current.get('wind_speed_10m'), ' км/ч'))}\n"
                f"📊 Давление: {b(_value(current.get('surface_pressure'), ' гПа'))}\n"
                f"🌍 Часовой пояс: {b(weather.get('timezone', '—'))}"
            )
            return await msg.edit(text)
        except (aiohttp.ClientError, asyncio.TimeoutError) as error:
            mod.logger.error("Weather request failed", exc_info=True)
            return await msg.edit(
                f"{emoji(5465665476971471368, '❌')} Не удалось получить погоду: "
                f"{b(error.__class__.__name__)}"
            )
