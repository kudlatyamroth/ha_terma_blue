"""Options schema for the rated power (no Home Assistant instance needed)."""

from __future__ import annotations

import probatio
import pytest

from custom_components.terma_blue.config_flow import OPTIONS_SCHEMA
from custom_components.terma_blue.const import CONF_RATED_POWER, CONF_SCHEDULE_INTERVAL


def test_defaults() -> None:
    assert OPTIONS_SCHEMA({}) == {CONF_RATED_POWER: 200, CONF_SCHEDULE_INTERVAL: 72}


def test_values_coerced_to_int() -> None:
    assert OPTIONS_SCHEMA({CONF_RATED_POWER: 400.0, CONF_SCHEDULE_INTERVAL: 0.0}) == {
        CONF_RATED_POWER: 400,
        CONF_SCHEDULE_INTERVAL: 0,
    }


@pytest.mark.parametrize("hours", [-1, 337])
def test_schedule_interval_out_of_range(hours: int) -> None:
    with pytest.raises(probatio.Invalid):
        OPTIONS_SCHEMA({CONF_SCHEDULE_INTERVAL: hours})


@pytest.mark.parametrize("power", [100, 1200])
def test_rated_power_out_of_range(power: int) -> None:
    with pytest.raises(probatio.Invalid):
        OPTIONS_SCHEMA({CONF_RATED_POWER: power})
