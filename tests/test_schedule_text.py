"""Schedule text field: parse and format (SPEC-005 phase C1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from custom_components.terma_blue.schedule import (
    OFF,
    PAYLOAD_LENGTH,
    Slot,
    Target,
    decode_frame,
    decode_week,
    encode_payload,
)
from custom_components.terma_blue.schedule_text import (
    ScheduleTextError,
    format_schedule,
    parse_schedule,
    program_lines,
)

FIXTURE = Path(__file__).parent / "fixtures" / "captures" / "012-schedule-frames.txt"
PAYLOAD_012 = b"".join(
    decode_frame(bytes.fromhex(f), n) for n, f in enumerate(FIXTURE.read_text().split("/"), 1)
)
OWNER = decode_week(PAYLOAD_012, early_start=0).days  # Mon-Fri 07-22, Sat-Sun 07-23, room 24
ROOM_24 = Slot(Target.ROOM, 24)


def test_owner_program_round_trip() -> None:
    assert format_schedule(OWNER, "pl") == "pn-pt 7-22 24; sb-nd 7-23 24"
    assert format_schedule(OWNER, "en") == "mo-fr 7-22 24; sa-su 7-23 24"
    assert parse_schedule("pn-pt 7-22 24; sb-nd 7-23 24") == OWNER
    assert encode_payload(parse_schedule("mo-fr 07:00-22:00 24; sa,su 7-23 24")) == PAYLOAD_012


def test_program_lines() -> None:
    assert program_lines(OWNER, "pl") == [
        "pn-pt  7:00–22:00  pomieszczenie 24 °C",
        "sb-nd  7:00–23:00  pomieszczenie 24 °C",
    ]
    days = parse_schedule("sa 45g; śr 7-8 22")
    assert program_lines(days, "en") == ["we  7:00–8:00  room 22 °C", "sa  all day  element 45 °C"]
    assert program_lines(days, "pl") == [
        "śr  7:00–8:00  pomieszczenie 22 °C",
        "sb  cały dzień  grzałka 45 °C",
    ]


def test_element_suffix_per_language() -> None:
    days = parse_schedule("sa 45g")
    assert format_schedule(days, "pl") == "sb 45g"
    assert format_schedule(days, "en") == "sa 45h"
    assert parse_schedule("sa 45h") == days


@pytest.mark.parametrize(
    "text",
    [
        "pn 6:30-8 22, 18-22 24; wt,cz 45G; sb 7-24 40h",
        "Mo 06:30-08:00 22, 18:00-22:00 24; tu, th 45g; sa 7-24 40g",
        "pn 6:30 - 8 22 , 18–22 24 ; wt,cz 45g ; sb 7-24 40g ;",
    ],
)
def test_parse_variants(text: str) -> None:
    days = parse_schedule(text)
    assert days[0][12] == OFF and days[0][13] == Slot(Target.ROOM, 22)  # 6:00 off, 6:30 on
    assert days[0][15] == Slot(Target.ROOM, 22) and days[0][16] == OFF  # 8:00 off again
    assert days[0][36:44] == (ROOM_24,) * 8
    assert days[1] == (Slot(Target.HEATER, 45),) * 48 == days[3]
    assert days[2] == (OFF,) * 48
    assert days[5] == (OFF,) * 14 + (Slot(Target.HEATER, 40),) * 34
    assert format_schedule(days, "pl") == "pn 6:30-8 22, 18-22 24; wt,cz 45g; sb 7-24 40g"


def test_polish_aliases_and_off() -> None:
    assert parse_schedule("śr 7-8 20") == parse_schedule("sr 7-8 20")
    assert parse_schedule("so 7-8 20") == parse_schedule("sb 7-8 20")
    empty = parse_schedule("wył")
    assert empty == ((OFF,) * 48,) * 7
    assert format_schedule(empty, "pl") == "wył."
    assert format_schedule(empty, "en") == "off"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "empty schedule"),
        ("pn 7:15-22 24", "only full or half hours"),
        ("pn 7-25 24", "only full or half hours"),
        ("xx 7-22 24", "unknown day"),
        ("pt-pn 7-22 24", "must go forward"),
        ("pn 7-22 24; pn-wt 8-9 20", "listed twice"),
        ("pn", "no time blocks"),
        ("pn 7-22", "expected FROM-TO TEMP"),
        ("pn 22-7 24", "start must be before end"),
        ("pn 7-10 24, 9-12 22", "blocks overlap"),
        ("pn 7-22 35", "room temperature must be 15–30"),
        ("pn 7-22 25g", "element temperature must be 30–60"),
    ],
)
def test_parse_errors(text: str, message: str) -> None:
    with pytest.raises(ScheduleTextError, match=message):
        parse_schedule(text)


def test_payload_has_padding() -> None:
    payload = encode_payload(parse_schedule("nd 45g"))
    assert len(payload) == PAYLOAD_LENGTH
    assert payload[6 * 48 :] == bytes([0x80 | 45]) * 48 + bytes(4)


def test_errors_in_polish() -> None:
    with pytest.raises(ScheduleTextError) as err:
        parse_schedule("pn 7:15-22 24")
    assert err.value.message("pl") == "pn 7:15: tylko pełne godziny lub połówki, 0–24."
    assert err.value.message("en") == str(err.value) == "pn 7:15: only full or half hours, 0–24."


def test_repeated_day_named_in_the_language() -> None:
    with pytest.raises(ScheduleTextError) as err:
        parse_schedule("pn 7-22 24; pn-wt 8-9 20")
    assert err.value.message("pl") == "pn-wt: dzień pn wpisany dwa razy."
    assert err.value.message("en") == "pn-wt: day mo is listed twice."
