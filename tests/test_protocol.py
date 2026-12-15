"""Decoder tests: capture fixtures (docs/protocol/captures/) and app-source examples."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pytest

from custom_components.terma_blue.protocol import (
    COUNTER_RESET,
    ELEMENT_MODES,
    ERROR_MODES,
    ROOM_MODES,
    TIMER_MODES,
    DeviceClock,
    KtxDeviceClass,
    KtxMode,
    Support,
    TemperaturePair,
    clock_in_sync,
    decode_clock,
    decode_device_class,
    decode_diagnostics,
    decode_heating_seconds,
    decode_mode,
    decode_mode_flag,
    decode_temperature_pair,
    decode_timer,
    encode_clock,
    encode_mode,
    encode_temperature,
    encode_timer,
    model_name,
    support_level,
    timer_mode,
)

FIXTURES = sorted((Path(__file__).parent / "fixtures" / "captures").glob("*.json"))


def _load(path: Path) -> dict:
    return json.loads(path.read_text())["reads"]


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
@pytest.mark.parametrize("char", ["room", "element"])
def test_temperature_pair_matches_capture(path: Path, char: str) -> None:
    read = _load(path)[char]
    decoded = decode_temperature_pair(bytes.fromhex(read["hex"]))
    assert decoded == TemperaturePair(current=read["current"], target=read["target"])


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.stem)
def test_mode_matches_capture(path: Path) -> None:
    read = _load(path)["mode"]
    assert decode_mode(bytes.fromhex(read["hex"])) is KtxMode[read["mode"]]


def test_fixtures_present() -> None:
    assert len(FIXTURES) >= 4


def test_temperature_pair_too_short() -> None:
    with pytest.raises(ValueError, match="too short"):
        decode_temperature_pair(bytes.fromhex("00ed00"))


def test_mode_unknown_value_is_none() -> None:
    assert decode_mode(bytes([0x21, 0, 0, 0])) is None


def test_mode_ignores_trailing_bytes() -> None:
    assert decode_mode(bytes([0x07, 0, 0, 0])) is KtxMode.SCHEDULE_ROOM


def test_mode_empty_payload() -> None:
    with pytest.raises(ValueError, match="empty"):
        decode_mode(b"")


# Rules below are `verified (app)`: examples follow docs/protocol/APP_ANALYSIS.md.


@pytest.mark.parametrize(
    ("raw", "mode"),
    [
        (0, KtxMode.OFF),
        (1, KtxMode.TIMER_ROOM),
        (2, KtxMode.TIMER_ELEMENT),
        (3, KtxMode.TIMER_RETURN_ROOM),
        (4, KtxMode.TIMER_RETURN_ELEMENT),
        (9, KtxMode.ANTIFREEZE),
        (16, KtxMode.ERROR_OVERHEAT),
        (17, KtxMode.ERROR_THERMISTOR),
        (18, KtxMode.ERROR_WORK_ON_DRY),
        (19, KtxMode.ERROR_OPEN_CO),
    ],
)
def test_mode_app_table(raw: int, mode: KtxMode) -> None:
    assert decode_mode(bytes([raw])) is mode


@pytest.mark.parametrize("raw", [10, 15, 20, 0x7F])
def test_mode_gaps_are_unknown(raw: int) -> None:
    assert decode_mode(bytes([raw])) is None


def test_mode_masks_bit_7() -> None:
    assert decode_mode(bytes([0x85])) is KtxMode.MANUAL_ROOM
    assert decode_mode_flag(bytes([0x85])) is True
    assert decode_mode_flag(bytes([0x05])) is False


def test_mode_flag_empty_payload() -> None:
    with pytest.raises(ValueError, match="empty"):
        decode_mode_flag(b"")


def test_room_and_element_modes_are_disjoint_and_cover_timers() -> None:
    assert not ROOM_MODES & ELEMENT_MODES
    assert TIMER_MODES <= ROOM_MODES | ELEMENT_MODES
    assert not ERROR_MODES & (ROOM_MODES | ELEMENT_MODES)


@pytest.mark.parametrize(("hex_", "minutes"), [("1e00", 30), ("f0", 240), ("00", 0)])
def test_timer_minutes_from_byte_0(hex_: str, minutes: int) -> None:
    assert decode_timer(bytes.fromhex(hex_)) == minutes


def test_timer_empty_payload() -> None:
    with pytest.raises(ValueError, match="empty"):
        decode_timer(b"")


def test_clock() -> None:
    assert decode_clock(bytes([1, 22, 48])) == DeviceClock(weekday=1, hour=22, minute=48)
    assert decode_clock(bytes([7, 0, 0, 0xFF])) == DeviceClock(weekday=7, hour=0, minute=0)


@pytest.mark.parametrize("hex_", ["0116", "001630", "081630", "011830", "01163c"])
def test_clock_invalid(hex_: str) -> None:
    with pytest.raises(ValueError, match="clock payload"):
        decode_clock(bytes.fromhex(hex_))


@pytest.mark.parametrize(
    ("hex_", "device_class"),
    [
        ("0f", KtxDeviceClass.SECOND),
        ("ff00", KtxDeviceClass.SECOND),
        ("00", KtxDeviceClass.FIRST),
        ("0e", KtxDeviceClass.FIRST),
        ("f0", KtxDeviceClass.FIRST),
    ],
)
def test_device_class(hex_: str, device_class: KtxDeviceClass) -> None:
    assert decode_device_class(bytes.fromhex(hex_)) is device_class


def test_device_class_empty_payload() -> None:
    with pytest.raises(ValueError, match="empty"):
        decode_device_class(b"")


# b4 heating counter: bytes 0-3 = uint32 BE seconds, verified by captures 010 and 011.


@pytest.mark.parametrize(
    ("hex_", "seconds"),
    [
        ("0000c94c0000b4b0", 51532),  # 010, first poll
        ("0000cba40000b4b0", 52132),  # 010, +300 per ~5 min of continuous heating
        ("0000d2ac0000b4b0", 53932),  # 011, last poll
        ("00000000", 0),  # after a reset (the app writes 4 zero bytes)
    ],
)
def test_heating_seconds(hex_: str, seconds: int) -> None:
    assert decode_heating_seconds(bytes.fromhex(hex_)) == seconds


def test_heating_seconds_too_short() -> None:
    with pytest.raises(ValueError, match="too short"):
        decode_heating_seconds(bytes.fromhex("0000c9"))


# --- Encoders for writes (SPEC-007), examples from the app source (APP_ANALYSIS.md) ---


@pytest.mark.parametrize(
    ("celsius", "element", "hex_"),
    [
        (30, False, "0000012c"),
        (15, False, "00000096"),
        (50, True, "000001f4"),
        (60, True, "00000258"),
    ],
)
def test_encode_temperature(celsius: int, element: bool, hex_: str) -> None:
    assert encode_temperature(celsius, element).hex() == hex_
    assert decode_temperature_pair(bytes(2) + bytes.fromhex(hex_)[2:]).target == celsius


@pytest.mark.parametrize(
    ("celsius", "element"),
    [(14, False), (31, False), (29, True), (61, True), (22.5, False), (True, False)],
)
def test_encode_temperature_rejects(celsius, element: bool) -> None:
    with pytest.raises(ValueError, match="setpoint"):
        encode_temperature(celsius, element)


def test_encode_mode() -> None:
    assert encode_mode(KtxMode.OFF) == b"\x00"
    assert encode_mode(KtxMode.SCHEDULE_ELEMENT) == b"\x08"


@pytest.mark.parametrize(("minutes", "hex_"), [(1, "0001"), (30, "001e"), (240, "00f0")])
def test_encode_timer(minutes: int, hex_: str) -> None:
    assert encode_timer(minutes).hex() == hex_


@pytest.mark.parametrize("minutes", [0, 241, 1.5])
def test_encode_timer_rejects(minutes) -> None:
    with pytest.raises(ValueError, match="timer"):
        encode_timer(minutes)


def test_encode_clock_round_trip() -> None:
    when = datetime(2026, 12, 13, 22, 48)  # Sunday
    assert encode_clock(when) == bytes([7, 22, 48])
    assert decode_clock(encode_clock(when)) == DeviceClock(weekday=7, hour=22, minute=48)


@pytest.mark.parametrize(
    ("element", "turn_off", "mode"),
    [
        (False, True, KtxMode.TIMER_ROOM),
        (True, True, KtxMode.TIMER_ELEMENT),
        (False, False, KtxMode.TIMER_RETURN_ROOM),
        (True, False, KtxMode.TIMER_RETURN_ELEMENT),
    ],
)
def test_timer_mode(element: bool, turn_off: bool, mode: KtxMode) -> None:
    assert timer_mode(element, turn_off) is mode


def test_counter_reset_payload() -> None:
    assert COUNTER_RESET == bytes.fromhex("00000000")


@pytest.mark.parametrize(
    ("clock", "now", "in_sync"),
    [
        (DeviceClock(1, 10, 0), datetime(2026, 12, 7, 10, 0), True),  # Monday, exact
        (DeviceClock(1, 10, 1), datetime(2026, 12, 7, 10, 0), True),  # +1 min
        (DeviceClock(1, 9, 59), datetime(2026, 12, 7, 10, 0), True),  # -1 min
        (DeviceClock(1, 10, 2), datetime(2026, 12, 7, 10, 0), False),
        (DeviceClock(1, 11, 0), datetime(2026, 12, 7, 10, 0), False),  # DST hour
        (DeviceClock(2, 10, 0), datetime(2026, 12, 7, 10, 0), False),  # wrong day
        (DeviceClock(7, 23, 59), datetime(2026, 12, 7, 0, 0), True),  # Sun→Mon wrap
    ],
)
def test_clock_in_sync(clock: DeviceClock, now: datetime, in_sync: bool) -> None:
    assert clock_in_sync(clock, now) is in_sync


# Capture 021: app screen (heating, PID 9) and the 00:17 screen (not heating, PID 21).
B8_HEATING = (
    "02 0f 00 00 0a 00 00 0e 00 00 00 00 00 00 00 22 00 00 00 00 00 30 02 3f "
    "01 1b 01 64 02 58 02 12 01 0c 09 00 00 41 04 d0 d1 01 00 53"
)
B8_IDLE = (
    "02 0f 00 00 0a 00 00 0e 00 00 00 00 00 00 00 21 00 00 00 00 00 30 02 3f "
    "01 1b 00 00 00 00 00 e8 00 e1 15 00 00 81 04 cf 61 01 00 00"
)


@pytest.mark.parametrize(
    ("hex_", "fill", "power", "pid"), [(B8_HEATING, 1, 100, 9), (B8_IDLE, 0, 0, 21)]
)
def test_diagnostics(hex_: str, fill: int, power: int, pid: int) -> None:
    d = decode_diagnostics(bytes.fromhex(hex_))
    assert (d.hardware_version, d.software_version, d.watchdog_resets) == (2, 15, 48)
    assert (d.regulator_fill, d.calculated_power, d.pid_value) == (fill, power, pid)


def test_diagnostics_too_short() -> None:
    with pytest.raises(ValueError, match="too short"):
        decode_diagnostics(bytes.fromhex("0f00"))


@pytest.mark.parametrize(
    ("name", "v2", "device_class", "support"),
    [
        ("KTX4 Blue TERMA", False, KtxDeviceClass.FIRST, Support.TESTED),
        ("KTX4 Blue TERMA", None, None, Support.TESTED),  # unknown yet = V1, first class
        ("MOA Blue", False, KtxDeviceClass.FIRST, Support.UNTESTED),
        ("KTX4 Blue TERMA", True, KtxDeviceClass.FIRST, Support.READ_ONLY),
        ("KTX4 Blue TERMA", False, KtxDeviceClass.SECOND, Support.READ_ONLY),
    ],
)
def test_support_level(
    name: str, v2: bool | None, device_class: KtxDeviceClass | None, support: Support
) -> None:
    assert support_level(name, v2, device_class) is support


def test_model_name() -> None:
    assert model_name("KTX4 Blue TERMA") == "KTX 4 Blue"
    assert model_name("MOA Blue 1") == "MOA Blue"
    assert model_name("Terma (CC:22:37:10:00:00)") == "Terma Blue heater"
