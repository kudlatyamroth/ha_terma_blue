"""Base entity shared by all Terma KTX 4 Blue platforms."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import TermaBlueCoordinator
from .protocol import model_name


def device_info(coordinator: TermaBlueCoordinator) -> DeviceInfo:
    """Device registry info for the heater behind this coordinator."""
    # Entities are created after the first poll, so b8 versions are known here.
    diagnostics = coordinator.device.diagnostics
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator.device.address)},
        connections={(CONNECTION_BLUETOOTH, coordinator.device.address)},
        name=coordinator.device.name,
        manufacturer=MANUFACTURER,
        model=model_name(coordinator.device.name),
        sw_version=None if diagnostics is None else str(diagnostics.software_version),
        hw_version=None if diagnostics is None else str(diagnostics.hardware_version),
    )


class TermaEntity(CoordinatorEntity[TermaBlueCoordinator]):
    """Entity that recomputes its `_attr_*` values on every coordinator update."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: TermaBlueCoordinator, key: str) -> None:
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
