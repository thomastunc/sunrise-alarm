"""Home Assistant level tests: setup, the sunrise, tomorrow, schedules, restarts."""

import json
from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.sunrise_alarm.const import DOMAIN

ALARM = "switch.bedroom"
TOMORROW = "switch.bedroom_tomorrow"
LIGHT = "light.bedroom"
WORK = {
    "id": "work",
    "name": "Work",
    "time": "06:30:00",
    "days": ["mon", "tue", "wed", "thu", "fri"],
    "enabled": True,
}
WEEKEND = {
    "id": "weekend",
    "name": "Weekend",
    "time": "07:30:00",
    "days": ["sat", "sun"],
    "enabled": True,
}
NIGHT = "2026-09-07 03:00:00+00:00"  # a Monday
SUNRISE = "2026-09-07 06:16:00+00:00"  # 16 of 30 minutes in
EVENING = "2026-09-07 20:00:00+00:00"
FRIDAY_EVENING = "2026-09-11 20:00:00+00:00"


@pytest.fixture(autouse=True)
def no_frontend(hass: HomeAssistant):
    """The compiled frontend is not installed here."""
    hass.config.components.update({"frontend", "http"})


@pytest.fixture
def bulb(hass: HomeAssistant):
    """An RGB bulb that reports back what it is told."""
    attributes = {"supported_color_modes": ["xy"], "supported_features": 32}
    hass.states.async_set(LIGHT, "off", attributes)
    on = async_mock_service(hass, "light", "turn_on")
    off = async_mock_service(hass, "light", "turn_off")

    class Bulb:
        turn_on, turn_off = on, off

        @staticmethod
        def report(state: str) -> None:
            hass.states.async_set(LIGHT, state, attributes)

        @property
        def brightness(self) -> list[int]:
            return [call.data["brightness_pct"] for call in on]

    return Bulb()


async def setup_alarm(hass: HomeAssistant, entry=None, **options) -> MockConfigEntry:
    await hass.config.async_set_time_zone("UTC")
    if entry is None:
        entry = MockConfigEntry(
            domain=DOMAIN,
            title="Bedroom",
            version=2,
            data={"name": "Bedroom"},
            options={"lights": [LIGHT], "schedules": [WORK, WEEKEND], **options},
        )
        entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def act(hass: HomeAssistant, service: str, entity_id=ALARM, **data) -> None:
    domain, _, name = service.rpartition(".")
    await hass.services.async_call(
        domain or DOMAIN, name, {"entity_id": entity_id, **data}, blocking=True
    )
    await hass.async_block_till_done()


async def later(hass: HomeAssistant, freezer, **delta) -> None:
    freezer.tick(timedelta(**delta))
    async_fire_time_changed(hass)
    # Home Assistant runs what is on an interval in the background.
    await hass.async_block_till_done(wait_background_tasks=True)


def attrs(hass: HomeAssistant) -> dict:
    return hass.states.get(ALARM).attributes


def tomorrow(hass: HomeAssistant) -> tuple:
    t = attrs(hass)["tomorrow"]
    return t["date"][-2:], t["time"], t["source"]


# --- setup --------------------------------------------------------------------


async def test_config_flow_creates_the_first_schedule(hass, bulb):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "name": "Bedroom",
            "lights": [LIGHT],
            "wake_time": "06:30:00",
            "days": ["mon", "tue", "wed", "thu", "fri"],
        },
    )
    assert result["type"] == "create_entry"
    [schedule] = result["options"]["schedules"]
    assert (schedule["name"], schedule["time"]) == ("Weekdays", "06:30:00")
    assert "wake_time" not in result["options"]


async def test_one_device_with_a_switch_per_schedule(hass, bulb, freezer):
    freezer.move_to(NIGHT)
    entry = await setup_alarm(hass)
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert len({e.device_id for e in entities}) == 1
    assert {ALARM, TOMORROW, "switch.bedroom_work", "switch.bedroom_weekend"} <= {
        e.entity_id for e in entities
    }
    assert hass.states.get("sensor.bedroom_next_wake_up").state.startswith(
        "2026-09-07T06:30"
    )


