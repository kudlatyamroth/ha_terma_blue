"""BLE transport for the Terma KTX 4 Blue: short connections with manual retry.

Decoding and encoding live in protocol.py (docs/protocol/KTX4_BLE.md). Write sequences follow the
BlueLine app (SPEC-007); every write is read back, compared and logged in hex.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

from bleak import BleakClient
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import establish_connection
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util import dt as dt_util

from .const import (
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
    DEFAULT_RATED_POWER,
    SERVICE_V2_UUID,
)
from .protocol import (
    COUNTER_RESET,
    ELEMENT_MODES,
    ELEMENT_SETPOINT_RANGE,
    ERROR_MODES,
    MANUAL_MODES,
    MODE_MASK,
    ROOM_MODES,
    ROOM_SETPOINT_RANGE,
    SCHEDULE_MODES,
    SETTABLE_MODES,
    TIMER_MODES,
    DeviceClock,
    Diagnostics,
    KtxDeviceClass,
    KtxMode,
    Support,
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
    support_level,
    timer_mode,
)
from .schedule import (
    DAYS_IN_WEEK,
    PACKET_COUNT,
    SLOT_BYTES_PER_PACKET,
    SLOTS_PER_DAY,
    ScheduleError,
    Slot,
    WeekSchedule,
    decode_week,
    encode_frame,
    encode_payload,
    frame_problem,
    frame_slots,
    read_request,
)

_LOGGER = logging.getLogger(__name__)

# One BLE operation at a time across all heaters, so several devices do not overload the
# adapter / proxy. The KTX 4 itself also accepts only one connection at a time.
BT_SERIAL_LOCK = asyncio.Lock()

MAX_CONNECT_ATTEMPTS = 5
CONNECTION_TIMEOUT = 20.0
RETRY_DELAY = 3.0

# Errors that mean "the BLE link failed, try again". Anything else is a bug and propagates.
BLE_ERRORS = (BleakError, TimeoutError, OSError)

# Schedule upload (app WriteSchedule): the heater asks for packets by notification.
SCHEDULE_UPLOAD_TIMEOUT = 30.0
MAX_PACKET_REQUESTS = 5  # the app gives up when one packet is asked for more often
SCHEDULE_SLOTS = DAYS_IN_WEEK * SLOTS_PER_DAY  # compared on read-back (padding left out)

# The app waits 1 s after a mode write before reading back (SetMode); we wait after every sequence.
WRITE_SETTLE_DELAY = 1.0
TIMER_TOLERANCE_MINUTES = 1  # the countdown may tick between write and read-back

# Characteristic keys used for raw diagnostics.
RAW_ROOM = "room"
RAW_ELEMENT = "element"
RAW_MODE = "mode"
RAW_COUNTER = "counter"
RAW_CLOCK = "clock"
RAW_TIMER = "timer"
RAW_DIAGNOSTIC = "diagnostic"

# Read after the basic state in the same connection. A failed read here only drops that value.
EXTRA_CHARS = {
    RAW_COUNTER: CHAR_HEATING_COUNTER,
    RAW_CLOCK: CHAR_CLOCK,
    RAW_TIMER: CHAR_TIMER,
    RAW_DIAGNOSTIC: CHAR_DIAGNOSTIC,
}


def _in_range(value: float | None, allowed: range, active: bool) -> float | None:
    if not active or value is None or not allowed.start <= value <= allowed.stop - 1:
        return None
    return value


class WriteNotConfirmedError(HomeAssistantError):
    """The heater answered a write with a different value."""


@dataclass(frozen=True)
class Write:
    """One characteristic write and how its read-back must look."""

    name: str
    char: str
    payload: bytes
    confirmed: Callable[[bytes], bool]


def _mode_write(mode: KtxMode) -> Write:
    return Write(
        f"mode {mode.name}",
        CHAR_MODE,
        encode_mode(mode),
        lambda back: bool(back) and back[0] & MODE_MASK == mode,
    )


def _temperature_write(celsius: int, element: bool) -> Write:
    payload = encode_temperature(celsius, element)
    # Only the target bytes 2-3; bytes 0-1 of a read are the current temperature.
    return Write(
        f"{'element' if element else 'room'} setpoint {celsius} °C",
        CHAR_ELEMENT_TEMP if element else CHAR_ROOM_TEMP,
        payload,
        lambda back: back[2:4] == payload[2:4],
    )


def _timer_write(minutes: int) -> Write:
    return Write(
        f"timer {minutes} min",
        CHAR_TIMER,
        encode_timer(minutes),
        lambda back: bool(back) and abs(back[0] - minutes) <= TIMER_TOLERANCE_MINUTES,
    )


class TermaBlueDevice:
    """State and BLE access for one Terma KTX 4 Blue heater."""

    def __init__(self, ble_device: BLEDevice) -> None:
        """Initialize the device."""
        self._ble_device = ble_device
        self.address = ble_device.address

        self._current_room_temp: float | None = None
        self._target_room_temp: float | None = None
        self._current_element_temp: float | None = None
        self._target_element_temp: float | None = None
        self._mode: KtxMode | None = None
        self._mode_flag: bool | None = None
        self._timer_minutes: int | None = None
        self._clock: DeviceClock | None = None
        self._device_class: KtxDeviceClass | None = None
        self._diagnostics: Diagnostics | None = None
        self._heating_seconds: int | None = None
        self.protocol_v2: bool | None = None  # V2 service seen on the last connection
        # Rated power of the element in W (from the config entry options), for energy.
        self.rated_power_w: int = DEFAULT_RATED_POWER
        # Weekly schedule: raw 340-byte payload + early start, decoded week (None if invalid).
        self.schedule_payload: bytes | None = None
        self.schedule_early_start: int | None = None
        self.schedule: WeekSchedule | None = None
        self.schedule_last_read: datetime | None = None  # set by the coordinator
        # Last raw payload per characteristic (RAW_* keys), for diagnostics and captures.
        self.raw: dict[str, bytes] = {}

    @property
    def name(self) -> str:
        """Return device name."""
        return self._ble_device.name or f"Terma ({self.address})"

    @property
    def current_room_temp(self) -> float | None:
        """Return current room temperature."""
        return self._current_room_temp

    @property
    def target_room_temp(self) -> float | None:
        """Return target room temperature."""
        return self._target_room_temp

    @property
    def current_element_temp(self) -> float | None:
        """Return current element temperature."""
        return self._current_element_temp

    @property
    def target_element_temp(self) -> float | None:
        """Return target element temperature."""
        return self._target_element_temp

    @property
    def room_setpoint(self) -> float | None:
        """Room target while a room mode is active and the value is a valid room setpoint.

        b1 mirrors the element target in element modes, and right after a switch to a schedule
        mode it still holds the old (mirrored) value for a while (capture 016), so a value out of
        the room range is not a setpoint.
        """
        return _in_range(self._target_room_temp, ROOM_SETPOINT_RANGE, self._mode in ROOM_MODES)

    @property
    def element_setpoint(self) -> float | None:
        """Element target while an element mode is active and the value is in the element range."""
        return _in_range(
            self._target_element_temp, ELEMENT_SETPOINT_RANGE, self._mode in ELEMENT_MODES
        )

    @property
    def mode(self) -> KtxMode | None:
        """Return the operating mode, or None if unknown (see raw[RAW_MODE])."""
        return self._mode

    @property
    def mode_flag(self) -> bool | None:
        """Bit 7 of the mode byte; meaning unknown (hypothesis: heating right now)."""
        return self._mode_flag

    @property
    def timer_remaining(self) -> int | None:
        """Minutes until the timer ends, only while a timer mode is active."""
        return self._timer_minutes if self._mode in TIMER_MODES else None

    @property
    def clock(self) -> DeviceClock | None:
        """Heater clock (b5)."""
        return self._clock

    @property
    def device_class(self) -> KtxDeviceClass | None:
        """Device class from the diagnostic characteristic (b8)."""
        return self._device_class

    @property
    def diagnostics(self) -> Diagnostics | None:
        """Selected b8 fields (versions, regulator, PID, watchdog)."""
        return self._diagnostics

    @property
    def support(self) -> Support:
        """Tested / untested / read-only, from the name, V2 service and device class."""
        return support_level(self.name, self.protocol_v2, self._device_class)

    @property
    def heating_seconds(self) -> int | None:
        """Seconds of heating since the last counter reset (b4, 300 s steps)."""
        return self._heating_seconds

    @property
    def heating_energy_kwh(self) -> float | None:
        """Energy used since the last counter reset: heating time × rated power."""
        if self._heating_seconds is None:
            return None
        return round(self._heating_seconds / 3600 * self.rated_power_w / 1000, 3)

    async def _execute_with_connection(
        self, operation: Callable[[BleakClient], Awaitable[None]]
    ) -> None:
        """Connect, run one operation, disconnect; retry on BLE errors."""
        async with BT_SERIAL_LOCK:
            last_error: Exception | None = None

            for attempt in range(1, MAX_CONNECT_ATTEMPTS + 1):
                client: BleakClient | None = None
                try:
                    _LOGGER.debug(
                        "Attempt %d/%d: connecting to %s",
                        attempt,
                        MAX_CONNECT_ATTEMPTS,
                        self.address,
                    )
                    client = await establish_connection(
                        BleakClient,
                        self._ble_device,
                        self.address,
                        max_attempts=1,  # retries are handled here
                        timeout=CONNECTION_TIMEOUT,
                    )

                    # Required through the ESPHome proxy: pair() makes the ESP32 encrypt the
                    # link with its stored bond. Without it every read failed (2026-12-15,
                    # docs/LESSONS.md); phones encrypt on their own, the proxy does not.
                    try:
                        await client.pair()
                    except (*BLE_ERRORS, NotImplementedError) as pair_err:
                        _LOGGER.debug("Pairing skipped for %s: %s", self.address, pair_err)

                    if not client.is_connected:
                        raise BleakError("Failed to establish connection")

                    await operation(client)
                    return

                except BLE_ERRORS as err:
                    last_error = err
                    _LOGGER.warning(
                        "BLE error on attempt %d/%d for %s: %s (%s)",
                        attempt,
                        MAX_CONNECT_ATTEMPTS,
                        self.address,
                        err,
                        type(err).__name__,
                    )
                finally:
                    if client is not None and client.is_connected:
                        try:
                            await client.disconnect()
                        except BLE_ERRORS as disconnect_err:
                            _LOGGER.debug(
                                "Error during disconnect from %s: %s", self.address, disconnect_err
                            )

                if attempt < MAX_CONNECT_ATTEMPTS:
                    await asyncio.sleep(RETRY_DELAY)

            error_msg = f"Failed to communicate with device after {MAX_CONNECT_ATTEMPTS} attempts"
            if last_error:
                error_msg = f"{error_msg}: {last_error}"
            raise BleakError(error_msg)

    async def update(self, read_schedule: bool = False) -> bool:
        """Read the basic state (b1-b3), the extra characteristics and, if asked, the schedule.

        Returns True when a requested schedule read succeeded (False if it failed or was not asked).
        """
        schedule_ok = False

        async def read_state(client: BleakClient) -> None:
            services = getattr(client, "services", None)  # test fakes have none
            self.protocol_v2 = services is not None and (
                services.get_service(SERVICE_V2_UUID) is not None
            )
            room = bytes(await client.read_gatt_char(CHAR_ROOM_TEMP))
            element = bytes(await client.read_gatt_char(CHAR_ELEMENT_TEMP))
            mode = bytes(await client.read_gatt_char(CHAR_MODE))
            raw = {RAW_ROOM: room, RAW_ELEMENT: element, RAW_MODE: mode}
            for key, char in EXTRA_CHARS.items():
                try:
                    raw[key] = bytes(await client.read_gatt_char(char))
                except BLE_ERRORS as err:
                    _LOGGER.warning("Read of %s (%s) failed: %s", key, char, err)
            self.raw = raw
            _LOGGER.debug("Raw %s", " | ".join(f"{k}: {v.hex(' ')}" for k, v in raw.items()))
            self._decode(room, element, mode)
            self._decode_extra(raw)
            # never write the clock blind (b5 read failed) or to a read-only heater
            if self._clock is not None and self.support is not Support.READ_ONLY:
                try:
                    await self._sync_clock(client, dt_util.now())
                except (WriteNotConfirmedError, *BLE_ERRORS) as err:
                    _LOGGER.warning("Clock sync failed: %s", err)
            if read_schedule:
                nonlocal schedule_ok
                schedule_ok = await self._read_schedule(client)

        await self._execute_with_connection(read_state)
        return schedule_ok

    async def _read_schedule(self, client: BleakClient) -> bool:
        """Read the 34 schedule packets and b7; a failure keeps the previous schedule."""
        frames: list[bytes] = []
        try:
            for number in range(1, PACKET_COUNT + 1):
                await client.write_gatt_char(CHAR_RECEIVE_DATA, read_request(number))
                frames.append(bytes(await client.read_gatt_char(CHAR_SEND_DATA)))
            early_start = bytes(await client.read_gatt_char(CHAR_EARLY_START))
            _LOGGER.debug(
                "Raw schedule frames: %s | early start: %s",
                " / ".join(f.hex(" ") for f in frames),
                early_start.hex(" "),
            )
            problems = [p for n, f in enumerate(frames, 1) if (p := frame_problem(f, n))]
            if problems:
                _LOGGER.warning(
                    "Schedule frames differ from the expected layout (%d of %d), first: %s",
                    len(problems),
                    len(frames),
                    problems[0],
                )
            payload = b"".join(frame_slots(f) for f in frames)
            if not early_start:
                raise ScheduleError("early start payload is empty")
        except (*BLE_ERRORS, ScheduleError) as err:
            _LOGGER.warning("Schedule read failed after %d frames: %s", len(frames), err)
            return False
        self.set_schedule(payload, early_start[0])
        return True

    def set_schedule(self, payload: bytes, early_start: int) -> None:
        """Store the raw schedule and decode it; an invalid week leaves `schedule` None."""
        self.schedule_payload = payload
        self.schedule_early_start = early_start
        try:
            self.schedule = decode_week(payload, early_start)
        except ScheduleError as err:
            self.schedule = None
            _LOGGER.warning("Schedule not decoded: %s (raw %s)", err, payload.hex(" "))

    def _decode(self, room: bytes, element: bytes, mode: bytes) -> None:
        """Decode raw payloads; a malformed payload keeps the previous value."""
        try:
            pair = decode_temperature_pair(room)
            self._current_room_temp, self._target_room_temp = pair.current, pair.target
        except ValueError as err:
            _LOGGER.warning("Room temperature not decoded: %s", err)
        try:
            pair = decode_temperature_pair(element)
            self._current_element_temp, self._target_element_temp = pair.current, pair.target
        except ValueError as err:
            _LOGGER.warning("Element temperature not decoded: %s", err)
        try:
            self._mode = decode_mode(mode)
            self._mode_flag = decode_mode_flag(mode)
            if self._mode is None:
                _LOGGER.warning("Unknown mode byte: 0x%02x", mode[0])
        except ValueError as err:
            _LOGGER.warning("Mode not decoded: %s", err)

        _LOGGER.debug(
            "Decoded room %s / %s °C, element %s / %s °C, mode %s",
            self._current_room_temp,
            self._target_room_temp,
            self._current_element_temp,
            self._target_element_temp,
            self._mode.name if self._mode is not None else None,
        )

    def _decode_extra(self, raw: dict[str, bytes]) -> None:
        """Decode the extra reads; a missing or malformed payload clears that value."""
        self._timer_minutes = self._try_decode(raw, RAW_TIMER, decode_timer)
        self._clock = self._try_decode(raw, RAW_CLOCK, decode_clock)
        self._device_class = self._try_decode(raw, RAW_DIAGNOSTIC, decode_device_class)
        self._diagnostics = self._try_decode(raw, RAW_DIAGNOSTIC, decode_diagnostics)
        self._heating_seconds = self._try_decode(raw, RAW_COUNTER, decode_heating_seconds)
        _LOGGER.debug(
            "Decoded timer %s min, clock %s, device class %s, heating %s s",
            self._timer_minutes,
            self._clock,
            self._device_class,
            self._heating_seconds,
        )

    @staticmethod
    def _try_decode[T](raw: dict[str, bytes], key: str, decode: Callable[[bytes], T]) -> T | None:
        data = raw.get(key)
        if data is None:
            return None
        try:
            return decode(data)
        except ValueError as err:
            _LOGGER.warning("%s not decoded: %s", key, err)
            return None

    # --- Writes (SPEC-007): app sequences, each read back and compared ------------------------

    def _check_writable(self, mode: KtxMode | None = None) -> None:
        """No writes while the heater reports an error, except turning it off."""
        if self._mode in ERROR_MODES and mode is not KtxMode.OFF:
            raise HomeAssistantError(
                f"Heater reports {self._mode.name}; only turning it off is allowed"
            )

    async def _write_verified(self, client: BleakClient, writes: list[Write]) -> dict[str, bytes]:
        """Write in order, wait, read back b1-b3 and every written char, compare.

        The read-back of b1-b3 also refreshes the state, like the app after a write. Returns the
        read-back payloads per characteristic.
        """
        for write in writes:
            _LOGGER.debug("Write %s: %s ← %s", write.name, write.char, write.payload.hex(" "))
            await client.write_gatt_char(write.char, write.payload, response=True)
        await asyncio.sleep(WRITE_SETTLE_DELAY)

        chars = [CHAR_ROOM_TEMP, CHAR_ELEMENT_TEMP, CHAR_MODE]
        chars += [w.char for w in writes if w.char not in chars]
        back = {char: bytes(await client.read_gatt_char(char)) for char in chars}
        self._decode(back[CHAR_ROOM_TEMP], back[CHAR_ELEMENT_TEMP], back[CHAR_MODE])
        if CHAR_TIMER in back:  # the card shows the timer end right after a start
            raw = {RAW_TIMER: back[CHAR_TIMER]}
            self._timer_minutes = self._try_decode(raw, RAW_TIMER, decode_timer)

        failed = []
        for write in writes:
            read = back[write.char]
            _LOGGER.debug("Read back %s: %s", write.name, read.hex(" "))
            if not write.confirmed(read):
                failed.append(f"{write.name}: wrote {write.payload.hex(' ')}, read {read.hex(' ')}")
        if failed:
            raise WriteNotConfirmedError(f"Heater did not confirm {'; '.join(failed)}")
        return back

    async def _run_writes(self, writes: list[Write]) -> None:
        """Run one write sequence in its own connection; BLE failures become HA errors."""

        async def operation(client: BleakClient) -> None:
            await self._write_verified(client, writes)

        try:
            await self._execute_with_connection(operation)
        except BLE_ERRORS as err:
            raise HomeAssistantError(f"Write to the heater failed: {err}") from err

    async def set_mode(self, mode: KtxMode) -> None:
        """Mode only: off, manual or schedule; the heater keeps its stored setpoint (app: SetMode)."""
        if mode not in SETTABLE_MODES:
            raise ValueError(f"mode {mode.name} cannot be set directly")
        self._check_writable(mode)
        await self._run_writes([_mode_write(mode)])

    async def set_mode_with_temperature(self, mode: KtxMode, celsius: int) -> None:
        """Mode, then the setpoint of the mode's target (app: WriteBasicParams)."""
        if mode not in MANUAL_MODES | SCHEDULE_MODES:
            raise ValueError(f"mode {mode.name} has no setpoint")
        self._check_writable(mode)
        element = mode in ELEMENT_MODES
        await self._run_writes([_mode_write(mode), _temperature_write(celsius, element)])

    async def set_temperature(self, celsius: int, element: bool) -> None:
        """Setpoint of the active manual/timer target only (Q1).

        Not in schedule modes: the heater drops it within ~30 min (capture 017, variant A).
        """
        self._check_writable()
        active = ELEMENT_MODES if element else ROOM_MODES
        if self._mode not in active:
            kind = "Element" if element else "Room"
            raise HomeAssistantError(f"{kind} temperature can only be set in a {kind.lower()} mode")
        if self._mode in SCHEDULE_MODES:
            raise ServiceValidationError(
                "The temperature cannot be changed while the schedule is running; "
                "switch to a manual mode first"
            )
        await self._run_writes([_temperature_write(celsius, element)])

    async def start_timer(
        self, minutes: int, celsius: int, element: bool, *, turn_off: bool
    ) -> None:
        """Setpoint, timer mode 1-4, then minutes (app: SetTimer)."""
        self._check_writable()
        await self._run_writes(
            [
                _temperature_write(celsius, element),
                _mode_write(timer_mode(element, turn_off)),
                _timer_write(minutes),
            ]
        )

    async def write_schedule(self, days: tuple[tuple[Slot, ...], ...]) -> None:
        """Upload the week like the app (WriteSchedule), keep b7, read the week back and compare."""
        self._check_writable()
        early_start = self.schedule_early_start
        if self.schedule_payload is None or early_start is None:
            raise HomeAssistantError("Read the schedule from the heater before changing it")
        payload = encode_payload(days)
        frames = [
            encode_frame(n, payload[(n - 1) * SLOT_BYTES_PER_PACKET : n * SLOT_BYTES_PER_PACKET])
            for n in range(1, PACKET_COUNT + 1)
        ]

        async def operation(client: BleakClient) -> None:
            await self._upload_frames(client, frames)
            _LOGGER.debug("Write early start: %s ← %02x", CHAR_EARLY_START, early_start)
            await client.write_gatt_char(CHAR_EARLY_START, bytes([early_start]), response=True)
            if not await self._read_schedule(client):
                raise WriteNotConfirmedError(
                    "Heater did not confirm the schedule: read-back failed"
                )
            back = self.schedule_payload or b""
            if back[:SCHEDULE_SLOTS] != payload[:SCHEDULE_SLOTS]:
                raise WriteNotConfirmedError(
                    f"Heater did not confirm the schedule: wrote {payload.hex(' ')}, "
                    f"read {back.hex(' ')}"
                )

        try:
            await self._execute_with_connection(operation)
        except (*BLE_ERRORS, ScheduleError) as err:
            raise HomeAssistantError(f"Schedule upload failed: {err}") from err

    async def _upload_frames(self, client: BleakClient, frames: list[bytes]) -> None:
        """Send packet 1, then each packet the heater asks for, until it notifies `xx 00 00`."""
        notes: asyncio.Queue[bytes] = asyncio.Queue()
        await client.start_notify(
            CHAR_RECEIVE_DATA, lambda _char, data: notes.put_nowait(bytes(data))
        )
        requests: dict[int, int] = {}
        number = 1
        try:
            async with asyncio.timeout(SCHEDULE_UPLOAD_TIMEOUT):
                while True:
                    _LOGGER.debug(
                        "Write schedule packet %d: %s", number, frames[number - 1].hex(" ")
                    )
                    await client.write_gatt_char(CHAR_SEND_DATA, frames[number - 1], response=True)
                    note = await notes.get()
                    _LOGGER.debug("Schedule notification: %s", note.hex(" "))
                    if len(note) < 3:
                        raise ScheduleError(f"short notification {note.hex(' ')}")
                    if note[1] == 0 and note[2] == 0:
                        return
                    number = note[1]
                    if not 1 <= number <= PACKET_COUNT:
                        raise ScheduleError(f"heater asked for packet {number}")
                    requests[number] = requests.get(number, 0) + 1
                    if requests[number] > MAX_PACKET_REQUESTS:
                        raise ScheduleError(f"heater asked for packet {number} too often")
        except TimeoutError as err:
            raise ScheduleError(f"no answer within {SCHEDULE_UPLOAD_TIMEOUT:g} s") from err
        finally:
            with contextlib.suppress(*BLE_ERRORS):
                await client.stop_notify(CHAR_RECEIVE_DATA)

    async def reset_counter(self) -> None:
        """Zero the heating-time counter, bytes 0-3 of b4 (app: ResetPower)."""
        self._check_writable()
        await self._run_writes(
            [
                Write(
                    "heating counter reset",
                    CHAR_HEATING_COUNTER,
                    COUNTER_RESET,
                    lambda back: back[0:4] == COUNTER_RESET,
                )
            ]
        )

    async def _sync_clock(self, client: BleakClient, now: datetime) -> bool:
        """Write `now` to b5 when the heater clock is off by more than 1 min (app: syncDate).

        Called inside a poll connection after b5 was read; returns True when it wrote.
        """
        if self._clock is not None and clock_in_sync(self._clock, now):
            return False
        payload = encode_clock(now)
        _LOGGER.info(
            "Heater clock %s differs from %s, writing %s",
            self._clock,
            now.strftime("%a %H:%M"),
            payload.hex(" "),
        )
        back = await self._write_verified(
            client,
            [Write("clock", CHAR_CLOCK, payload, lambda b: self._clock_confirmed(b, now))],
        )
        self._clock = decode_clock(back[CHAR_CLOCK])
        return True

    @staticmethod
    def _clock_confirmed(back: bytes, now: datetime) -> bool:
        try:
            return clock_in_sync(decode_clock(back), now)
        except ValueError:
            return False
