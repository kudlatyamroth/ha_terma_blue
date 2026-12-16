"""Weekly schedule as one line of text (SPEC-005 phase C), e.g. `pn-pt 7-22 24; sb-nd 7-23 24`.

Pure: parse (Polish or English day names) and format (HA language). No Home Assistant imports.
"""

from __future__ import annotations

import re

from .schedule import (
    DAYS_IN_WEEK,
    HEATER_RANGE,
    OFF,
    ROOM_RANGE,
    SLOT_MINUTES,
    SLOTS_PER_DAY,
    Slot,
    Target,
)

type Days = tuple[tuple[Slot, ...], ...]

DAY_NAMES = {
    "pl": ("pn", "wt", "sr", "cz", "pt", "sb", "nd"),
    "en": ("mo", "tu", "we", "th", "fr", "sa", "su"),
}
DAY_ALIASES = {name: index for names in DAY_NAMES.values() for index, name in enumerate(names)}
DAY_ALIASES |= {"śr": 2, "so": 5}
OFF_WORDS = {"off", "wył", "wył.", "wyl", "wyl."}
WORDS = {
    "pl": {"off": "wył.", "room": "pomieszczenie", "heater": "grzałka", "all_day": "cały dzień"},
    "en": {"off": "off", "room": "room", "heater": "element", "all_day": "all day"},
}
HEATER_SUFFIXES = ("g", "h")
HEATER_SUFFIX = {"pl": "g", "en": "h"}  # g = grzałka, h = heating element; both parse
# Program lines are read, not typed: Polish `śr` there; the text field keeps ASCII `sr`.
PROGRAM_DAY_NAMES = {**DAY_NAMES, "pl": ("pn", "wt", "śr", "cz", "pt", "sb", "nd")}

_TIME = r"(\d{1,2}(?::\d{2})?)"
_GROUP = re.compile(r"([^\d]*)(.*)")
_BLOCK = re.compile(rf"^(?:{_TIME}\s*[-–]\s*{_TIME}\s+)?(\d{{1,2}})\s*([gh]?)$")


# Same texts as `exceptions.schedule_*` in translations/ without the "Schedule not changed: " prefix
# (tests/test_translations.py checks they match).
ERRORS = {
    "time": (
        "{where} {value}: only full or half hours, 0–24.",
        "{where} {value}: tylko pełne godziny lub połówki, 0–24.",
    ),
    "day": (
        "{where}: unknown day (use mo tu we th fr sa su).",
        "{where}: nieznany dzień (użyj pn wt sr cz pt sb nd).",
    ),
    "day_order": (
        "{where}: a day range must go forward (Monday first).",
        "{where}: zakres dni musi iść do przodu (od poniedziałku).",
    ),
    "heater": (
        "{where} {value}: element temperature must be 30–60 °C.",
        "{where} {value}: temperatura grzałki musi wynosić 30–60 °C.",
    ),
    "room": (
        "{where} {value}: room temperature must be 15–30 °C (for element, add h, e.g. 45h).",
        "{where} {value}: temperatura pomieszczenia musi wynosić 15–30 °C (dla grzałki dodaj g, np. 45g).",
    ),
    "empty": (
        'empty schedule; enter "off" for no heating at all.',
        "pusty harmonogram; wpisz „wył”, aby wyłączyć grzanie na cały tydzień.",
    ),
    "twice": ("{where}: day {value} is listed twice.", "{where}: dzień {value} wpisany dwa razy."),
    "no_blocks": (
        "{where}: no time blocks (e.g. {where} 7-22 24).",
        "{where}: brak godzin i temperatury (np. {where} 7-22 24).",
    ),
    "block": (
        "{where} {value}: expected FROM-TO TEMP, e.g. 7-22 24.",
        "{where} {value}: oczekiwano OD-DO TEMP, np. 7-22 24.",
    ),
    "backwards": (
        "{where} {value}: start must be before end (split at midnight).",
        "{where} {value}: początek musi być przed końcem (podziel o północy).",
    ),
    "overlap": ("{where} {value}: blocks overlap.", "{where} {value}: bloki nachodzą na siebie."),
}


class ScheduleTextError(ValueError):
    """The text is not a valid schedule; the message names the wrong part (English by default)."""

    def __init__(
        self, key: str, where: str = "", value: str = "", day_index: int | None = None
    ) -> None:
        """Keep the parts so the message can be given in the HA language."""
        self.key, self.where, self.value, self.day_index = key, where, value, day_index
        super().__init__(self.message("en"))

    def placeholders(self, language: str) -> dict[str, str]:
        """`where` / `value` for the message; a repeated day is named in `language`."""
        value = self.value
        if self.day_index is not None:
            value = DAY_NAMES[_language(language)][self.day_index]
        return {"where": self.where, "value": value}

    def message(self, language: str) -> str:
        """The message in Polish or English."""
        english, polish = ERRORS[self.key]
        template = polish if _language(language) == "pl" else english
        return template.format(**self.placeholders(language))


def _language(language: str) -> str:
    return "pl" if language.startswith("pl") else "en"


def _slot_index(value: str, where: str) -> int:
    hour_text, _, minute_text = value.partition(":")
    hour, minute = int(hour_text), int(minute_text or 0)
    if minute not in (0, SLOT_MINUTES) or hour > 24 or (hour == 24 and minute):
        raise ScheduleTextError("time", where, value)
    return hour * 2 + minute // SLOT_MINUTES


def _parse_days(text: str) -> list[int]:
    days: list[int] = []
    for item in text.split(","):
        first, _, last = item.partition("-")
        if first not in DAY_ALIASES or (last and last not in DAY_ALIASES):
            raise ScheduleTextError("day", item)
        start = DAY_ALIASES[first]
        end = DAY_ALIASES[last] if last else start
        if end < start:
            raise ScheduleTextError("day_order", item)
        days.extend(range(start, end + 1))
    return days


