"""Sensor platform for the Terma KTX 4 Blue: temperatures, mode and raw diagnostics."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .api import (
    RAW_CLOCK,
    RAW_COUNTER,
    RAW_DIAGNOSTIC,
    RAW_ELEMENT,
    RAW_MODE,
    RAW_ROOM,
    RAW_TIMER,
    TermaBlueDevice,
)
from .const import DOMAIN
from .coordinator import TermaBlueCoordinator
from .entity import TermaEntity
from .protocol import MODE_MASK, KtxDeviceClass, KtxMode
from .schedule import next_change, slot_at, slot_label

WEEKDAYS = {
    "en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    "pl": ("pn", "wt", "śr", "cz", "pt", "sb", "nd"),
}


@dataclass(frozen=True, kw_only=True)
class TermaSensorDescription(SensorEntityDescription):
    """Sensor description with a value getter on the device."""

    value_fn: Callable[[TermaBlueDevice], float | int | str | datetime | None] = lambda _: None
    # Texts in the HA language (clock, schedule target); used instead of value_fn when set.
    text_fn: Callable[[TermaBlueDevice, str], str | None] | None = None


def _mode_value(device: TermaBlueDevice) -> str | None:
    if device.mode is not None:
        return device.mode.name.lower()
    raw = device.raw.get(RAW_MODE)
    return f"unknown_{raw[0] & MODE_MASK}" if raw else None


def _clock_value(device: TermaBlueDevice, language: str) -> str | None:
    clock = device.clock
    if clock is None:
        return None
    days = WEEKDAYS["pl" if language.startswith("pl") else "en"]
    return f"{days[clock.weekday - 1]} {clock.hour:02d}:{clock.minute:02d}"


def _schedule_target_now(device: TermaBlueDevice, language: str) -> str | None:
    week = device.schedule
    return None if week is None else slot_label(slot_at(week, dt_util.now()), language)


def _schedule_next_change(device: TermaBlueDevice) -> datetime | None:
    week = device.schedule
    return None if week is None else next_change(week, dt_util.now())


def _mode_flag_value(device: TermaBlueDevice) -> int | None:
    return None if device.mode_flag is None else int(device.mode_flag)


def _b8(
    key: str,
    icon: str,
    enabled: bool = True,
    state_class: SensorStateClass = SensorStateClass.MEASUREMENT,
) -> TermaSensorDescription:
    def get(device: TermaBlueDevice) -> int | None:
        return None if device.diagnostics is None else getattr(device.diagnostics, key)

    return TermaSensorDescription(
        key=key,
        icon=icon,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=enabled,
        state_class=state_class,
        value_fn=get,
    )


def _diagnostic(key: str, icon: str, fn: Callable[[TermaBlueDevice], str | int | None]):
    return TermaSensorDescription(
        key=key, icon=icon, entity_category=EntityCategory.DIAGNOSTIC, value_fn=fn
    )


def _raw_value(key: str) -> Callable[[TermaBlueDevice], str | None]:
    def get(device: TermaBlueDevice) -> str | None:
        raw = device.raw.get(key)
        return raw.hex(" ") if raw is not None else None

    return get


def _temperature(key: str, fn: Callable[[TermaBlueDevice], float | None]):
    return TermaSensorDescription(
        key=key,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=fn,
    )


SENSORS: tuple[TermaSensorDescription, ...] = (
    _temperature("current_room_temperature", lambda d: d.current_room_temp),
    _temperature("target_room_temperature", lambda d: d.room_setpoint),
    _temperature(
        "current_element_temperature",
        lambda d: d.current_element_temp,
    ),
    _temperature("target_element_temperature", lambda d: d.element_setpoint),
    TermaSensorDescription(
        key="operating_mode",
        icon="mdi:cog",
        device_class=SensorDeviceClass.ENUM,
        options=[mode.name.lower() for mode in KtxMode],
        value_fn=_mode_value,
    ),
    TermaSensorDescription(
        key="timer_remaining",
        icon="mdi:timer-outline",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda d: d.timer_remaining,
    ),
    # Counter of the device since its last reset; TOTAL_INCREASING handles a reset to 0.
    TermaSensorDescription(
        key="heating_time",
        icon="mdi:timer-sand",
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfTime.HOURS,
        suggested_display_precision=2,
        value_fn=lambda d: (
            None if d.heating_seconds is None else round(d.heating_seconds / 3600, 4)
        ),
    ),
    TermaSensorDescription(
        key="heating_energy",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda d: d.heating_energy_kwh,
    ),
    TermaSensorDescription(
        key="schedule_target_now",
        icon="mdi:calendar-today",
        text_fn=_schedule_target_now,
    ),
    TermaSensorDescription(
        key="schedule_next_change",
        icon="mdi:calendar-arrow-right",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_schedule_next_change,
    ),
    TermaSensorDescription(
        key="schedule_early_start",
        icon="mdi:clock-start",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda d: d.schedule_early_start,
    ),
    TermaSensorDescription(
        key="schedule_last_read",
        icon="mdi:calendar-sync",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d: d.schedule_last_read,
    ),
    TermaSensorDescription(
        key="device_clock",
        icon="mdi:clock-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        text_fn=_clock_value,
    ),
    TermaSensorDescription(
        key="device_class",
        icon="mdi:information-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.ENUM,
        options=[device_class.value for device_class in KtxDeviceClass],
        value_fn=lambda d: d.device_class,
    ),
    _diagnostic("mode_flag", "mdi:flag-outline", _mode_flag_value),
    # b8 fields (SPEC-008, capture 021); power has no unit, the app does not state one.
    _b8("regulator_fill", "mdi:pulse"),
    _b8("calculated_power", "mdi:flash"),
    _b8("pid_value", "mdi:tune-variant", enabled=False),
    _b8(
        "watchdog_resets",
        "mdi:restart-alert",
        enabled=False,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    # Raw payloads for captures (docs/protocol/captures/), hex with spaces.
    _diagnostic("raw_room", "mdi:hexadecimal", _raw_value(RAW_ROOM)),
    _diagnostic("raw_element", "mdi:hexadecimal", _raw_value(RAW_ELEMENT)),
    _diagnostic("raw_mode", "mdi:hexadecimal", _raw_value(RAW_MODE)),
    _diagnostic("raw_counter", "mdi:hexadecimal", _raw_value(RAW_COUNTER)),
    _diagnostic("raw_clock", "mdi:hexadecimal", _raw_value(RAW_CLOCK)),
    _diagnostic("raw_timer", "mdi:hexadecimal", _raw_value(RAW_TIMER)),
    _diagnostic("raw_diagnostic", "mdi:hexadecimal", _raw_value(RAW_DIAGNOSTIC)),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensor entities."""
    coordinator: TermaBlueCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(TermaBlueSensor(coordinator, description) for description in SENSORS)


class TermaBlueSensor(TermaEntity, SensorEntity):
    """Sensor reading one value from the device."""

    def __init__(
        self, coordinator: TermaBlueCoordinator, description: TermaSensorDescription
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._value_fn = description.value_fn
        self._text_fn = description.text_fn
        self._update_attrs()

    def _update_attrs(self) -> None:
        device = self.coordinator.device
        if self._text_fn is not None:
            value = self._text_fn(device, self._language())
        else:
            value = self._value_fn(device)
        options = self.entity_description.options
        if options is not None and value is not None and value not in options:
            # An unknown mode byte (`unknown_<n>`) stays visible for captures.
            self._attr_options = [*options, str(value)]
        self._attr_native_value = value
