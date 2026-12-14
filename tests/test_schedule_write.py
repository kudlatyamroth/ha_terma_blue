"""Schedule upload like the app's WriteSchedule, with read-back (SPEC-005 phase C2)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from bleak.backends.device import BLEDevice
from homeassistant.exceptions import HomeAssistantError

from custom_components.terma_moa_blue import api
from custom_components.terma_moa_blue.api import TermaMoaBlueDevice, WriteNotConfirmedError
from custom_components.terma_moa_blue.const import (
    CHAR_EARLY_START,
    CHAR_RECEIVE_DATA,
    CHAR_SEND_DATA,
)
from custom_components.terma_moa_blue.schedule import (
    PACKET_COUNT,
    READ_FRAME_HEADER,
    SLOT_BYTES_PER_PACKET,
    encode_frame,
    encode_payload,
)
from custom_components.terma_moa_blue.schedule_text import parse_schedule

NEW = parse_schedule("pn-pt 6-22 23; sb-nd 7-23 24")
OLD = encode_payload(parse_schedule("pn-pt 7-22 24; sb-nd 7-23 24"))


class FakeScheduleHeater:
    """Asks for packets by notification like the heater; `requests` replaces the normal order."""

    def __init__(
        self, requests: list[bytes] | None = None, keep_old: bool = False, silent: bool = False
    ) -> None:
        self.payload = bytearray(OLD)
        self.early_start = 15
        self.uploaded: list[bytes] = []
        self.written: list[tuple[str, bytes]] = []
        self.requests = list(requests) if requests is not None else None
        self.keep_old = keep_old
        self.silent = silent
        self.notify: Callable[[Any, bytearray], None] | None = None
        self.read_number = 0
        self.notifying = False

    async def start_notify(self, char: str, callback: Callable[[Any, bytearray], None]) -> None:
        assert char == CHAR_RECEIVE_DATA
        self.notify = callback
        self.notifying = True

    async def stop_notify(self, char: str) -> None:
        self.notifying = False

    def _answer(self, note: bytes) -> None:
        assert self.notify is not None
        asyncio.get_running_loop().call_soon(self.notify, None, bytearray(note))

    async def write_gatt_char(self, char: str, data: bytes, response: bool | None = None) -> None:
        data = bytes(data)
        if char == CHAR_SEND_DATA:
            assert response is True and data[0] == 0x55
            number = data[1]
            self.uploaded.append(data)
            if not self.keep_old:
                start = (number - 1) * SLOT_BYTES_PER_PACKET
                self.payload[start : start + SLOT_BYTES_PER_PACKET] = data[3:13]
            if self.silent:
                return
            if self.requests is not None:
                self._answer(self.requests.pop(0))
            else:
                following = number + 1 if number < PACKET_COUNT else 0
                self._answer(bytes([0xAA, following, 0]))
        elif char == CHAR_RECEIVE_DATA:  # read request BB n 22 crc
            self.read_number = data[1]
        else:
            self.written.append((char, data))
            if char == CHAR_EARLY_START:
                self.early_start = data[0]

    async def read_gatt_char(self, char: str) -> bytearray:
        if char == CHAR_SEND_DATA:
            n = self.read_number
            start = (n - 1) * SLOT_BYTES_PER_PACKET
            slots = bytes(self.payload[start : start + SLOT_BYTES_PER_PACKET])
            return bytearray(encode_frame(n, slots, READ_FRAME_HEADER))
        assert char == CHAR_EARLY_START
        return bytearray([self.early_start])


def _device(heater: FakeScheduleHeater) -> TermaMoaBlueDevice:
    device = TermaMoaBlueDevice(BLEDevice("AA:BB:CC:DD:EE:FF", "KTX4 Blue TERMA", None))
    device.set_schedule(OLD, 15)

    async def run_directly(operation: Any) -> None:
        await operation(heater)

    device._execute_with_connection = run_directly  # type: ignore[method-assign]
    return device


def test_upload_in_order_keeps_early_start_and_reads_back() -> None:
    heater = FakeScheduleHeater()
    device = _device(heater)
    asyncio.run(device.write_schedule(NEW))
    assert [f[1] for f in heater.uploaded] == list(range(1, PACKET_COUNT + 1))
    assert heater.written == [(CHAR_EARLY_START, bytes([15]))]
    assert device.schedule_payload == encode_payload(NEW)
    assert device.schedule is not None and device.schedule.days == NEW
    assert not heater.notifying


def test_upload_sends_the_packet_the_heater_asks_for() -> None:
    order = [3, 2, 2, *range(4, PACKET_COUNT + 1)]  # skips ahead, asks for 2 twice
    notes = [bytes([0xAA, n, 0]) for n in order] + [bytes([0xAA, 0, 0])]
    heater = FakeScheduleHeater(requests=notes)
    device = _device(heater)
    asyncio.run(device.write_schedule(NEW))
    assert [f[1] for f in heater.uploaded] == [1, *order]
    assert device.schedule_payload == encode_payload(NEW)


def test_upload_gives_up_on_a_packet_asked_for_too_often() -> None:
    heater = FakeScheduleHeater(requests=[bytes([0xAA, 2, 0])] * 10)
    with pytest.raises(HomeAssistantError, match="packet 2 too often"):
        asyncio.run(_device(heater).write_schedule(NEW))
    assert heater.written == []  # no b7 after a failed upload
    assert not heater.notifying


def test_upload_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api, "SCHEDULE_UPLOAD_TIMEOUT", 0.05)
    heater = FakeScheduleHeater(silent=True)
    with pytest.raises(HomeAssistantError, match="no answer"):
        asyncio.run(_device(heater).write_schedule(NEW))
    assert not heater.notifying


def test_read_back_mismatch() -> None:
    heater = FakeScheduleHeater(keep_old=True)
    device = _device(heater)
    with pytest.raises(WriteNotConfirmedError, match="did not confirm the schedule"):
        asyncio.run(device.write_schedule(NEW))
    assert device.schedule_payload == OLD  # HA shows what the heater really has


def test_upload_needs_a_schedule_read_first() -> None:
    heater = FakeScheduleHeater()
    device = _device(heater)
    device.schedule_payload = None
    with pytest.raises(HomeAssistantError, match="Read the schedule"):
        asyncio.run(device.write_schedule(NEW))
    assert heater.uploaded == []
