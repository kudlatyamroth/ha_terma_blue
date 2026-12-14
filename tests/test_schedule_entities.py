"""Schedule sensors and option numbers on the owner's schedule (capture 012)."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from zoneinfo import ZoneInfo

import pytest
from bleak.backends.device import BLEDevice
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util import dt as dt_util

from custom_components.terma_moa_blue import sensor
from custom_components.terma_moa_blue.api import TermaMoaBlueDevice
from custom_components.terma_moa_blue.coordinator import TermaMoaBlueCoordinator
from custom_components.terma_moa_blue.number import OPTIONS, TermaOptionNumber
from custom_components.terma_moa_blue.schedule import decode_frame
from custom_components.terma_moa_blue.schedule_text import parse_schedule
from custom_components.terma_moa_blue.sensor import SENSORS, TermaMoaBlueSensor
from custom_components.terma_moa_blue.text import TermaScheduleText

TZ = ZoneInfo("Europe/Warsaw")
FIXTURE = Path(__file__).parent / "fixtures" / "captures" / "012-schedule-frames.txt"
# Capture 012 program: Mon-Fri 07-22, Sat-Sun 07-23, room 24 °C. 2026-12-10 is a Thursday.
THURSDAY_2226 = datetime(2026, 12, 10, 22, 26, tzinfo=TZ)
THURSDAY_1200 = datetime(2026, 12, 10, 12, 0, tzinfo=TZ)


@pytest.fixture(autouse=True)
def warsaw_time_zone() -> Iterator[None]:
    previous = dt_util.get_default_time_zone()
    dt_util.set_default_time_zone(TZ)
    yield
    dt_util.set_default_time_zone(previous)


def _coordinator(with_schedule: bool = True) -> Any:
    device = TermaMoaBlueDevice(BLEDevice("AA:BB:CC:DD:EE:FF", "KTX4 Blue TERMA", None))
    if with_schedule:
        frames = [bytes.fromhex(f) for f in FIXTURE.read_text().split("/")]
        device.set_schedule(b"".join(decode_frame(f, n) for n, f in enumerate(frames, 1)), 0)
    coordinator = SimpleNamespace(
        device=device,
        intervals=[],
        updates=0,
    )
    coordinator.set_schedule_interval = coordinator.intervals.append
    coordinator.async_update_listeners = lambda: None
    return coordinator


def _freeze(monkeypatch: pytest.MonkeyPatch, now: datetime) -> None:
    monkeypatch.setattr(sensor.dt_util, "now", lambda: now)


def _sensor(coordinator: Any, key: str) -> object:
    description = next(d for d in SENSORS if d.key == key)
    return TermaMoaBlueSensor(cast(TermaMoaBlueCoordinator, coordinator), description).native_value


@pytest.mark.parametrize(
    ("now", "target", "change"),
    [
        (THURSDAY_1200, "Room 24 °C", datetime(2026, 12, 10, 22, 0, tzinfo=TZ)),
        (THURSDAY_2226, "off", datetime(2026, 12, 11, 7, 0, tzinfo=TZ)),
    ],
)
def test_schedule_sensors(
    monkeypatch: pytest.MonkeyPatch, now: datetime, target: str, change: datetime
) -> None:
    _freeze(monkeypatch, now)
    coordinator = _coordinator()
    assert _sensor(coordinator, "schedule_target_now") == target
    assert _sensor(coordinator, "schedule_next_change") == change


def test_schedule_sensors_without_schedule() -> None:
    coordinator = _coordinator(with_schedule=False)
    assert _sensor(coordinator, "schedule_target_now") is None
    assert _sensor(coordinator, "schedule_next_change") is None


def _numbers(options: dict[str, int]) -> tuple[Any, SimpleNamespace, dict[str, TermaOptionNumber]]:
    coordinator = _coordinator()
    entry = SimpleNamespace(options=options)

    def update_entry(entry_: SimpleNamespace, *, options: dict[str, int]) -> None:
        entry_.options = options

    hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=update_entry))
    numbers = {}
    for description in OPTIONS:
        number = TermaOptionNumber(
            cast(TermaMoaBlueCoordinator, coordinator), cast(ConfigEntry, entry), description
        )
        number.hass = cast(HomeAssistant, hass)
        numbers[description.key] = number
    return coordinator, entry, numbers


def test_numbers_show_options_or_defaults() -> None:
    _, _, numbers = _numbers({})
    assert numbers["rated_power"].native_value == 200
    assert numbers["schedule_interval"].native_value == 72
    _, _, numbers = _numbers({"rated_power": 120, "schedule_interval": 0})
    assert numbers["rated_power"].native_value == 120
    assert numbers["schedule_interval"].native_value == 0


def test_numbers_store_and_apply() -> None:
    coordinator, entry, numbers = _numbers({"rated_power": 200, "schedule_interval": 72})
    asyncio.run(numbers["rated_power"].async_set_native_value(120.0))
    assert entry.options == {"rated_power": 120, "schedule_interval": 72}
    assert coordinator.device.rated_power_w == 120
    asyncio.run(numbers["schedule_interval"].async_set_native_value(24.0))
    assert entry.options == {"rated_power": 120, "schedule_interval": 24}
    assert coordinator.intervals == [24]


def _text(coordinator: Any) -> TermaScheduleText:
    uploads: list[Any] = []
    coordinator.uploads = uploads

    async def upload(days: Any) -> None:
        uploads.append(days)

    coordinator.async_write_schedule = upload
    return TermaScheduleText(cast(TermaMoaBlueCoordinator, coordinator))


def test_schedule_text_shows_the_program() -> None:
    entity = _text(_coordinator())
    assert entity.native_value == "mo-fr 7-22 24; sa-su 7-23 24"  # no hass yet: English
    assert entity.extra_state_attributes == {
        "program": "mo-fr  7:00–22:00  room 24 °C\nsa-su  7:00–23:00  room 24 °C",
        "text": "mo-fr 7-22 24; sa-su 7-23 24",
    }
    assert _text(_coordinator(with_schedule=False)).native_value is None


def test_schedule_text_uploads_a_change_only() -> None:
    coordinator = _coordinator()
    entity = _text(coordinator)
    asyncio.run(entity.async_set_value("pn-pt 7-22 24; sb-nd 7-23 24"))  # same program
    assert coordinator.uploads == []
    asyncio.run(entity.async_set_value("pn-pt 6-22 24; sb-nd 7-23 24"))
    assert coordinator.uploads == [parse_schedule("mo-fr 6-22 24; sa-su 7-23 24")]


def test_schedule_text_rejects_bad_text() -> None:
    coordinator = _coordinator()
    with pytest.raises(ServiceValidationError, match="Schedule not changed: pn 7:15"):
        asyncio.run(_text(coordinator).async_set_value("pn 7:15-22 24"))
    assert coordinator.uploads == []


def test_failed_upload_forces_a_schedule_read() -> None:
    async def failing_write(*_args: Any) -> None:
        raise HomeAssistantError("Schedule upload failed: no answer")

    fake = SimpleNamespace(
        device=SimpleNamespace(write_schedule=None),
        async_write=failing_write,
        _schedule_forced=False,
    )
    with pytest.raises(HomeAssistantError):
        asyncio.run(TermaMoaBlueCoordinator.async_write_schedule(cast(Any, fake), ()))
    assert fake._schedule_forced is True
