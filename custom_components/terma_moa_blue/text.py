"""Text platform for the Terma KTX 4 Blue: the weekly schedule as one line (SPEC-005 phase C)."""

from __future__ import annotations

import logging

from homeassistant.components.text import TextEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import TermaMoaBlueCoordinator
from .entity import TermaEntity
from .schedule_text import ScheduleTextError, format_schedule, parse_schedule, program_lines

_LOGGER = logging.getLogger(__name__)

MAX_STATE_LENGTH = 255  # Home Assistant's limit for a state
TOO_LONG = "too long, see the program attribute"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the schedule text."""
    coordinator: TermaMoaBlueCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([TermaScheduleText(coordinator)])


class TermaScheduleText(TermaEntity, TextEntity):
    """The heater's weekly program, e.g. `pn-pt 7-22 24; sb-nd 7-23 24`; setting it uploads it."""

    _attr_name = "Schedule"
    _attr_icon = "mdi:calendar-edit"
    _attr_native_max = MAX_STATE_LENGTH

    def __init__(self, coordinator: TermaMoaBlueCoordinator) -> None:
        """Initialize the text."""
        super().__init__(coordinator, "schedule_text")
        self._update_attrs()

    def _language(self) -> str:
        return self.hass.config.language if self.hass is not None else "en"

    def _update_attrs(self) -> None:
        week = self.coordinator.device.schedule
        if week is None:
            self._attr_native_value = None
            self._attr_extra_state_attributes = {"program": None}
            return
        text = format_schedule(week.days, self._language())
        self._attr_native_value = text if len(text) <= MAX_STATE_LENGTH else TOO_LONG
        self._attr_extra_state_attributes = {
            "program": "\n".join(program_lines(week.days, self._language())),
            "text": text,
        }

    async def async_set_value(self, value: str) -> None:
        """Parse, validate and upload the week; the previous program goes to the log."""
        try:
            days = parse_schedule(value)
        except ScheduleTextError as err:
            prefix = (
                "Harmonogram nie zmieniony"
                if self._language().startswith("pl")
                else "Schedule not changed"
            )
            raise ServiceValidationError(f"{prefix}: {err.message(self._language())}") from err
        week = self.coordinator.device.schedule
        if week is not None and week.days == days:
            return
        _LOGGER.info(
            "Uploading schedule %s; previous: %s",
            format_schedule(days, "pl"),
            format_schedule(week.days, "pl") if week is not None else "unknown",
        )
        await self.coordinator.async_write_schedule(days)
