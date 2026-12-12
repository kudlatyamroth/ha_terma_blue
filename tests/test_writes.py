"""Write sequences (SPEC-007) on a fake heater: order, payloads, read-back checks, BLE errors."""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import cast

import pytest
from bleak import BleakClient
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from homeassistant.exceptions import HomeAssistantError

from custom_components.terma_moa_blue import api
from custom_components.terma_moa_blue.api import TermaMoaBlueDevice, WriteNotConfirmedError
from custom_components.terma_moa_blue.const import (
    CHAR_CLOCK,
    CHAR_ELEMENT_TEMP,
    CHAR_HEATING_COUNTER,
    CHAR_MODE,
    CHAR_ROOM_TEMP,
    CHAR_TIMER,
)
from custom_components.terma_moa_blue.protocol import DeviceClock, KtxMode


class FakeHeater:
    """Stores writes like the heater: setpoints in target bytes 2-3, timer minutes in byte 0.

    `ignore` lists characteristics whose writes the heater silently drops (read-back mismatch);
    `fail_write` raises a BLE error on that characteristic's write.
    """

    def __init__(self, mode: int = 5, ignore: tuple[str, ...] = (), fail_write: str = "") -> None:
        self.values = {
            CHAR_ROOM_TEMP: bytes.fromhex("00ef00f0"),  # 23.9 / 24.0
            CHAR_ELEMENT_TEMP: bytes.fromhex("01a900f0"),  # 42.5 / mirrors 24.0
            CHAR_MODE: bytes([mode]),
            CHAR_HEATING_COUNTER: bytes.fromhex("0000cb840000b4b0"),
            CHAR_CLOCK: bytes([7, 22, 48]),
            CHAR_TIMER: bytes.fromhex("0000"),
        }
        self.ignore = ignore
        self.fail_write = fail_write
        self.writes: list[tuple[str, bytes]] = []
        self.reads: list[str] = []

    async def write_gatt_char(self, char: str, data: bytes, response: bool | None = None) -> None:
        assert response is True
        if char == self.fail_write:
            raise BleakError("disconnected")
        self.writes.append((char, bytes(data)))
        if char in self.ignore:
            return
        old = self.values[char]
        if char in (CHAR_ROOM_TEMP, CHAR_ELEMENT_TEMP):
            self.values[char] = old[:2] + bytes(data)[2:4]
        elif char == CHAR_TIMER:
            self.values[char] = bytes([data[1], 0])
        elif char == CHAR_HEATING_COUNTER:
            self.values[char] = bytes(data) + old[4:]
        else:
            self.values[char] = bytes(data)

    async def read_gatt_char(self, char: str) -> bytearray:
        self.reads.append(char)
        return bytearray(self.values[char])


@pytest.fixture(autouse=True)
def no_settle_delay(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api, "WRITE_SETTLE_DELAY", 0)


def _device(heater: FakeHeater) -> TermaMoaBlueDevice:
    device = TermaMoaBlueDevice(BLEDevice("AA:BB:CC:DD:EE:FF", "KTX4 Blue TERMA", None))

    async def run_directly(operation) -> None:
        await operation(heater)

    device._execute_with_connection = run_directly  # type: ignore[method-assign]
    v = heater.values
    device._decode(v[CHAR_ROOM_TEMP], v[CHAR_ELEMENT_TEMP], v[CHAR_MODE])
    return device


def test_set_mode_only_writes_b3_and_reads_back_state() -> None:
    heater = FakeHeater(mode=5)
    device = _device(heater)
    asyncio.run(device.set_mode(KtxMode.OFF))
    assert heater.writes == [(CHAR_MODE, b"\x00")]
    assert heater.reads == [CHAR_ROOM_TEMP, CHAR_ELEMENT_TEMP, CHAR_MODE]
    assert device.mode is KtxMode.OFF


def test_set_mode_with_temperature_order_as_the_app() -> None:
    heater = FakeHeater(mode=0)
    device = _device(heater)
    asyncio.run(device.set_mode_with_temperature(KtxMode.MANUAL_ELEMENT, 45))
    assert heater.writes == [
        (CHAR_MODE, b"\x06"),
        (CHAR_ELEMENT_TEMP, bytes.fromhex("000001c2")),
    ]
    assert device.mode is KtxMode.MANUAL_ELEMENT
    assert device.element_setpoint == 45.0


def test_set_temperature_active_kind_only() -> None:
    heater = FakeHeater(mode=5)
    device = _device(heater)
    asyncio.run(device.set_temperature(23, element=False))
    assert heater.writes == [(CHAR_ROOM_TEMP, bytes.fromhex("000000e6"))]
    assert device.room_setpoint == 23.0
    with pytest.raises(HomeAssistantError, match="Element temperature can only be set"):
        asyncio.run(device.set_temperature(45, element=True))


def test_set_temperature_in_schedule_mode_rejected_unless_allowed() -> None:
    heater = FakeHeater(mode=7)
    device = _device(heater)
    with pytest.raises(HomeAssistantError, match="Switch to a manual mode"):
        asyncio.run(device.set_temperature(25, element=False))
    assert heater.writes == []
    asyncio.run(device.set_temperature(25, element=False, allow_schedule=True))  # W3b hook
    assert heater.writes == [(CHAR_ROOM_TEMP, bytes.fromhex("000000fa"))]


