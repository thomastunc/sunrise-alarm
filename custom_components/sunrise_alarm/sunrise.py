"""The sunrise curve: brightness and colour for a progress between 0 and 1.

Pure Python: no Home Assistant imports, so it can be unit tested and run from
scripts/simulate_sunrise.py.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Point:
    """Control point of the sunrise curve."""

    at: float  # progress 0.0 - 1.0
    brightness: float  # percent 0 - 100
    rgb: tuple[int, int, int]


# Tune these against the real bulb; the points *are* the brightness curve, so
# no separate easing function is needed.
PROFILES: dict[str, tuple[Point, ...]] = {
    # Philips-inspired: starts at the lowest level, steady climb, ends amber
    # (~2500K). Pair with a low max_brightness for a dark bedroom.
    "philips": (
        Point(0.00, 1, (255, 15, 0)),
        Point(0.20, 5, (255, 40, 0)),
        Point(0.40, 15, (255, 70, 5)),
        Point(0.60, 35, (255, 105, 20)),
        Point(0.80, 65, (255, 135, 45)),
        Point(1.00, 100, (255, 160, 70)),
    ),
    # Gentle: smoother ramp, no last-minute surge, stays warm to the end.
    "gentle": (
        Point(0.00, 1, (255, 30, 0)),
        Point(0.20, 4, (255, 60, 5)),
        Point(0.40, 12, (255, 100, 15)),
        Point(0.60, 28, (255, 140, 40)),
        Point(0.80, 55, (255, 180, 90)),
        Point(1.00, 100, (255, 214, 170)),
    ),
    # Daylight: usable light early, ends near white. For dark winter mornings.
    "daylight": (
        Point(0.00, 1, (255, 25, 0)),
        Point(0.10, 3, (255, 60, 0)),
        Point(0.30, 15, (255, 120, 20)),
        Point(0.50, 40, (255, 170, 60)),
        Point(0.75, 75, (255, 214, 140)),
        Point(1.00, 100, (255, 240, 220)),
    ),
}

SUNRISE: tuple[Point, ...] = PROFILES["philips"]


def kelvin(rgb: tuple[int, int, int]) -> int:
    """Return the colour temperature closest to a colour of the sunrise.

    For lights that only do white. Judged by its green, which rises steadily
    from red to white. The usual conversion takes deep red for a cool white.
    """
    return round(100 * math.exp((rgb[1] + 161.12) / 99.47))


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def state_at(
    progress: float, max_brightness: float = 100, points: tuple[Point, ...] = SUNRISE
) -> tuple[int, tuple[int, int, int]]:
    """Return (brightness_pct, rgb) for a progress value, clamped to [0, 1]."""
    p = min(1.0, max(0.0, progress))
    lo, hi = points[0], points[-1]
    for a, b in zip(points, points[1:]):
        if p <= b.at:
            lo, hi = a, b
            break
    t = 0.0 if hi.at == lo.at else (p - lo.at) / (hi.at - lo.at)
    brightness = _lerp(lo.brightness, hi.brightness, t) * max_brightness / 100
    rgb = tuple(round(_lerp(c, d, t)) for c, d in zip(lo.rgb, hi.rgb))
    return max(1, round(brightness)), rgb  # type: ignore[return-value]
