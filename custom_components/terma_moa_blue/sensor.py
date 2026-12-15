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
    TermaMoaBlueDevice,
)
from .const import DOMAIN
from .coordinator import TermaMoaBlueCoordinator
from .entity import TermaEntity
from .protocol import MODE_MASK
from .schedule import next_change, slot_at, slot_label

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


@dataclass(frozen=True, kw_only=True)
class TermaSensorDescription(SensorEntityDescription):
    """Sensor description with a value getter on the device."""

    value_fn: Callable[[TermaMoaBlueDevice], float | int | str | datetime | None]


def _mode_value(device: TermaMoaBlueDevice) -> str | None:
    if device.mode is not None:
        return device.mode.name.lower()
    raw = device.raw.get(RAW_MODE)
    return f"unknown_{raw[0] & MODE_MASK}" if raw else None


def _clock_value(device: TermaMoaBlueDevice) -> str | None:
    clock = device.clock
    if clock is None:
        return None
    return f"{WEEKDAYS[clock.weekday - 1]} {clock.hour:02d}:{clock.minute:02d}"


def _schedule_target_now(device: TermaMoaBlueDevice) -> str | None:
    week = device.schedule
    return None if week is None else slot_label(slot_at(week, dt_util.now()))


def _schedule_next_change(device: TermaMoaBlueDevice) -> datetime | None:
    week = device.schedule
    return None if week is None else next_change(week, dt_util.now())


def _mode_flag_value(device: TermaMoaBlueDevice) -> int | None:
    return None if device.mode_flag is None else int(device.mode_flag)


def _b8(
    key: str,
    name: str,
    icon: str,
    enabled: bool = True,
    state_class: SensorStateClass = SensorStateClass.MEASUREMENT,
) -> TermaSensorDescription:
    def get(device: TermaMoaBlueDevice) -> int | None:
        return None if device.diagnostics is None else getattr(device.diagnostics, key)

    return TermaSensorDescription(
        key=key,
        name=name,
        icon=icon,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=enabled,
        state_class=state_class,
        value_fn=get,
    )


def _diagnostic(
    key: str, name: str, icon: str, fn: Callable[[TermaMoaBlueDevice], str | int | None]
):
    return TermaSensorDescription(
        key=key, name=name, icon=icon, entity_category=EntityCategory.DIAGNOSTIC, value_fn=fn
    )


def _raw_value(key: str) -> Callable[[TermaMoaBlueDevice], str | None]:
    def get(device: TermaMoaBlueDevice) -> str | None:
        raw = device.raw.get(key)
        return raw.hex(" ") if raw is not None else None

    return get


def _temperature(key: str, name: str, fn: Callable[[TermaMoaBlueDevice], float | None]):
    return TermaSensorDescription(
        key=key,
        name=name,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=fn,
    )


SENSORS: tuple[TermaSensorDescription, ...] = (
    _temperature(
        "current_room_temperature", "Current Room Temperature", lambda d: d.current_room_temp
    ),
    _temperature("target_room_temperature", "Target Room Temperature", lambda d: d.room_setpoint),
    _temperature(
        "current_element_temperature",
        "Current Element Temperature",
        lambda d: d.current_element_temp,
    ),
    _temperature(
        "target_element_temperature", "Target Element Temperature", lambda d: d.element_setpoint
    ),
    TermaSensorDescription(
        key="operating_mode", name="Operating Mode", icon="mdi:cog", value_fn=_mode_value
    ),
    TermaSensorDescription(
        key="timer_remaining",
        name="Timer Remaining",
        icon="mdi:timer-outline",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda d: d.timer_remaining,
    ),
    # Counter of the device since its last reset; TOTAL_INCREASING handles a reset to 0.
    TermaSensorDescription(
        key="heating_time",
        name="Heating Time",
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
        name="Energy",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=lambda d: d.heating_energy_kwh,
    ),
    TermaSensorDescription(
        key="schedule_target_now",
        name="Schedule Target Now",
        icon="mdi:calendar-today",
        value_fn=_schedule_target_now,
    ),
    TermaSensorDescription(
        key="schedule_next_change",
        name="Schedule Next Change",
        icon="mdi:calendar-arrow-right",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_schedule_next_change,
    ),
    TermaSensorDescription(
        key="schedule_early_start",
        name="Schedule Early Start",
        icon="mdi:clock-start",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        value_fn=lambda d: d.schedule_early_start,
    ),
    TermaSensorDescription(
        key="schedule_last_read",
        name="Schedule Last Read",
        icon="mdi:calendar-sync",
        entity_category=EntityCategory.DIAGNOSTIC,
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda d: d.schedule_last_read,
    ),
    _diagnostic("device_clock", "Heater Clock", "mdi:clock-outline", _clock_value),
    _diagnostic(
        "device_class", "Device Class", "mdi:information-outline", lambda d: d.device_class
    ),
    _diagnostic("mode_flag", "Mode Bit 7", "mdi:flag-outline", _mode_flag_value),
    # b8 fields (SPEC-008, capture 021); power has no unit, the app does not state one.
    _b8("regulator_fill", "Power Regulator Fill", "mdi:pulse"),
    _b8("calculated_power", "Calculated Power", "mdi:flash"),
    _b8("pid_value", "PID Value", "mdi:tune-variant", enabled=False),
    _b8(
        "watchdog_resets",
        "Watchdog Resets",
        "mdi:restart-alert",
        enabled=False,
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    # Raw payloads for captures (docs/protocol/captures/), hex with spaces.
    _diagnostic("raw_room", "Raw Room Payload", "mdi:hexadecimal", _raw_value(RAW_ROOM)),
    _diagnostic("raw_element", "Raw Element Payload", "mdi:hexadecimal", _raw_value(RAW_ELEMENT)),
    _diagnostic("raw_mode", "Raw Mode Payload", "mdi:hexadecimal", _raw_value(RAW_MODE)),
    _diagnostic(
        "raw_counter", "Raw Heating Counter Payload", "mdi:hexadecimal", _raw_value(RAW_COUNTER)
    ),
    _diagnostic("raw_clock", "Raw Clock Payload", "mdi:hexadecimal", _raw_value(RAW_CLOCK)),
    _diagnostic("raw_timer", "Raw Timer Payload", "mdi:hexadecimal", _raw_value(RAW_TIMER)),
    _diagnostic(
        "raw_diagnostic", "Raw Diagnostic Payload", "mdi:hexadecimal", _raw_value(RAW_DIAGNOSTIC)
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensor entities."""
    coordinator: TermaMoaBlueCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(TermaMoaBlueSensor(coordinator, description) for description in SENSORS)


class TermaMoaBlueSensor(TermaEntity, SensorEntity):
    """Sensor reading one value from the device."""

    def __init__(
        self, coordinator: TermaMoaBlueCoordinator, description: TermaSensorDescription
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._value_fn = description.value_fn
        self._update_attrs()

    def _update_attrs(self) -> None:
        self._attr_native_value = self._value_fn(self.coordinator.device)
