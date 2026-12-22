<img src="custom_components/sunrise_alarm/brand/icon.png" width="96" align="right" alt="">

# Sunrise Alarm

Home Assistant custom integration that turns any `light` entities into a
wake-up light: a gradual sunrise of brightness and colour that finishes at your
wake-up time.

One device per alarm, aimed at one or more lights, with as many schedules as you
like. Change only tomorrow without touching a schedule, pause for a holiday, and
control it all from a tile.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/tile-dark.png">
  <img src="docs/tile-light.png" width="346" alt="Two tiles side by side: a
  ceiling light that is off, and the wake-up light with 'Tomorrow 6:30 AM'.">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/dialog-dark.png">
  <img src="docs/dialog-light.png" width="346" alt="The dialog of the wake-up
  light: tomorrow's alarm at 06:30 with a switch, the schedules Weekdays at 6:30
  AM and Weekend at 7:30 AM, a button to add a schedule, and On, Pause and Off
  for all schedules.">
</picture>

> [!NOTE]
> This is a fork of [sibizaestruch/sunrise-alarm](https://github.com/sibizaestruch/sunrise-alarm)
> by Salva Ibiza, who made the sunrise curves, the light profiles and the clock
> based engine. Scheduling, the card and the actions are different here, see
> [Coming from the original](#coming-from-the-original).

## Install

Needs Home Assistant 2026.1 or newer.

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=thomastunc&repository=sunrise-alarm&category=integration)

Or add `https://github.com/thomastunc/sunrise-alarm` as a custom repository of
the type *Integration*. Download it and restart Home Assistant. By hand: copy
`custom_components/sunrise_alarm` into `/config/custom_components/` and restart.

It uses the same domain as the original, so only one of the two can be
installed.

Then **Settings → Devices & services → Add integration → Sunrise Alarm**.

## The tile

The integration registers its own card, there is no resource to add. Pick
**Sunrise Alarm** in the card picker, or:

```yaml
type: custom:sunrise-alarm-card
entity: switch.bedroom
```

| Option | |
| --- | --- |
| `entity` | The alarm switch (required) |
| `name`, `icon` | Instead of those of the switch |
| `color` | A Home Assistant colour name or a CSS colour, `orange` by default |

- **Tap the icon** to switch tomorrow's alarm off or on. Only tomorrow: the
  schedules stay as they are. Without an alarm tomorrow it sets a one-off, at the
  time you used last.
- **Tap the rest** for the dialog: tomorrow's time, the schedules, a pause, the
  light settings, and snooze and stop while the alarm is going.

"Tomorrow" is the coming morning. After midnight that is today, until the alarm
has been.

## How it decides

For each day, the first of these that applies:

1. a one-off change for that day;
2. a pause, or the alarm switched off: no alarm;
3. the earliest enabled schedule for that weekday.

Then, when the sunrise is about to start, it checks the conditions under *Only
wake up when*. If they are not met, that alarm is skipped, one-off or not, and
the dialog says so. They are not checked again later that morning, nor when you
run the alarm by hand. A condition that cannot be checked, for example because
its entity is gone, is ignored and logged: rather a sunrise too many than
oversleeping.

A one-off also goes off during a pause. A pause includes its last day and ends
by itself.

The light is computed from the clock every 5 seconds, so a restart during a
sunrise resumes at the right brightness.

## Settings

Shared by every schedule of an alarm.

| Setting | |
| --- | --- |
| Lights | One or more |
| Sunrise duration, maximum brightness, profile | What the sunrise looks like |
| Lights off after wake-up | 0 leaves them on |
| Snooze time | Lights off, then a 5 minute sunrise |
| Pause Adaptive Lighting | Marks the lights as manually controlled in [Adaptive Lighting](https://github.com/basnijholt/adaptive-lighting) for the sunrise. It takes them back once they have been off |
| Only wake up when | Any Home Assistant conditions, for example that someone is home. Leave empty to always wake up |
| Actions before the sunrise | Run once, just before the lights turn on |
| Actions after the alarm | Run once when it is over: complete with the lights left on, switched off, or stopped. Not on a snooze |

*Configure* of the integration has all of these, and the schedules as well for
who does not use the tile. The dialog has the schedules and everything about the
sunrise and snooze.

Lights that only do white get a matching colour temperature instead of a colour.

## Entities

| Entity | |
| --- | --- |
| Switch, named after the alarm | On = the schedules are active. Its attributes hold everything the card shows |
| Switch *Tomorrow* | The coming morning only |
| Switch per schedule | |
| Sensor *Next wake-up* | Timestamp |
| Buttons | Test (1 minute), run now, snooze, stop |

## Actions

All of them target the alarm switch.

| Action | Fields |
| --- | --- |
| `sunrise_alarm.start` | `duration` in minutes |
| `sunrise_alarm.stop` | |
| `sunrise_alarm.snooze` | `minutes` |
| `sunrise_alarm.set_tomorrow` | `enabled`, `time` |
| `sunrise_alarm.reset_tomorrow` | |
| `sunrise_alarm.pause` | `until`, the last day without an alarm |
| `sunrise_alarm.resume` | |
| `sunrise_alarm.save_schedule` | `schedule_id` to change one, `name`, `time`, `days`, `enabled` |
| `sunrise_alarm.delete_schedule` | `schedule_id` |
| `sunrise_alarm.configure` | `duration`, `max_brightness`, `profile`, `hold_minutes`, `snooze_minutes` |

```yaml
action: sunrise_alarm.set_tomorrow
target:
  entity_id: switch.bedroom
data:
  time: "08:15"
```

## Coming from the original

An existing alarm is migrated: its times per weekday become schedules, one per
time. The card keeps its type, `custom:sunrise-alarm-card`, so it turns into the
tile. The actions `set_schedule` and `set_days` are gone, use `save_schedule`.
Going back to the original means adding the alarm again.

## Profiles

Pick one when you add the alarm, and change it later in the dialog under *Light
and snooze*:

| Profile | Shape |
| --- | --- |
| `philips` | Starts at the lowest level, steady climb, ends amber (~2500K) |
| `gentle` | Smooth ramp, no last-minute surge, warm to the end |
| `daylight` | Usable light early, ends near white — for dark mornings |

<img src="docs/profiles.gif" width="480" alt="The three profiles running side
by side: each bar is the whole 30-minute sunrise as a gradient, lit left to
right by a sweeping playhead, philips still dark at the halfway mark where
daylight is already bright.">

## Tuning the curve

A profile is just a list of control points in
`custom_components/sunrise_alarm/sunrise.py`. Edit them, or add a profile to
`PROFILES` with a label under `selector.profile` in `translations/`, then look
before touching the bulb:

```bash
uv run python scripts/simulate_sunrise.py --duration 30 --profile gentle
```

## Development

```bash
uv sync            # installs homeassistant + pytest + ruff
uv run pytest
uv run ruff check .
```

Local Home Assistant with the integration mounted:

```bash
mkdir -p config/custom_components
ln -s ../../custom_components/sunrise_alarm config/custom_components/sunrise_alarm
docker run --rm -p 8123:8123 -v "$PWD/config:/config" \
  ghcr.io/home-assistant/home-assistant:stable
```

Then open http://localhost:8123. A `light.*` demo entity can be added with the
`demo` integration or a `template` light.

The brand icon is generated, not hand-drawn — edit and re-run:

```bash
uv run --no-project --with pillow python scripts/make_icon.py
```

So is the profiles GIF — re-run it after retuning the curves:

```bash
uv run --no-project --with pillow python scripts/make_profiles_gif.py
```

Hassfest validation:

```bash
docker run --rm -v "$PWD:/github/workspace" ghcr.io/home-assistant/hassfest:latest
```
