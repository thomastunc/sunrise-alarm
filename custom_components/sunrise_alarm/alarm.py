"""The alarm at runtime: ticks on a timer, drives the lights, keeps the schedules."""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable
from copy import deepcopy
from datetime import date, datetime, time, timedelta
from typing import Any

from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_ON,
    STATE_UNAVAILABLE,
)
from homeassistant.core import CALLBACK_TYPE, Context, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import condition
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.script import Script, async_validate_actions_config
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    ACTION_TIMEOUT,
    CONF_ADAPTIVE_LIGHTING,
    CONF_CONDITIONS,
    CONF_ENABLED,
    CONF_END_ACTIONS,
    CONF_LIGHTS,
    CONF_NAME,
    CONF_OVERRIDE,
    CONF_PAUSED_UNTIL,
    CONF_PROFILE,
    CONF_SCHEDULES,
    CONF_SNOOZE_MINUTES,
    CONF_START_ACTIONS,
    DEFAULT_PROFILE,
    DEFAULT_WAKE_TIME,
    DOMAIN,
    FINISHED_MINUTES,
    SETTINGS,
    SETTLE_TIMEOUT,
    SNOOZE_RAMP,
    UPDATE_INTERVAL,
    WEEKDAYS,
)
from .schedule import Override, Plan, Schedule, Wake
from .sunrise import PROFILES, Point, kelvin, state_at

_LOGGER = logging.getLogger(__name__)

COLOR_MODES = {"hs", "rgb", "rgbw", "rgbww", "xy"}
TRANSITION_SUPPORT = 32  # LightEntityFeature.TRANSITION

ADAPTIVE_LIGHTING = "adaptive_lighting"
SERVICE_SET_MANUAL_CONTROL = "set_manual_control"

STORAGE_VERSION = 1

type SunriseAlarmConfigEntry = ConfigEntry[SunriseAlarm]


def storage_key(entry_id: str) -> str:
    """Return where the runtime state of an alarm is stored."""
    return f"{DOMAIN}.{entry_id}"


