"""When the alarm goes off.

Pure Python: no Home Assistant imports, so the rules can be tested on their own.

A day has at most one alarm. In order, what decides it:

1. the one-off for that date: a time of its own, or "skip";
2. a pause (switched off, or away until a date): no alarm;
3. the earliest enabled schedule that includes the weekday.

The day an alarm belongs to is the day you wake up, so the sunrise of a 00:05
alarm on Monday starts on Sunday evening.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, tzinfo

LOOK_AHEAD = 15  # days: a weekly alarm that is skipped once is still found
NOON = time(12)


@dataclass(frozen=True)
class Schedule:
    """A wake time on a set of weekdays (Monday is 0)."""

    id: str
    name: str
    time: time
    days: frozenset[int]
    enabled: bool = True


@dataclass(frozen=True)
class Override:
    """What happens on one date instead of the schedules. No time: skip it."""

    date: date
    time: time | None


@dataclass(frozen=True)
class Wake:
    """One alarm: the sunrise starts at `start` and is complete at `end`."""

    start: datetime
    end: datetime
    schedule: Schedule | None  # None for a one-off


@dataclass(frozen=True)
class Plan:
    """Everything that decides when the alarm goes off."""

    schedules: tuple[Schedule, ...]
    duration: timedelta
    tz: tzinfo
    enabled: bool = True
    paused_until: date | None = None  # inclusive
    override: Override | None = None

    def regular(self, day: date) -> Schedule | None:
        """Return the schedule for a day, ignoring pauses and one-offs."""
        due = [s for s in self.schedules if s.enabled and day.weekday() in s.days]
        return min(due, key=lambda s: s.time, default=None)

    def paused(self, day: date) -> bool:
        """Whether the schedules are paused on a day."""
        return not self.enabled or (
            self.paused_until is not None and day <= self.paused_until
        )

    def overridden(self, day: date) -> Override | None:
        """Return the one-off for a day, if there is one."""
        if self.override is not None and self.override.date == day:
            return self.override
        return None

    def wake(self, day: date) -> Wake | None:
        """Return the alarm of a day, with everything taken into account."""
        if (override := self.overridden(day)) is not None:
            return self._wake(day, override.time, None) if override.time else None
        if self.paused(day) or (schedule := self.regular(day)) is None:
            return None
        return self._wake(day, schedule.time, schedule)

    def _wake(self, day: date, at: time, schedule: Schedule | None) -> Wake:
        # In UTC, so a sunrise across a clock change keeps its real length.
        end = self.moment(day, at)
        return Wake(end - self.duration, end, schedule)

    def moment(self, day: date, at: time) -> datetime:
        """Return a local time on a day, in UTC."""
        return datetime.combine(day, at, tzinfo=self.tz).astimezone(UTC)

    def _days(self, now: datetime) -> Iterator[date]:
        today = now.astimezone(self.tz).date()
        days = {today + timedelta(days=n) for n in range(LOOK_AHEAD)}
        if self.paused_until is not None and self.paused_until > today:
            resume = self.paused_until + timedelta(days=1)
            days |= {resume + timedelta(days=n) for n in range(LOOK_AHEAD)}
        if self.override is not None:
            days.add(self.override.date)
        return iter(sorted(day for day in days if day >= today))

    def active(self, now: datetime) -> Wake | None:
        """Return the alarm whose sunrise is running at `now`."""
        for day in self._days(now):
            wake = self.wake(day)
            if wake is not None and wake.start <= now < wake.end:
                return wake
        return None

    def next(self, now: datetime) -> Wake | None:
        """Return the first alarm that still has to complete."""
        for day in self._days(now):
            wake = self.wake(day)
            if wake is not None and wake.end > now:
                return wake
        return None

    def coming_day(
        self, now: datetime, default: time, stopped_until: datetime | None = None
    ) -> date:
        """Return the date of the coming morning: what "tomorrow" is about.

        After midnight that is today, until today's alarm has been. An alarm
        that was stopped before its wake time has been, too.
        """
        local = now.astimezone(self.tz)
        today = local.date()
        done = max(now, stopped_until) if stopped_until else now
        times = []
        if (override := self.overridden(today)) is not None and override.time:
            times.append(override.time)
        elif (schedule := self.regular(today)) is not None:
            times.append(schedule.time)
        elif local.time() < NOON:
            times.append(default)
        if any(self.moment(today, at) > done for at in times):
            return today
        return today + timedelta(days=1)
