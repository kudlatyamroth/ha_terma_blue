# Project Status

Single source of truth for progress. Roadmap: `PLAN.md`.

| Spec | Title | Status |
| :--- | :--- | :--- |
| — | Harness (AGENTS.md, docs, skills) | ✅ Complete (2026-12-08) |
| SPEC-001 | Rebrand MOA → Terma Blue, domain `terma_blue` (KTX 4 tested) | ✅ Complete (2026-12-16, CI green): model check + Repairs warning, read-only for V2 / second class, README warning + "Help add your heater"; steps 1–3 done (directory `custom_components/terma_blue/`, manifest, translations EN + PL), step 3b verified on HA, step 4 done (old panel, pairing script, INSTALL / QUICKSTART / EXAMPLES removed; 2026-12-16); step 5 done (README / info.md / CHANGELOG rewritten, 2026-12-16); next step 6 (full verification) |
| SPEC-002 | ESP32 / ESPHome pairing guide | ✅ Complete (2026-12-16): one guide `docs/esphome/README.md` (SLZB-06 + plain ESP32, `bluetoothctl` kept as an alternative), `PAIRING_GUIDE.md` removed; owner confirmed the guide |
| SPEC-003 | KTX 4 read decoding + raw diagnostics (read-only) — runs before SPEC-001 | ✅ Complete (2026-12-10) |
| SPEC-004 | `runtime_data` and the v0.1.0 release | ✅ Complete (2026-12-17): `entry.runtime_data`; `v0.1.0` released by hand and installed through the Marketplace; automatic releases with commitizen on merge to `main` (`v0.1.1` verified), PR commit check, `Release-As:` footer for a chosen version (1.0.0); hacs/default#16649 open, all checks green, waits for maintainer approval (review takes months); notify instead of polling moved to a later spec |
| SPEC-006 | Timer, energy counter, full mode table, extra raw reads (read-only) | ✅ Complete (2026-12-10) |
| SPEC-007 | Writes: mode, setpoint, timer start/stop, counter reset, clock sync | ✅ Complete (2026-12-14) |
| SPEC-005 | Weekly schedule (read / text field / write) | ✅ Complete (2026-12-15): schedule read + cache + button, sensors, Schedule text field (PL/EN days; edit = upload with full read-back), `program` attribute; calendar removed; S4 passed (capture 020) |
| SPEC-008 | b8 diagnostics as sensors (versions, power regulator, PID, watchdog) | ✅ Complete (2026-12-15): b8 layout verified (capture 021), device page shows firmware / hardware version, 4 diagnostic sensors; dropping `pair()` per connection failed (every read failed through the proxy, reverted, LESSONS); blutter + PR #229 decompiles the new app 2.0.1 (2026-12-15, `APP_ANALYSIS.md`) |
| SPEC-009 | Full EN + PL localization of entities, states and exceptions | ✅ Complete (2026-12-17): all 39 entities, states and 30 errors in EN + PL, Python-built texts localized (HA system language); owner UI check passed |
| SPEC-010 | Other variants: V2 firmware, second device class, fil pilote | ✅ Approved (2026-12-17), not started: reads only, 100 % from the app source; all three variants; next step 1 (V2 detection, ≈ 30 k tokens) |

## Known Facts About the Hardware

- Pairing with `bluetoothctl` on the owner's machine did **not** work.
- One-time pairing from an ESP32 (ESPHome `ble_client`, passkey `123456`, MITM) **did** work; see `docs/esphome/ktx4-pairing.yaml`. After pairing the `ble_client` blocks were removed and the HA Terma integration connected.
- Advertised name `KTX4 Blue TERMA`; pairing mode = hold power 3–5 s (BT LED blinks slowly); only one BLE connection at a time.
- Owner's proxy: SMLIGHT SLZB-06mg24 with the vendor ESPHome Bluetooth package, ESPHome 2026.11.2.
- Owner's radiator: 960 × 200 mm, painted (metallic black), 200 W at 75/65/20 → heating element **200 W** per Terma's selection table (painted 960 × 200 = 200 W; galvanic finish would be 120 W). Not measured with a wattmeter.
- Values decoded correctly since v1.1.0 (big-endian / 10, 1-byte mode); see `docs/protocol/KTX4_BLE.md`.

## Owner Decisions

- 2026-12-08: domain `terma_ktx4_blue`; drop `HA_custom_thermostat_panel/`; translations EN + PL only.
- 2026-12-15: domain changed to `terma_blue` (other Terma Blue heaters may follow); V2 / second-class heaters read-only; README asks owners of other models for logs.
- 2026-12-17: releases come from merges to `main` (commitizen, Conventional Commits; merge commit, not squash); version chosen by a `Release-As:` footer (planned 1.0.0).
- 2026-12-17: uv / uvx only, no pip or pipx anywhere (CI included).
- 2026-12-17: submit to the HACS default list / Marketplace (hacs/default#16649).

## Completed

- 2026-12-08: Harness set up (AGENTS.md, CLAUDE.md, STATUS, LESSONS, spec template, protocol spec skeleton, skills).
- 2026-12-10: SPEC-003 closed and deployed (KTX 4 decoding, raw diagnostics).
- 2026-12-10: SPEC-006 closed and deployed: full mode table, timer, clock, device class, heating time + energy (200 W default); app source accepted as protocol evidence.
- 2026-12-10: SPEC-005 phase A closed and deployed: weekly schedule read (configurable interval, default 72 h, refresh button, stored cache), calendar, schedule sensors, rated power / interval as config entities.
- 2026-12-14: SPEC-007 closed and deployed: climate on/off + setpoint, presets manual / schedule / timer, mode select, `start_timer` action + Stop Timer + timer settings, `status` attribute for the tile card with an extra read at timer end / schedule change, counter reset, clock sync in every poll; W1–W7 passed (captures 014–019). Setpoints are rejected in schedule modes (the heater drops them within ~30 min, 017).
- 2026-12-15: SPEC-005 phase C closed and deployed: schedule as a text field (`pn-pt 7-22 24; sb-nd 7-23 24`), upload like the app with full read-back, calendar removed; S4 passed (capture 020).
- 2026-12-15: SPEC-008 closed and deployed: b8 layout verified on three app screens (capture 021); firmware 15 / hardware 2 on the device page; sensors Power Regulator Fill, Calculated Power, PID Value, Watchdog Resets.
- 2026-12-16: SPEC-001 closed and deployed: domain `terma_blue`, Terma Blue name, model check (Repairs warning, read-only for V2 / second class), discovery card with the heater name and Terma icon, Bluetooth MAC on the device page, EN + PL, old panel / pairing script / guides removed, README / info / CHANGELOG rewritten. CI (hassfest, HACS) green on PR #1 after enabling Actions, repo topics and manifest `categories`.
- 2026-12-16: SPEC-002 closed: ESP32 / ESPHome pairing guide (`docs/esphome/README.md`) with the owner's SLZB-06 config; the bond lives only on the pairing ESP32, which stays the proxy; `bluetoothctl` kept as an untested-here alternative; `PAIRING_GUIDE.md` removed.
- 2026-12-17: SPEC-009 closed and deployed: full EN + PL localization (`translation_key` on all 39 entities, ENUM mode / device class sensors, translated errors via `errors.translated`, localized status / schedule / clock texts), `tests/test_translations.py`; owner checked PL and EN.
- 2026-12-17: first release `v0.1.0` (https://github.com/kudlatyamroth/ha_terma_blue/releases/tag/v0.1.0), installed through the HA Marketplace as a custom repository.
