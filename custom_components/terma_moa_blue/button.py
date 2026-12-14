"""Button platform for the Terma KTX 4 Blue: refresh the schedule."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import TermaMoaBlueCoordinator
from .entity import TermaEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the button."""
    coordinator: TermaMoaBlueCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            TermaRefreshScheduleButton(coordinator),
            TermaStopTimerButton(coordinator),
            TermaResetCounterButton(coordinator),
        ]
    )


class TermaRefreshScheduleButton(TermaEntity, ButtonEntity):
    """Read the schedule from the heater now; restarts the refresh interval."""

    _attr_name = "Refresh Schedule"
    _attr_icon = "mdi:calendar-refresh"

    def __init__(self, coordinator: TermaMoaBlueCoordinator) -> None:
        """Initialize the button."""
        super().__init__(coordinator, "refresh_schedule")

    def _update_attrs(self) -> None:
        """Nothing to copy: the button has no state."""

    async def async_press(self) -> None:
        """Request a schedule read with the next poll."""
        await self.coordinator.async_refresh_schedule()


class TermaStopTimerButton(TermaEntity, ButtonEntity):
    """End a running timer: back to the mode before it (stored by start_timer), else off."""

    _attr_name = "Stop Timer"
    _attr_icon = "mdi:timer-off-outline"

    def __init__(self, coordinator: TermaMoaBlueCoordinator) -> None:
        """Initialize the button."""
        super().__init__(coordinator, "stop_timer")

    def _update_attrs(self) -> None:
        """Nothing to copy: the button has no state."""

    async def async_press(self) -> None:
        """Restore the previous mode."""
        await self.coordinator.async_stop_timer()


class TermaResetCounterButton(TermaEntity, ButtonEntity):
    """Zero the heater's heating-time counter (b4); the energy sensor sees a meter reset."""

    _attr_name = "Reset Heating Counter"
    _attr_icon = "mdi:counter"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: TermaMoaBlueCoordinator) -> None:
        """Initialize the button."""
        super().__init__(coordinator, "reset_heating_counter")

    def _update_attrs(self) -> None:
        """Nothing to copy: the button has no state."""

    async def async_press(self) -> None:
        """Write zeros to the counter and read it back."""
        await self.coordinator.async_write(self.coordinator.device.reset_counter)
