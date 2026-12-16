"""Terma Blue integration for Home Assistant."""

from __future__ import annotations

import logging

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.storage import Store

from .const import (
    CONF_RATED_POWER,
    CONF_SCHEDULE_INTERVAL,
    DEFAULT_RATED_POWER,
    DEFAULT_SCHEDULE_INTERVAL,
    DOMAIN,
    MANUFACTURER,
)
from .coordinator import STORAGE_VERSION, TermaBlueCoordinator
from .errors import translated
from .protocol import model_name

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.BUTTON,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.TEXT,
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Terma Blue from a config entry."""
    address = entry.data["address"]

    ble_device = bluetooth.async_ble_device_from_address(hass, address.upper(), connectable=True)
    if not ble_device:
        raise translated(ConfigEntryNotReady, "device_not_found", address=address)

    # Options changes reload the entry (OptionsFlowWithReload), so reading them once here is enough.
    coordinator = TermaBlueCoordinator(
        hass,
        ble_device,
        entry_id=entry.entry_id,
        schedule_interval_hours=entry.options.get(
            CONF_SCHEDULE_INTERVAL, DEFAULT_SCHEDULE_INTERVAL
        ),
    )
    await coordinator.async_load_schedule()
    await coordinator.async_load_timer()
    coordinator.device.rated_power_w = entry.options.get(CONF_RATED_POWER, DEFAULT_RATED_POWER)

    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception as err:
        raise translated(ConfigEntryNotReady, "unable_to_connect", error=err) from err

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator

    # Register device with manufacturer info
    device_registry = dr.async_get(hass)
    device_registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, address)},
        name=entry.title,
        manufacturer=MANUFACTURER,
        model=model_name(coordinator.device.name),
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        coordinator: TermaBlueCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.async_shutdown()

    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete the cached schedule and the stored mode before a timer."""
    for name in ("schedule", "timer"):
        await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{name}.{entry.entry_id}").async_remove()
