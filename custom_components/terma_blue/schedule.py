"""Terma KTX 4 Blue weekly schedule: frames, CRC and the week model.

Pure functions, no Home Assistant imports. Rules are `verified (app)` from
docs/protocol/APP_ANALYSIS.md (schedule section) and docs/protocol/KTX4_BLE.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from enum import StrEnum

DAYS_IN_WEEK = 7
SLOTS_PER_DAY = 48  # 30-minute slots
SLOT_MINUTES = 30
SLOT_BYTES_PER_PACKET = 10
PACKET_COUNT = 34  # 34 × 10 = 340 bytes: 336 slots + 4 padding bytes
PAYLOAD_LENGTH = PACKET_COUNT * SLOT_BYTES_PER_PACKET
FRAME_LENGTH = 15  # 55 | n | 22 | 10 slot bytes | crc_hi crc_lo

REQUEST_HEADER = 0xBB
UPLOAD_FRAME_HEADER = 0x55  # frames the app writes (upload)
READ_FRAME_HEADER = 0xDD  # frames the heater answers with on a read (capture 012)
SCHEDULE_COMMAND = 0x22

TARGET_BIT = 0x80
TEMPERATURE_MASK = 0x7F

# Allowed setpoints per target (same as the app); anything else means an invalid schedule.
ROOM_RANGE = range(15, 31)
HEATER_RANGE = range(30, 61)


class ScheduleError(ValueError):
    """A schedule frame or payload that cannot be decoded."""


class Target(StrEnum):
    """Which sensor a schedule slot controls."""

    ROOM = "room"
    HEATER = "heater"


@dataclass(frozen=True)
class Slot:
    """One 30-minute slot. `target` and `temperature` are None when the slot is off."""

    target: Target | None = None
    temperature: int | None = None

    @property
    def is_off(self) -> bool:
        """Return True when the heater is off in this slot."""
        return self.target is None


OFF = Slot()


@dataclass(frozen=True)
class WeekSchedule:
    """Seven days (Monday first) of 48 slots, plus the early start in minutes (b7)."""

    days: tuple[tuple[Slot, ...], ...]
    early_start: int


@dataclass(frozen=True)
class Block:
    """Equal consecutive slots of one day, `start_slot` inclusive, `end_slot` exclusive."""

    weekday: int  # 0 = Monday
    start_slot: int
    end_slot: int
    slot: Slot

    @property
    def start(self) -> time:
        """Start time of the block."""
        return _slot_time(self.start_slot)

    @property
    def end(self) -> time | None:
        """End time of the block, None when it runs to midnight."""
        return None if self.end_slot == SLOTS_PER_DAY else _slot_time(self.end_slot)


def _slot_time(index: int) -> time:
    minutes = index * SLOT_MINUTES
    return time(minutes // 60, minutes % 60)


def crc16_ccitt_false(data: bytes) -> int:
    """CRC-16/CCITT-FALSE: poly 0x1021, init 0xFFFF, no reflection, no xor-out."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def _with_crc(body: bytes) -> bytes:
    return body + crc16_ccitt_false(body).to_bytes(2, "big")


def _check_packet_number(number: int) -> None:
    if not 1 <= number <= PACKET_COUNT:
        raise ScheduleError(f"packet number out of range: {number}")


def read_request(number: int) -> bytes:
    """Request for schedule packet `number` (1..34), written to RECEIVE_DATA."""
    _check_packet_number(number)
    return _with_crc(bytes([REQUEST_HEADER, number, SCHEDULE_COMMAND]))


def encode_frame(number: int, slot_bytes: bytes, header: int = UPLOAD_FRAME_HEADER) -> bytes:
    """Schedule packet frame: upload format by default, `READ_FRAME_HEADER` as the heater answers."""
    _check_packet_number(number)
    if len(slot_bytes) != SLOT_BYTES_PER_PACKET:
        raise ScheduleError(
            f"packet needs {SLOT_BYTES_PER_PACKET} slot bytes: {slot_bytes.hex(' ')}"
        )
    return _with_crc(bytes([header, number, SCHEDULE_COMMAND]) + slot_bytes)


def decode_frame(frame: bytes, number: int, header: int = READ_FRAME_HEADER) -> bytes:
    """Check one frame read from SEND_DATA (`DD n 22 <10 slots> crc`) and return its slot bytes."""
    if len(frame) != FRAME_LENGTH:
        raise ScheduleError(f"frame length {len(frame)}, expected {FRAME_LENGTH}: {frame.hex(' ')}")
    if frame[0] != header or frame[2] != SCHEDULE_COMMAND:
        raise ScheduleError(f"unexpected frame header: {frame.hex(' ')}")
    if frame[1] != number:
        raise ScheduleError(f"expected packet {number}, got {frame[1]}: {frame.hex(' ')}")
    if crc16_ccitt_false(frame[:13]) != int.from_bytes(frame[13:15], "big"):
        raise ScheduleError(f"bad CRC: {frame.hex(' ')}")
    return frame[3:13]


def frame_slots(frame: bytes) -> bytes:
    """Slot bytes 3-12 of a frame read from SEND_DATA, taken as the app does (no checks)."""
    if len(frame) < 13:
        raise ScheduleError(f"frame too short: {frame.hex(' ')}")
    return frame[3:13]


