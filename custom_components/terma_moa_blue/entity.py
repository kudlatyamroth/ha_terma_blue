"""Base entity shared by all Terma KTX 4 Blue platforms."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import TermaMoaBlueCoordinator


def device_info(coordinator: TermaMoaBlueCoordinator) -> DeviceInfo:
    """Device registry info for the heater behind this coordinator."""
    # Entities are created after the first poll, so b8 versions are known here.
    diagnostics = coordinator.device.diagnostics
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator.device.address)},
        name=coordinator.device.name,
        manufacturer=MANUFACTURER,
        model=MODEL,
        sw_version=None if diagnostics is None else str(diagnostics.software_version),
        hw_version=None if diagnostics is None else str(diagnostics.hardware_version),
    )


class TermaEntity(CoordinatorEntity[TermaMoaBlueCoordinator]):
    """Entity that recomputes its `_attr_*` values on every coordinator update."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TermaMoaBlueCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device.address}_{key}"
        self._attr_device_info = device_info(coordinator)

    def _update_attrs(self) -> None:
        """Copy device state into `_attr_*` values."""
        raise NotImplementedError

    def _handle_coordinator_update(self) -> None:
        self._update_attrs()
        super()._handle_coordinator_update()