def _parse_slot(temperature: str, suffix: str, where: str) -> Slot:
    value = int(temperature)
    if suffix:
        if value not in HEATER_RANGE:
            raise ScheduleTextError("heater", where, temperature + suffix)
        return Slot(Target.HEATER, value)
    if value not in ROOM_RANGE:
        raise ScheduleTextError("room", where, temperature)
    return Slot(Target.ROOM, value)


def parse_schedule(text: str) -> Days:
    """Parse the whole week; days not listed are off. `off` / `wył` = an empty week."""
    text = text.strip().lower()
    if not text:
        raise ScheduleTextError("empty")
    week = [[OFF] * SLOTS_PER_DAY for _ in range(DAYS_IN_WEEK)]
    if text in OFF_WORDS:
        return tuple(tuple(day) for day in week)
    seen: set[int] = set()
    for group in filter(None, (g.strip() for g in text.split(";"))):
        # days are letters, blocks start with a digit: `pn, sr 7-22 24` works too
        split = _GROUP.match(group)
        days_text = re.sub(r"\s+", "", split[1]) if split else group
        blocks_text = split[2] if split else ""
        days = _parse_days(days_text)
        if repeated := seen.intersection(days):
            raise ScheduleTextError("twice", days_text, day_index=min(repeated))
        seen.update(days)
        if not blocks_text.strip():
            raise ScheduleTextError("no_blocks", days_text)
        slots = [OFF] * SLOTS_PER_DAY
        for block in (b.strip() for b in blocks_text.split(",")):
            match = _BLOCK.match(block)
            if match is None:
                raise ScheduleTextError("block", days_text, block)
            start_text, end_text, temperature, suffix = match.groups()
            where = days_text
            start = _slot_index(start_text, where) if start_text else 0
            end = _slot_index(end_text, where) if end_text else SLOTS_PER_DAY
            if start >= end:
                raise ScheduleTextError("backwards", where, block)
            slot = _parse_slot(temperature, suffix, where)
            if any(s is not OFF for s in slots[start:end]):
                raise ScheduleTextError("overlap", where, block)
            slots[start:end] = [slot] * (end - start)
        for day in days:
            week[day] = list(slots)
    return tuple(tuple(day) for day in week)


def _runs(day: tuple[Slot, ...]) -> tuple[tuple[int, int, Slot], ...]:
    """Non-off runs of equal slots as (start, end, slot)."""
    runs: list[tuple[int, int, Slot]] = []
    start = 0
    for index in range(1, SLOTS_PER_DAY + 1):
        if index == SLOTS_PER_DAY or day[index] != day[start]:
            if not day[start].is_off:
                runs.append((start, index, day[start]))
            start = index
    return tuple(runs)


def _groups(days: Days) -> list[tuple[list[int], tuple[tuple[int, int, Slot], ...]]]:
    """Days with the same blocks, in week order; off days left out."""
    groups: dict[tuple[tuple[int, int, Slot], ...], list[int]] = {}
    for index, day in enumerate(days):
        if runs := _runs(day):
            groups.setdefault(runs, []).append(index)
    return sorted(((d, r) for r, d in groups.items()), key=lambda group: group[0][0])


def _days_text(days: list[int], names: tuple[str, ...]) -> str:
    parts: list[str] = []
    start = previous = days[0]
    for day in [*days[1:], None]:
        if day is not None and day == previous + 1:
            previous = day
            continue
        parts.append(names[start] if start == previous else f"{names[start]}-{names[previous]}")
        if day is not None:
            start = previous = day
    return ",".join(parts)


def _time(index: int, full: bool) -> str:
    hour, minute = divmod(index * SLOT_MINUTES, 60)
    if full:
        return f"{hour}:{minute:02d}"
    return f"{hour}:{minute:02d}" if minute else str(hour)


def _temperature(slot: Slot, lang: str) -> str:
    suffix = HEATER_SUFFIX[lang] if slot.target is Target.HEATER else ""
    return f"{slot.temperature}{suffix}"


def format_schedule(days: Days, language: str) -> str:
    """Shortest text for the week, e.g. `pn-pt 7-22 24; sb-nd 7-23 24`; parses back to `days`."""
    lang = _language(language)
    groups = _groups(days)
    if not groups:
        return WORDS[lang]["off"]
    parts = []
    for group_days, runs in groups:
        blocks = ", ".join(
            _temperature(slot, lang)
            if (start, end) == (0, SLOTS_PER_DAY)
            else f"{_time(start, False)}-{_time(end, False)} {_temperature(slot, lang)}"
            for start, end, slot in runs
        )
        parts.append(f"{_days_text(group_days, DAY_NAMES[lang])} {blocks}")
    return "; ".join(parts)


def program_lines(days: Days, language: str) -> list[str]:
    """One readable line per day group, e.g. `pn-pt  7:00–22:00  pomieszczenie 24 °C`."""
    lang = _language(language)
    words = WORDS[lang]
    groups = _groups(days)
    if not groups:
        return [words["off"]]
    lines = []
    for group_days, runs in groups:
        blocks = ", ".join(
            (
                words["all_day"]
                if (start, end) == (0, SLOTS_PER_DAY)
                else f"{_time(start, True)}–{_time(end, True)}"
            )
            + f"  {words['heater' if slot.target is Target.HEATER else 'room']} {slot.temperature} °C"
            for start, end, slot in runs
        )
        lines.append(f"{_days_text(group_days, PROGRAM_DAY_NAMES[lang])}  {blocks}")
    return lines
