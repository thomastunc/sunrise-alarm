"""Buttons to run the alarm by hand, without touching the schedules."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .alarm import SunriseAlarm, SunriseAlarmConfigEntry
from .const import TEST_DURATION
from .entity import SunriseAlarmEntity


@dataclass(frozen=True, kw_only=True)
class SunriseAlarmButtonDescription(ButtonEntityDescription):
    """A button and what it does."""

    press: Callable[[SunriseAlarm], Awaitable[None]]


BUTTONS = [
    SunriseAlarmButtonDescription(
        key="test",
        translation_key="test",
        press=lambda alarm: alarm.async_start_sunrise(TEST_DURATION),
    ),
    SunriseAlarmButtonDescription(
        key="run",
        translation_key="run",
        press=lambda alarm: alarm.async_start_sunrise(),
    ),
    SunriseAlarmButtonDescription(
        key="snooze",
        translation_key="snooze",
        press=lambda alarm: alarm.async_snooze(),
    ),
    SunriseAlarmButtonDescription(
        key="stop",
        translation_key="stop",
        press=lambda alarm: alarm.async_stop(),
    ),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SunriseAlarmConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons."""
    async_add_entities(
        SunriseAlarmButton(entry.runtime_data, description) for description in BUTTONS
    )


class SunriseAlarmButton(SunriseAlarmEntity, ButtonEntity):
    """One press, one alarm method."""

    entity_description: SunriseAlarmButtonDescription

    def __init__(
        self, alarm: SunriseAlarm, description: SunriseAlarmButtonDescription
    ) -> None:
        """Initialise the entity."""
        super().__init__(alarm, description.key)
        self.entity_description = description

    async def async_press(self) -> None:
        """Run the action."""
        await self.entity_description.press(self._alarm)
