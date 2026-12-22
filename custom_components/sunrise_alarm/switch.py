"""Switches: the alarm itself, the coming morning, and one per schedule."""

from __future__ import annotations

from datetime import date, time
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .alarm import SunriseAlarm, SunriseAlarmConfigEntry
from .const import FEATURE_ALARM
from .entity import SunriseAlarmEntity

SCHEDULE_KEY = "schedule_"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunriseAlarmConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches, and keep one per schedule while they come and go."""
    alarm = entry.runtime_data
    async_add_entities([SunriseAlarmSwitch(alarm), TomorrowSwitch(alarm)])
    known: set[str] = set()

    @callback
    def sync() -> None:
        current = {schedule["id"] for schedule in alarm.schedules}
        # Compared with the registry too: one can be deleted while not running.
        registry = er.async_get(hass)
        prefix = f"{entry.entry_id}_{SCHEDULE_KEY}"
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            schedule_id = entity.unique_id.removeprefix(prefix)
            if schedule_id != entity.unique_id and schedule_id not in current:
                registry.async_remove(entity.entity_id)
        new = [s["id"] for s in alarm.schedules if s["id"] not in known]
        known.clear()
        known.update(current)
        if new:
            async_add_entities(
                ScheduleSwitch(alarm, schedule_id) for schedule_id in new
            )

    sync()
    entry.async_on_unload(alarm.async_add_listener(sync))


class SunriseAlarmSwitch(SunriseAlarmEntity, SwitchEntity):
    """The alarm. Off means that no schedule goes off until it is on again."""

    _attr_name = None
    _attr_supported_features = FEATURE_ALARM
    _attr_translation_key = "alarm"
    _unrecorded_attributes = frozenset({MATCH_ALL})

    @property
    def is_on(self) -> bool:
        """Whether the schedules are active."""
        return self._alarm.enabled and self._alarm.paused_until is None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Everything the card and the dialog show."""
        return self._alarm.describe()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch the schedules on, ending a pause."""
        await self._alarm.async_set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the schedules off until further notice."""
        await self._alarm.async_set_enabled(False)

    # --- actions, see services.py -------------------------------------------

    async def async_service_start(self, duration: float | None = None) -> None:
        """Run a sunrise now."""
        await self._alarm.async_start_sunrise(duration)

    async def async_service_stop(self) -> None:
        """Stop the alarm and turn the lights off."""
        await self._alarm.async_stop()

    async def async_service_snooze(self, minutes: float | None = None) -> None:
        """Turn the lights off and start again later."""
        await self._alarm.async_snooze(minutes)

    async def async_service_set_tomorrow(
        self, enabled: bool, time: time | None = None
    ) -> None:
        """Change the coming morning only."""
        await self._alarm.async_set_tomorrow(enabled, time)

    async def async_service_reset_tomorrow(self) -> None:
        """Follow the schedules again."""
        await self._alarm.async_reset_tomorrow()

    async def async_service_pause(self, until: date) -> None:
        """Pause the schedules up to and including a date."""
        await self._alarm.async_pause(until)

    async def async_service_resume(self) -> None:
        """End the pause."""
        await self._alarm.async_resume()

    async def async_service_save_schedule(
        self, schedule_id: str | None = None, **changes: Any
    ) -> None:
        """Add or change a schedule."""
        if "time" in changes:
            changes["time"] = changes["time"].isoformat()
        await self._alarm.async_save_schedule(schedule_id, **changes)

    async def async_service_delete_schedule(self, schedule_id: str) -> None:
        """Delete a schedule."""
        await self._alarm.async_delete_schedule(schedule_id)

    async def async_service_configure(self, **changes: Any) -> None:
        """Change the settings shared by every schedule."""
        await self._alarm.async_configure(**changes)


class TomorrowSwitch(SunriseAlarmEntity, SwitchEntity):
    """Whether the alarm goes off the coming morning. Leaves the schedules alone."""

    _attr_translation_key = "tomorrow"

    def __init__(self, alarm: SunriseAlarm) -> None:
        """Initialise the entity."""
        super().__init__(alarm, "tomorrow")

    @property
    def is_on(self) -> bool:
        """Whether there is an alarm the coming morning."""
        return self._alarm.tomorrow_on

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """The date and time it is about."""
        tomorrow = self._alarm.tomorrow(dt_util.now())
        return {key: tomorrow[key] for key in ("date", "time", "source")}

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Set the alarm for the coming morning."""
        await self._alarm.async_set_tomorrow(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Skip the coming morning."""
        await self._alarm.async_set_tomorrow(False)


class ScheduleSwitch(SunriseAlarmEntity, SwitchEntity):
    """One schedule."""

    _attr_translation_key = "schedule"

    def __init__(self, alarm: SunriseAlarm, schedule_id: str) -> None:
        """Initialise the entity."""
        super().__init__(alarm, f"{SCHEDULE_KEY}{schedule_id}")
        self._schedule_id = schedule_id

    @property
    def _schedule(self) -> dict[str, Any] | None:
        for schedule in self._alarm.schedules:
            if schedule["id"] == self._schedule_id:
                return schedule
        return None

    @property
    def available(self) -> bool:
        """Whether the schedule still exists."""
        return self._schedule is not None

    @property
    def name(self) -> str | None:
        """Name of the schedule."""
        return schedule["name"] if (schedule := self._schedule) else None

    @property
    def is_on(self) -> bool:
        """Whether the schedule is switched on."""
        return bool((schedule := self._schedule) and schedule["enabled"])

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """When the schedule goes off."""
        if (schedule := self._schedule) is None:
            return {}
        return {
            "schedule_id": self._schedule_id,
            "time": schedule["time"][:5],
            "days": schedule["days"],
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch the schedule on."""
        await self._alarm.async_save_schedule(self._schedule_id, enabled=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the schedule off."""
        await self._alarm.async_save_schedule(self._schedule_id, enabled=False)