@pytest.mark.parametrize(
    ("old", "expected"),
    [
        (
            {"schedule": {"mon": "07:00:00", "tue": "07:00:00", "sat": "09:30:00"}},
            [("07:00:00", ["mon", "tue"]), ("09:30:00", ["sat"])],
        ),
        (
            {"wake_time": "07:30:00", "days": ["sat", "sun"]},
            [("07:30:00", ["sat", "sun"])],
        ),
    ],
)
async def test_version_1_is_migrated(hass, bulb, old, expected):
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        title="Bedroom",
        data={"name": "Bedroom", "lights": [LIGHT], "duration": 20, **old},
    )
    entry.add_to_hass(hass)
    await setup_alarm(hass, entry)
    assert entry.version == 2
    assert [(s["time"], s["days"]) for s in entry.options["schedules"]] == expected
    assert attrs(hass)["duration"] == 20
    assert not {"schedule", "wake_time", "days"} & set(entry.data)


async def options(hass, entry, step: str, *inputs: dict) -> dict:
    """Walk through the options from the menu."""
    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    for answer in ({"next_step_id": step}, *inputs):
        result = await flow.async_configure(result["flow_id"], answer)
    await hass.async_block_till_done()
    return result


async def test_schedules_in_the_options(hass, bulb, freezer):
    freezer.move_to(EVENING)
    entry = await setup_alarm(hass)
    await act(hass, "pause", until="2026-09-10")
    # another time, the rest as it was
    form = await options(hass, entry, "schedules", {"schedule": "work"})
    assert form["step_id"] == "edit_schedule"
    change = {"wake_time": "06:45:00", "days": ["tue", "mon"], "enabled": True}
    result = await hass.config_entries.options.async_configure(
        form["flow_id"], {**change, "name": "Work", "delete": False}
    )
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    assert attrs(hass)["schedules"][0] == {
        **WORK,
        "time": "06:45:00",
        "days": ["mon", "tue"],
    }
    assert attrs(hass)["paused_until"] == "2026-09-10"
    # a new one is named after its days
    await options(
        hass,
        entry,
        "add_schedule",
        {"wake_time": "09:00:00", "days": ["sun", "sat"], "enabled": False},
    )
    added = attrs(hass)["schedules"][2]
    assert (added["name"], added["days"]) == ("Weekend", ["sat", "sun"])
    assert added["enabled"] is False
    # and gone again
    await options(
        hass,
        entry,
        "schedules",
        {"schedule": added["id"]},
        {**change, "delete": True},
    )
    assert [s["id"] for s in attrs(hass)["schedules"]] == ["work", "weekend"]


async def test_options_flow_keeps_the_schedules(hass, bulb, freezer):
    freezer.move_to(EVENING)
    entry = await setup_alarm(hass)
    await act(hass, "set_tomorrow", time="08:00:00")
    await options(
        hass,
        entry,
        "settings",
        {"lights": [LIGHT], "duration": 45, "profile": "gentle"},
    )
    assert entry.options["schedules"] == [WORK, WEEKEND]
    assert attrs(hass)["duration"] == 45
    assert tomorrow(hass) == ("08", "08:00", "one_off")


# --- the sunrise --------------------------------------------------------------


async def test_a_sunrise_brightens_to_full(hass, bulb, freezer):
    freezer.move_to(NIGHT)
    await setup_alarm(hass)
    await act(hass, "start", duration=1)
    assert bulb.turn_on[0].data["brightness_pct"] == 1
    assert "transition" not in bulb.turn_on[0].data  # no fade from the old level
    bulb.report("on")
    for _ in range(13):
        await later(hass, freezer, seconds=5)
    assert bulb.turn_on[1].data["transition"] == 5
    assert bulb.brightness == sorted(bulb.brightness)
    assert bulb.brightness[-1] == 100
    assert attrs(hass)["phase"] == "finished"
    assert not bulb.turn_off


async def test_the_schedule_starts_the_sunrise(hass, bulb, freezer):
    freezer.move_to("2026-09-07 05:59:50+00:00")
    await setup_alarm(hass)
    assert not bulb.turn_on
    await later(hass, freezer, seconds=15)
    assert bulb.brightness == [1]
    assert attrs(hass)["phase"] == "sunrise"


async def test_resumes_halfway_after_a_restart(hass, bulb, freezer):
    freezer.move_to(SUNRISE)
    await setup_alarm(hass)
    assert 15 < bulb.brightness[0] < 30
    assert 0.5 < attrs(hass)["progress"] < 0.56


