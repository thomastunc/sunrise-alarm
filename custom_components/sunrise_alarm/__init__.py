"""Sunrise Alarm: turns Home Assistant lights into a wake-up light."""

from __future__ import annotations

import hashlib
import logging
import uuid
from pathlib import Path
from typing import Any

from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .alarm import STORAGE_VERSION, SunriseAlarm, SunriseAlarmConfigEntry, storage_key
from .const import (
    CONF_DAYS,
    CONF_SCHEDULE,
    CONF_SCHEDULES,
    CONF_WAKE_TIME,
    DEFAULT_DAYS,
    DEFAULT_WAKE_TIME,
    DOMAIN,
    WEEKDAYS,
)
from .services import async_setup_services

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [Platform.BUTTON, Platform.SENSOR, Platform.SWITCH]
CARD_URL = f"/{DOMAIN}/sunrise-alarm-card.js"
CARD_FILE = Path(__file__).parent / "www" / "sunrise-alarm-card.js"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the services and the dashboard card."""
    async_setup_services(hass)
    await _async_register_card(hass)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: SunriseAlarmConfigEntry
) -> bool:
    """Set up a sunrise alarm from a config entry."""
    alarm = SunriseAlarm(hass, entry)
    await alarm.async_load()
    entry.runtime_data = alarm
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(alarm.async_start())
    entry.async_on_unload(entry.add_update_listener(_async_updated))
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: SunriseAlarmConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(
    hass: HomeAssistant, entry: SunriseAlarmConfigEntry
) -> None:
    """Forget the stored state of a deleted alarm."""
    await Store(hass, STORAGE_VERSION, storage_key(entry.entry_id)).async_remove()


async def _async_updated(hass: HomeAssistant, entry: SunriseAlarmConfigEntry) -> None:
    """Options are read live, so nothing reloads and a sunrise carries on."""
    await entry.runtime_data.async_config_changed()


async def async_migrate_entry(
    hass: HomeAssistant, entry: SunriseAlarmConfigEntry
) -> bool:
    """Turn the wake time per weekday of version 1 into schedules."""
    if entry.version > 2:
        return False
    if entry.version == 1:
        data, options = dict(entry.data), dict(entry.options)
        merged = {**data, **options}
        if CONF_SCHEDULE in merged:
            per_day = merged[CONF_SCHEDULE]
        else:  # before 0.3: one time on a set of days
            wake = merged.get(CONF_WAKE_TIME, DEFAULT_WAKE_TIME)
            per_day = dict.fromkeys(merged.get(CONF_DAYS, DEFAULT_DAYS), wake)
        for old in (data, options):
            for key in (CONF_SCHEDULE, CONF_WAKE_TIME, CONF_DAYS):
                old.pop(key, None)
        options[CONF_SCHEDULES] = schedules_from_days(per_day, hass.config.language)
        hass.config_entries.async_update_entry(
            entry, data=data, options=options, version=2
        )
    return True


_NAMES = {
    "en": {"week": "Weekdays", "weekend": "Weekend", "all": "Every day", "n": "Alarm"},
    "nl": {"week": "Werkdagen", "weekend": "Weekend", "all": "Elke dag", "n": "Wekker"},
}


def schedule_name(days: list[str], language: str, number: int = 1) -> str:
    """Name a schedule after its days."""
    names = _NAMES.get(language.split("-")[0], _NAMES["en"])
    match sorted(WEEKDAYS[day] for day in days):
        case [0, 1, 2, 3, 4, 5, 6]:
            return names["all"]
        case [0, 1, 2, 3, 4]:
            return names["week"]
        case [5, 6]:
            return names["weekend"]
    return f"{names['n']} {number}"


def new_schedule(
    wake: str,
    days: list[str],
    language: str,
    number: int = 1,
    name: str = "",
    enabled: bool = True,
) -> dict[str, Any]:
    """Return a schedule as it is stored, named after its days by default."""
    return {
        "id": uuid.uuid4().hex[:8],
        "name": name or schedule_name(days, language, number),
        "time": wake,
        "days": sorted(set(days), key=WEEKDAYS.__getitem__),
        "enabled": enabled,
    }


def schedules_from_days(per_day: dict[str, str], language: str) -> list[dict]:
    """Group the days that share a wake time into one schedule each."""
    by_time: dict[str, list[str]] = {}
    for day in WEEKDAYS:
        if day in per_day:
            by_time.setdefault(per_day[day], []).append(day)
    return [
        new_schedule(wake, days, language, number)
        for number, (wake, days) in enumerate(by_time.items(), start=1)
    ]


async def _async_register_card(hass: HomeAssistant) -> None:
    """Serve the dashboard card and load it, so users add no resource."""
    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(CARD_URL, str(CARD_FILE), cache_headers=False)]
        )
        # A hash in the URL, so browsers load a new version right after an update.
        digest = await hass.async_add_executor_job(
            lambda: hashlib.sha256(CARD_FILE.read_bytes()).hexdigest()[:12]
        )
        add_extra_js_url(hass, f"{CARD_URL}?v={digest}")
    except Exception:
        # The alarm itself has to work without its card.
        _LOGGER.warning("Dashboard card not registered", exc_info=True)
