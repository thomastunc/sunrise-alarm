"""Sensor with the next wake-up time."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .alarm import SunriseAlarm, SunriseAlarmConfigEntry
from .entity import SunriseAlarmEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunriseAlarmConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensor."""
    async_add_entities([NextWakeSensor(entry.runtime_data)])


class NextWakeSensor(SunriseAlarmEntity, SensorEntity):
    """The moment the next sunrise is complete."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_translation_key = "next_wake"

    def __init__(self, alarm: SunriseAlarm) -> None:
        """Initialise the entity."""
        super().__init__(alarm, "next_wake")

    @property
    def native_value(self) -> datetime | None:
        """Return the next wake-up time."""
        wake = self._alarm.next_wake(dt_util.utcnow())
        return wake.end if wake else None
