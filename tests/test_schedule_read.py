"""Schedule read over a fake BLE client and the "is a read due" rule (no Home Assistant instance)."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from homeassistant.util import dt as dt_util

from custom_components.terma_moa_blue.api import TermaMoaBlueDevice
from custom_components.terma_moa_blue.const import (
    CHAR_CLOCK,
    CHAR_DIAGNOSTIC,
    CHAR_EARLY_START,
    CHAR_ELEMENT_TEMP,
    CHAR_HEATING_COUNTER,
    CHAR_MODE,
    CHAR_RECEIVE_DATA,
    CHAR_ROOM_TEMP,
    CHAR_SEND_DATA,
    CHAR_TIMER,
)
from custom_components.terma_moa_blue.coordinator import schedule_due
from custom_components.terma_moa_blue.schedule import (
    PAYLOAD_LENGTH,
    READ_FRAME_HEADER,
    SLOTS_PER_DAY,
    Slot,
    Target,
    encode_frame,
)


@pytest.fixture(autouse=True)
def _clock_in_sync(monkeypatch: pytest.MonkeyPatch) -> None:
    """HA time = the fake heater clock (Thursday 20:38), so polls do not sync the clock."""
    monkeypatch.setattr(dt_util, "now", lambda: datetime(2026, 12, 10, 20, 38))


NOW = datetime(2026, 12, 10, 21, 0, tzinfo=UTC)
H72 = timedelta(hours=72)

# Monday 06:00-08:00 room 24 °C, rest off.
PROGRAM = bytearray(PAYLOAD_LENGTH)
PROGRAM[12:16] = bytes([24]) * 4
PROGRAM = bytes(PROGRAM)

BASIC = {
    CHAR_ROOM_TEMP: bytes.fromhex("00f2012c"),
    CHAR_ELEMENT_TEMP: bytes.fromhex("0193012c"),
    CHAR_MODE: bytes.fromhex("07"),
    CHAR_HEATING_COUNTER: bytes.fromhex("0000c94c0000b4b0"),
    CHAR_CLOCK: bytes([4, 20, 38]),
    CHAR_TIMER: bytes.fromhex("0000"),
    CHAR_DIAGNOSTIC: bytes.fromhex("020f"),
    CHAR_EARLY_START: bytes([30]),
}


class FakeHeater:
    """Answers schedule requests like the app expects; can corrupt frames or drop the link."""

    def __init__(
        self, payload: bytes = PROGRAM, fail_at: int | None = None, corrupt: bool = False
    ) -> None:
        self.payload = payload
        self.fail_at = fail_at
        self.corrupt = corrupt
        self.requested = 0
        self.writes: list[tuple[str, bytes]] = []

    async def write_gatt_char(self, char: str, data: bytes) -> None:
        self.writes.append((char, bytes(data)))
        self.requested = data[1]

    async def read_gatt_char(self, char: str) -> bytearray:
        if char == CHAR_SEND_DATA:
            n = self.requested
            if n == self.fail_at:
                raise BleakError("disconnected")
            frame = encode_frame(n, self.payload[(n - 1) * 10 : n * 10], READ_FRAME_HEADER)
            if self.corrupt:
                frame = frame[:-1] + b"\x00"  # bad CRC, slot bytes intact
            return bytearray(frame)
        return bytearray(BASIC[char])


def _device() -> TermaMoaBlueDevice:
    return TermaMoaBlueDevice(BLEDevice("AA:BB:CC:DD:EE:FF", "KTX4 Blue TERMA", None))


def _update(device: TermaMoaBlueDevice, heater: FakeHeater, read_schedule: bool) -> bool:
    async def run_directly(operation) -> None:
        await operation(heater)

    device._execute_with_connection = run_directly  # type: ignore[method-assign]
    return asyncio.run(device.update(read_schedule=read_schedule))


def test_schedule_read() -> None:
    device, heater = _device(), FakeHeater()
    assert _update(device, heater, read_schedule=True) is True
    assert [c for c, _ in heater.writes] == [CHAR_RECEIVE_DATA] * 34
    assert heater.writes[0][1][:3] == bytes([0xBB, 1, 0x22])
    assert device.schedule_payload == PROGRAM
    assert device.schedule_early_start == 30
    assert device.schedule is not None
    assert device.schedule.days[0][12] == Slot(Target.ROOM, 24)
    assert device.current_room_temp == 24.2  # basic state read in the same connection


def test_no_schedule_read_when_not_due() -> None:
    device, heater = _device(), FakeHeater()
    assert _update(device, heater, read_schedule=False) is False
    assert heater.writes == []
    assert device.schedule is None


def test_failed_read_keeps_previous_schedule() -> None:
    device = _device()
    _update(device, FakeHeater(), read_schedule=True)
    other = bytearray(PROGRAM)
    other[20] = 22
    assert _update(device, FakeHeater(bytes(other), fail_at=17), read_schedule=True) is False
    assert device.schedule_payload == PROGRAM
    assert device.current_element_temp == 40.3  # basic state still updated


def test_frames_with_unexpected_layout_are_used_like_the_app(
    caplog: pytest.LogCaptureFixture,
) -> None:
    device = _device()
    assert _update(device, FakeHeater(corrupt=True), read_schedule=True) is True
    assert device.schedule_payload == PROGRAM
    assert "differ from the expected layout (34 of 34)" in caplog.text


def test_uninitialised_schedule_is_stored_but_not_decoded(caplog: pytest.LogCaptureFixture) -> None:
    device = _device()
    assert _update(device, FakeHeater(b"\xff" * PAYLOAD_LENGTH), read_schedule=True) is True
    assert device.schedule_payload == b"\xff" * PAYLOAD_LENGTH
    assert device.schedule is None
    assert "Schedule not decoded" in caplog.text


def test_empty_schedule_decodes_to_all_off() -> None:
    device = _device()
    _update(device, FakeHeater(bytes(PAYLOAD_LENGTH)), read_schedule=True)
    assert device.schedule is not None
    assert all(slot.is_off for day in device.schedule.days for slot in day)
    assert len(device.schedule.days[6]) == SLOTS_PER_DAY


@pytest.mark.parametrize(
    ("kwargs", "due"),
    [
        ({"has_cache": False, "last_read": None, "interval": H72}, True),  # first start
        ({"has_cache": False, "last_read": None, "interval": None}, True),  # manual: one read
        ({"has_cache": True, "last_read": NOW - timedelta(hours=71), "interval": H72}, False),
        ({"has_cache": True, "last_read": NOW - H72, "interval": H72}, True),
        ({"has_cache": True, "last_read": NOW - timedelta(days=30), "interval": None}, False),
        ({"has_cache": True, "last_read": NOW, "interval": H72, "forced": True}, True),
        ({"has_cache": True, "last_read": NOW, "interval": None, "forced": True}, True),
        # failed read: wait for the retry time, then read
        (
            {
                "has_cache": False,
                "last_read": None,
                "interval": H72,
                "retry_at": NOW + timedelta(minutes=5),
            },
            False,
        ),
        ({"has_cache": True, "last_read": NOW - H72, "interval": H72, "retry_at": NOW}, True),
        # the button overrides a pending retry
        (
            {
                "has_cache": True,
                "last_read": NOW,
                "interval": H72,
                "retry_at": NOW + timedelta(hours=1),
                "forced": True,
            },
            True,
        ),
    ],
)
def test_schedule_due(kwargs: dict, due: bool) -> None:
    kwargs = {"retry_at": None, "forced": False} | kwargs
    assert schedule_due(NOW, **kwargs) is due
