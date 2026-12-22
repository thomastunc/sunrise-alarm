"""Config and options flow for Sunrise Alarm."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import new_schedule, schedules_from_days
from .alarm import SunriseAlarmConfigEntry
from .const import (
    CONF_ADAPTIVE_LIGHTING,
    CONF_CONDITIONS,
    CONF_DAYS,
    CONF_DELETE,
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
    CONF_SCHEDULE,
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


class ConditionSelector(selector.ConditionSelector):
    """The condition editor, keeping what was entered.

    Home Assistant's own returns parsed templates and durations, which cannot be
    stored. They are parsed again when the alarm looks at them.
    """

    def __call__(self, data: Any) -> Any:
        """Validate the conditions."""
        super().__call__(deepcopy(data))
        return data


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
        vol.Optional(CONF_CONDITIONS): ConditionSelector(),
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

SCHEDULE_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_NAME): selector.TextSelector(),
        vol.Required(
            CONF_WAKE_TIME, default=DEFAULT_WAKE_TIME
        ): selector.TimeSelector(),
        vol.Required(CONF_DAYS, default=DEFAULT_DAYS): _select(
            CONF_DAYS, list(WEEKDAYS), multiple=True
        ),
        vol.Required(CONF_ENABLED, default=True): selector.BooleanSelector(),
    }
)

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
    """Change the lights, the sunrise and the schedules of an existing alarm."""

    _schedule_id: str

    @property
    def _current(self) -> dict[str, Any]:
        return {**self.config_entry.data, **self.config_entry.options}

    @property
    def _schedules(self) -> list[dict[str, Any]]:
        return [dict(schedule) for schedule in self._current.get(CONF_SCHEDULES, [])]

    def _save_schedules(self, schedules: list[dict[str, Any]]) -> ConfigFlowResult:
        return self.async_create_entry(
            data={**self.config_entry.options, CONF_SCHEDULES: schedules}
        )

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose what to change."""
        steps = ["schedules", "add_schedule", "settings"]
        return self.async_show_menu(
            step_id="init", menu_options=steps if self._schedules else steps[1:]
        )

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the lights and the sunrise."""
        current = self._current
        if user_input is not None:
            keep = {key: current[key] for key in KEPT if key in current}
            return self.async_create_entry(data={**user_input, **keep})
        return self.async_show_form(
            step_id="settings",
            data_schema=self.add_suggested_values_to_schema(OPTIONS_SCHEMA, current),
        )

    async def async_step_add_schedule(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Add a schedule."""
        if user_input is not None:
            schedules = self._schedules
            schedules.append(
                new_schedule(
                    user_input[CONF_WAKE_TIME],
                    user_input[CONF_DAYS],
                    self.hass.config.language,
                    number=len(schedules) + 1,
                    name=user_input.get(CONF_NAME, "").strip(),
                    enabled=user_input[CONF_ENABLED],
                )
            )
            return self._save_schedules(schedules)
        return self.async_show_form(
            step_id="add_schedule", data_schema=SCHEDULE_SCHEMA, last_step=True
        )

    async def async_step_schedules(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick the schedule to change."""
        if user_input is not None:
            self._schedule_id = user_input[CONF_SCHEDULE]
            return await self.async_step_edit_schedule()
        options = [
            selector.SelectOptionDict(
                value=schedule["id"],
                label=f"{schedule['time'][:5]} · {schedule['name']}",
            )
            for schedule in sorted(self._schedules, key=lambda s: s["time"])
        ]
        picker = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=options, mode=selector.SelectSelectorMode.LIST
            )
        )
        return self.async_show_form(
            step_id="schedules",
            data_schema=vol.Schema({vol.Required(CONF_SCHEDULE): picker}),
            last_step=False,
        )

    async def async_step_edit_schedule(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change or delete the schedule."""
        schedules = self._schedules
        schedule = next((s for s in schedules if s["id"] == self._schedule_id), None)
        if schedule is None:  # deleted from the dialog meanwhile
            return self.async_abort(reason="schedule_gone")
        if user_input is not None:
            if user_input[CONF_DELETE]:
                schedules.remove(schedule)
            else:
                schedule.update(
                    name=user_input.get(CONF_NAME, "").strip() or schedule["name"],
                    time=user_input[CONF_WAKE_TIME],
                    days=sorted(user_input[CONF_DAYS], key=WEEKDAYS.__getitem__),
                    enabled=user_input[CONF_ENABLED],
                )
            return self._save_schedules(schedules)
        return self.async_show_form(
            step_id="edit_schedule",
            data_schema=self.add_suggested_values_to_schema(
                SCHEDULE_SCHEMA.extend(
                    {
                        vol.Required(
                            CONF_DELETE, default=False
                        ): selector.BooleanSelector()
                    }
                ),
                {**schedule, CONF_WAKE_TIME: schedule["time"]},
            ),
            last_step=True,
        )
