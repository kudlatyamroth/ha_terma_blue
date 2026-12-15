"""Entity attribute mapping from decoded device state (no Home Assistant instance needed)."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import cast

import pytest
from bleak.backends.device import BLEDevice
from homeassistant.components.climate import HVACAction, HVACMode

from custom_components.terma_moa_blue.api import TermaMoaBlueDevice
from custom_components.terma_moa_blue.climate import TermaMoaBlueClimate
from custom_components.terma_moa_blue.coordinator import TermaMoaBlueCoordinator
from custom_components.terma_moa_blue.entity import device_info
from custom_components.terma_moa_blue.sensor import SENSORS, TermaMoaBlueSensor
from tests.test_protocol import B8_HEATING

CAPTURES = {
    # capture: (room hex, element hex, mode hex)
    "002-schedule-room": ("00ed012c", "01f4012c", "07"),
    "003-manual-room": ("00ef012c", "0213012c", "05"),
    "004-off": ("00f000f0", "020b00f0", "00"),
    "007-manual-room-heating": ("00d7012c", "0161012c", "05"),
    "008-manual-element": ("00db01f4", "01ad01f4", "06"),
    # app-source examples (no capture yet)
    "app-timer-room": ("00d7012c", "0161012c", "81"),
    "app-timer-return-element": ("00db01f4", "01ad01f4", "04"),
    "app-antifreeze": ("003c00f0", "005000f0", "09"),
    "app-error-overheat": ("00f000f0", "033400f0", "10"),
}

EXTRA = {
    "counter": bytes.fromhex("0000d2ac0000b4b0"),  # capture 011
    "clock": bytes([1, 22, 48]),
    "timer": bytes.fromhex("1e00"),
    "diagnostic": bytes.fromhex("00"),
}


def _coordinator(capture: str) -> TermaMoaBlueCoordinator:
    device = TermaMoaBlueDevice(BLEDevice("AA:BB:CC:DD:EE:FF", "KTX4 Blue TERMA", None))
    room, element, mode = (bytes.fromhex(h) for h in CAPTURES[capture])
    device.raw = {"room": room, "element": element, "mode": mode, **EXTRA}
    device._decode(room, element, mode)
    device._decode_extra(device.raw)
    return cast(TermaMoaBlueCoordinator, SimpleNamespace(device=device, timer_end=None))


def _sensor_values(capture: str) -> dict[str, object]:
    coordinator = _coordinator(capture)
    return {d.key: TermaMoaBlueSensor(coordinator, d).native_value for d in SENSORS}


@pytest.mark.parametrize(
    ("capture", "room_mode", "element_mode"),
    [
        ("002-schedule-room", HVACMode.HEAT, HVACMode.OFF),
        ("003-manual-room", HVACMode.HEAT, HVACMode.OFF),
        ("004-off", HVACMode.OFF, HVACMode.OFF),
        ("app-timer-room", HVACMode.HEAT, HVACMode.OFF),
        ("app-timer-return-element", HVACMode.OFF, HVACMode.HEAT),
        ("app-antifreeze", HVACMode.OFF, HVACMode.OFF),
        ("app-error-overheat", HVACMode.OFF, HVACMode.OFF),
    ],
)
def test_climate_hvac_mode(capture: str, room_mode: HVACMode, element_mode: HVACMode) -> None:
    coordinator = _coordinator(capture)
    assert TermaMoaBlueClimate(coordinator, use_room_temp=True).hvac_mode is room_mode
    assert TermaMoaBlueClimate(coordinator, use_room_temp=False).hvac_mode is element_mode


def test_room_climate_values_capture_003() -> None:
    climate = TermaMoaBlueClimate(_coordinator("003-manual-room"), use_room_temp=True)
    assert climate.native_current_temperature == 23.9
    assert climate.native_target_temperature == 30.0
    assert climate.hvac_action is HVACAction.HEATING
    assert climate.extra_state_attributes == {
        "ktx_mode": "manual_room",
        "last_setpoint": 30,
        "status": "30 °C",
    }


def test_sensors_capture_004_off() -> None:
    values = _sensor_values("004-off")
    assert values["operating_mode"] == "off"  # mode 0 must not be treated as "no value"
    assert values["current_room_temperature"] == 24.0
    assert values["current_element_temperature"] == 52.3
    assert values["raw_room"] == "00 f0 00 f0"
    assert values["raw_element"] == "02 0b 00 f0"
    assert values["raw_mode"] == "00"


def test_unknown_mode_sensor_shows_raw_value() -> None:
    coordinator = _coordinator("004-off")
    device = coordinator.device
    device.raw["mode"] = bytes([0x21, 0, 0, 0])
    device._decode(device.raw["room"], device.raw["element"], device.raw["mode"])
    mode_sensor = next(d for d in SENSORS if d.key == "operating_mode")
    assert TermaMoaBlueSensor(coordinator, mode_sensor).native_value == "unknown_33"


@pytest.mark.parametrize(
    ("capture", "room_target", "element_target"),
    [
        ("007-manual-room-heating", 30.0, None),  # b2 target 30.0 is only a mirror
        ("008-manual-element", None, 50.0),  # b1 target 50.0 is only a mirror
        ("004-off", None, None),  # device keeps 24.0, but nothing is active
    ],
)
def test_target_only_for_active_mode(
    capture: str, room_target: float | None, element_target: float | None
) -> None:
    coordinator = _coordinator(capture)
    room = TermaMoaBlueClimate(coordinator, use_room_temp=True)
    element = TermaMoaBlueClimate(coordinator, use_room_temp=False)
    assert room.native_target_temperature == room_target
    assert element.native_target_temperature == element_target
    values = _sensor_values(capture)
    assert values["target_room_temperature"] == room_target
    assert values["target_element_temperature"] == element_target


def test_element_climate_heats_in_element_mode() -> None:
    element = TermaMoaBlueClimate(_coordinator("008-manual-element"), use_room_temp=False)
    assert element.hvac_mode is HVACMode.HEAT
    assert element.native_current_temperature == 42.9
    assert element.hvac_action is HVACAction.HEATING


def test_sensors_timer_room_mode() -> None:
    values = _sensor_values("app-timer-room")
    assert values["operating_mode"] == "timer_room"
    assert values["mode_flag"] == 1
    assert values["timer_remaining"] == 30
    assert values["target_room_temperature"] == 30.0
    assert values["device_clock"] == "Mon 22:48"
    assert values["device_class"] == "first"
    assert values["raw_counter"] == "00 00 d2 ac 00 00 b4 b0"
    assert values["raw_timer"] == "1e 00"


def test_sensors_outside_timer_mode() -> None:
    values = _sensor_values("003-manual-room")
    assert values["timer_remaining"] is None
    assert values["mode_flag"] == 0


@pytest.mark.parametrize(
    ("capture", "mode"),
    [("app-antifreeze", "antifreeze"), ("app-error-overheat", "error_overheat")],
)
def test_mode_sensor_special_modes(capture: str, mode: str) -> None:
    assert _sensor_values(capture)["operating_mode"] == mode


def test_unknown_mode_sensor_masks_bit_7() -> None:
    coordinator = _coordinator("004-off")
    device = coordinator.device
    device.raw["mode"] = bytes([0xA1])
    device._decode(device.raw["room"], device.raw["element"], device.raw["mode"])
    mode_sensor = next(d for d in SENSORS if d.key == "operating_mode")
    assert TermaMoaBlueSensor(coordinator, mode_sensor).native_value == "unknown_33"


def test_heating_time_and_energy_sensors() -> None:
    values = _sensor_values("003-manual-room")
    assert values["heating_time"] == 14.9811  # 53932 s
    assert values["heating_energy"] == 2.996  # default 200 W
    descriptions = {d.key: d for d in SENSORS}
    assert descriptions["heating_energy"].state_class == "total_increasing"
    assert descriptions["heating_time"].state_class == "total_increasing"


def test_schedule_diagnostic_sensors() -> None:
    coordinator = _coordinator("003-manual-room")
    device = coordinator.device
    assert _sensor_values("003-manual-room")["schedule_early_start"] is None
    device.set_schedule(bytes(340), early_start=45)
    device.schedule_last_read = datetime(2026, 12, 10, 20, 0, tzinfo=UTC)
    values = {d.key: TermaMoaBlueSensor(coordinator, d).native_value for d in SENSORS}
    assert values["schedule_early_start"] == 45
    assert values["schedule_last_read"] == datetime(2026, 12, 10, 20, 0, tzinfo=UTC)


def test_b8_sensors_and_versions() -> None:
    coordinator = _coordinator("003-manual-room")
    device = coordinator.device
    device._decode_extra({**EXTRA, "diagnostic": bytes.fromhex(B8_HEATING)})
    values = {d.key: TermaMoaBlueSensor(coordinator, d).native_value for d in SENSORS}
    assert (values["regulator_fill"], values["calculated_power"]) == (1, 100)
    assert (values["pid_value"], values["watchdog_resets"]) == (9, 48)
    info = device_info(coordinator)
    assert (info.get("sw_version"), info.get("hw_version")) == ("15", "2")
    assert _sensor_values("003-manual-room")["calculated_power"] is None  # short b8
