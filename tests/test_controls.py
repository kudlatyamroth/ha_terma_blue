"""Entity → device write mapping (SPEC-007 step 2): climate, mode select."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any, cast

import pytest
from bleak.backends.device import BLEDevice
from homeassistant.components.climate import ClimateEntityFeature, HVACMode
from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.terma_blue.api import TermaBlueDevice
from custom_components.terma_blue.climate import TermaBlueClimate
from custom_components.terma_blue.coordinator import TermaBlueCoordinator
from custom_components.terma_blue.protocol import KtxMode, Support
from custom_components.terma_blue.select import TermaModeSelect

STATES = {
    # (room hex, element hex, mode hex), captures 003 / 004 / 008 / 002 / 009
    "manual_room": ("00ef012c", "0213012c", "05"),
    "off": ("00f000f0", "020b00f0", "00"),
    "manual_element": ("00db01f4", "01ad01f4", "06"),
    "schedule_room": ("00ed00f0", "01f400f0", "07"),
    "off_element_mirror": ("00f001f4", "020b01f4", "00"),
    "overheat": ("00f000f0", "033400f0", "10"),
    "timer_room": ("00ef00dc", "021300dc", "01"),
}


class FakeCoordinator(SimpleNamespace):
    """Records `async_write(method, *args, **kwargs)` calls by method name."""

    def __init__(self, state: str) -> None:
        device = TermaBlueDevice(BLEDevice("AA:BB:CC:DD:EE:FF", "KTX4 Blue TERMA", None))
        device._decode(*(bytes.fromhex(h) for h in STATES[state]))
        super().__init__(
            device=device,
            writes=[],
            timer_end=None,
            timer_minutes=60,
            timer_room_temp=22,
            timer_element_temp=45,
            timer_turn_off=False,
        )

    async def async_write(self, write: Any, *args: Any, **kwargs: Any) -> None:
        self.writes.append((write.__name__, args, kwargs))

    async def async_start_timer(self, *args: Any, **kwargs: Any) -> None:
        self.writes.append(("coordinator.start_timer", args, kwargs))


def _coordinator(state: str) -> FakeCoordinator:
    return FakeCoordinator(state)


def _climate(coordinator: FakeCoordinator, room: bool) -> TermaBlueClimate:
    return TermaBlueClimate(cast(TermaBlueCoordinator, coordinator), use_room_temp=room)


def test_heat_turns_on_manual_mode_with_last_setpoint() -> None:
    coordinator = _coordinator("off")  # b1 keeps 24.0 while off
    asyncio.run(_climate(coordinator, room=True).async_set_hvac_mode(HVACMode.HEAT))
    assert coordinator.writes == [("set_mode_with_temperature", (KtxMode.MANUAL_ROOM, 24), {})]


def test_heat_uses_setpoint_seen_in_own_mode() -> None:
    coordinator = _coordinator("manual_element")
    climate = _climate(coordinator, room=False)  # sees 50 °C
    coordinator.device._decode(*(bytes.fromhex(h) for h in STATES["manual_room"]))
    climate._update_attrs()
    asyncio.run(climate.async_set_hvac_mode(HVACMode.HEAT))
    assert coordinator.writes == [("set_mode_with_temperature", (KtxMode.MANUAL_ELEMENT, 50), {})]


def test_heat_falls_back_to_minimum_for_mirrored_target() -> None:
    coordinator = _coordinator("off")  # element target mirrors room 24.0, below 30
    asyncio.run(_climate(coordinator, room=False).async_set_hvac_mode(HVACMode.HEAT))
    assert coordinator.writes == [("set_mode_with_temperature", (KtxMode.MANUAL_ELEMENT, 30), {})]


def test_heat_out_of_range_room_target_falls_back_to_minimum() -> None:
    coordinator = _coordinator("off_element_mirror")  # b1 target 50.0 > 30
    asyncio.run(_climate(coordinator, room=True).async_set_hvac_mode(HVACMode.HEAT))
    assert coordinator.writes == [("set_mode_with_temperature", (KtxMode.MANUAL_ROOM, 15), {})]


def test_heat_when_already_heating_this_kind_writes_nothing() -> None:
    coordinator = _coordinator("schedule_room")
    asyncio.run(_climate(coordinator, room=True).async_set_hvac_mode(HVACMode.HEAT))
    assert coordinator.writes == []


def test_off_only_from_the_active_entity() -> None:
    coordinator = _coordinator("manual_room")
    asyncio.run(_climate(coordinator, room=False).async_set_hvac_mode(HVACMode.OFF))
    assert coordinator.writes == []
    asyncio.run(_climate(coordinator, room=True).async_set_hvac_mode(HVACMode.OFF))
    assert coordinator.writes == [("set_mode", (KtxMode.OFF,), {})]


def test_setpoint_feature_only_on_the_active_kind() -> None:
    coordinator = _coordinator("manual_room")
    room, element = _climate(coordinator, room=True), _climate(coordinator, room=False)
    assert room.supported_features & ClimateEntityFeature.TARGET_TEMPERATURE
    assert not element.supported_features & ClimateEntityFeature.TARGET_TEMPERATURE
    assert room.supported_features & ClimateEntityFeature.TURN_ON
    assert room.target_temperature_step == 1
    schedule = _climate(_coordinator("schedule_room"), room=True)
    assert not schedule.supported_features & ClimateEntityFeature.TARGET_TEMPERATURE
    assert schedule.hvac_mode is HVACMode.HEAT


def test_set_temperature_whole_degrees() -> None:
    coordinator = _coordinator("manual_room")
    climate = _climate(coordinator, room=True)
    asyncio.run(climate.async_set_temperature(temperature=23.0))
    assert coordinator.writes == [("set_temperature", (23,), {"element": False})]
    with pytest.raises(ServiceValidationError, match="whole degrees"):
        asyncio.run(climate.async_set_temperature(temperature=22.5))


def test_set_temperature_on_inactive_kind_raises_from_device() -> None:
    """The real device method rejects it (Q1); the entity does not pre-filter."""
    device = FakeCoordinator("manual_room").device
    with pytest.raises(HomeAssistantError, match="Element temperature can only be set"):
        asyncio.run(device.set_temperature(45, element=True))


def test_mode_select_options_and_write() -> None:
    coordinator = _coordinator("manual_element")
    select = TermaModeSelect(cast(TermaBlueCoordinator, coordinator))
    assert select.current_option == "manual_heater"
    assert select.options == [
        "off",
        "manual_room",
        "manual_heater",
        "schedule_room",
        "schedule_heater",
    ]
    asyncio.run(select.async_select_option("schedule_room"))
    asyncio.run(select.async_select_option("manual_heater"))  # current mode: no write
    assert coordinator.writes == [("set_mode", (KtxMode.SCHEDULE_ROOM,), {})]


def test_mode_select_shows_special_mode_read_only() -> None:
    select = TermaModeSelect(cast(TermaBlueCoordinator, _coordinator("overheat")))
    assert select.current_option == "error_overheat"
    assert select.options[-1] == "error_overheat"
    with pytest.raises(ServiceValidationError, match="cannot be selected"):
        asyncio.run(select.async_select_option("error_overheat"))


class _FailingDevice:
    async def set_mode(self, mode: KtxMode) -> None:
        raise HomeAssistantError("Heater did not confirm mode")


def test_coordinator_refreshes_after_a_failed_write() -> None:
    calls: list[str] = []
    fake = SimpleNamespace(
        async_request_refresh=lambda: _record(calls, "refresh"),
        async_update_listeners=lambda: calls.append("listeners"),
        _track_timer_and_schedule=lambda: calls.append("track"),
        device=SimpleNamespace(support=Support.TESTED),
    )
    with pytest.raises(HomeAssistantError, match="did not confirm"):
        asyncio.run(
            TermaBlueCoordinator.async_write(
                cast(TermaBlueCoordinator, fake), _FailingDevice().set_mode, KtxMode.OFF
            )
        )
    assert calls == ["refresh"]


async def _record(calls: list[str], name: str) -> None:
    calls.append(name)


def test_coordinator_updates_listeners_after_a_confirmed_write() -> None:
    calls: list[str] = []
    fake = SimpleNamespace(
        async_request_refresh=lambda: _record(calls, "refresh"),
        async_update_listeners=lambda: calls.append("listeners"),
        _track_timer_and_schedule=lambda: calls.append("track"),
        device=SimpleNamespace(support=Support.TESTED),
    )

    async def ok(mode: KtxMode) -> None:
        calls.append(f"write {mode.name}")

    asyncio.run(TermaBlueCoordinator.async_write(cast(TermaBlueCoordinator, fake), ok, KtxMode.OFF))
    assert calls == ["write OFF", "track", "listeners"]


def test_stale_mirrored_target_after_switch_to_schedule_is_not_a_setpoint() -> None:
    """Capture 016: 1 s after b3 ← 07 the room target still read 45.0 (mirrored element target)."""
    coordinator = _coordinator("manual_element")
    device = coordinator.device
    device._decode(bytes.fromhex("00f101c2"), bytes.fromhex("01c301c2"), bytes.fromhex("07"))
    assert device.room_setpoint is None
    room = _climate(coordinator, room=True)
    assert room.hvac_mode is HVACMode.HEAT
    assert room.target_temperature is None
    device._decode(bytes.fromhex("00f000f0"), bytes.fromhex("01d800f0"), bytes.fromhex("07"))
    assert device.room_setpoint == 24.0  # next poll: the schedule block target


@pytest.mark.parametrize(
    ("saved", "expected"),
    [(45, 45), (45.0, 45), (None, 30), ("x", 30), (75, 30)],  # out of range / junk → minimum
)
def test_last_element_setpoint_restored_after_restart(saved: object, expected: int) -> None:
    coordinator = _coordinator("off")  # element target mirrors room 24.0 → no element setpoint
    climate = _climate(coordinator, room=False)

    async def last_state() -> State:
        return State("climate.element", "off", {"last_setpoint": saved})

    climate.async_get_last_state = last_state  # type: ignore[method-assign]
    asyncio.run(climate._async_restore_setpoint())
    asyncio.run(climate.async_set_hvac_mode(HVACMode.HEAT))
    assert coordinator.writes == [
        ("set_mode_with_temperature", (KtxMode.MANUAL_ELEMENT, expected), {})
    ]


@pytest.mark.parametrize(
    ("state", "room", "preset"),
    [
        ("manual_room", True, "manual"),
        ("schedule_room", True, "schedule"),
        ("schedule_room", False, None),
        ("manual_element", False, "manual"),
        ("off", True, None),
        ("timer_room", True, "timer"),
        ("timer_room", False, None),
    ],
)
def test_preset_follows_mode_of_this_kind(state: str, room: bool, preset: str | None) -> None:
    climate = _climate(_coordinator(state), room=room)
    assert climate.preset_mode == preset
    assert climate.preset_modes == ["manual", "schedule", "timer"]
    assert climate.supported_features & ClimateEntityFeature.PRESET_MODE


def test_preset_writes() -> None:
    coordinator = _coordinator("manual_room")  # room 30 °C
    room = _climate(coordinator, room=True)
    asyncio.run(room.async_set_preset_mode("manual"))  # already running
    asyncio.run(room.async_set_preset_mode("schedule"))
    asyncio.run(_climate(coordinator, room=False).async_set_preset_mode("manual"))
    assert coordinator.writes == [
        ("set_mode", (KtxMode.SCHEDULE_ROOM,), {}),
        ("set_mode_with_temperature", (KtxMode.MANUAL_ELEMENT, 30), {}),
    ]
    asyncio.run(room.async_set_preset_mode("timer"))  # settings from the device page
    assert coordinator.writes[-1] == (
        "coordinator.start_timer",
        (60, 22, False),
        {"turn_off": False},
    )
    with pytest.raises(ServiceValidationError, match="Unknown preset"):
        asyncio.run(room.async_set_preset_mode("eco"))


def test_start_timer_action_maps_entity_kind() -> None:
    coordinator = _coordinator("manual_element")
    asyncio.run(_climate(coordinator, room=True).async_start_timer(5, 22.0, "turn_off"))
    asyncio.run(_climate(coordinator, room=False).async_start_timer(60, 45, "return_to_previous"))
    assert coordinator.writes == [
        ("coordinator.start_timer", (5, 22, False), {"turn_off": True}),
        ("coordinator.start_timer", (60, 45, True), {"turn_off": False}),
    ]
    with pytest.raises(ServiceValidationError, match="between 30 and 60"):
        asyncio.run(_climate(coordinator, room=False).async_start_timer(5, 25, "turn_off"))


class _TimerCoordinator(FakeCoordinator):
    """Runs the real start / stop timer logic with recorded writes and Store saves."""

    def __init__(self, state: str) -> None:
        super().__init__(state)
        self.timer_previous = None
        self.saved: list[Any] = []

    async def _async_save_timer(self, previous: Any) -> None:
        self.timer_previous = previous
        self.saved.append(previous)

    def set_state(self, state: str) -> None:
        self.device._decode(*(bytes.fromhex(h) for h in STATES[state]))

    async def start(self, *args: Any, **kwargs: Any) -> None:
        await TermaBlueCoordinator.async_start_timer(cast(Any, self), *args, **kwargs)

    async def stop(self) -> None:
        await TermaBlueCoordinator.async_stop_timer(cast(Any, self))


def test_timer_start_then_stop_restores_manual_mode_and_setpoint() -> None:
    coordinator = _TimerCoordinator("manual_element")  # 50 °C
    asyncio.run(coordinator.start(5, 22, False, turn_off=True))
    coordinator.set_state("timer_room")
    asyncio.run(
        coordinator.start(10, 23, False, turn_off=True)
    )  # second timer keeps the first mode
    asyncio.run(coordinator.stop())
    assert coordinator.saved == [(KtxMode.MANUAL_ELEMENT, 50)] * 2 + [None]
    assert coordinator.writes == [
        ("start_timer", (5, 22, False), {"turn_off": True}),
        ("start_timer", (10, 23, False), {"turn_off": True}),
        ("set_mode_with_temperature", (KtxMode.MANUAL_ELEMENT, 50), {}),
    ]


def test_timer_from_schedule_restores_mode_only() -> None:
    coordinator = _TimerCoordinator("schedule_room")
    asyncio.run(coordinator.start(5, 22, False, turn_off=False))
    coordinator.set_state("timer_room")
    asyncio.run(coordinator.stop())
    assert coordinator.writes[-1] == ("set_mode", (KtxMode.SCHEDULE_ROOM,), {})


def test_stop_timer_without_stored_mode_turns_off() -> None:
    coordinator = _TimerCoordinator("timer_room")  # started from the app
    asyncio.run(coordinator.stop())
    assert coordinator.writes == [("set_mode", (KtxMode.OFF,), {})]


def test_stop_timer_without_a_timer_is_rejected() -> None:
    coordinator = _TimerCoordinator("manual_room")
    with pytest.raises(ServiceValidationError, match="No timer"):
        asyncio.run(coordinator.stop())
    assert coordinator.writes == []


def test_start_timer_action_defaults_from_settings() -> None:
    coordinator = _coordinator("manual_room")
    coordinator.timer_turn_off = True
    asyncio.run(_climate(coordinator, room=False).async_start_timer(minutes=15))
    assert coordinator.writes == [("coordinator.start_timer", (15, 45, True), {"turn_off": True})]


def test_read_only_heater_refuses_writes() -> None:
    calls: list[str] = []
    fake = SimpleNamespace(device=SimpleNamespace(support=Support.READ_ONLY))

    async def write(mode: KtxMode) -> None:
        calls.append("write")

    with pytest.raises(ServiceValidationError, match="not supported for this heater"):
        asyncio.run(
            TermaBlueCoordinator.async_write(cast(TermaBlueCoordinator, fake), write, KtxMode.OFF)
        )
    assert calls == []


def test_support_issue_follows_the_heater(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[tuple[str, str]] = []
    monkeypatch.setattr(
        "custom_components.terma_blue.coordinator.ir.async_create_issue",
        lambda hass, domain, issue_id, **kw: events.append(("create", kw["translation_key"])),
    )
    monkeypatch.setattr(
        "custom_components.terma_blue.coordinator.ir.async_delete_issue",
        lambda hass, domain, issue_id: events.append(("delete", issue_id)),
    )
    device = SimpleNamespace(support=Support.UNTESTED, name="MOA Blue")
    fake = SimpleNamespace(hass=None, device=device, _entry_id="e1", _support=None)
    coordinator = cast(TermaBlueCoordinator, fake)
    TermaBlueCoordinator._update_support_issue(coordinator)
    TermaBlueCoordinator._update_support_issue(coordinator)  # unchanged: no new issue
    device.support = Support.READ_ONLY
    TermaBlueCoordinator._update_support_issue(coordinator)
    device.support = Support.TESTED
    TermaBlueCoordinator._update_support_issue(coordinator)
    assert events == [
        ("create", "support_untested"),
        ("create", "support_read_only"),
        ("delete", "support_e1"),
    ]