async def test_stop_ends_today_only(hass, bulb, freezer):
    freezer.move_to(SUNRISE)
    entry = await setup_alarm(hass)
    sent = len(bulb.turn_on)
    await act(hass, "stop")
    assert bulb.turn_off
    await later(hass, freezer, seconds=30)
    assert len(bulb.turn_on) == sent
    assert tomorrow(hass) == ("08", "06:30", "schedule")
    # a restart does not bring it back
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(bulb.turn_on) == sent


async def test_snooze_survives_a_restart(hass, bulb, freezer):
    freezer.move_to(SUNRISE)
    entry = await setup_alarm(hass)
    await act(hass, "snooze", minutes=2)
    assert attrs(hass)["phase"] == "snoozed"
    bulb.turn_on.clear()
    await hass.config_entries.async_reload(entry.entry_id)
    await later(hass, freezer, minutes=1)
    assert not bulb.turn_on
    await later(hass, freezer, seconds=65)
    assert bulb.brightness[0] <= 2


async def test_no_second_sunrise_after_a_snooze(hass, bulb, freezer):
    """The rest of the scheduled sunrise does not follow the snoozed one."""
    freezer.move_to("2026-09-07 06:05:00+00:00")
    await setup_alarm(hass)
    await act(hass, "snooze", minutes=1)
    bulb.turn_on.clear()
    for _ in range(80):  # to 06:18, well before the scheduled 06:30
        await later(hass, freezer, seconds=10)
    assert bulb.brightness == sorted(bulb.brightness)
    assert bulb.brightness[-1] == 100


async def test_lights_go_off_after_the_extra_time(hass, bulb, freezer):
    freezer.move_to("2026-09-07 06:29:00+00:00")
    await setup_alarm(hass, hold_minutes=2)
    await later(hass, freezer, seconds=65)
    assert bulb.brightness[-1] == 100
    assert attrs(hass)["phase"] == "finished"
    await later(hass, freezer, seconds=60)
    assert not bulb.turn_off
    await later(hass, freezer, seconds=65)
    assert bulb.turn_off


async def test_plain_light_gets_no_colour(hass, bulb, freezer):
    hass.states.async_set(LIGHT, "off", {"supported_color_modes": ["brightness"]})
    freezer.move_to(SUNRISE)
    await setup_alarm(hass)
    assert "rgb_color" not in bulb.turn_on[0].data


async def test_white_light_gets_a_colour_temperature(hass, bulb, freezer):
    white = {
        "supported_color_modes": ["color_temp"],
        "min_color_temp_kelvin": 2200,
        "max_color_temp_kelvin": 4000,
    }
    hass.states.async_set(LIGHT, "off", white)
    freezer.move_to(SUNRISE)
    await setup_alarm(hass)
    await later(hass, freezer, minutes=15)
    kelvins = [call.data["color_temp_kelvin"] for call in bulb.turn_on]
    assert kelvins[0] == 2200, "deep red is as warm as it gets"
    assert kelvins[-1] == 2524, "the amber it ends with"
    assert "rgb_color" not in bulb.turn_on[0].data


async def test_unavailable_light_is_skipped(hass, bulb, freezer, caplog):
    bulb.report("unavailable")
    freezer.move_to(SUNRISE)
    await setup_alarm(hass)
    assert not bulb.turn_on
    assert attrs(hass)["phase"] == "sunrise"
    assert f"{LIGHT} is unavailable" in caplog.text


async def test_changing_a_setting_does_not_interrupt(hass, bulb, freezer):
    freezer.move_to(SUNRISE)
    await setup_alarm(hass)
    await act(hass, "configure", max_brightness=50, profile="daylight")
    assert attrs(hass)["phase"] == "sunrise"
    assert not bulb.turn_off
    assert attrs(hass)["max_brightness"] == 50


async def test_buttons(hass, bulb, freezer):
    freezer.move_to(NIGHT)
    await setup_alarm(hass)
    await act(hass, "button.press", "button.bedroom_test_sunrise_1_min")
    assert attrs(hass)["phase"] == "sunrise"
    await act(hass, "button.press", "button.bedroom_snooze")
    assert attrs(hass)["phase"] == "snoozed"
    await act(hass, "button.press", "button.bedroom_stop")
    assert attrs(hass)["phase"] == "armed"


# --- tomorrow -----------------------------------------------------------------


