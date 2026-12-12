"""Device state handling: decoding of raw reads (no BLE involved)."""

from __future__ import annotations

import asyncio

from bleak.backends.device import BLEDevice
from bleak.exc import BleakError

from custom_components.terma_moa_blue.api import TermaMoaBlueDevice
from custom_components.terma_moa_blue.const import (
    CHAR_CLOCK,
    CHAR_ELEMENT_TEMP,
    CHAR_MODE,
    CHAR_ROOM_TEMP,
    CHAR_TIMER,
)
from custom_components.terma_moa_blue.protocol import DeviceClock, KtxDeviceClass, KtxMode


def _device() -> TermaMoaBlueDevice:
    return TermaMoaBlueDevice(BLEDevice("AA:BB:CC:DD:EE:FF", "KTX4 Blue TERMA", None))


def test_decode_capture_003() -> None:
    device = _device()
    device._decode(bytes.fromhex("00ef012c"), bytes.fromhex("0213012c"), bytes.fromhex("05"))
    assert device.current_room_temp == 23.9
    assert device.target_room_temp == 30.0
    assert device.current_element_temp == 53.1
    assert device.target_element_temp == 30.0
    assert device.mode is KtxMode.MANUAL_ROOM


def test_malformed_payload_keeps_previous_values() -> None:
    device = _device()
    device._decode(bytes.fromhex("00ef012c"), bytes.fromhex("0213012c"), bytes.fromhex("05"))
    device._decode(bytes.fromhex("00"), bytes.fromhex("020b00f0"), b"")
    assert device.current_room_temp == 23.9  # kept
    assert device.current_element_temp == 52.3  # updated
    assert device.mode is KtxMode.MANUAL_ROOM  # kept


def test_unknown_mode_is_none() -> None:
    device = _device()
    device._decode(bytes.fromhex("00ef012c"), bytes.fromhex("0213012c"), bytes([0x21, 0, 0, 0]))
    assert device.mode is None


EXTRA = {
    "counter": bytes.fromhex("00000102"),
    "clock": bytes([3, 7, 5]),
    "timer": bytes.fromhex("1e00"),
    "diagnostic": bytes.fromhex("0f00"),
}


def test_decode_extra_reads() -> None:
    device = _device()
    device._decode(bytes.fromhex("00ef012c"), bytes.fromhex("0213012c"), bytes.fromhex("81"))
    device._decode_extra(EXTRA)
    assert device.mode is KtxMode.TIMER_ROOM
    assert device.mode_flag is True
    assert device.timer_remaining == 30
    assert device.clock == DeviceClock(weekday=3, hour=7, minute=5)
    assert device.device_class is KtxDeviceClass.SECOND
    assert device.room_setpoint == 30.0  # timer room mode uses the room target


def test_timer_remaining_only_in_timer_modes() -> None:
    device = _device()
    device._decode(bytes.fromhex("00ef012c"), bytes.fromhex("0213012c"), bytes.fromhex("05"))
    device._decode_extra(EXTRA)
    assert device.mode_flag is False
    assert device.timer_remaining is None


def test_missing_or_malformed_extra_reads_clear_values() -> None:
    device = _device()
    device._decode_extra(EXTRA)
    device._decode_extra({"clock": bytes([9, 7, 5])})
    assert device.clock is None
    assert device.device_class is None


class _FakeClient:
    """Answers reads from a table; a missing characteristic raises BleakError."""

    def __init__(self, values: dict[str, bytes]) -> None:
        self.values = values

    async def read_gatt_char(self, char: str) -> bytearray:
        if char not in self.values:
            raise BleakError(f"characteristic {char} not found")
        return bytearray(self.values[char])


def test_update_survives_failed_extra_read() -> None:
    device = _device()
    client = _FakeClient(
        {
            CHAR_ROOM_TEMP: bytes.fromhex("00ef012c"),
            CHAR_ELEMENT_TEMP: bytes.fromhex("0213012c"),
            CHAR_MODE: bytes.fromhex("02"),
            CHAR_TIMER: bytes.fromhex("0a00"),
            CHAR_CLOCK: bytes([1, 22, 48]),
        }
    )

    async def run_directly(operation) -> None:
        await operation(client)

    device._execute_with_connection = run_directly  # type: ignore[method-assign]
    asyncio.run(device.update())
    assert device.mode is KtxMode.TIMER_ELEMENT
    assert device.timer_remaining == 10
    assert device.clock == DeviceClock(weekday=1, hour=22, minute=48)
    assert device.device_class is None
    assert set(device.raw) == {"room", "element", "mode", "timer", "clock"}


def test_heating_energy_from_counter_and_rated_power() -> None:
    device = _device()
    assert device.heating_seconds is None
    assert device.heating_energy_kwh is None
    device._decode_extra({"counter": bytes.fromhex("0000d2ac0000b4b0")})  # capture 011
    assert device.heating_seconds == 53932
    assert device.rated_power_w == 200  # default
    assert device.heating_energy_kwh == 2.996  # 14.98 h × 200 W
    device.rated_power_w = 120
    assert device.heating_energy_kwh == 1.798
