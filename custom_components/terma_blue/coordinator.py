"""Data update coordinator for the Terma KTX 4 Blue: 5-min polls plus a rare schedule read."""

from __future__ import annotations

import logging
import random
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from bleak.backends.device import BLEDevice
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import TermaBlueDevice
from .const import (
    DEFAULT_TIMER_ELEMENT_TEMP,
    DEFAULT_TIMER_MINUTES,
    DEFAULT_TIMER_ROOM_TEMP,
    DOMAIN,
    SCHEDULE_RETRY_DELAY,
    UPDATE_INTERVAL,
)
from .errors import translated
from .protocol import ELEMENT_MODES, MANUAL_MODES, SETTABLE_MODES, TIMER_MODES, KtxMode, Support
from .schedule import Slot
from .status import next_refresh

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1

# Mode (and manual setpoint) to restore with Stop Timer (SPEC-007 Q2).
type TimerPrevious = tuple[KtxMode, int | None]


def schedule_due(
    now: datetime,
    *,
    has_cache: bool,
    last_read: datetime | None,
    interval: timedelta | None,
    retry_at: datetime | None,
    forced: bool,
) -> bool:
    """Whether the next poll should also read the schedule (SPEC-005, phase A).

    `interval` None = manual only (button), except one read while there is no cache.
    """
    if forced:
        return True
    if retry_at is not None and now < retry_at:
        return False
    if not has_cache or last_read is None:
        return True
    return interval is not None and now - last_read >= interval