async def test_tomorrow_off_and_on_again(hass, bulb, freezer):
    freezer.move_to(EVENING)
    entry = await setup_alarm(hass)
    assert tomorrow(hass) == ("08", "06:30", "schedule")
    await act(hass, "switch.turn_off", TOMORROW)
    assert tomorrow(hass) == ("08", None, "skipped")
    assert hass.states.get(TOMORROW).state == "off"
    assert attrs(hass)["next_wake"].day == 9
    await act(hass, "switch.turn_on", TOMORROW)
    assert tomorrow(hass) == ("08", "06:30", "schedule")
    assert entry.options["override"] is None
    assert entry.options["schedules"] == [WORK, WEEKEND]


async def test_skipped_tomorrow_stays_dark_the_day_after_works(hass, bulb, freezer):
    freezer.move_to(EVENING)
    await setup_alarm(hass)
    await act(hass, "switch.turn_off", TOMORROW)
    freezer.move_to("2026-09-08 06:15:00+00:00")
    await later(hass, freezer, seconds=5)
    assert not bulb.turn_on
    freezer.move_to("2026-09-09 06:15:00+00:00")
    await later(hass, freezer, seconds=5)
    assert bulb.turn_on


async def test_tomorrow_on_a_free_day_uses_the_last_time(hass, bulb, freezer):
    freezer.move_to("2026-09-11 06:10:00+00:00")  # Friday, during the sunrise
    await setup_alarm(hass, schedules=[WORK])
    freezer.move_to(FRIDAY_EVENING)
    await later(hass, freezer, seconds=5)
    assert tomorrow(hass) == ("12", None, "none")
    await act(hass, "switch.turn_on", TOMORROW)
    assert tomorrow(hass) == ("12", "06:30", "one_off")
    await act(hass, "switch.turn_off", TOMORROW)
    assert tomorrow(hass) == ("12", None, "none")


async def test_another_time_tomorrow_only(hass, bulb, freezer):
    freezer.move_to(EVENING)
    await setup_alarm(hass)
    await act(hass, "set_tomorrow", time="05:00:00")
    assert tomorrow(hass) == ("08", "05:00", "one_off")
    await act(hass, "reset_tomorrow")
    assert tomorrow(hass) == ("08", "06:30", "schedule")


async def test_switching_off_halfway_turns_the_lights_off(hass, bulb, freezer):
    freezer.move_to(SUNRISE)
    await setup_alarm(hass)
    await act(hass, "switch.turn_off", TOMORROW)
    assert bulb.turn_off
    assert attrs(hass)["phase"] == "armed"


# --- pause and schedules ------------------------------------------------------


async def test_pause_until_a_date(hass, bulb, freezer):
    freezer.move_to(EVENING)
    await setup_alarm(hass)
    await act(hass, "pause", until="2026-09-10")
    assert attrs(hass)["phase"] == "paused"
    assert hass.states.get(ALARM).state == "off"
    assert tomorrow(hass) == ("08", None, "paused")
    assert attrs(hass)["next_wake"].day == 11
    # a one-off still works, and can be taken back
    await act(hass, "switch.turn_on", TOMORROW)
    assert tomorrow(hass) == ("08", "06:30", "one_off")
    await act(hass, "switch.turn_off", TOMORROW)
    assert tomorrow(hass) == ("08", None, "paused")
    # over by itself
    freezer.move_to("2026-09-11 01:00:00+00:00")
    await later(hass, freezer, seconds=5)
    assert attrs(hass)["phase"] == "armed"
    assert hass.states.get(ALARM).state == "on"


async def test_pause_in_the_past_is_refused(hass, bulb, freezer):
    freezer.move_to(EVENING)
    await setup_alarm(hass)
    with pytest.raises(ServiceValidationError):
        await act(hass, "pause", until="2026-09-01")


async def test_switching_off_during_a_pause_is_for_good(hass, bulb, freezer):
    freezer.move_to(EVENING)
    await setup_alarm(hass)
    await act(hass, "pause", until="2026-09-10")
    await act(hass, "switch.turn_off")
    assert attrs(hass)["phase"] == "off"
    assert attrs(hass)["paused_until"] is None
    assert attrs(hass)["next_wake"] is None


