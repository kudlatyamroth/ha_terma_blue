"""Number platform for the Terma KTX 4 Blue: options as config entities on the device page."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
    RestoreNumber,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfPower, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_RATED_POWER,
    CONF_SCHEDULE_INTERVAL,
    DEFAULT_RATED_POWER,
    DEFAULT_SCHEDULE_INTERVAL,
    DOMAIN,
    MAX_ELEMENT_TEMP,
    MAX_RATED_POWER,
    MAX_ROOM_TEMP,
    MAX_SCHEDULE_INTERVAL,
    MAX_TIMER_MINUTES,
    MIN_ELEMENT_TEMP,
    MIN_RATED_POWER,
    MIN_ROOM_TEMP,
    MIN_SCHEDULE_INTERVAL,
)
from .coordinator import TermaMoaBlueCoordinator
from .entity import TermaEntity


@dataclass(frozen=True, kw_only=True)
class TermaOptionDescription(NumberEntityDescription):
    """A config entry option shown as a number; `apply` updates the running coordinator."""

    default: int
    apply: Callable[[TermaMoaBlueCoordinator, int], None]


def _apply_rated_power(coordinator: TermaMoaBlueCoordinator, value: int) -> None:
    coordinator.device.rated_power_w = value


def _apply_schedule_interval(coordinator: TermaMoaBlueCoordinator, value: int) -> None:
    coordinator.set_schedule_interval(value)


OPTIONS: tuple[TermaOptionDescription, ...] = (
    TermaOptionDescription(
        key=CONF_RATED_POWER,
        name="Rated Power",
        icon="mdi:flash",
        native_min_value=MIN_RATED_POWER,
        native_max_value=MAX_RATED_POWER,
        native_step=1,
        native_unit_of_measurement=UnitOfPower.WATT,
        default=DEFAULT_RATED_POWER,
        apply=_apply_rated_power,
    ),
    TermaOptionDescription(
        key=CONF_SCHEDULE_INTERVAL,
        name="Schedule Refresh Interval",
        icon="mdi:calendar-refresh",
        native_min_value=MIN_SCHEDULE_INTERVAL,
        native_max_value=MAX_SCHEDULE_INTERVAL,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.HOURS,
        default=DEFAULT_SCHEDULE_INTERVAL,
        apply=_apply_schedule_interval,
    ),
)


# Timer settings: kept by the entity itself (restore state); key = coordinator attribute.
TIMER_SETTINGS: tuple[NumberEntityDescription, ...] = (
    NumberEntityDescription(
        key="timer_minutes",
        name="Timer Duration",
        icon="mdi:timer-cog-outline",
        native_min_value=1,
        native_max_value=MAX_TIMER_MINUTES,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.MINUTES,
    ),
    NumberEntityDescription(
        key="timer_room_temp",
        name="Timer Room Temperature",
        icon="mdi:home-thermometer-outline",
        native_min_value=MIN_ROOM_TEMP,
        native_max_value=MAX_ROOM_TEMP,
        native_step=1,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
    NumberEntityDescription(
        key="timer_element_temp",
        name="Timer Heater Temperature",
        icon="mdi:radiator",
        native_min_value=MIN_ELEMENT_TEMP,
        native_max_value=MAX_ELEMENT_TEMP,
        native_step=1,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the option numbers."""
    coordinator: TermaMoaBlueCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            *(TermaOptionNumber(coordinator, entry, d) for d in OPTIONS),
            *(TermaTimerNumber(coordinator, d) for d in TIMER_SETTINGS),
        ]
    )


class TermaOptionNumber(TermaEntity, NumberEntity):
    """Edits one option of the config entry; the options form shows the same value."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(
        self,
        coordinator: TermaMoaBlueCoordinator,
        entry: ConfigEntry,
        description: TermaOptionDescription,
    ) -> None:
        """Initialize the number."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._entry = entry
        self._option = description
        self._update_attrs()

    def _update_attrs(self) -> None:
        self._attr_native_value = self._entry.options.get(self._option.key, self._option.default)

    async def async_set_native_value(self, value: float) -> None:
        """Store the option and apply it at once (no reload)."""
        number = int(value)
        self.hass.config_entries.async_update_entry(
            self._entry, options={**self._entry.options, self._option.key: number}
        )
        self._option.apply(self.coordinator, number)
        self.coordinator.async_update_listeners()


class TermaTimerNumber(TermaEntity, RestoreNumber):
    """Timer setting for the Timer preset and start_timer defaults; survives a restart."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX

    def __init__(
        self, coordinator: TermaMoaBlueCoordinator, description: NumberEntityDescription
    ) -> None:
        """Initialize the number."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._key = description.key
        self._update_attrs()

    def _update_attrs(self) -> None:
        self._attr_native_value = getattr(self.coordinator, self._key)

    async def async_added_to_hass(self) -> None:
        """Restore the last value into the coordinator."""
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if last is not None and last.native_value is not None:
            self._store(last.native_value)

    def _store(self, value: float) -> None:
        if self.min_value <= value <= self.max_value:
            setattr(self.coordinator, self._key, int(value))
            self._update_attrs()

    async def async_set_native_value(self, value: float) -> None:
        """Keep the new value."""
        self._store(value)
        self.async_write_ha_state()
