"""Status text and refresh times for the climate card (SPEC-007 step 3b)."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from custom_components.terma_moa_blue.protocol import KtxMode
from custom_components.terma_moa_blue.schedule import decode_frame, decode_week
from custom_components.terma_moa_blue.status import next_refresh, status_text

TZ = ZoneInfo("Europe/Warsaw")
FIXTURE = Path(__file__).parent / "fixtures" / "captures" / "012-schedule-frames.txt"
# Owner's program (capture 012): Mon-Fri 07-22, Sat-Sun 07-23, room 24 °C.
WEEK = decode_week(
    b"".join(
        decode_frame(bytes.fromhex(f), n)
        for n, f in enumerate(FIXTURE.read_text().split("/"), start=1)
    ),
    early_start=0,
)
MONDAY_2015 = datetime(2026, 12, 14, 20, 15, tzinfo=TZ)
MONDAY_2230 = datetime(2026, 12, 14, 22, 30, tzinfo=TZ)
END = datetime(2026, 12, 14, 20, 31, tzinfo=TZ)


@pytest.mark.parametrize(
    ("mode", "setpoint", "now", "language", "text"),
    [
        (KtxMode.SCHEDULE_ROOM, 24.0, MONDAY_2015, "pl", "24 °C do 22:00"),
        (KtxMode.SCHEDULE_ROOM, None, MONDAY_2230, "pl", "wył. do 07:00"),
        (KtxMode.SCHEDULE_ROOM, 24.0, MONDAY_2015, "en", "24 °C until 22:00"),
        (KtxMode.TIMER_ROOM, 22.0, MONDAY_2015, "pl", "22 °C, wyłączy o 20:31"),
        (KtxMode.TIMER_RETURN_ELEMENT, 50.0, MONDAY_2015, "pl", "50 °C, powrót o 20:31"),
        (KtxMode.MANUAL_ELEMENT, 45.0, MONDAY_2015, "pl", "45 °C"),
        (KtxMode.OFF, None, MONDAY_2015, "pl", "Wyłączony"),
        (KtxMode.OFF, None, MONDAY_2015, "de", "Off"),
        (KtxMode.ERROR_OVERHEAT, None, MONDAY_2015, "pl", "error_overheat"),
        (None, None, MONDAY_2015, "pl", None),
    ],
)
def test_status_text(
    mode: KtxMode | None, setpoint: float | None, now: datetime, language: str, text: str | None
) -> None:
    assert status_text(mode, setpoint, END, WEEK, now, language) == text


def test_status_without_schedule_or_timer_end() -> None:
    assert status_text(KtxMode.SCHEDULE_ROOM, 24.0, None, None, MONDAY_2015, "pl") == ("24 °C")
    assert status_text(KtxMode.TIMER_ROOM, 22.0, None, WEEK, MONDAY_2015, "pl") == "22 °C"


def test_next_refresh() -> None:
    assert next_refresh(KtxMode.TIMER_ROOM, END, WEEK, MONDAY_2015) == END + timedelta(seconds=15)
    assert next_refresh(KtxMode.SCHEDULE_ROOM, None, WEEK, MONDAY_2015) == datetime(
        2026, 12, 14, 22, 0, 30, tzinfo=TZ
    )
    assert next_refresh(KtxMode.MANUAL_ROOM, None, WEEK, MONDAY_2015) is None
