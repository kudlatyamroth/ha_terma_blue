"""One-line heater status for the climate card (`status` attribute, SPEC-007 step 3b)."""

from __future__ import annotations

from datetime import datetime, timedelta

from .protocol import MANUAL_MODES, SCHEDULE_MODES, TIMER_MODES, KtxMode, timer_mode
from .schedule import WeekSchedule, next_change, slot_at

TEXTS = {
    "en": {
        "off": "Off",
        "manual": "{t} °C",
        "schedule": "{t}",
        "schedule_off": "off",
        "until": " until {at}",
        "timer": "{t} °C",
        "timer_off": ", turns off at {at}",
        "timer_return": ", returns at {at}",
        "antifreeze": "Antifreeze",
        "error_overheat": "Error: overheat",
        "error_thermistor": "Error: temperature sensor",
        "error_work_on_dry": "Error: dry run",
        "error_open_co": "Error: open heating circuit",
    },
    "pl": {
        "off": "Wyłączony",
        "manual": "{t} °C",
        "schedule": "{t}",
        "schedule_off": "wył.",
        "until": " do {at}",
        "timer": "{t} °C",
        "timer_off": ", wyłączy się o {at}",
        "timer_return": ", powrót o {at}",
        "antifreeze": "Przeciwzamrożeniowy",
        "error_overheat": "Błąd: przegrzanie",
        "error_thermistor": "Błąd: czujnik temperatury",
        "error_work_on_dry": "Błąd: praca na sucho",
        "error_open_co": "Błąd: otwarty obieg CO",
    },
}
TIMER_REFRESH_DELAY = timedelta(seconds=15)
# The heater clock may be a little off until clock sync (step 4) runs.
SCHEDULE_REFRESH_DELAY = timedelta(seconds=30)


def _hhmm(when: datetime) -> str:
    # shortcut: no weekday for a change more than a day away, add it if someone asks.
    return when.strftime("%H:%M")


def status_text(
    mode: KtxMode | None,
    setpoint: float | None,
    timer_end: datetime | None,
    week: WeekSchedule | None,
    now: datetime,
    language: str,
) -> str | None:
    """`24 °C do 22:00`, `wył. do 07:00`, `22 °C, wyłączy się o 20:31`, … (pl, else en); the preset names the mode."""
    text = TEXTS["pl" if language.startswith("pl") else "en"]
    temp = f"{setpoint:g}" if setpoint is not None else "?"
    if mode is None:
        return None
    if mode is KtxMode.OFF:
        return text["off"]
    if mode in MANUAL_MODES:
        return text["manual"].format(t=temp)
    if mode in SCHEDULE_MODES:
        if week is None:
            return text["schedule"].format(t=f"{temp} °C")
        slot = slot_at(week, now)
        value = text["schedule_off"] if slot.is_off else f"{slot.temperature} °C"
        result = text["schedule"].format(t=value)
        if (change := next_change(week, now)) is not None:
            result += text["until"].format(at=_hhmm(change))
        return result
    if mode in TIMER_MODES:
        result = text["timer"].format(t=temp)
        if timer_end is not None:
            turns_off = mode in (timer_mode(False, True), timer_mode(True, True))
            result += text["timer_off" if turns_off else "timer_return"].format(at=_hhmm(timer_end))
        return result
    return text[mode.name.lower()]  # antifreeze, errors (same labels as the mode translations)


def next_refresh(
    mode: KtxMode | None, timer_end: datetime | None, week: WeekSchedule | None, now: datetime
) -> datetime | None:
    """When to read the heater again so the card follows a timer end or a schedule change."""
    if mode in TIMER_MODES and timer_end is not None:
        return timer_end + TIMER_REFRESH_DELAY
    if mode in SCHEDULE_MODES and week is not None and (change := next_change(week, now)):
        return change + SCHEDULE_REFRESH_DELAY
    return None
