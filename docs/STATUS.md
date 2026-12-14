# Project Status

Single source of truth for progress. Roadmap: `PLAN.md`.

| Spec | Title | Status |
| :--- | :--- | :--- |
| — | Harness (AGENTS.md, docs, skills) | ✅ Complete (2026-12-08) |
| SPEC-001 | Rebrand MOA → KTX 4 (tooling moved to SPEC-003) | 📝 Draft, awaiting approval — after SPEC-003 |
| SPEC-002 | ESP32 / ESPHome pairing guide | 📝 Draft, owner answers collected, awaiting approval |
| SPEC-003 | KTX 4 read decoding + raw diagnostics (read-only) — runs before SPEC-001 | ✅ Complete (2026-12-10) |
| SPEC-004 | Stability and HA modernization | 📝 Not started |
| SPEC-006 | Timer, energy counter, full mode table, extra raw reads (read-only) | ✅ Complete (2026-12-10) |
| SPEC-007 | Writes: mode, setpoint, timer start/stop, counter reset, clock sync | 🔄 In progress: steps 1, 2, 2b done (2026-12-13: climate on/off + setpoint, mode select; W1–W4, W3b passed; schedule-mode setpoint rejected, the heater drops it within ~30 min, capture 017) ; step 3 done (2026-12-14: start_timer action, Stop Timer button, Timer preset; W5, W5b passed, capture 018) ; step 3b done (status attribute for the tile card, extra read at timer end / schedule change, Timer preset from timer settings; W5c, W5d passed) ; step 4 done (Reset Heating Counter, clock sync; W6, W7 passed, capture 019) — next step 5 (close) |
| SPEC-005 | Weekly schedule (read / calendar / write) | ✅ Phase A complete (2026-12-10): schedule read, cache, button, calendar, settings on the device page; phase C (upload) after SPEC-007 |

## Known Facts About the Hardware

- Pairing with `bluetoothctl` on the owner's machine did **not** work.
- One-time pairing from an ESP32 (ESPHome `ble_client`, passkey `123456`, MITM) **did** work; see `docs/esphome/ktx4-pairing.yaml`. After pairing the `ble_client` blocks were removed and the HA Terma integration connected.
- Advertised name `KTX4 Blue TERMA`; pairing mode = hold power 3–5 s (BT LED blinks slowly); only one BLE connection at a time.
- Owner's proxy: SMLIGHT SLZB-06mg24 with the vendor ESPHome Bluetooth package, ESPHome 2026.11.2.
- Owner's radiator: 960 × 200 mm, painted (metallic black), 200 W at 75/65/20 → heating element **200 W** per Terma's selection table (painted 960 × 200 = 200 W; galvanic finish would be 120 W). Not measured with a wattmeter.
- Values decoded correctly since v1.1.0 (big-endian / 10, 1-byte mode); see `docs/protocol/KTX4_BLE.md`.

## Owner Decisions

- 2026-12-08: domain `terma_ktx4_blue`; drop `HA_custom_thermostat_panel/`; translations EN + PL only.

## Completed

- 2026-12-08: Harness set up (AGENTS.md, CLAUDE.md, STATUS, LESSONS, spec template, protocol spec skeleton, skills).
- 2026-12-10: SPEC-003 closed and deployed (KTX 4 decoding, raw diagnostics).
- 2026-12-10: SPEC-006 closed and deployed: full mode table, timer, clock, device class, heating time + energy (200 W default); app source accepted as protocol evidence.
- 2026-12-10: SPEC-005 phase A closed and deployed: weekly schedule read (configurable interval, default 72 h, refresh button, stored cache), calendar, schedule sensors, rated power / interval as config entities.