class SunriseAlarm:
    """One alarm for one or more lights.

    What should happen is computed from the clock on every tick, so a restart
    halfway through a sunrise resumes at the right brightness. What cannot be
    computed (a snooze, a stop, lights to switch off later) is stored.

    `_session` spans the alarm from the first light until it is over, snoozes
    included. The start actions run when it opens and the end actions when it
    closes, also when Home Assistant was restarted in between.
    """

    def __init__(self, hass: HomeAssistant, entry: SunriseAlarmConfigEntry) -> None:
        """Initialise the alarm."""
        self.hass = hass
        self.entry = entry
        self._listeners: list[CALLBACK_TYPE] = []
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, storage_key(entry.entry_id)
        )
        self._lock = asyncio.Lock()
        self._published: dict[str, Any] | None = None

        # Runtime state that survives a restart
        self._manual: tuple[datetime, datetime] | None = None
        self._stopped_until: datetime | None = None
        self._off_at: datetime | None = None
        self._finished_at: datetime | None = None
        self._closing_since: datetime | None = None
        self._session = False
        self._last_time: str | None = None
        self._skipped: datetime | None = None

        # The sunrise being driven right now
        self._running: tuple[datetime, datetime] | None = None
        self._last: tuple[int, tuple[int, int, int]] | None = None

    # --- configuration ------------------------------------------------------

    @property
    def _cfg(self) -> dict[str, Any]:
        return {**self.entry.data, **self.entry.options}

    @property
    def name(self) -> str:
        """Name of the alarm."""
        return self._cfg[CONF_NAME]

    @property
    def enabled(self) -> bool:
        """Whether the schedules are switched on."""
        return self._cfg.get(CONF_ENABLED, True)

    @property
    def lights(self) -> list[str]:
        """Light entities driven by this alarm."""
        return list(self._cfg[CONF_LIGHTS])

    @property
    def schedules(self) -> list[dict[str, Any]]:
        """The schedules as they are stored."""
        return [dict(s) for s in self._cfg.get(CONF_SCHEDULES, [])]

    @property
    def paused_until(self) -> date | None:
        """Last day of the pause; None when there is none, or it is over."""
        until = dt_util.parse_date(self._cfg.get(CONF_PAUSED_UNTIL) or "")
        return until if until and until >= dt_util.now().date() else None

    @property
    def settings(self) -> dict[str, Any]:
        """The settings shared by every schedule."""
        return {key: self._cfg.get(key, default) for key, default in SETTINGS.items()}

    @property
    def duration(self) -> timedelta:
        """Length of the sunrise."""
        return timedelta(minutes=float(self.settings["duration"]))

    @property
    def _curve(self) -> tuple[Point, ...]:
        """Sunrise curve to follow. Falls back if a saved profile disappeared."""
        return PROFILES.get(self.settings[CONF_PROFILE], PROFILES[DEFAULT_PROFILE])

    @property
    def device_info(self) -> DeviceInfo:
        """Device grouping every entity of this alarm."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry.entry_id)},
            name=self.name,
            manufacturer="Sunrise Alarm",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def plan(self) -> Plan:
        """The rules that decide when the alarm goes off."""
        override = self._cfg.get(CONF_OVERRIDE)
        parsed = None
        if override and (day := dt_util.parse_date(override["date"])):
            at = override.get("time")
            parsed = Override(day, dt_util.parse_time(at) if at else None)
        return Plan(
            schedules=tuple(
                Schedule(
                    id=s["id"],
                    name=s["name"],
                    time=dt_util.parse_time(s["time"]) or time(7, 30),
                    days=frozenset(WEEKDAYS[d] for d in s["days"] if d in WEEKDAYS),
                    enabled=s.get("enabled", True),
                )
                for s in self.schedules
            ),
            duration=self.duration,
            tz=dt_util.get_default_time_zone(),
            enabled=self.enabled,
            paused_until=self.paused_until,
            override=parsed,
        )

    # --- what is happening --------------------------------------------------

    def window(self, now: datetime) -> tuple[datetime, datetime] | None:
        """Return the (start, end) of the sunrise running at `now`, if any."""
        if self._manual is not None and now < self._manual[1]:
            # Before its start this is a snooze: nothing else runs meanwhile.
            return self._manual if now >= self._manual[0] else None
        wake = self.plan.active(now)
        if wake is None or self._is_stopped(wake):
            return None
        return wake.start, wake.end

    def _is_stopped(self, wake: Wake) -> bool:
        return self._stopped_until is not None and wake.end <= self._stopped_until

    def snoozed_until(self, now: datetime) -> datetime | None:
        """Return when the lights come back after a snooze."""
        if self._manual is not None and now < self._manual[0]:
            return self._manual[0]
        return None

    def next_wake(self, now: datetime) -> Wake | None:
        """Return the next alarm, leaving out one that was stopped early."""
        plan = self.plan
        wake = plan.next(now)
        if wake is not None and self._is_stopped(wake):
            wake = plan.next(wake.end)
        return wake

    @property
    def _default_time(self) -> str:
        """Time for a one-off on a day without an alarm."""
        if self._last_time:
            return self._last_time
        return next((s["time"] for s in self.schedules), DEFAULT_WAKE_TIME)

    def coming_day(self, now: datetime) -> date:
        """Return the date that "tomorrow" is about."""
        default = dt_util.parse_time(self._default_time) or time(7, 30)
        return self.plan.coming_day(now, default, self._stopped_until)

    def tomorrow(self, now: datetime) -> dict[str, Any]:
        """Describe the alarm of the coming morning."""
        plan = self.plan
        day = self.coming_day(now)
        wake = plan.wake(day)
        regular = plan.regular(day)
        if plan.overridden(day) is not None:
            source = "one_off" if wake else "skipped"
        elif wake:
            source = "schedule"
        else:
            source = "paused" if regular and plan.paused(day) else "none"
        return {
            "date": day.isoformat(),
            "time": dt_util.as_local(wake.end).strftime("%H:%M") if wake else None,
            "source": source,
            "schedule": regular.name if regular else None,
            "schedule_time": regular.time.strftime("%H:%M") if regular else None,
            "default_time": self._default_time[:5],
        }

    @property
    def tomorrow_on(self) -> bool:
        """Whether the alarm goes off the coming morning."""
        return self.tomorrow(dt_util.now())["time"] is not None

    def phase(self, now: datetime) -> str:
        """Return what the alarm is doing."""
        if self.window(now) is not None:
            return "sunrise"
        if self.snoozed_until(now) is not None:
            return "snoozed"
        if self._closing_since is None and (
            self._off_at is not None
            or (
                self._finished_at is not None
                and now - self._finished_at < timedelta(minutes=FINISHED_MINUTES)
            )
        ):
            return "finished"
        if not self.enabled:
            return "off"
        if self.paused_until is not None:
            return "paused"
        return "armed"

    def describe(self, now: datetime | None = None) -> dict[str, Any]:
        """Return everything the entities and the dashboard show."""
        now = now or dt_util.now()
        window = self.window(now)
        wake = self.next_wake(now)
        local = dt_util.as_local
        return {
            "phase": self.phase(now),
            "progress": (
                round((now - window[0]) / (window[1] - window[0]), 2)
                if window
                else None
            ),
            "sunrise_start": local(window[0]) if window else None,
            "sunrise_end": local(window[1]) if window else None,
            "snoozed_until": (
                local(until) if (until := self.snoozed_until(now)) else None
            ),
            "lights_off_at": local(self._off_at) if self._off_at else None,
            "skipped": (
                local(self._skipped)
                if self._skipped and local(self._skipped).date() == local(now).date()
                else None
            ),
            "next_sunrise": local(wake.start) if wake else None,
            "next_wake": local(wake.end) if wake else None,
            "next_schedule": wake.schedule.name if wake and wake.schedule else None,
            "tomorrow": self.tomorrow(now),
            "schedules": self.schedules,
            "paused_until": self.paused_until.isoformat()
            if self.paused_until
            else None,
            "lights": self.lights,
            **self.settings,
        }

    # --- telling the entities -----------------------------------------------

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        """Call `listener` whenever something changed."""
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            self._listeners.remove(listener)

        return remove

    @callback
    def _publish(self) -> None:
        described = self.describe()
        if described == self._published:
            return
        self._published = described
        for listener in list(self._listeners):
            listener()

    # --- lifecycle ----------------------------------------------------------

    async def async_load(self) -> None:
        """Restore what was going on before a restart."""
        stored = await self._store.async_load() or {}

        def moment(key: str) -> datetime | None:
            return dt_util.parse_datetime(stored.get(key) or "")

        start, end = moment("manual_start"), moment("manual_end")
        self._manual = (start, end) if start and end else None
        self._stopped_until = moment("stopped_until")
        self._off_at = moment("off_at")
        self._finished_at = moment("finished_at")
        self._closing_since = moment("closing_since")
        self._session = bool(stored.get("session"))
        self._last_time = stored.get("last_time")
        self._skipped = moment("skipped")

    async def _save(self) -> None:
        def iso(value: datetime | None) -> str | None:
            return value.isoformat() if value else None

        await self._store.async_save(
            {
                "manual_start": iso(self._manual[0] if self._manual else None),
                "manual_end": iso(self._manual[1] if self._manual else None),
                "stopped_until": iso(self._stopped_until),
                "off_at": iso(self._off_at),
                "finished_at": iso(self._finished_at),
                "closing_since": iso(self._closing_since),
                "session": self._session,
                "last_time": self._last_time,
                "skipped": iso(self._skipped),
            }
        )

    @callback
    def async_start(self) -> CALLBACK_TYPE:
        """Start ticking. Returns the unsubscribe callback."""
        self.entry.async_create_task(self.hass, self._tick())
        return async_track_time_interval(
            self.hass, self._tick, timedelta(seconds=UPDATE_INTERVAL)
        )

    async def async_config_changed(self) -> None:
        """Apply changed options without interrupting a running sunrise."""
        await self._tick()

    # --- driving the lights -------------------------------------------------

    async def _tick(self, _now: datetime | None = None) -> None:
        """Bring the lights in line with the clock."""
        if self._lock.locked():
            return  # still busy with the previous one; the next is seconds away
        async with self._lock:
            await self._step()
        self._publish()

    async def _step(self) -> None:
        now = dt_util.utcnow()
        window = self.window(now)
        if window is not None:
            if self._running is None:
                # Only for one that is due by itself and has yet to start. Not
                # when run by hand, after a snooze or after a restart halfway.
                by_itself = self._manual is None and not self._session
                if by_itself and not await self._conditions_met():
                    _LOGGER.info("%s: skipped, conditions not met", self.name)
                    self._skipped = window[1]
                    self._pass_current(now)
                    await self._save()
                    return
                await self._begin(now)
                now = dt_util.utcnow()
                if (window := self.window(now)) is None:
                    return  # stopped or already over while the actions ran
            self._running = window
            await self._drive(now, window)
        elif self._running is not None:
            ended, self._running, self._last = self._running[1], None, None
            if now >= ended:
                await self._complete(now)
            elif self.snoozed_until(now) is None:
                # Skipped or rescheduled halfway through: not today after all.
                await self._switch_off()
        elif self._closing_since is not None:
            if self._settled(now):
                await self._close()
        elif self._off_at is not None:
            if now >= self._off_at:
                _LOGGER.info("%s: extra time over, lights off", self.name)
                await self._switch_off()
        elif self._session and self.snoozed_until(now) is None:
            # The sunrise ended while Home Assistant was down.
            await self._close()

    async def _begin(self, now: datetime) -> None:
        """Get everything out of the way for a sunrise."""
        self._off_at = None
        self._finished_at = None
        self._closing_since = None
        self._last = None
        self._skipped = None
        first = not self._session
        self._session = True
        if first and self._manual is None and (wake := self.plan.active(now)):
            self._last_time = dt_util.as_local(wake.end).time().isoformat()
        await self._save()
        if first:
            _LOGGER.info("%s: sunrise started", self.name)
            await self._run_actions(CONF_START_ACTIONS, wait=ACTION_TIMEOUT)
            for entity_id in self.lights:
                state = self.hass.states.get(entity_id)
                if state is None or state.state == STATE_UNAVAILABLE:
                    _LOGGER.warning("%s: %s is unavailable", self.name, entity_id)
        await self._pause_adaptive_lighting()

    async def _drive(self, now: datetime, window: tuple[datetime, datetime]) -> None:
        start, end = window
        brightness, rgb = self._state_at((now - start) / (end - start))
        if self._last is not None:
            last_brightness, last_rgb = self._last
            if (
                brightness == last_brightness
                and max(abs(a - b) for a, b in zip(rgb, last_rgb, strict=True)) < 3
            ):
                return
        self._last = (brightness, rgb)
        await self._apply(brightness, rgb)

    async def _complete(self, now: datetime) -> None:
        """Land on the final state, and plan what comes after it."""
        _LOGGER.info("%s: sunrise completed", self.name)
        await self._apply(*self._state_at(1.0))
        self._manual = None
        self._finished_at = now
        hold = float(self.settings["hold_minutes"])
        if hold:
            self._off_at = now + timedelta(minutes=hold)
            await self._save()
        else:
            await self._close()

    async def _close(self) -> None:
        """Finish up: the alarm is over."""
        self._off_at = None
        self._closing_since = None
        was_open, self._session = self._session, False
        await self._save()
        if was_open:
            await self._run_actions(CONF_END_ACTIONS)

    async def _switch_off(self) -> None:
        """Turn the lights off, and close once they are."""
        self._manual = None
        self._off_at = None
        self._finished_at = None
        self._closing_since = dt_util.utcnow()
        await self._save()
        await self._turn_off()

    def _settled(self, now: datetime) -> bool:
        """Whether the lights are off.

        Ending earlier could let a motion automation that the end actions switch
        back on see a light that is still on, and keep it on.
        """
        if self._closing_since is None:
            return True
        if (now - self._closing_since).total_seconds() >= SETTLE_TIMEOUT:
            return True
        states = [self.hass.states.get(entity_id) for entity_id in self.lights]
        return not any(state and state.state == STATE_ON for state in states)

    def _state_at(self, progress: float) -> tuple[int, tuple[int, int, int]]:
        return state_at(progress, float(self.settings["max_brightness"]), self._curve)

    async def _apply(self, brightness: int, rgb: tuple[int, int, int]) -> None:
        for entity_id in self.lights:
            state = self.hass.states.get(entity_id)
            if state is None or state.state == STATE_UNAVAILABLE:
                _LOGGER.debug("%s: skipping unavailable light %s", self.name, entity_id)
                continue
            data = {ATTR_ENTITY_ID: entity_id, "brightness_pct": brightness}
            # No transition from off: many lights power on at their previous
            # level and fade from there, a bright flash before the sunrise.
            if (
                state.state == STATE_ON
                and state.attributes.get("supported_features", 0) & TRANSITION_SUPPORT
            ):
                data["transition"] = UPDATE_INTERVAL  # smooth over the tick interval
            modes = set(state.attributes.get("supported_color_modes") or ())
            if COLOR_MODES & modes:
                data["rgb_color"] = list(rgb)
            elif "color_temp" in modes:
                coolest = state.attributes.get("max_color_temp_kelvin") or 6500
                warmest = state.attributes.get("min_color_temp_kelvin") or 2000
                data["color_temp_kelvin"] = max(warmest, min(coolest, kelvin(rgb)))
            _LOGGER.debug("%s: %s -> %s", self.name, entity_id, data)
            await self.hass.services.async_call(
                LIGHT_DOMAIN, SERVICE_TURN_ON, data, blocking=False
            )

    async def _turn_off(self) -> None:
        await self.hass.services.async_call(
            LIGHT_DOMAIN,
            SERVICE_TURN_OFF,
            {ATTR_ENTITY_ID: self.lights},
            blocking=False,
        )

    # --- everything around the lights ---------------------------------------

    async def _conditions_met(self) -> bool:
        """Return whether every condition for the alarm is met.

        One that cannot be checked, because its entity is gone for example, does
        not count: rather a sunrise too many than oversleeping.
        """
        met = True
        for config in self._cfg.get(CONF_CONDITIONS) or ():
            check = None
            try:
                [parsed] = cv.CONDITIONS_SCHEMA([deepcopy(config)])
                check = await condition.async_from_config(
                    self.hass,
                    await condition.async_validate_condition_config(self.hass, parsed),
                )
                if check(self.hass, None) is False:
                    met = False
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning(
                    "%s: ignoring a condition that cannot be checked: %s",
                    self.name,
                    err,
                )
            finally:
                # Newer versions of Home Assistant can keep track of states.
                if unload := getattr(check, "async_unload", None):
                    unload()
        return met

    async def _pause_adaptive_lighting(self) -> None:
        """Keep Adaptive Lighting away from the lights until they turn off.

        It forgets this by itself when a light turns off, so it is asked again
        for every sunrise and never told to resume: at the wake-up time that
        would dim the lights right away to what suits the dark outside.

        Per light, as each can be in a different Adaptive Lighting entry.
        """
        if not self._cfg.get(CONF_ADAPTIVE_LIGHTING, True):
            return
        if not self.hass.services.has_service(
            ADAPTIVE_LIGHTING, SERVICE_SET_MANUAL_CONTROL
        ):
            return
        for entity_id in self.lights:
            try:
                await self.hass.services.async_call(
                    ADAPTIVE_LIGHTING,
                    SERVICE_SET_MANUAL_CONTROL,
                    {"lights": [entity_id], "manual_control": True},
                    blocking=True,
                )
            except (HomeAssistantError, ValueError) as err:
                # Most likely a light Adaptive Lighting does not manage.
                _LOGGER.debug("%s: Adaptive Lighting: %s", self.name, err)

    async def _run_actions(self, key: str, wait: float | None = None) -> None:
        """Run the start or end actions, without ever holding up the alarm."""
        actions = self._cfg.get(key)
        if not actions:
            return

        async def run() -> None:
            try:
                sequence = await async_validate_actions_config(
                    self.hass, cv.SCRIPT_SCHEMA(actions)
                )
                script = Script(self.hass, sequence, f"{self.name} {key}", DOMAIN)
                await script.async_run(context=Context())
            except Exception:
                _LOGGER.exception("%s: the %s failed", self.name, key)

        # Not tied to the entry: end actions must finish, also during a reload.
        task = self.hass.async_create_task(run(), f"{DOMAIN} {key}")
        if wait:
            await asyncio.wait([task], timeout=wait)

    # --- by hand ------------------------------------------------------------

    def _pass_current(self, now: datetime) -> None:
        """Do not fall back into the scheduled sunrise that is running now."""
        wake = self.plan.active(now)
        self._stopped_until = wake.end if wake else None

    async def async_start_sunrise(self, duration: float | None = None) -> None:
        """Run a sunrise now, optionally with another duration (minutes)."""
        now = dt_util.utcnow()
        length = timedelta(minutes=duration) if duration else self.duration
        self._pass_current(now)
        self._manual = (now, now + length)
        self._last = None
        await self._save()
        await self._tick()

    async def async_stop(self) -> None:
        """Stop the alarm and turn the lights off. Tomorrow is not affected."""
        _LOGGER.info("%s: stopped", self.name)
        self._pass_current(dt_util.utcnow())
        self._running = None
        self._last = None
        await self._switch_off()
        self._publish()

    async def async_snooze(self, minutes: float | None = None) -> None:
        """Turn the lights off and run a short sunrise again in `minutes`."""
        minutes = minutes or float(self.settings[CONF_SNOOZE_MINUTES])
        _LOGGER.info("%s: snoozed for %s minutes", self.name, minutes)
        now = dt_util.utcnow()
        self._pass_current(now)
        start = now + timedelta(minutes=minutes)
        self._manual = (start, start + timedelta(minutes=SNOOZE_RAMP))
        self._running = None
        self._last = None
        self._off_at = None
        self._finished_at = None
        self._closing_since = None
        await self._save()
        await self._turn_off()
        self._publish()

    # --- changing the schedules ---------------------------------------------

    async def _update_options(self, **changes: Any) -> None:
        self.hass.config_entries.async_update_entry(
            self.entry, options={**self.entry.options, **changes}
        )
        await self._tick()
        self._publish()  # a tick that was still busy skips the one above

    async def async_set_enabled(self, enabled: bool) -> None:
        """Switch every schedule on or off, ending a pause or one-off."""
        if enabled == self.enabled and self.paused_until is None:
            return
        await self._update_options(
            **{CONF_ENABLED: enabled, CONF_PAUSED_UNTIL: None, CONF_OVERRIDE: None}
        )

    async def async_pause(self, until: date) -> None:
        """Pause the schedules up to and including a date."""
        if until < dt_util.now().date():
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="pause_in_past"
            )
        await self._update_options(
            **{CONF_ENABLED: True, CONF_PAUSED_UNTIL: until.isoformat()}
        )

    async def async_resume(self) -> None:
        """End the pause."""
        await self._update_options(**{CONF_ENABLED: True, CONF_PAUSED_UNTIL: None})

    async def async_set_tomorrow(
        self, enabled: bool = True, at: time | None = None
    ) -> None:
        """Change the alarm of the coming morning only."""
        plan = self.plan
        day = self.coming_day(dt_util.now())
        scheduled = plan.regular(day)
        if not enabled:
            at = None
        elif at is not None:
            at = at.replace(second=0, microsecond=0)
        elif plan.wake(day) is not None:
            return
        elif scheduled is not None:
            at = scheduled.time
        else:
            at = dt_util.parse_time(self._default_time) or time(7, 30)

        if at is not None and (scheduled is None or at != scheduled.time):
            self._last_time = at.isoformat()
            await self._save()
        # Nothing to remember when this is what the schedules do anyway.
        by_itself = scheduled.time if scheduled and not plan.paused(day) else None
        override = {"date": day.isoformat(), "time": at.isoformat() if at else None}
        await self._update_options(
            **{CONF_OVERRIDE: None if at == by_itself else override}
        )

    async def async_reset_tomorrow(self) -> None:
        """Go back to what the schedules say."""
        await self._update_options(**{CONF_OVERRIDE: None})

    async def async_save_schedule(
        self, schedule_id: str | None = None, **changes: Any
    ) -> str:
        """Add a schedule, or change the given fields of an existing one."""
        schedules = self.schedules
        if schedule_id is None:
            schedule_id = uuid.uuid4().hex[:8]
            schedules.append(
                {
                    "id": schedule_id,
                    "name": self.name,
                    "time": DEFAULT_WAKE_TIME,
                    "days": [],
                    "enabled": True,
                    **changes,
                }
            )
        else:
            self._find(schedules, schedule_id).update(changes)
        for schedule in schedules:
            schedule["days"] = sorted(set(schedule["days"]), key=WEEKDAYS.__getitem__)
        await self._update_options(**{CONF_SCHEDULES: schedules})
        return schedule_id

    async def async_delete_schedule(self, schedule_id: str) -> None:
        """Delete a schedule."""
        schedules = self.schedules
        schedules.remove(self._find(schedules, schedule_id))
        await self._update_options(**{CONF_SCHEDULES: schedules})

    @staticmethod
    def _find(schedules: list[dict[str, Any]], schedule_id: str) -> dict[str, Any]:
        for schedule in schedules:
            if schedule["id"] == schedule_id:
                return schedule
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="unknown_schedule",
            translation_placeholders={"schedule_id": schedule_id},
        )

    async def async_configure(self, **changes: Any) -> None:
        """Change the settings shared by every schedule."""
        await self._update_options(**changes)