async def test_alarm_off_until_further_notice(hass, bulb, freezer):
    freezer.move_to(EVENING)
    await setup_alarm(hass)
    await act(hass, "switch.turn_off")
    assert attrs(hass)["phase"] == "off"
    assert attrs(hass)["next_wake"] is None
    await act(hass, "switch.turn_on")
    assert attrs(hass)["next_wake"].day == 8


async def test_add_change_and_delete_a_schedule(hass, bulb, freezer):
    freezer.move_to(EVENING)
    await setup_alarm(hass)
    await act(hass, "save_schedule", name="Early", time="05:00:00", days=["wed", "tue"])
    [*_, early] = attrs(hass)["schedules"]
    assert early["days"] == ["tue", "wed"]
    assert hass.states.get("switch.bedroom_early").state == "on"
    assert tomorrow(hass) == ("08", "05:00", "schedule")

    await act(hass, "save_schedule", schedule_id=early["id"], time="05:15:00")
    assert tomorrow(hass) == ("08", "05:15", "schedule")
    await act(hass, "switch.turn_off", "switch.bedroom_early")
    assert tomorrow(hass) == ("08", "06:30", "schedule")

    await act(hass, "delete_schedule", schedule_id=early["id"])
    assert len(attrs(hass)["schedules"]) == 2
    assert hass.states.get("switch.bedroom_early") is None
    assert er.async_get(hass).async_get("switch.bedroom_early") is None
    with pytest.raises(ServiceValidationError):
        await act(hass, "delete_schedule", schedule_id=early["id"])


async def test_an_action_on_the_device_reaches_only_the_alarm(hass, bulb, freezer):
    freezer.move_to(EVENING)
    await setup_alarm(hass)
    device_id = er.async_get(hass).async_get(ALARM).device_id
    await hass.services.async_call(
        DOMAIN, "save_schedule", {"device_id": device_id, "name": "X"}, blocking=True
    )
    assert len(attrs(hass)["schedules"]) == 3


# --- around the sunrise -------------------------------------------------------


def _event(name: str) -> list[dict]:
    return [{"event": name}]


@pytest.fixture
def ran(hass: HomeAssistant) -> list[str]:
    events: list[str] = []
    for name in ("before", "after"):
        hass.bus.async_listen(name, lambda event: events.append(event.event_type))
    return events


ACTIONS = {"start_actions": _event("before"), "end_actions": _event("after")}


async def test_actions_once_around_a_snoozed_alarm(hass, bulb, freezer, ran):
    freezer.move_to("2026-09-07 06:29:30+00:00")
    await setup_alarm(hass, **ACTIONS)
    assert ran == ["before"]
    await act(hass, "snooze", minutes=1)
    assert ran == ["before"]
    for _ in range(40):
        await later(hass, freezer, seconds=10)
    assert ran == ["before", "after"]


async def test_end_actions_wait_until_the_lights_are_off(hass, bulb, freezer, ran):
    freezer.move_to(SUNRISE)
    await setup_alarm(hass, **ACTIONS)
    bulb.report("on")
    await act(hass, "stop")
    await later(hass, freezer, seconds=5)
    assert ran == ["before"]
    bulb.report("off")
    await later(hass, freezer, seconds=5)
    assert ran == ["before", "after"]


async def test_end_actions_run_when_the_end_was_missed(hass, bulb, freezer, ran):
    """Home Assistant restarts and is only back after the wake-up time."""
    freezer.move_to(SUNRISE)
    entry = await setup_alarm(hass, **ACTIONS)
    await hass.config_entries.async_unload(entry.entry_id)
    freezer.move_to("2026-09-07 07:00:00+00:00")
    await setup_alarm(hass, entry)
    assert ran == ["before", "after"]


HOME = {
    "condition": "numeric_state",
    "entity_id": "zone.home",
    "above": 0,
}


async def test_skipped_when_the_conditions_are_not_met(hass, bulb, freezer, ran):
    freezer.move_to(NIGHT)
    hass.states.async_set("zone.home", "0")
    entry = await setup_alarm(hass, conditions=[HOME], **ACTIONS)
    await later(hass, freezer, hours=3, minutes=1)
    assert not bulb.turn_on
    assert not ran
    assert attrs(hass)["phase"] == "armed"
    assert attrs(hass)["skipped"].isoformat() == "2026-09-07T06:30:00+00:00"
    assert tomorrow(hass) == ("08", "06:30", "schedule")
    # not looked at again, also not after a restart
    hass.states.async_set("zone.home", "1")
    await hass.config_entries.async_unload(entry.entry_id)
    await setup_alarm(hass, entry)
    await later(hass, freezer, minutes=5)
    assert not bulb.turn_on
    # and the next day it wakes as usual
    await later(hass, freezer, days=1)
    assert attrs(hass)["phase"] == "sunrise"
    assert attrs(hass)["skipped"] is None
    assert bulb.turn_on


