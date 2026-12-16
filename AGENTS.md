# Agent Harness & Guidelines for Terma Blue

**Terma Blue** (domain `terma_blue`, repo `kudlatyamroth/ha_terma_blue`) is a Home Assistant custom
integration (HACS) for Terma Blue electric heating elements over Bluetooth Low Energy, developed
and tested with the **Terma KTX 4 Blue**. It is a fork of `johnfromul/terma_moa_blue`,
rebranded to Terma Blue in SPEC-001 (see `PLAN.md`).

This file is the always-in-context router. Keep context lean: read only the docs and skills
relevant to the current task.

---

## 1. Hard Non-Negotiables

1. **Spec-First Workflow (SDD):** for anything beyond a trivial fix, create or update
   `docs/specs/NNN-<slug>.md` from `docs/specs/TEMPLATE.md` and wait for explicit owner approval
   before writing implementation code. Execute one checklist step per turn, then stop with a
   summary and a proposed commit message.
2. **Protocol Spec Is the Source of Truth:** every byte layout, scale, offset and mode value lives
   in `docs/protocol/KTX4_BLE.md` with a status (`unverified` / `hypothesis` / `verified`).
   Decoder code must match it; never change decoding without first updating the protocol spec and
   adding a test fixture backed by a capture or by an example from the app source.
3. **Evidence, Not Guesses:** a field becomes `verified` when backed by **either** at least two
   captures in `docs/protocol/captures/` (raw hex + reference values from the device/app/thermometer)
   **or** the official BlueLine app source (`docs/protocol/APP_ANALYSIS.md`) that fully defines the
   rule (owner decision 2026-12-10). Write the evidence next to the status. When a capture
   contradicts the app, the capture wins (the app's read code has bugs, e.g. `hi*255+lo`).
   Something the app does not define (e.g. the b4 layout) still needs captures. Never present a
   hypothesis as fact.
4. **Safe Writes:** do not add or change BLE writes until the matching reads are `verified`.
   Every write does a read-back and logs hex. Respect the element temperature limits from the
   protocol spec.
5. **Owner Has the Hardware:** the agent cannot talk to the device. When a step needs a
   measurement, write exactly what the owner must do and record, then stop and wait for results.
6. **Continuous Learning:** before starting, read `docs/STATUS.md` and `docs/LESSONS.md`.
   Before closing, add new pitfalls to `docs/LESSONS.md` and update `docs/STATUS.md`.
7. **Python Quality Gate:** every Python file written or edited passes `ruff check --fix`,
   `ruff format`, a clean `ruff check`, and `ty check` with no diagnostics (`just py-check` once
   SPEC-001 adds it). Target the Python version in `pyproject.toml`.
8. **Command Runner:** prefer `just` recipes (`just --list`) over raw commands.

---

## 2. Context Router

| Task | Docs | Skill |
| :--- | :--- | :--- |
| Starting or closing any task | `docs/STATUS.md`, `docs/LESSONS.md`, `docs/specs/TEMPLATE.md` | `.agents/skills/spec-driven-workflow/SKILL.md` |
| Roadmap | `PLAN.md` | — |
| Decoding BLE values, captures, protocol changes | `docs/protocol/KTX4_BLE.md`, `docs/protocol/captures/` | `.agents/skills/ble-protocol-decoding/SKILL.md` |
| Connecting / pairing via ESP32 | `docs/esphome/` (SPEC-002), `PAIRING_GUIDE.md` | — |

Skills live in `.agents/skills/`; `.claude/skills` is a symlink to it.

---

## 3. Codebase Map

- `custom_components/terma_blue/` (was `terma_moa_blue/` before SPEC-001)
  - `api.py` — BLE transport (bleak + bleak-retry-connector), global serial lock, read/write of characteristics. Decoding is inline today; SPEC-003 moves it to `protocol.py`.
  - `const.py` — domain, GATT UUIDs, temperature limits, `OperatingMode`.
  - `coordinator.py` — `DataUpdateCoordinator`, polling with jitter.
  - `climate.py` — two climate entities (room / element).
  - `sensor.py` — temperature and mode sensors.
  - `config_flow.py` — Bluetooth discovery + manual pick.
  - `manifest.json`, `strings.json`, `translations/`.
- `docs/` — status, lessons, specs, protocol spec and captures.
- `.github/workflows/` — HACS and hassfest validation.