def frame_problem(frame: bytes, number: int) -> str | None:
    """What differs from the expected `DD n 22 … crc` read frame, or None.

    The app does not check read frames; the layout comes from capture 012. Problems are only
    reported, the slot range check rejects real garbage.
    """
    try:
        decode_frame(frame, number)
    except ScheduleError as err:
        return str(err)
    return None


def decode_slot(value: int) -> Slot:
    """Decode one slot byte: bits 0-6 = °C (0 = off), bit 7 = heater (1) or room (0)."""
    temperature = value & TEMPERATURE_MASK
    if temperature == 0:
        return OFF
    target = Target.HEATER if value & TARGET_BIT else Target.ROOM
    allowed = HEATER_RANGE if target is Target.HEATER else ROOM_RANGE
    if temperature not in allowed:
        raise ScheduleError(
            f"{target} temperature {temperature} °C out of range in slot 0x{value:02x}"
        )
    return Slot(target, temperature)


def encode_slot(slot: Slot) -> int:
    """Slot byte for an upload: `0` = off, else °C with bit 7 set for the heater."""
    if slot.target is None or slot.temperature is None:
        return 0
    return slot.temperature | (TARGET_BIT if slot.target is Target.HEATER else 0)


def encode_payload(days: tuple[tuple[Slot, ...], ...]) -> bytes:
    """340-byte upload payload: 7 × 48 slot bytes, Monday first, plus 4 zero padding bytes."""
    if len(days) != DAYS_IN_WEEK or any(len(day) != SLOTS_PER_DAY for day in days):
        raise ScheduleError("a week needs 7 days of 48 slots")
    data = bytes(encode_slot(slot) for day in days for slot in day)
    return data + bytes(PAYLOAD_LENGTH - len(data))


def decode_week(payload: bytes, early_start: int) -> WeekSchedule:
    """Decode the 340-byte payload (34 packets joined) into seven days of slots."""
    if len(payload) != PAYLOAD_LENGTH:
        raise ScheduleError(f"payload length {len(payload)}, expected {PAYLOAD_LENGTH}")
    days = tuple(
        tuple(decode_slot(b) for b in payload[day * SLOTS_PER_DAY : (day + 1) * SLOTS_PER_DAY])
        for day in range(DAYS_IN_WEEK)
    )
    return WeekSchedule(days=days, early_start=early_start)


def blocks(week: WeekSchedule) -> list[Block]:
    """Merge equal consecutive slots per day; off blocks included, days never merged."""
    result: list[Block] = []
    for weekday, day in enumerate(week.days):
        start = 0
        for index in range(1, SLOTS_PER_DAY + 1):
            if index == SLOTS_PER_DAY or day[index] != day[start]:
                result.append(Block(weekday, start, index, day[start]))
                start = index
    return result


def slot_at(week: WeekSchedule, when: datetime) -> Slot:
    """Slot active at wall-clock time `when` (the heater clock follows local time)."""
    index = (when.hour * 60 + when.minute) // SLOT_MINUTES
    return week.days[when.weekday()][index]


def next_change(week: WeekSchedule, when: datetime) -> datetime | None:
    """Start of the next slot that differs from the current one, None if the week never changes."""
    current = slot_at(week, when)
    start = when.replace(minute=when.minute - when.minute % SLOT_MINUTES, second=0, microsecond=0)
    for step in range(1, DAYS_IN_WEEK * SLOTS_PER_DAY + 1):
        candidate = start + timedelta(minutes=step * SLOT_MINUTES)
        if slot_at(week, candidate) != current:
            return candidate
    return None


@dataclass(frozen=True)
class Occurrence:
    """One non-off block on a concrete date."""

    start: datetime
    end: datetime
    slot: Slot


SLOT_LABELS = {
    "en": ("Off", "Room", "Element"),
    "pl": ("Wyłączony", "Pomieszczenie", "Grzałka"),
}


def slot_label(slot: Slot, language: str = "en") -> str:
    """Short text for a slot: `Off`, `Room 24 °C`, `Element 50 °C` (pl: `Pomieszczenie 24 °C`, …)."""
    off, room, element = SLOT_LABELS["pl" if language.startswith("pl") else "en"]
    if slot.target is None:
        return off
    return f"{room if slot.target is Target.ROOM else element} {slot.temperature} °C"


def occurrences(week: WeekSchedule, start: datetime, end: datetime) -> list[Occurrence]:
    """Non-off blocks overlapping [start, end), on wall-clock dates in `start`'s time zone.

    Blocks never cross midnight (one per day, as the app shows them).
    """
    tz = start.tzinfo
    on_blocks = [b for b in blocks(week) if not b.slot.is_off]
    result: list[Occurrence] = []
    day = start.date()
    last_day = end.astimezone(tz).date()
    while day <= last_day:
        for block in on_blocks:
            if block.weekday != day.weekday():
                continue
            begin = datetime.combine(day, block.start, tz)
            finish = (
                datetime.combine(day + timedelta(days=1), time(0), tz)
                if block.end is None
                else datetime.combine(day, block.end, tz)
            )
            if begin < end and finish > start:
                result.append(Occurrence(begin, finish, block.slot))
        day += timedelta(days=1)
    return result


def current_or_next(week: WeekSchedule, now: datetime) -> Occurrence | None:
    """The block running at `now`, else the next one within a week; None for an empty week."""
    found = occurrences(week, now, now + timedelta(days=DAYS_IN_WEEK + 1))
    return found[0] if found else None