async def test_conditions_do_not_end_a_sunrise(hass, bulb, freezer):
    freezer.move_to(SUNRISE)
    hass.states.async_set("zone.home", "1")
    entry = await setup_alarm(hass, conditions=[HOME])
    assert bulb.turn_on
    hass.states.async_set("zone.home", "0")
    await later(hass, freezer, seconds=5)
    assert attrs(hass)["phase"] == "sunrise"
    # nor when Home Assistant restarts halfway through, nor after a snooze
    await hass.config_entries.async_unload(entry.entry_id)
    await setup_alarm(hass, entry)
    assert attrs(hass)["phase"] == "sunrise"
    await act(hass, "snooze", minutes=2)
    await later(hass, freezer, minutes=2, seconds=5)
    assert attrs(hass)["phase"] == "sunrise"


async def test_conditions_do_not_matter_by_hand(hass, bulb, freezer):
    freezer.move_to(EVENING)
    hass.states.async_set("zone.home", "0")
    await setup_alarm(hass, conditions=[HOME])
    await act(hass, "start")
    assert attrs(hass)["phase"] == "sunrise"


@pytest.mark.parametrize(
    "broken",
    [{**HOME, "entity_id": "sensor.gone"}, {"condition": "does_not_exist"}],
)
async def test_a_broken_condition_is_ignored(hass, bulb, freezer, caplog, broken):
    freezer.move_to(SUNRISE)
    hass.states.async_set("zone.home", "1")
    entry = await setup_alarm(hass, conditions=[broken, HOME])
    assert attrs(hass)["phase"] == "sunrise"
    assert "ignoring a condition" in caplog.text
    # the others still count
    await hass.config_entries.async_remove(entry.entry_id)
    hass.states.async_set("zone.home", "0")
    await setup_alarm(hass, conditions=[broken, HOME])
    assert attrs(hass)["phase"] == "armed"


async def test_conditions_are_stored_as_entered(hass, bulb, freezer):
    freezer.move_to(EVENING)
    entry = await setup_alarm(hass)
    conditions = [
        {"condition": "template", "value_template": "{{ is_state('sun.sun', 'x') }}"},
        {
            "condition": "state",
            "entity_id": "person.me",
            "state": "home",
            "for": {"minutes": 5},
        },
    ]
    await options(
        hass, entry, "settings", {"lights": [LIGHT], "conditions": conditions}
    )
    assert entry.options["conditions"] == conditions
    assert json.loads(json.dumps(entry.options["conditions"])) == conditions
    await options(hass, entry, "settings", {"lights": [LIGHT]})
    assert "conditions" not in entry.options


async def test_failing_actions_do_not_stop_the_sunrise(hass, bulb, freezer):
    freezer.move_to(SUNRISE)
    await setup_alarm(hass, start_actions=[{"action": "does_not.exist"}])
    assert bulb.turn_on


async def test_adaptive_lighting_is_paused_for_every_sunrise(hass, bulb, freezer):
    """It resumes by itself once the light is off, so a snooze needs a new pause."""
    calls = async_mock_service(hass, "adaptive_lighting", "set_manual_control")
    freezer.move_to(SUNRISE)
    await setup_alarm(hass)
    assert calls[0].data == {"lights": [LIGHT], "manual_control": True}
    await act(hass, "snooze", minutes=1)
    assert len(calls) == 1
    await later(hass, freezer, seconds=65)
    assert len(calls) == 2
    for _ in range(40):
        await later(hass, freezer, seconds=10)
    assert attrs(hass)["phase"] == "finished"
    assert all(call.data["manual_control"] for call in calls), "no dip at wake-up"


async def test_adaptive_lighting_can_be_left_alone(hass, bulb, freezer):
    calls = async_mock_service(hass, "adaptive_lighting", "set_manual_control")
    freezer.move_to(SUNRISE)
    await setup_alarm(hass, adaptive_lighting=False)
    assert not calls
