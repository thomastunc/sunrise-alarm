"""Constants for the Sunrise Alarm integration."""

from __future__ import annotations

DOMAIN = "sunrise_alarm"

# Setup and options form
CONF_NAME = "name"
CONF_LIGHTS = "lights"
CONF_DURATION = "duration"
CONF_MAX_BRIGHTNESS = "max_brightness"
CONF_PROFILE = "profile"
CONF_SNOOZE_MINUTES = "snooze_minutes"
CONF_HOLD_MINUTES = "hold_minutes"
CONF_ADAPTIVE_LIGHTING = "adaptive_lighting"
CONF_CONDITIONS = "conditions"
CONF_START_ACTIONS = "start_actions"
CONF_END_ACTIONS = "end_actions"

# Owned by the dialog, the entities and the services
CONF_ENABLED = "enabled"
CONF_SCHEDULES = "schedules"
CONF_OVERRIDE = "override"
CONF_PAUSED_UNTIL = "paused_until"

# Version 1 entries only, see async_migrate_entry
CONF_WAKE_TIME = "wake_time"
CONF_DAYS = "days"
CONF_SCHEDULE = "schedule"

# Options form only
CONF_DELETE = "delete"

DEFAULT_NAME = "Sunrise Alarm"
DEFAULT_WAKE_TIME = "07:30:00"
DEFAULT_DAYS = ["mon", "tue", "wed", "thu", "fri"]
DEFAULT_DURATION = 30  # minutes
DEFAULT_MAX_BRIGHTNESS = 100  # percent
DEFAULT_PROFILE = "philips"
DEFAULT_SNOOZE_MINUTES = 9
DEFAULT_HOLD_MINUTES = 0  # minutes to stay lit after wake time; 0 = leave the lights on

WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}

# Settings that apply to every schedule, changeable from the dialog
SETTINGS = {
    CONF_DURATION: DEFAULT_DURATION,
    CONF_MAX_BRIGHTNESS: DEFAULT_MAX_BRIGHTNESS,
    CONF_PROFILE: DEFAULT_PROFILE,
    CONF_HOLD_MINUTES: DEFAULT_HOLD_MINUTES,
    CONF_SNOOZE_MINUTES: DEFAULT_SNOOZE_MINUTES,
}

UPDATE_INTERVAL = 5  # seconds between light updates during a sunrise
SNOOZE_RAMP = 5  # minutes of sunrise after a snooze
TEST_DURATION = 1  # minutes for the test button
FINISHED_MINUTES = 30  # how long snooze and stop stay on offer after a sunrise
ACTION_TIMEOUT = 5  # seconds the sunrise waits for the start actions
SETTLE_TIMEOUT = 15  # seconds to wait for the lights to report off

# Marks the switch of the alarm itself. The others on the device lack it, so
# actions aimed at the whole device end up at the right one.
FEATURE_ALARM = 1
