"""The rules that decide when the alarm goes off."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from custom_components.sunrise_alarm.schedule import Override, Plan, Schedule

TZ = ZoneInfo("Europe/Amsterdam")
WORK = Schedule("work", "Work", time(6, 30), frozenset(range(5)))
WEEKEND = Schedule("weekend", "Weekend", time(7, 30), frozenset({5, 6}))
DEFAULT = time(7, 30)
FRI, SAT, SUN, MON = (date(2026, 9, d) for d in (11, 12, 13, 14))


def plan(*schedules, **kwargs) -> Plan:
    kwargs.setdefault("duration", timedelta(minutes=30))
    return Plan(schedules=schedules or (WORK, WEEKEND), tz=TZ, **kwargs)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=TZ)


def test_each_day_follows_its_own_schedule():
    assert plan().next(at(FRI, 3)).end == at(FRI, 6, 30)
    assert plan().next(at(FRI, 12)).end == at(SAT, 7, 30)
    assert plan().next(at(SUN, 12)).schedule is WORK


def test_active_only_during_the_sunrise():
    assert plan().active(at(FRI, 5, 59)) is None
    assert plan().active(at(FRI, 6)).start == at(FRI, 6)
    assert plan().active(at(FRI, 6, 29)) is not None
    assert plan().active(at(FRI, 6, 30)) is None


def test_the_earliest_schedule_of_a_day_wins():
    early = Schedule("early", "Early", time(5), frozenset({4}))
    assert plan(WORK, early).regular(FRI) is early
    off = Schedule("early", "Early", time(5), frozenset({4}), enabled=False)
    assert plan(WORK, off).regular(FRI) is WORK


def test_no_schedules_no_alarm():
    empty = Plan(schedules=(), duration=timedelta(minutes=30), tz=TZ)
    assert empty.next(at(FRI, 3)) is None
    assert empty.active(at(FRI, 3)) is None


def test_skipping_one_day_leaves_the_rest():
    skipped = plan(override=Override(SAT, None))
    assert skipped.wake(SAT) is None
    assert skipped.next(at(FRI, 12)).end == at(SUN, 7, 30)


def test_a_skipped_weekly_alarm_is_found_a_week_later():
    weekly = Schedule("w", "Weekly", time(8), frozenset({5}))
    skipped = plan(weekly, override=Override(SAT, None))
    assert skipped.next(at(FRI, 12)).end == at(date(2026, 9, 19), 8)


def test_a_one_off_replaces_the_schedule_once():
    once = plan(override=Override(SAT, time(9)))
    wake = once.next(at(FRI, 12))
    assert (wake.end, wake.schedule) == (at(SAT, 9), None)
    assert once.next(at(SAT, 9)).end == at(SUN, 7, 30)


def test_a_one_off_works_on_a_free_day_and_during_a_pause():
    free = plan(WORK, override=Override(SAT, time(9)))
    assert free.next(at(FRI, 12)).end == at(SAT, 9)
    paused = plan(paused_until=MON, override=Override(SAT, time(9)))
    assert paused.next(at(FRI, 12)).end == at(SAT, 9)
    off = plan(enabled=False, override=Override(SAT, time(9)))
    assert off.next(at(FRI, 12)).end == at(SAT, 9)


def test_a_pause_includes_its_last_day():
    paused = plan(paused_until=SUN)
    assert paused.wake(SUN) is None
    assert paused.next(at(FRI, 3)).end == at(MON, 6, 30)


def test_a_long_pause_still_knows_the_next_alarm():
    paused = plan(paused_until=date(2026, 12, 31))
    assert paused.next(at(FRI, 3)).end == at(date(2027, 1, 1), 6, 30)


def test_a_sunrise_can_start_the_evening_before():
    night = plan(Schedule("n", "Night", time(0, 5), frozenset({0})))
    assert night.active(at(SUN, 23, 50)).end == at(MON, 0, 5)


def test_clock_change_keeps_the_length_of_the_sunrise():
    spring = date(2026, 3, 29)  # 02:00 becomes 03:00
    wake = plan(Schedule("s", "S", time(3, 10), frozenset({6}))).wake(spring)
    assert wake.end - wake.start == timedelta(minutes=30)
    assert wake.start.astimezone(TZ).strftime("%H:%M") == "01:40"


def test_coming_day_is_tomorrow_in_the_evening():
    assert plan().coming_day(at(FRI, 22), DEFAULT) == SAT


def test_coming_day_is_today_after_midnight_until_the_alarm():
    assert plan().coming_day(at(FRI, 0, 30), DEFAULT) == FRI
    assert plan().coming_day(at(FRI, 6, 29), DEFAULT) == FRI
    assert plan().coming_day(at(FRI, 6, 30), DEFAULT) == SAT


def test_coming_day_stays_put_when_skipped():
    skipped = plan(override=Override(FRI, None))
    assert skipped.coming_day(at(FRI, 0, 30), DEFAULT) == FRI
    assert skipped.coming_day(at(FRI, 7), DEFAULT) == SAT


def test_coming_day_moves_on_after_a_stop():
    stopped = at(FRI, 6, 30)
    assert plan().coming_day(at(FRI, 6, 10), DEFAULT, stopped) == SAT


def test_coming_day_on_a_free_day():
    free = plan(WORK)
    assert free.coming_day(at(SAT, 1), DEFAULT) == SAT
    assert free.coming_day(at(SAT, 9), DEFAULT) == SUN


def test_coming_day_with_an_afternoon_alarm():
    late = plan(Schedule("l", "Late shift", time(15), frozenset(range(7))))
    assert late.coming_day(at(FRI, 13), DEFAULT) == FRI
    assert late.coming_day(at(FRI, 16), DEFAULT) == SAT
