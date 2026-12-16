"""Translation files: EN == strings.json, EN / PL parity, coverage of modes and exceptions (SPEC-009)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from homeassistant.config_entries import ConfigEntry
from homeassistant.exceptions import ServiceValidationError

from custom_components.terma_blue.button import (
    TermaRefreshScheduleButton,
    TermaResetCounterButton,
    TermaStopTimerButton,
)
from custom_components.terma_blue.climate import TermaBlueClimate
from custom_components.terma_blue.coordinator import TermaBlueCoordinator
from custom_components.terma_blue.entity import TermaEntity
from custom_components.terma_blue.errors import translated
from custom_components.terma_blue.number import (
    OPTIONS,
    TIMER_SETTINGS,
    TermaOptionNumber,
    TermaTimerNumber,
)
from custom_components.terma_blue.protocol import KtxDeviceClass, KtxMode
from custom_components.terma_blue.schedule_text import ERRORS
from custom_components.terma_blue.select import TermaAfterTimerSelect, TermaModeSelect, mode_option
from custom_components.terma_blue.sensor import SENSORS, TermaBlueSensor
from custom_components.terma_blue.status import TEXTS
from custom_components.terma_blue.text import TermaScheduleText
from tests.test_entities import _coordinator

COMPONENT = Path(__file__).parent.parent / "custom_components" / "terma_blue"
STRINGS = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))
EN = json.loads((COMPONENT / "translations" / "en.json").read_text(encoding="utf-8"))
PL = json.loads((COMPONENT / "translations" / "pl.json").read_text(encoding="utf-8"))
PLACEHOLDER = re.compile(r"\{(\w+)\}")

ENTITY_KEYS = {
    "climate": {"room_climate", "element_climate"},
    "select": {"mode", "after_timer"},
    "button": {"refresh_schedule", "stop_timer", "reset_heating_counter"},
    "number": {
        "rated_power",
        "schedule_interval",
        "timer_minutes",
        "timer_room_temp",
        "timer_element_temp",
    },
    "text": {"schedule_text"},
    "sensor": {
        "current_room_temperature",
        "target_room_temperature",
        "current_element_temperature",
        "target_element_temperature",
        "operating_mode",
        "timer_remaining",
        "heating_time",
        "heating_energy",
        "schedule_target_now",
        "schedule_next_change",
        "schedule_early_start",
        "schedule_last_read",
        "device_clock",
        "device_class",
        "mode_flag",
        "regulator_fill",
        "calculated_power",
        "pid_value",
        "watchdog_resets",
        "raw_room",
        "raw_element",
        "raw_mode",
        "raw_counter",
        "raw_clock",
        "raw_timer",
        "raw_diagnostic",
    },
}
SCHEDULE_ERRORS = {
    "time",
    "day",
    "day_order",
    "heater",
    "room",
    "empty",
    "twice",
    "no_blocks",
    "block",
    "backwards",
    "overlap",
}
EXCEPTIONS = {
    "device_not_found",
    "unable_to_connect",
    "communication_error",
    "read_only_heater",
    "no_timer_running",
    "whole_degrees_only",
    "unknown_preset",
    "temperature_out_of_range",
    "mode_not_selectable",
    "heater_error_mode",
    "write_not_confirmed",
    "write_failed",
    "room_temp_wrong_mode",
    "element_temp_wrong_mode",
    "schedule_mode_temp_blocked",
    "schedule_not_read",
    "schedule_readback_failed",
    "schedule_not_confirmed",
    "schedule_upload_failed",
} | {f"schedule_{key}" for key in SCHEDULE_ERRORS}


def leaves(node: Any, path: str = "") -> dict[str, str]:
    """Flatten a translation tree to {"a.b.c": text}."""
    if isinstance(node, str):
        return {path: node}
    return {k: v for key, child in node.items() for k, v in leaves(child, f"{path}.{key}").items()}


def test_strings_equal_en() -> None:
    assert STRINGS == EN


def test_en_pl_same_keys_and_placeholders() -> None:
    en, pl = leaves(EN), leaves(PL)
    assert en.keys() == pl.keys()
    for key, text in en.items():
        assert set(PLACEHOLDER.findall(text)) == set(PLACEHOLDER.findall(pl[key])), key
        assert pl[key].strip(), key


@pytest.mark.parametrize("doc", [EN, PL], ids=["en", "pl"])
def test_every_entity_named(doc: dict[str, Any]) -> None:
    entity = doc["entity"]
    assert {platform: set(items) for platform, items in entity.items()} == ENTITY_KEYS
    for items in entity.values():
        assert all(item["name"] for item in items.values())


@pytest.mark.parametrize("doc", [EN, PL], ids=["en", "pl"])
def test_mode_states_cover_every_mode(doc: dict[str, Any]) -> None:
    entity = doc["entity"]
    assert set(entity["sensor"]["operating_mode"]["state"]) == {m.name.lower() for m in KtxMode}
    assert set(entity["select"]["mode"]["state"]) == {mode_option(m) for m in KtxMode}
    assert set(entity["sensor"]["device_class"]["state"]) == {c.value for c in KtxDeviceClass}


@pytest.mark.parametrize("doc", [EN, PL], ids=["en", "pl"])
def test_after_timer_matches_service_selector(doc: dict[str, Any]) -> None:
    assert doc["entity"]["select"]["after_timer"]["state"] == doc["selector"]["at_end"]["options"]


@pytest.mark.parametrize("doc", [EN, PL], ids=["en", "pl"])
def test_every_exception_has_a_message(doc: dict[str, Any]) -> None:
    assert set(doc["exceptions"]) == EXCEPTIONS
    assert all(item["message"] for item in doc["exceptions"].values())


def _all_entities() -> list[tuple[str, TermaEntity]]:
    coordinator = _coordinator("003-manual-room")
    extra = SimpleNamespace(
        device=coordinator.device,
        timer_end=None,
        timer_turn_off=False,
        timer_minutes=60,
        timer_room_temp=22,
        timer_element_temp=45,
    )
    c = cast(TermaBlueCoordinator, extra)
    entry = cast(ConfigEntry, SimpleNamespace(options={}))
    return [
        ("climate", TermaBlueClimate(c, use_room_temp=True)),
        ("climate", TermaBlueClimate(c, use_room_temp=False)),
        ("select", TermaModeSelect(c)),
        ("select", TermaAfterTimerSelect(c)),
        ("button", TermaRefreshScheduleButton(c)),
        ("button", TermaStopTimerButton(c)),
        ("button", TermaResetCounterButton(c)),
        *(("number", TermaOptionNumber(c, entry, d)) for d in OPTIONS),
        *(("number", TermaTimerNumber(c, d)) for d in TIMER_SETTINGS),
        ("text", TermaScheduleText(c)),
        *(("sensor", TermaBlueSensor(c, d)) for d in SENSORS),
    ]


def test_live_entities_use_translations() -> None:
    """Every entity has a translation key with a name, and no hardcoded name shadows it."""
    entities = _all_entities()
    assert len(entities) == 39
    assert {(p, e.translation_key) for p, e in entities} == {
        (p, k) for p, keys in ENTITY_KEYS.items() for k in keys
    }
    for _, entity in entities:
        assert not hasattr(entity, "_attr_name"), entity.translation_key
        description = getattr(entity, "entity_description", None)
        assert not isinstance(getattr(description, "name", None), str), entity.translation_key


@pytest.mark.parametrize("doc", [EN, PL], ids=["en", "pl"])
def test_live_options_translated(doc: dict[str, Any]) -> None:
    for platform, entity in _all_entities():
        options = getattr(entity, "options", None)
        if options is None:
            continue
        states = doc["entity"][platform][entity.translation_key]["state"]
        assert set(options) <= set(states), entity.translation_key


def test_unknown_mode_stays_a_valid_enum_option() -> None:
    coordinator = _coordinator("003-manual-room")
    device = coordinator.device
    device.raw["mode"] = bytes([0x0F])  # not a KtxMode
    device._decode(device.raw["room"], device.raw["element"], device.raw["mode"])
    assert device.mode is None
    sensor = TermaBlueSensor(coordinator, next(d for d in SENSORS if d.key == "operating_mode"))
    assert sensor.native_value == "unknown_15"
    assert sensor.options is not None and "unknown_15" in sensor.options


def test_every_exception_key_is_raised_in_code() -> None:
    source = "\n".join(path.read_text(encoding="utf-8") for path in COMPONENT.glob("*.py"))
    quoted = set(re.findall(r'"(\w+)"', source))
    raised = {key for key in EXCEPTIONS if key in quoted}
    raised |= {f"schedule_{key}" for key in ERRORS}  # text.py: f"schedule_{err.key}"
    assert raised == EXCEPTIONS


@pytest.mark.parametrize(
    ("doc", "index", "prefix"),
    [(EN, 0, "Schedule not changed: "), (PL, 1, "Nie zmieniono harmonogramu: ")],
    ids=["en", "pl"],
)
def test_schedule_text_errors_match_translations(
    doc: dict[str, Any], index: int, prefix: str
) -> None:
    for key, texts in ERRORS.items():
        assert doc["exceptions"][f"schedule_{key}"]["message"] == prefix + texts[index], key


@pytest.mark.parametrize(("doc", "language"), [(EN, "en"), (PL, "pl")], ids=["en", "pl"])
def test_status_labels_match_mode_states(doc: dict[str, Any], language: str) -> None:
    states = doc["entity"]["sensor"]["operating_mode"]["state"]
    for mode in (KtxMode.ANTIFREEZE, *(m for m in KtxMode if m.name.startswith("ERROR"))):
        key = mode.name.lower()
        assert TEXTS[language][key] == states[key]


def test_translated_error_keeps_key_and_english_fallback() -> None:
    err = translated(ServiceValidationError, "temperature_out_of_range", min=30, max=60)
    assert str(err) == "Temperature must be between 30 and 60 °C."
    assert err.translation_domain == "terma_blue"
    assert err.translation_key == "temperature_out_of_range"
    assert err.translation_placeholders == {"min": "30", "max": "60"}
