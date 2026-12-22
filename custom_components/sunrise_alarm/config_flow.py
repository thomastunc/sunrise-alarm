"""Config and options flow for Sunrise Alarm."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import schedules_from_days
from .alarm import SunriseAlarmConfigEntry
from .const import (
    CONF_ADAPTIVE_LIGHTING,
    CONF_DAYS,
    CONF_DURATION,
    CONF_ENABLED,
    CONF_END_ACTIONS,
    CONF_HOLD_MINUTES,
    CONF_LIGHTS,
    CONF_MAX_BRIGHTNESS,
    CONF_NAME,
    CONF_OVERRIDE,
    CONF_PAUSED_UNTIL,
    CONF_PROFILE,
    CONF_SCHEDULES,
    CONF_SNOOZE_MINUTES,
    CONF_START_ACTIONS,
    CONF_WAKE_TIME,
    DEFAULT_DAYS,
    DEFAULT_NAME,
    DEFAULT_WAKE_TIME,
    DOMAIN,
    SETTINGS,
    WEEKDAYS,
)
from .sunrise import PROFILES

# Not on the form: these belong to the dialog, the entities and the actions.
KEPT = (CONF_ENABLED, CONF_SCHEDULES, CONF_OVERRIDE, CONF_PAUSED_UNTIL)

LIGHTS = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="light", multiple=True)
)


def _number(low: float, high: float, step: float, unit: str) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=low, max=high, step=step, unit_of_measurement=unit
        )
    )


def _select(key: str, options: list[str], multiple: bool) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            translation_key=key,
            multiple=multiple,
            mode=selector.SelectSelectorMode.LIST,
        )
    )


SETTINGS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_DURATION, default=SETTINGS[CONF_DURATION]): _number(
            0.5, 180, 0.5, "min"
        ),
        vol.Required(
            CONF_MAX_BRIGHTNESS, default=SETTINGS[CONF_MAX_BRIGHTNESS]
        ): _number(1, 100, 1, "%"),
        vol.Required(CONF_PROFILE, default=SETTINGS[CONF_PROFILE]): _select(
            CONF_PROFILE, list(PROFILES), multiple=False
        ),
        vol.Required(CONF_HOLD_MINUTES, default=SETTINGS[CONF_HOLD_MINUTES]): _number(
            0, 180, 1, "min"
        ),
        vol.Required(
            CONF_SNOOZE_MINUTES, default=SETTINGS[CONF_SNOOZE_MINUTES]
        ): _number(1, 60, 1, "min"),
        vol.Required(CONF_ADAPTIVE_LIGHTING, default=True): selector.BooleanSelector(),
        vol.Optional(CONF_START_ACTIONS): selector.ActionSelector(),
        vol.Optional(CONF_END_ACTIONS): selector.ActionSelector(),
    }
)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME, default=DEFAULT_NAME): selector.TextSelector(),
        vol.Required(CONF_LIGHTS): LIGHTS,
        vol.Required(
            CONF_WAKE_TIME, default=DEFAULT_WAKE_TIME
        ): selector.TimeSelector(),
        vol.Required(CONF_DAYS, default=DEFAULT_DAYS): _select(
            CONF_DAYS, list(WEEKDAYS), multiple=True
        ),
    }
).extend(SETTINGS_SCHEMA.schema)

OPTIONS_SCHEMA = vol.Schema({vol.Required(CONF_LIGHTS): LIGHTS}).extend(
    SETTINGS_SCHEMA.schema
)


class SunriseAlarmConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the initial configuration."""

    VERSION = 2

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set up the alarm with its first schedule."""
        if user_input is not None:
            options = {**user_input}
            name = options.pop(CONF_NAME)
            wake = options.pop(CONF_WAKE_TIME)
            days = options.pop(CONF_DAYS)
            options[CONF_SCHEDULES] = schedules_from_days(
                dict.fromkeys(days, wake), self.hass.config.language
            )
            return self.async_create_entry(
                title=name, data={CONF_NAME: name}, options=options
            )
        return self.async_show_form(step_id="user", data_schema=USER_SCHEMA)

    @staticmethod
    @callback
    def async_get_options_flow(entry: SunriseAlarmConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return SunriseAlarmOptionsFlow()


class SunriseAlarmOptionsFlow(OptionsFlow):
    """Change the lights and the sunrise of an existing alarm."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the settings."""
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            keep = {key: current[key] for key in KEPT if key in current}
            return self.async_create_entry(data={**user_input, **keep})
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(OPTIONS_SCHEMA, current),
        )