class TermaBlueCoordinator(DataUpdateCoordinator[None]):
    """Polls the heater; reads the weekly schedule when it is due and keeps it in a Store."""

    def __init__(
        self,
        hass: HomeAssistant,
        ble_device: BLEDevice,
        *,
        entry_id: str = "",
        schedule_interval_hours: int = 0,
    ) -> None:
        """Initialize the coordinator."""
        # Add 0-60s random jitter to interval to prevent update cycles from synchronizing
        jitter = random.randint(0, 60)
        interval_with_jitter = UPDATE_INTERVAL + jitter

        _LOGGER.debug(
            "Initializing coordinator for %s with interval %ds (base %ds + jitter %ds)",
            ble_device.address,
            interval_with_jitter,
            UPDATE_INTERVAL,
            jitter,
        )

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=interval_with_jitter),
        )
        self.device = TermaBlueDevice(ble_device)
        self._entry_id = entry_id
        self._support: Support | None = None  # last state shown as a Repairs issue
        self.schedule_interval: timedelta | None = None
        self.set_schedule_interval(schedule_interval_hours)
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.schedule.{entry_id}"
        )
        self._schedule_forced = False
        self._schedule_retry_at: datetime | None = None
        self._timer_store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.timer.{entry_id}"
        )
        self.timer_previous: TimerPrevious | None = None
        self.timer_end: datetime | None = None  # estimated from b6 minutes (±1 min)
        self._unsub_wakeup: CALLBACK_TYPE | None = None
        # Timer settings (number / select entities restore them on start)
        self.timer_minutes = DEFAULT_TIMER_MINUTES
        self.timer_room_temp = DEFAULT_TIMER_ROOM_TEMP
        self.timer_element_temp = DEFAULT_TIMER_ELEMENT_TEMP
        self.timer_turn_off = False

    def set_schedule_interval(self, hours: int) -> None:
        """Hours between schedule reads; 0 = only with the button (checked at the next poll)."""
        self.schedule_interval = timedelta(hours=hours) if hours > 0 else None

    async def async_load_schedule(self) -> None:
        """Load the cached schedule, so entities have it before the next read."""
        data = await self._store.async_load()
        if not data:
            return
        try:
            payload = bytes.fromhex(data["payload"])
            early_start = int(data["early_start"])
            last_read = dt_util.parse_datetime(data["last_read"])
        except (KeyError, TypeError, ValueError) as err:
            _LOGGER.warning("Cached schedule ignored: %s", err)
            return
        self.device.set_schedule(payload, early_start)
        self.device.schedule_last_read = last_read

    async def _async_save_schedule(self) -> None:
        device = self.device
        if device.schedule_payload is None or device.schedule_last_read is None:
            return
        await self._store.async_save(
            {
                "payload": device.schedule_payload.hex(),
                "early_start": device.schedule_early_start,
                "last_read": device.schedule_last_read.isoformat(),
            }
        )

    async def async_refresh_schedule(self) -> None:
        """Read the schedule at the next refresh (button); a success restarts the interval."""
        self._schedule_forced = True
        self._schedule_retry_at = None
        await self.async_request_refresh()

    async def async_write[**P](
        self, write: Callable[P, Awaitable[None]], *args: P.args, **kwargs: P.kwargs
    ) -> None:
        """Run one device write (SPEC-007) and show the result.

        A confirmed write already refreshed the state from its read-back; a failed or
        unconfirmed one triggers a poll so the UI shows the real state, then re-raises.
        """
        if self.device.support is Support.READ_ONLY:
            raise translated(ServiceValidationError, "read_only_heater")
        try:
            await write(*args, **kwargs)
        except HomeAssistantError:
            await self.async_request_refresh()
            raise
        self._track_timer_and_schedule()
        self.async_update_listeners()

    def _track_timer_and_schedule(self) -> None:
        """Update the timer end and plan a read right after the timer end / schedule change."""
        now = dt_util.now()
        remaining = self.device.timer_remaining
        if remaining is None:
            self.timer_end = None
        else:
            estimate = now + timedelta(minutes=remaining)
            # b6 counts whole minutes: keep the earlier estimate while it still fits
            old = self.timer_end
            if old is None or old <= now or abs(estimate - old) > timedelta(minutes=1):
                self.timer_end = estimate
        if self._unsub_wakeup is not None:
            self._unsub_wakeup()
            self._unsub_wakeup = None
        wake = next_refresh(self.device.mode, self.timer_end, self.device.schedule, now)
        if wake is not None:
            self._unsub_wakeup = async_track_point_in_time(self.hass, self._async_wakeup, wake)

    async def _async_wakeup(self, _now: datetime) -> None:
        self._unsub_wakeup = None
        await self.async_request_refresh()

    async def async_load_timer(self) -> None:
        """Load the mode stored before a timer started from HA."""
        data = await self._timer_store.async_load()
        if not data:
            return
        try:
            self.timer_previous = (KtxMode(data["mode"]), data.get("setpoint"))
        except (KeyError, TypeError, ValueError) as err:
            _LOGGER.warning("Stored mode before the timer ignored: %s", err)

    async def _async_save_timer(self, previous: TimerPrevious | None) -> None:
        self.timer_previous = previous
        if previous is None:
            await self._timer_store.async_remove()
        else:
            await self._timer_store.async_save({"mode": int(previous[0]), "setpoint": previous[1]})

    async def async_start_timer(
        self, minutes: int, celsius: int, element: bool, *, turn_off: bool
    ) -> None:
        """Start a timer; remember the mode before it for Stop Timer (Q2)."""
        device = self.device
        mode = device.mode
        previous: TimerPrevious | None = None
        if mode in TIMER_MODES:
            previous = self.timer_previous  # a new timer keeps the mode from before the first one
        elif mode in SETTABLE_MODES:
            setpoint = device.element_setpoint if mode in ELEMENT_MODES else device.room_setpoint
            manual = mode in MANUAL_MODES and setpoint is not None
            previous = (mode, round(setpoint) if manual and setpoint is not None else None)
        await self.async_write(device.start_timer, minutes, celsius, element, turn_off=turn_off)
        await self._async_save_timer(previous)

    async def async_stop_timer(self) -> None:
        """Return to the mode stored before the timer; off if none is stored."""
        device = self.device
        if device.mode not in TIMER_MODES:
            raise translated(ServiceValidationError, "no_timer_running")
        previous = self.timer_previous
        if previous is None:
            _LOGGER.info("Stop Timer: no mode stored from before the timer, turning off")
            await self.async_write(device.set_mode, KtxMode.OFF)
        elif previous[1] is not None:
            await self.async_write(device.set_mode_with_temperature, previous[0], previous[1])
        else:
            await self.async_write(device.set_mode, previous[0])
        await self._async_save_timer(None)

    async def async_write_schedule(self, days: tuple[tuple[Slot, ...], ...]) -> None:
        """Upload the week; on success it is the cached schedule, on failure re-read it."""
        try:
            await self.async_write(self.device.write_schedule, days)
        except HomeAssistantError:
            self._schedule_forced = True  # the heater may hold half an upload: read it soon
            raise
        self.device.schedule_last_read = dt_util.utcnow()
        await self._async_save_schedule()
        self.async_update_listeners()

    async def _async_update_data(self) -> None:
        """Fetch data from the device."""
        now = dt_util.utcnow()
        read_schedule = schedule_due(
            now,
            has_cache=self.device.schedule_payload is not None,
            last_read=self.device.schedule_last_read,
            interval=self.schedule_interval,
            retry_at=self._schedule_retry_at,
            forced=self._schedule_forced,
        )
        try:
            schedule_ok = await self.device.update(read_schedule=read_schedule)
        except Exception as err:
            raise translated(UpdateFailed, "communication_error", error=err) from err
        mode = self.device.mode
        if self.timer_previous is not None and mode is not None and mode not in TIMER_MODES:
            await self._async_save_timer(None)  # the timer ended (or was stopped elsewhere)
        self._track_timer_and_schedule()
        self._update_support_issue()

        if not read_schedule:
            return
        self._schedule_forced = False
        if schedule_ok:
            self._schedule_retry_at = None
            self.device.schedule_last_read = now
            await self._async_save_schedule()
        else:
            self._schedule_retry_at = now + timedelta(seconds=SCHEDULE_RETRY_DELAY)

    def _update_support_issue(self) -> None:
        """One Repairs issue per entry while the heater is not the tested kind."""
        support = self.device.support
        if support is self._support:
            return
        self._support = support
        issue_id = f"support_{self._entry_id}"
        if support is Support.TESTED:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=f"support_{support}",
            translation_placeholders={"name": self.device.name},
        )

    async def async_shutdown(self) -> None:
        """Shutdown the coordinator."""
        # No persistent connection to close
        if self._unsub_wakeup is not None:
            self._unsub_wakeup()
            self._unsub_wakeup = None


type TermaBlueConfigEntry = ConfigEntry[TermaBlueCoordinator]
