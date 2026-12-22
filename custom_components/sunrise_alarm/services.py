"""Actions of the Sunrise Alarm integration. All of them target the alarm's switch."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import service

from .const import (
    CONF_DURATION,
    CONF_HOLD_MINUTES,
    CONF_MAX_BRIGHTNESS,
    CONF_PROFILE,
    CONF_SNOOZE_MINUTES,
    DOMAIN,
    FEATURE_ALARM,
    WEEKDAYS,
)
from .sunrise import PROFILES


def _number(low: float, high: float) -> vol.All:
    return vol.All(vol.Coerce(float), vol.Range(min=low, max=high))


SERVICES: dict[str, dict | None] = {
    "start": {vol.Optional("duration"): _number(0.1, 180)},
    "stop": None,
    "snooze": {vol.Optional("minutes"): _number(0.1, 180)},
    "set_tomorrow": {
        vol.Optional("enabled", default=True): cv.boolean,
        vol.Optional("time"): cv.time,
    },
    "reset_tomorrow": None,
    "pause": {vol.Required("until"): cv.date},
    "resume": None,
    "save_schedule": {
        vol.Optional("schedule_id"): cv.string,
        vol.Optional("name"): vol.All(cv.string, vol.Strip, vol.Length(min=1)),
        vol.Optional("time"): cv.time,
        vol.Optional("days"): vol.All(cv.ensure_list, [vol.In(WEEKDAYS)]),
        vol.Optional("enabled"): cv.boolean,
    },
    "delete_schedule": {vol.Required("schedule_id"): cv.string},
    "configure": {
        vol.Optional(CONF_DURATION): _number(0.5, 180),
        vol.Optional(CONF_MAX_BRIGHTNESS): _number(1, 100),
        vol.Optional(CONF_PROFILE): vol.In(PROFILES),
        vol.Optional(CONF_HOLD_MINUTES): _number(0, 180),
        vol.Optional(CONF_SNOOZE_MINUTES): _number(1, 60),
    },
}


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    for name, schema in SERVICES.items():
        service.async_register_platform_entity_service(
            hass,
            DOMAIN,
            name,
            entity_domain=SWITCH_DOMAIN,
            schema=schema,
            func=f"async_service_{name}",
            required_features=[FEATURE_ALARM],
        )
