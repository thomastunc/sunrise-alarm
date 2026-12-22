"""Base entity of the Sunrise Alarm integration."""

from __future__ import annotations

from homeassistant.helpers.entity import Entity

from .alarm import SunriseAlarm


class SunriseAlarmEntity(Entity):
    """An entity on the alarm's device that follows what the alarm does."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, alarm: SunriseAlarm, key: str | None = None) -> None:
        """Initialise the entity. The one without a key is the alarm itself."""
        self._alarm = alarm
        self._attr_device_info = alarm.device_info
        entry_id = alarm.entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}" if key else entry_id

    async def async_added_to_hass(self) -> None:
        """Follow the alarm."""
        self.async_on_remove(self._alarm.async_add_listener(self.async_write_ha_state))
