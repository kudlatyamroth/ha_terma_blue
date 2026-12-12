"""Button platform for the Terma KTX 4 Blue: refresh the schedule, W3b test hook (SPEC-007)."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import TermaMoaBlueCoordinator
from .entity import TermaEntity
from .protocol import ELEMENT_MODES, SCHEDULE_MODES


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the button."""
    coordinator: TermaMoaBlueCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [TermaRefreshScheduleButton(coordinator), TermaScheduleSetpointTestButton(coordinator)]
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


class TermaScheduleSetpointTestButton(TermaEntity, ButtonEntity):
    """Owner check W3b only: setpoint +1 °C in a schedule mode without changing the mode.

    Temporary (SPEC-007 step 2); replaced by variant B or C in step 2b.
    """

    _attr_name = "Test W3b Schedule Setpoint +1"
    _attr_icon = "mdi:test-tube"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: TermaMoaBlueCoordinator) -> None:
        """Initialize the button."""
        super().__init__(coordinator, "test_w3b_schedule_setpoint")

    def _update_attrs(self) -> None:
        """Nothing to copy: the button has no state."""

    async def async_press(self) -> None:
        """Write the active schedule target + 1 °C, keep the schedule mode."""
        device = self.coordinator.device
        if device.mode not in SCHEDULE_MODES:
            raise HomeAssistantError("W3b test only works in a schedule mode")
        element = device.mode in ELEMENT_MODES
        target = device.element_setpoint if element else device.room_setpoint
        if not target:
            raise HomeAssistantError("W3b test needs a running schedule block (target is 0)")
        await self.coordinator.async_write(
            device.set_temperature, round(target) + 1, element=element, allow_schedule=True
        )
