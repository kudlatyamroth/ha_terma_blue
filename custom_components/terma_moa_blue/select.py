"""Select platform for the Terma KTX 4 Blue: operating mode (SPEC-007)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .coordinator import TermaMoaBlueCoordinator
from .entity import TermaEntity
from .protocol import KtxMode

# Modes the select can write ("mode only": the heater keeps its stored setpoint).
SELECTABLE = {
    "off": KtxMode.OFF,
    "manual_room": KtxMode.MANUAL_ROOM,
    "manual_heater": KtxMode.MANUAL_ELEMENT,
    "schedule_room": KtxMode.SCHEDULE_ROOM,
    "schedule_heater": KtxMode.SCHEDULE_ELEMENT,
}


def mode_option(mode: KtxMode) -> str:
    """Option text for a mode: `manual_heater`, `timer_return_room`, `error_overheat`, …"""
    return mode.name.lower().replace("element", "heater")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the mode select."""
    coordinator: TermaMoaBlueCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([TermaModeSelect(coordinator), TermaAfterTimerSelect(coordinator)])


class TermaModeSelect(TermaEntity, SelectEntity):
    """Operating mode. Timer, antifreeze and error modes appear only while active (read-only)."""

    _attr_name = "Mode"
    _attr_icon = "mdi:radiator"

    def __init__(self, coordinator: TermaMoaBlueCoordinator) -> None:
        """Initialize the select."""
        super().__init__(coordinator, "mode")
        self._update_attrs()

    def _update_attrs(self) -> None:
        mode = self.coordinator.device.mode
        current = mode_option(mode) if mode is not None else None
        options = list(SELECTABLE)
        if current is not None and current not in SELECTABLE:
            options.append(current)
        self._attr_options = options
        self._attr_current_option = current

    async def async_select_option(self, option: str) -> None:
        """Write the mode only; timer / antifreeze / error modes cannot be selected."""
        mode = SELECTABLE.get(option)
        if mode is None:
            raise ServiceValidationError(f"Mode {option} cannot be selected")
        if mode is self.coordinator.device.mode:
            return
        await self.coordinator.async_write(self.coordinator.device.set_mode, mode)


AFTER_TIMER_OFF = "turn_off"
AFTER_TIMER_RETURN = "return_to_previous"


class TermaAfterTimerSelect(TermaEntity, SelectEntity, RestoreEntity):
    """What a timer from the Timer preset does at its end; survives a restart."""

    _attr_name = "After Timer"
    _attr_icon = "mdi:timer-check-outline"
    _attr_translation_key = "after_timer"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: TermaMoaBlueCoordinator) -> None:
        """Initialize the select."""
        super().__init__(coordinator, "after_timer")
        self._attr_options = [AFTER_TIMER_RETURN, AFTER_TIMER_OFF]
        self._update_attrs()

    def _update_attrs(self) -> None:
        turn_off = self.coordinator.timer_turn_off
        self._attr_current_option = AFTER_TIMER_OFF if turn_off else AFTER_TIMER_RETURN

    async def async_added_to_hass(self) -> None:
        """Restore the last choice into the coordinator."""
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) is not None and state.state in self.options:
            self.coordinator.timer_turn_off = state.state == AFTER_TIMER_OFF
            self._update_attrs()

    async def async_select_option(self, option: str) -> None:
        """Keep the choice."""
        self.coordinator.timer_turn_off = option == AFTER_TIMER_OFF
        self._update_attrs()
        self.async_write_ha_state()