def test_start_timer_sequence_as_the_app() -> None:
    heater = FakeHeater(mode=6)
    device = _device(heater)
    asyncio.run(device.start_timer(30, 22, element=False, turn_off=True))
    assert heater.writes == [
        (CHAR_ROOM_TEMP, bytes.fromhex("000000dc")),
        (CHAR_MODE, b"\x01"),
        (CHAR_TIMER, bytes.fromhex("001e")),
    ]
    assert device.mode is KtxMode.TIMER_ROOM


def test_start_timer_return_mode_for_element() -> None:
    heater = FakeHeater(mode=5)
    asyncio.run(_device(heater).start_timer(5, 50, element=True, turn_off=False))
    assert heater.writes[1] == (CHAR_MODE, b"\x04")


def test_timer_read_back_tolerates_one_minute_tick() -> None:
    heater = FakeHeater(mode=5)
    original = heater.read_gatt_char

    async def ticking(char: str) -> bytearray:
        data = await original(char)
        return bytearray([data[0] - 1, 0]) if char == CHAR_TIMER else data

    heater.read_gatt_char = ticking  # type: ignore[method-assign]
    asyncio.run(_device(heater).start_timer(30, 22, element=False, turn_off=True))


def test_reset_counter_keeps_bytes_4_to_7() -> None:
    heater = FakeHeater(mode=5)
    asyncio.run(_device(heater).reset_counter())
    assert heater.writes == [(CHAR_HEATING_COUNTER, bytes(4))]
    assert heater.values[CHAR_HEATING_COUNTER] == bytes.fromhex("000000000000b4b0")


def test_mismatch_raises_with_both_hex_values() -> None:
    heater = FakeHeater(mode=5, ignore=(CHAR_ROOM_TEMP,))
    device = _device(heater)
    with pytest.raises(WriteNotConfirmedError) as err:
        asyncio.run(device.set_mode_with_temperature(KtxMode.MANUAL_ROOM, 27))
    message = str(err.value)
    assert "room setpoint 27 °C: wrote 00 00 01 0e, read 00 ef 00 f0" in message
    assert "mode MANUAL_ROOM" not in message  # the mode write was confirmed
    assert device.mode is KtxMode.MANUAL_ROOM  # state still refreshed from the read-back


def test_ble_error_becomes_home_assistant_error() -> None:
    heater = FakeHeater(mode=5, fail_write=CHAR_MODE)
    with pytest.raises(HomeAssistantError, match="Write to the heater failed: disconnected"):
        asyncio.run(_device(heater).set_mode(KtxMode.OFF))


def test_mismatch_is_not_retried_as_a_ble_error() -> None:
    assert not issubclass(WriteNotConfirmedError, BleakError)
    assert not issubclass(WriteNotConfirmedError, api.BLE_ERRORS)


@pytest.mark.parametrize("mode", [16, 17, 18, 19])
def test_error_mode_allows_only_off(mode: int) -> None:
    heater = FakeHeater(mode=mode)
    device = _device(heater)
    with pytest.raises(HomeAssistantError, match="only turning it off"):
        asyncio.run(device.set_mode(KtxMode.MANUAL_ROOM))
    with pytest.raises(HomeAssistantError, match="only turning it off"):
        asyncio.run(device.start_timer(5, 22, element=False, turn_off=True))
    asyncio.run(device.set_mode(KtxMode.OFF))
    assert heater.writes == [(CHAR_MODE, b"\x00")]


@pytest.mark.parametrize("mode", [KtxMode.TIMER_ROOM, KtxMode.ANTIFREEZE, KtxMode.ERROR_OVERHEAT])
def test_set_mode_rejects_modes_with_own_sequence(mode: KtxMode) -> None:
    with pytest.raises(ValueError, match="cannot be set directly"):
        asyncio.run(_device(FakeHeater()).set_mode(mode))


def test_invalid_setpoint_writes_nothing() -> None:
    heater = FakeHeater(mode=0)
    with pytest.raises(ValueError, match="setpoint"):
        asyncio.run(_device(heater).set_mode_with_temperature(KtxMode.MANUAL_ROOM, 31))
    assert heater.writes == []


def _sync(heater: FakeHeater, now: datetime) -> tuple[TermaMoaBlueDevice, bool]:
    device = _device(heater)
    device._clock = DeviceClock(*heater.values[CHAR_CLOCK])
    return device, asyncio.run(device._sync_clock(cast(BleakClient, heater), now))


def test_clock_sync_skips_within_one_minute() -> None:
    heater = FakeHeater()
    _, wrote = _sync(heater, datetime(2026, 12, 13, 22, 49))  # Sunday, heater 22:48
    assert wrote is False
    assert heater.writes == []


def test_clock_sync_writes_when_off(caplog: pytest.LogCaptureFixture) -> None:
    heater = FakeHeater()
    caplog.set_level("INFO")
    device, wrote = _sync(heater, datetime(2026, 12, 13, 23, 48))  # DST-like hour shift
    assert wrote is True
    assert heater.writes == [(CHAR_CLOCK, bytes([7, 23, 48]))]
    assert device.clock == DeviceClock(7, 23, 48)
    assert "Heater clock" in caplog.text


def test_clock_sync_mismatch_raises() -> None:
    heater = FakeHeater(ignore=(CHAR_CLOCK,))
    with pytest.raises(WriteNotConfirmedError, match="clock"):
        _sync(heater, datetime(2026, 12, 14, 8, 0))
