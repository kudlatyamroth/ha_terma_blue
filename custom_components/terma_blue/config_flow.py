"""Config flow for Terma Blue integration."""

from __future__ import annotations

import logging
from typing import Any

import probatio
from homeassistant import config_entries
from homeassistant.components.bluetooth import (
    BluetoothServiceInfoBleak,
    async_discovered_service_info,
)
from homeassistant.const import CONF_ADDRESS, UnitOfPower, UnitOfTime
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)

from .const import (
    CONF_RATED_POWER,
    CONF_SCHEDULE_INTERVAL,
    DEFAULT_RATED_POWER,
    DEFAULT_SCHEDULE_INTERVAL,
    DOMAIN,
    MAX_RATED_POWER,
    MAX_SCHEDULE_INTERVAL,
    MIN_RATED_POWER,
    MIN_SCHEDULE_INTERVAL,
    SERVICE_UUID,
    TERMA_MAC_PREFIX,
)

_LOGGER = logging.getLogger(__name__)

OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_RATED_POWER, default=DEFAULT_RATED_POWER): probatio.All(
            NumberSelector(
                NumberSelectorConfig(
                    min=MIN_RATED_POWER,
                    max=MAX_RATED_POWER,
                    step=1,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement=UnitOfPower.WATT,
                )
            ),
            probatio.Coerce(int),
        ),
        probatio.Required(CONF_SCHEDULE_INTERVAL, default=DEFAULT_SCHEDULE_INTERVAL): probatio.All(
            NumberSelector(
                NumberSelectorConfig(
                    min=MIN_SCHEDULE_INTERVAL,
                    max=MAX_SCHEDULE_INTERVAL,
                    step=1,
                    mode=NumberSelectorMode.BOX,
                    unit_of_measurement=UnitOfTime.HOURS,
                )
            ),
            probatio.Coerce(int),
        ),
    }
)


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Terma Blue."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovery_info: BluetoothServiceInfoBleak | None = None
        self._discovered_devices: dict[str, str] = {}

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Get the options flow (rated power for the energy sensor)."""
        return OptionsFlow()

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> config_entries.ConfigFlowResult:
        """Handle the bluetooth discovery step."""
        await self.async_set_unique_id(discovery_info.address)
        self._abort_if_unique_id_configured()
        self._discovery_info = discovery_info
        self.context["title_placeholders"] = {"name": discovery_info.name or "Terma Blue"}
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Confirm discovery."""
        assert self._discovery_info is not None

        if user_input is not None:
            return self.async_create_entry(
                title=self._discovery_info.name or "Terma Blue",
                data={CONF_ADDRESS: self._discovery_info.address},
            )

        self._set_confirm_only()
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={"name": self._discovery_info.name or "Terma Blue"},
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle the user step to pick discovered device."""
        if user_input is not None:
            address = user_input[CONF_ADDRESS]
            await self.async_set_unique_id(address, raise_on_progress=False)
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=self._discovered_devices[address],
                data={CONF_ADDRESS: address},
            )

        current_addresses = self._async_current_ids()
        _LOGGER.debug("Current configured addresses: %s", current_addresses)

        # Scan all Bluetooth devices for debugging
        all_devices = []
        for discovery_info in async_discovered_service_info(self.hass):
            all_devices.append(f"{discovery_info.name} ({discovery_info.address})")
            _LOGGER.debug(
                "Found BLE device: %s (%s) - RSSI: %s - Services: %s",
                discovery_info.name,
                discovery_info.address,
                discovery_info.rssi,
                discovery_info.service_uuids,
            )

            if (
                discovery_info.address in current_addresses
                or discovery_info.address in self._discovered_devices
            ):
                continue

            # Look for Terma Blue devices by SERVICE UUID or name
            is_terma_device = False

            # Check by service UUID (most reliable)
            if SERVICE_UUID in discovery_info.service_uuids:
                is_terma_device = True
                _LOGGER.info(
                    "Found Terma device by SERVICE UUID: %s (%s)",
                    discovery_info.name,
                    discovery_info.address,
                )
            elif discovery_info.address.upper().startswith(TERMA_MAC_PREFIX):
                is_terma_device = True
                _LOGGER.info(
                    "Found Terma device by address: %s (%s)",
                    discovery_info.name,
                    discovery_info.address,
                )
            # Fallback: check by name
            elif discovery_info.name and any(
                marker in discovery_info.name.upper()
                for marker in ("KTX4", "KTX 4", "MOA", "TERMA")
            ):
                is_terma_device = True
                _LOGGER.info(
                    "Found Terma device by NAME: %s (%s)",
                    discovery_info.name,
                    discovery_info.address,
                )

            if is_terma_device:
                self._discovered_devices[discovery_info.address] = (
                    f"{discovery_info.name} ({discovery_info.address})"
                )

        _LOGGER.info("Total BLE devices found: %d", len(all_devices))
        _LOGGER.info("Terma devices found: %d", len(self._discovered_devices))

        if not self._discovered_devices:
            _LOGGER.warning("No Terma Blue devices found. All BLE devices: %s", all_devices)
            return self.async_abort(reason="no_devices_found")

        return self.async_show_form(
            step_id="user",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_ADDRESS): probatio.In(self._discovered_devices),
                }
            ),
        )


class OptionsFlow(config_entries.OptionsFlowWithReload):
    """Options: rated power of the heating element, schedule refresh interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
