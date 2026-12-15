"""Terma KTX 4 Blue BLE payload decoding.

Pure functions, no Home Assistant imports. Every rule here must match
docs/protocol/KTX4_BLE.md and be covered by a test: a capture fixture in
tests/fixtures/captures/ or, for `verified (app)` rules, an example from the BlueLine app source.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum, StrEnum

MODE_MASK = 0x7F  # the app ignores bit 7 of the mode byte; its meaning is unknown


class KtxMode(IntEnum):
    """Operating mode (characteristic b3, byte 0 & 0x7F). Names follow docs/protocol/APP_ANALYSIS.md."""

    OFF = 0
    TIMER_ROOM = 1  # timer, turns off when it ends
    TIMER_ELEMENT = 2
    TIMER_RETURN_ROOM = 3  # timer, returns to the previous mode when it ends (app: "dryer")
    TIMER_RETURN_ELEMENT = 4
    MANUAL_ROOM = 5  # BlueLine app: "custom"
    MANUAL_ELEMENT = 6
    SCHEDULE_ROOM = 7
    SCHEDULE_ELEMENT = 8
    ANTIFREEZE = 9
    ERROR_OVERHEAT = 16
    ERROR_THERMISTOR = 17
    ERROR_WORK_ON_DRY = 18
    ERROR_OPEN_CO = 19


ROOM_MODES = frozenset(
    {
        KtxMode.TIMER_ROOM,
        KtxMode.TIMER_RETURN_ROOM,
        KtxMode.MANUAL_ROOM,
        KtxMode.SCHEDULE_ROOM,
    }
)
ELEMENT_MODES = frozenset(
    {
        KtxMode.TIMER_ELEMENT,
        KtxMode.TIMER_RETURN_ELEMENT,
        KtxMode.MANUAL_ELEMENT,
        KtxMode.SCHEDULE_ELEMENT,
    }
)
TIMER_MODES = frozenset(
    {
        KtxMode.TIMER_ROOM,
        KtxMode.TIMER_ELEMENT,
        KtxMode.TIMER_RETURN_ROOM,
        KtxMode.TIMER_RETURN_ELEMENT,
    }
)
ERROR_MODES = frozenset(
    {
        KtxMode.ERROR_OVERHEAT,
        KtxMode.ERROR_THERMISTOR,
        KtxMode.ERROR_WORK_ON_DRY,
        KtxMode.ERROR_OPEN_CO,
    }
)
MANUAL_MODES = frozenset({KtxMode.MANUAL_ROOM, KtxMode.MANUAL_ELEMENT})
SCHEDULE_MODES = frozenset({KtxMode.SCHEDULE_ROOM, KtxMode.SCHEDULE_ELEMENT})
# Modes HA may write with "mode only"; timer modes go through the timer sequence.
SETTABLE_MODES = frozenset({KtxMode.OFF}) | MANUAL_MODES | SCHEDULE_MODES

# Setpoint limits of the app, whole degrees (docs/protocol/APP_ANALYSIS.md).
ROOM_SETPOINT_RANGE = range(15, 31)
ELEMENT_SETPOINT_RANGE = range(30, 61)
TIMER_MINUTES_RANGE = range(1, 241)

COUNTER_RESET = bytes(4)  # b4 ← 00 00 00 00 (app: ResetPower)


class KtxDeviceClass(StrEnum):
    """Device class from b8 byte 0; selects which UI the app shows."""

    FIRST = "first"
    SECOND = "second"


class Support(StrEnum):
    """How far the integration supports a heater (SPEC-001 step 3b)."""

    TESTED = "tested"  # KTX 4 Blue, V1 firmware, first class
    UNTESTED = "untested"  # another name, V1, first class: everything on, warning only
    READ_ONLY = "read_only"  # V2 firmware or second class: writes refused


TESTED_NAMES = ("KTX4", "KTX 4")


def support_level(
    name: str, protocol_v2: bool | None, device_class: KtxDeviceClass | None
) -> Support:
    """V2 or second class (heater target 0-100, not °C) → read-only; unknown values count as V1."""
    if protocol_v2 or device_class is KtxDeviceClass.SECOND:
        return Support.READ_ONLY
    if any(marker in name.upper() for marker in TESTED_NAMES):
        return Support.TESTED
    return Support.UNTESTED


def model_name(name: str) -> str:
    """Device registry model from the advertised name."""
    upper = name.upper()
    if any(marker in upper for marker in TESTED_NAMES):
        return "KTX 4 Blue"
    return "MOA Blue" if "MOA" in upper else "Terma Blue heater"


DIAGNOSTIC_LENGTH = 44


@dataclass(frozen=True)
class Diagnostics:
    """Fields of b8 shown in HA; layout verified on three app screens (capture 021)."""

    hardware_version: int  # byte 0
    software_version: int  # byte 1
    watchdog_resets: int  # bytes 20-21
    regulator_fill: int  # byte 26, 0 or 1 so far
    calculated_power: int  # byte 27, 0-100 so far (unit not stated by the app)
    pid_value: int  # byte 34


@dataclass(frozen=True)
class TemperaturePair:
    """Current and target temperature in °C from one temperature characteristic."""

    current: float
    target: float


def _uint16_be_tenths(data: bytes, offset: int) -> float:
    return int.from_bytes(data[offset : offset + 2], "big") / 10


def decode_temperature_pair(data: bytes) -> TemperaturePair:
    """Decode b1 (room) or b2 (element): [cur_hi, cur_lo, tgt_hi, tgt_lo], uint16 BE / 10."""
    if len(data) < 4:
        raise ValueError(f"temperature payload too short: {data.hex(' ')!r}")
    return TemperaturePair(current=_uint16_be_tenths(data, 0), target=_uint16_be_tenths(data, 2))


def decode_mode(data: bytes) -> KtxMode | None:
    """Decode b3 byte 0 with bit 7 masked (as the app). Unknown values return None."""
    if not data:
        raise ValueError("mode payload is empty")
    try:
        return KtxMode(data[0] & MODE_MASK)
    except ValueError:
        return None


def decode_mode_flag(data: bytes) -> bool:
    """Bit 7 of b3 byte 0. Meaning unknown (hypothesis: heating right now)."""
    if not data:
        raise ValueError("mode payload is empty")
    return bool(data[0] & ~MODE_MASK & 0xFF)


def decode_timer(data: bytes) -> int:
    """Decode b6: byte 0 = minutes until the timer ends."""
    if not data:
        raise ValueError("timer payload is empty")
    return data[0]


@dataclass(frozen=True)
class DeviceClock:
    """Heater clock from b5."""

    weekday: int  # 1 = Monday … 7 = Sunday
    hour: int
    minute: int


def decode_clock(data: bytes) -> DeviceClock:
    """Decode b5: [weekday 1=Mon..7=Sun, hour, minute]."""
    if len(data) < 3:
        raise ValueError(f"clock payload too short: {data.hex(' ')!r}")
    weekday, hour, minute = data[0], data[1], data[2]
    if not (1 <= weekday <= 7 and hour <= 23 and minute <= 59):
        raise ValueError(f"clock payload out of range: {data.hex(' ')!r}")
    return DeviceClock(weekday=weekday, hour=hour, minute=minute)


def decode_device_class(data: bytes) -> KtxDeviceClass:
    """Decode b8 byte 0: low nibble 0xF → second device class, otherwise first."""
    if not data:
        raise ValueError("diagnostic payload is empty")
    return KtxDeviceClass.SECOND if data[0] & 0x0F == 0x0F else KtxDeviceClass.FIRST


def decode_diagnostics(data: bytes) -> Diagnostics:
    """Decode the b8 fields of `Diagnostics` (uint8 / uint16 BE)."""
    if len(data) < DIAGNOSTIC_LENGTH:
        raise ValueError(f"diagnostic payload too short: {data.hex(' ')!r}")
    return Diagnostics(
        hardware_version=data[0],
        software_version=data[1],
        watchdog_resets=int.from_bytes(data[20:22], "big"),
        regulator_fill=data[26],
        calculated_power=data[27],
        pid_value=data[34],
    )


def decode_heating_seconds(data: bytes) -> int:
    """Decode b4 bytes 0-3: seconds of heating since the last reset (uint32 BE, 300 s steps).

    Bytes 4-7 hold a second, still unknown counter and are ignored (captures 010, 011).
    """
    if len(data) < 4:
        raise ValueError(f"heating counter payload too short: {data.hex(' ')!r}")
    return int.from_bytes(data[0:4], "big")


# --- Encoders for writes (SPEC-007, all `verified (app)`) ---------------------------------------


def encode_mode(mode: KtxMode) -> bytes:
    """Encode b3: one byte, the mode number (app: encodeOperatingMode)."""
    return bytes([mode])


def encode_temperature(celsius: int, element: bool) -> bytes:
    """Encode a b1 (room) or b2 (element) setpoint: whole °C × 10 as uint32 BE (30 → 00 00 01 2c).

    The app writes whole degrees only, within room 15-30 °C / element 30-60 °C.
    """
    allowed = ELEMENT_SETPOINT_RANGE if element else ROOM_SETPOINT_RANGE
    if isinstance(celsius, bool) or not isinstance(celsius, int) or celsius not in allowed:
        kind = "element" if element else "room"
        raise ValueError(
            f"{kind} setpoint must be a whole number {allowed.start}-{allowed.stop - 1} °C: "
            f"{celsius!r}"
        )
    return (celsius * 10).to_bytes(4, "big")


def encode_timer(minutes: int) -> bytes:
    """Encode b6: `00 mm` (app: encodeTimerTime), 1-240 minutes. A read has the minutes in byte 0."""
    if (
        isinstance(minutes, bool)
        or not isinstance(minutes, int)
        or minutes not in TIMER_MINUTES_RANGE
    ):
        raise ValueError(f"timer must be 1-240 minutes: {minutes!r}")
    return bytes([0, minutes])


def encode_clock(when: datetime) -> bytes:
    """Encode b5: [weekday 1=Mon..7=Sun, hour, minute] from local wall-clock time."""
    return bytes([when.isoweekday(), when.hour, when.minute])


def timer_mode(element: bool, turn_off: bool) -> KtxMode:
    """Timer mode for a target: `1`/`2` turn off at the end, `3`/`4` return to the previous mode."""
    if turn_off:
        return KtxMode.TIMER_ELEMENT if element else KtxMode.TIMER_ROOM
    return KtxMode.TIMER_RETURN_ELEMENT if element else KtxMode.TIMER_RETURN_ROOM


MINUTES_PER_WEEK = 7 * 24 * 60
CLOCK_TOLERANCE_MINUTES = 1  # a poll can straddle a minute


def clock_in_sync(clock: DeviceClock, now: datetime) -> bool:
    """True when the heater clock is within ±1 min of `now` (wraps around the week)."""
    device = ((clock.weekday - 1) * 24 + clock.hour) * 60 + clock.minute
    local = ((now.isoweekday() - 1) * 24 + now.hour) * 60 + now.minute
    diff = abs(device - local) % MINUTES_PER_WEEK
    return min(diff, MINUTES_PER_WEEK - diff) <= CLOCK_TOLERANCE_MINUTES
