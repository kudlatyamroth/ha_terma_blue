"""Data update coordinator for the Terma KTX 4 Blue: 5-min polls plus a rare schedule read."""

from __future__ import annotations

import logging
import random
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from typing import Any

from bleak.backends.device import BLEDevice
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import TermaMoaBlueDevice
from .const import DOMAIN, SCHEDULE_RETRY_DELAY, UPDATE_INTERVAL

_LOGGER = logging.getLogger(__name__)

STORAGE_VERSION = 1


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


class TermaMoaBlueCoordinator(DataUpdateCoordinator[None]):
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
        self.device = TermaMoaBlueDevice(ble_device)
        self.schedule_interval: timedelta | None = None
        self.set_schedule_interval(schedule_interval_hours)
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.schedule.{entry_id}"
        )
        self._schedule_forced = False
        self._schedule_retry_at: datetime | None = None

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
        try:
            await write(*args, **kwargs)
        except HomeAssistantError:
            await self.async_request_refresh()
            raise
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
            raise UpdateFailed(f"Error communicating with device: {err}") from err

        if not read_schedule:
            return
        self._schedule_forced = False
        if schedule_ok:
            self._schedule_retry_at = None
            self.device.schedule_last_read = now
            await self._async_save_schedule()
        else:
            self._schedule_retry_at = now + timedelta(seconds=SCHEDULE_RETRY_DELAY)

    async def async_shutdown(self) -> None:
        """Shutdown the coordinator."""
        # No persistent connection to close
