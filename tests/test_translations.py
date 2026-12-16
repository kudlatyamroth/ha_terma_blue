"""Translation files: EN == strings.json, EN / PL parity, coverage of modes and exceptions (SPEC-009)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from custom_components.terma_blue.protocol import KtxDeviceClass, KtxMode
from custom_components.terma_blue.select import mode_option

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
