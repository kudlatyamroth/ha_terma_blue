"""Climate platform for the Terma KTX 4 Blue: room and element thermostats (SPEC-007)."""

from __future__ import annotations

from typing import Any

import probatio
from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN, MAX_ELEMENT_TEMP, MAX_ROOM_TEMP, MIN_ELEMENT_TEMP, MIN_ROOM_TEMP
from .coordinator import TermaMoaBlueCoordinator
from .entity import TermaEntity
from .protocol import ELEMENT_MODES, ROOM_MODES, SCHEDULE_MODES, TIMER_MODES, KtxMode
from .status import status_text


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the room and element climate entities."""
    coordinator: TermaMoaBlueCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            TermaMoaBlueClimate(coordinator, use_room_temp=True),
            TermaMoaBlueClimate(coordinator, use_room_temp=False),
        ]
    )
    entity_platform.async_get_current_platform().async_register_entity_service(
        SERVICE_START_TIMER,
        {
            probatio.Optional("minutes"): probatio.All(
                probatio.Coerce(int), probatio.Range(min=1, max=240)
            ),
            probatio.Optional("temperature"): probatio.Coerce(float),
            probatio.Optional("at_end"): probatio.In(list(AT_END_TURN_OFF)),
        },
        "async_start_timer",
    )


ON_OFF = (
    ClimateEntityFeature.TURN_OFF | ClimateEntityFeature.TURN_ON | ClimateEntityFeature.PRESET_MODE
)
PRESET_MANUAL = "manual"
PRESET_SCHEDULE = "schedule"
PRESET_TIMER = "timer"  # starts a timer with the settings from the device page


def whole_degrees(temperature: float) -> int:
    """The heater takes whole degrees only (like the app)."""
    celsius = round(temperature)
    if abs(temperature - celsius) > 1e-6:
        raise ServiceValidationError(f"Use whole degrees, got {temperature} °C")
    return celsius


ATTR_LAST_SETPOINT = "last_setpoint"
ATTR_STATUS = "status"  # one-line state for the tile card (state_content), step 3b
SERVICE_START_TIMER = "start_timer"
AT_END_TURN_OFF = {"turn_off": True, "return_to_previous": False}  # value: timer mode 1/2 vs 3/4


class TermaMoaBlueClimate(TermaEntity, ClimateEntity, RestoreEntity):
    """Room or element thermostat. HEAT when the heater runs in a mode of this kind.

    Heat → manual mode of this kind with the last known setpoint; Off → off. The setpoint can only
    be changed while a mode of this kind runs (owner decision Q1); the other entity hides it.
    The last setpoint survives a restart (state attribute `last_setpoint`, restored on start).
    """

    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = ON_OFF
    _attr_target_temperature_step = 1

    def __init__(self, coordinator: TermaMoaBlueCoordinator, use_room_temp: bool) -> None:
        """Initialize the climate entity."""
        super().__init__(coordinator, "room_climate" if use_room_temp else "element_climate")
        self._use_room_temp = use_room_temp
        self._manual_mode = KtxMode.MANUAL_ROOM if use_room_temp else KtxMode.MANUAL_ELEMENT
        self._schedule_mode = KtxMode.SCHEDULE_ROOM if use_room_temp else KtxMode.SCHEDULE_ELEMENT
        self._attr_translation_key = "room_climate" if use_room_temp else "element_climate"
        self._own_modes = ROOM_MODES if use_room_temp else ELEMENT_MODES
        self._last_setpoint: int | None = None  # seen while a mode of this kind ran
        self._attr_hvac_modes = [HVACMode.OFF, HVACMode.HEAT]
        self._attr_preset_modes = [PRESET_MANUAL, PRESET_SCHEDULE, PRESET_TIMER]
        if use_room_temp:
            self._attr_name = "Room Temperature"
            self._attr_min_temp, self._attr_max_temp = MIN_ROOM_TEMP, MAX_ROOM_TEMP
        else:
            self._attr_name = "Element Temperature"
            self._attr_min_temp, self._attr_max_temp = MIN_ELEMENT_TEMP, MAX_ELEMENT_TEMP
        self._update_attrs()

    def _update_attrs(self) -> None:
        device = self.coordinator.device
        if self._use_room_temp:
            current, target, own_modes = (
                device.current_room_temp,
                device.room_setpoint,
                ROOM_MODES,
            )
        else:
            current, target, own_modes = (
                device.current_element_temp,
                device.element_setpoint,
                ELEMENT_MODES,
            )
        mode = device.mode
        self._attr_native_current_temperature = current
        self._attr_native_target_temperature = target
        active = mode in own_modes
        self._attr_hvac_mode = HVACMode.HEAT if active else HVACMode.OFF
        if mode is self._manual_mode:
            self._attr_preset_mode = PRESET_MANUAL
        elif mode is self._schedule_mode:
            self._attr_preset_mode = PRESET_SCHEDULE
        elif active and mode in TIMER_MODES:
            self._attr_preset_mode = PRESET_TIMER
        else:
            self._attr_preset_mode = None
        # No slider in schedule modes: the heater drops such a setpoint (capture 017).
        settable = active and mode not in SCHEDULE_MODES
        self._attr_supported_features = (
            ON_OFF | ClimateEntityFeature.TARGET_TEMPERATURE if settable else ON_OFF
        )
        if target is not None and self._attr_min_temp <= target <= self._attr_max_temp:
            self._last_setpoint = round(target)

        if self._attr_hvac_mode is HVACMode.OFF:
            self._attr_hvac_action = HVACAction.OFF
        elif current is not None and target is not None and current < target - 0.5:
            self._attr_hvac_action = HVACAction.HEATING
        else:
            self._attr_hvac_action = HVACAction.IDLE

        self._attr_extra_state_attributes = {
            "ktx_mode": mode.name.lower() if mode is not None else None,
            ATTR_LAST_SETPOINT: self._last_setpoint,
            ATTR_STATUS: status_text(
                mode,
                device.element_setpoint if mode in ELEMENT_MODES else device.room_setpoint,
                self.coordinator.timer_end,
                device.schedule,
                dt_util.now(),
                self.hass.config.language if self.hass is not None else "en",
            ),
        }

    async def async_added_to_hass(self) -> None:
        """Restore the last setpoint of this kind from the previous run."""
        await super().async_added_to_hass()
        await self._async_restore_setpoint()

    async def _async_restore_setpoint(self) -> None:
        if self._last_setpoint is not None or (state := await self.async_get_last_state()) is None:
            return
        value = state.attributes.get(ATTR_LAST_SETPOINT)
        if isinstance(value, int | float) and self._attr_min_temp <= value <= self._attr_max_temp:
            self._last_setpoint = round(value)
            self._update_attrs()

    def _turn_on_setpoint(self) -> int:
        """Setpoint for Heat: last one seen in a mode of this kind, else the raw target, else min.

        b1 keeps the last room target while off (capture 004), so it is a good guess after a
        restart; a mirrored target out of this kind's range falls back to the minimum.
        """
        if self._last_setpoint is not None:
            return self._last_setpoint
        device = self.coordinator.device
        raw = device.target_room_temp if self._use_room_temp else device.target_element_temp
        if raw is not None and self._attr_min_temp <= raw <= self._attr_max_temp:
            return round(raw)
        return int(self._attr_min_temp)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Write the setpoint; only while a mode of this kind runs (not in schedule modes yet)."""
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is None:
            return
        await self.coordinator.async_write(
            self.coordinator.device.set_temperature,
            whole_degrees(temperature),
            element=not self._use_room_temp,
        )

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Manual → mode + setpoint like Heat; schedule → mode only; the running preset: nothing."""
        if preset_mode == self._attr_preset_mode:
            return
        device = self.coordinator.device
        if preset_mode == PRESET_MANUAL:
            await self.coordinator.async_write(
                device.set_mode_with_temperature, self._manual_mode, self._turn_on_setpoint()
            )
        elif preset_mode == PRESET_SCHEDULE:
            await self.coordinator.async_write(device.set_mode, self._schedule_mode)
        elif preset_mode == PRESET_TIMER:
            await self.async_start_timer()
        else:
            raise ServiceValidationError(f"Unknown preset {preset_mode}")

    async def async_start_timer(
        self,
        minutes: int | None = None,
        temperature: float | None = None,
        at_end: str | None = None,
    ) -> None:
        """Timer of this kind (room / element); missing values come from the timer settings."""
        coordinator = self.coordinator
        if minutes is None:
            minutes = coordinator.timer_minutes
        if temperature is None:
            temperature = (
                coordinator.timer_room_temp
                if self._use_room_temp
                else coordinator.timer_element_temp
            )
        turn_off = coordinator.timer_turn_off if at_end is None else AT_END_TURN_OFF[at_end]
        celsius = whole_degrees(temperature)
        if not self._attr_min_temp <= celsius <= self._attr_max_temp:
            raise ServiceValidationError(
                f"Temperature must be {self._attr_min_temp:g}–{self._attr_max_temp:g} °C"
            )
        await coordinator.async_start_timer(
            minutes, celsius, not self._use_room_temp, turn_off=turn_off
        )

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Heat → manual mode of this kind with a setpoint; Off → off (only if this kind runs)."""
        device = self.coordinator.device
        if hvac_mode == HVACMode.OFF:
            if device.mode in self._own_modes:
                await self.coordinator.async_write(device.set_mode, KtxMode.OFF)
            return
        if device.mode in self._own_modes:
            return  # already heating in a mode of this kind
        await self.coordinator.async_write(
            device.set_mode_with_temperature, self._manual_mode, self._turn_on_setpoint()
        )
