---
name: ble-protocol-decoding
description: Method for reverse-engineering and fixing Terma KTX 4 Blue BLE value decoding — capture loop, hypothesis tracking in the protocol spec, capture-backed golden tests. Use when values in Home Assistant look wrong, when adding or changing any decode/encode logic, or when the owner sends raw bytes or device readings.
---

# BLE Protocol Decoding

The agent cannot reach the device. The owner runs measurements; the agent designs them,
records the results and turns them into spec entries, fixtures and code.

## 1. Capture Loop

1. **Design one measurement:** change exactly one thing from the previous known state
   (e.g. element target 45 → 50 °C). Write the instructions for the owner: what to set,
   which characteristics to read, which reference values to note (display/LEDs, BlueLine app,
   thermometer, wattmeter).
2. **Record** the result as `docs/protocol/captures/NNN-<slug>.md` from `captures/TEMPLATE.md`.
   Raw hex goes in verbatim — never reformat or "fix" it.
3. **Diff** against the previous capture: which bytes changed and by how much.
4. **Hypothesize** a rule and test it against all captures so far. Common candidates:
   little vs big endian, `/10`, `/2`, `-40` offset, signed `int16`, single byte, BCD,
   bitfield (e.g. `0x20/0x21` → bit 5 = ? , bit 0 = on).
5. **Update** `docs/protocol/KTX4_BLE.md`: rule, status `hypothesis`, capture links.
6. **Confirm** with at least two more captures at different values → status `verified`.
   A contradicting capture sends the field back to `hypothesis` (log it in the spec change log).

**Shortcut — app source as evidence (owner decision 2026-12-10):** when the decompiled BlueLine app
(`docs/protocol/APP_ANALYSIS.md`) fully defines a rule (layout, enum, write payload), the field is
`verified (app)` without captures: implement it directly and keep a raw diagnostic sensor next to
it. Run the capture loop only when HA shows something that disagrees with the device or the app,
or when the app does not define the rule. Captures beat the app when they disagree.

## 2. From Spec to Code

1. Decoding lives in a pure module `protocol.py` (no Home Assistant imports):
   `decode_<char>(data: bytes) -> <Dataclass>` and `encode_<action>(...) -> bytes`.
2. For every capture, add a fixture `tests/fixtures/captures/NNN-<slug>.json`:
   `{"char": "b2", "hex": "...", "expected": {...}}`. For `verified (app)` fields without a
   capture, test the rule with examples taken from the app source (unit tests, not capture fixtures).
3. Write or extend the golden test first (it must fail on the old decoder), then fix `protocol.py`.
4. `api.py` only moves bytes and calls `protocol.py`; it logs raw hex at debug level for every read.
5. Only `verified` fields drive entities. `hypothesis` fields may be exposed as diagnostic
   sensors (disabled by default) to help further captures.

## 3. Writes

- No write for a field until its read is `verified`.
- Every write: log payload hex, read back, log read-back hex, compare.
- Clamp to the verified range in the protocol spec.

## 4. Useful Tooling

- ESPHome `ble_client` + lambda logging `format_hex_pretty(x)` for each characteristic.
- HA debug logging: `logger: logs: custom_components.terma_blue: debug (before SPEC-001: terma_moa_blue)`.
- `tools/ktx4_probe.py` (bleak) for a full GATT dump, if a host connection works.
