# SPEC-001: Rebrand MOA → Terma Blue (KTX 4 tested) + Python tooling

- **Status:** Approved (owner, 2026-12-15)
- **Date Created:** 2026-12-08
- **Area:** Integration code, Docs, Tooling
- **Related:** `PLAN.md` stage 1, `docs/STATUS.md`

---

## 1. Summary & Motivation

The repo is a fork of `johnfromul/terma_moa_blue`. Everything still says "MOA Blue": domain,
class names, manifest, Bluetooth matcher, docs, translations. This spec renames the integration to
`terma_blue`, removes the parts we do not need, and adds the Python quality tooling. BLE
logic and decoding do **not** change here (that is SPEC-003).

Owner decisions (2026-12-08):
- Domain `terma_ktx4_blue` — replaced on 2026-12-15 by `terma_blue` (below).
- Remove `HA_custom_thermostat_panel/` (built-in HA cards are enough).
- Translations: English + Polish only; others welcome as contributions.

Owner decisions (2026-12-15):
- Discover Terma heaters by MAC prefix as well as by name, and warn about models other than KTX 4
  (decompiled new app, `APP_ANALYSIS.md`): tested only with KTX 4 Blue; MOA should work in theory.
- README gets a large warning for everyone: tested only with KTX 4 Blue.
- **Domain `terma_blue`** (generic, other Terma Blue heaters may follow from the app source).
- V2 heaters and second-class devices: **read-only** (writes refused with a clear message) until
  someone with such a heater sends logs; V2 decoding itself is a later spec.
- README explains what we need to add a model: HA debug log, app diagnostics screenshots (with
  the raw frame), Android Bluetooth HCI snoop log of the app.

## 2. Non-Negotiables Checklist

- [x] No decoding changes (SPEC-003 owns them).
- [x] No new BLE writes.
- [ ] Python passes `ruff` + `ty` (`just py-check`).

## 3. Affected Files

- New: `pyproject.toml`, `justfile`, `.gitignore` (add `.venv/`, `.idea/`, caches).
- Renamed: `custom_components/terma_moa_blue/` → `custom_components/terma_blue/`.
- Modified: `const.py`, `api.py`, `coordinator.py`, `climate.py`, `sensor.py`, `config_flow.py`,
  `__init__.py`, `manifest.json`, `strings.json`, `translations/en.json`, `.icons/README.md`.
- New: `translations/pl.json`.
- Removed: `translations/cs.json`, `HA_custom_thermostat_panel/`, `pair_terma.sh`.
- Docs: `README.md`, `info.md`, `hacs.json`, `CHANGELOG.md`, `PAIRING_GUIDE.md`.
  `INSTALL.md`, `QUICKSTART.md`, `EXAMPLES.md` overlap heavily with README → merged into README
  and removed.

## 4. Technical Design

### Tooling
- `pyproject.toml`: `requires-python` = Python version required by the current Home Assistant
  release (checked in step 1); `[tool.ruff] target-version`, `[tool.ty.environment] python-version`
  set to match. Dev deps via `uv`: `homeassistant` (so `ty` can resolve imports), `bleak`,
  `bleak-retry-connector`, `pytest`.
- `justfile`: `py-check` (ruff fix + format, then ruff check + format check + ty), `py-check check`
  (report only), `test` (pytest; tests arrive in SPEC-003).

### Domain
- `terma_blue` (owner, 2026-12-15). A domain rename breaks existing installs (entities and
  config entries must be added again), so it is done once, here. HA domains carry no `ha_`
  prefix; the GitHub repo may be renamed (e.g. `ha_terma_blue`) by the owner — the manifest URLs
  follow whatever the repo is called at step 3.

### Code
- `DOMAIN = "terma_blue"`; classes `TermaMoaBlue*` → `TermaBlue*`
  (`TermaBlueDevice`, `TermaBlueCoordinator`, `TermaBlueClimate`, `TermaBlueSensor`).
- `device_info(coordinator)` (exists): `model` from the advertised name (e.g. `KTX4 Blue TERMA` →
  "KTX 4 Blue"), "Terma Blue heater" when unknown.
- Czech comments → English. Default titles: the advertised name, else `"Terma Blue"`.

### manifest.json
- `domain`, `name: "Terma Blue"`, `codeowners: ["@kudlatyamroth"]`,
  `documentation` / `issue_tracker` → the repo URL at step 3,
  `loggers: ["custom_components.terma_blue"]`, `version: "0.1.0"`.
- `bluetooth` matcher: `local_name: "KTX4*"` and `local_name: "KTX 4*"` instead of
  `local_name: "MOA Blue*"` (advertised name is `KTX4 Blue TERMA`; owner rule: a name containing
  `KTX4` or `KTX 4` is our device). `config_flow.py` manual pick uses the same rule
  (`"KTX4" in name or "KTX 4" in name`, case-insensitive).
- **Other Terma heaters:** HA's manifest matcher cannot match an address prefix (only name,
  service UUID, manufacturer data), so automatic discovery stays name-based (`KTX4*`, `KTX 4*`,
  `MOA*`). The manual pick in `config_flow.py` also lists devices whose address starts with
  `CC:22:37:1` (the new app's scan filter) or that advertise the service `d97352b0`.
  The MAC prefix does not tell the model.

### Model check and warnings
- After the first poll, a Repairs issue (`homeassistant.helpers.issue_registry`, severity
  warning, not fixable, one per entry) when the heater is not the tested kind. Signals (app source,
  `APP_ANALYSIS.md`):
  - advertised name without `KTX4` / `KTX 4` → "tested only with KTX 4 Blue; MOA Blue should work
    in theory, not confirmed";
  - V2 heater (service `D97302C1-D19E-11E2-9E96-0800200C9A66` present) or **second device
    class** (b8 byte 0 low nibble `0xF`; heater target 0–100, not °C) → stronger text: "this
    heater uses a protocol variant the integration does not support; values or writes may be
    wrong".
- Untested name only (e.g. MOA Blue, V1, first class): writes stay enabled, warning only.
- **V2 or second class: read-only.** Every write (mode, setpoint, timer, counter reset, clock
  sync, schedule upload) raises `ServiceValidationError` ("not supported for this heater yet,
  see README"); the poll skips the clock sync. Readings use the V1 decoding and may be wrong; the
  Repairs text says so.
- EN + PL texts in `strings.json` / translations.
- Tests: issue created / not created for name, V2 service and device class; writes refused for
  V2 / second class, allowed for KTX 4.

### Docs
- **README warning at the top** (GitHub `> [!WARNING]` block): tested only with Terma KTX 4 Blue
  (V1 protocol, first device class); MOA Blue should work in theory but is not confirmed; other
  Terma Blue heaters (SOA, SKT4, V2 models) are untested and may not work; V2 and second-class
  heaters are read-only. The same text in `info.md` (HACS).
- **README "Help add your heater"**: what to send in an issue —
  1. HA debug log (`logger: logs: custom_components.terma_blue: debug`) with a few polls;
  2. app diagnostics screenshots (Terma Blue app → heater → Diagnostics, the whole screen with the
     "raw frame"), in two states (heating / not heating), with the time;
  3. Android Bluetooth HCI snoop log (Developer options → "Enable Bluetooth HCI snoop log",
     Bluetooth off/on, use the app, then a bug report from Developer options), if possible;
  4. model, advertised name, what works and what does not.
  Close the app before HA polls (one connection at a time).
- README rewritten for KTX 4; credits to the original author kept; pairing section only points to
  `PAIRING_GUIDE.md` (rewritten in SPEC-002).
- `CHANGELOG.md`: new `0.1.0` fork section on top; MOA history kept under "Upstream history".
- Credits: `CREDITS.md` (added 2026-12-09) is the single place for thanks (johnfromul, the KTX4
  gist, HA forum thread). README gets a short "Credits" section linking to it; `info.md` too.
- `LICENSE`: keep `Copyright (c) 2026 johnfromul` (required by MIT) and add a line for the fork's
  changes.

## 5. Owner Measurements Needed

None (advertised name known: `KTX4 Blue TERMA`).

## 6. Verification Plan

- [x] `just py-check` clean (2026-12-16, 311 tests pass)
- [x] `grep -rni moa` only hits the fork origin / upstream history / credits, MOA as an untested model (discovery, warning, tests) and `PAIRING_GUIDE.md` (SPEC-002 rewrites it)
- [ ] hassfest + HACS green in CI (2026-12-16: Actions started after the next push; hassfest green; HACS failed only on missing GitHub repo topics → owner adds them; manifest `categories` added for the HACS warning)
- [x] Owner: integration installs in HA under the new domain and the device is found
- [x] Owner: no Repairs issue for the KTX 4 (tested kind)

## 7. Step-by-Step Checklist

- [x] **Step 1:** (2026-12-15: `.gitignore` already covered `.venv`, `.idea` user files, caches and `local/`; added `/Screenshot_*`; whole `.idea/` ignored and untracked, each developer sets the interpreter) ~~Tooling~~ moved to SPEC-003 step 1; here only `.gitignore` and the `.idea/` switch to the Python interpreter from `.venv`.
- [x] **Step 2:** (2026-12-15, 302 tests; manifest `domain` / `loggers` changed here too, HA needs them to match the directory) Rename directory, domain, classes, `device_info` helper, comments to English.
      Also update `custom_components.terma_moa_blue` imports in `tests/`.
- [x] **Step 0:** owner chose the domain `terma_blue` (2026-12-15).
- [x] **Step 3:** (2026-12-16, 302 tests; repo `kudlatyamroth/ha_terma_blue`; `strings.json` = `en.json` now, it lacked the entity and service texts; `pl.json` already existed) `manifest.json`, `hacs.json`, `strings.json`, `en.json`, new `pl.json`, remove `cs.json`.
- [x] **Step 3b:** (2026-12-16, 311 tests; owner verified on HA: discovery card with the device name + Terma icon from `brand/`, device page KTX 4 Blue / fw 15 / hw 2, no Repairs issue, writes and clock sync work; `protocol.support_level` + `model_name`, V2 seen from the GATT services of each connection, issue `support_<entry>`, writes refused in `coordinator.async_write`, clock sync skipped) manual pick by MAC prefix / service; model check + Repairs issue; read-only for V2 / second class; tests.
- [x] **Step 4:** (2026-12-16; README took the still-valid bits: two-thermostat card with current entity IDs, troubleshooting "not in the list" / "already configured" / "unable to connect" (one connection, PAIRING_GUIDE), multiple heaters; old bluetoothctl steps and MOA examples dropped, README rewrite in step 5) Remove `HA_custom_thermostat_panel/`, `pair_terma.sh`; merge INSTALL / QUICKSTART /
      EXAMPLES into README.
- [x] **Step 5:** (2026-12-16; README from the code: features, warning, pairing → ESPHome yaml + PAIRING_GUIDE, examples with current entity IDs, Help add your heater; info.md short with the same warning; CHANGELOG 0.1.0 + upstream history (1.0.15–1.0.20 by @Orfin2 noted, upstream "Unreleased" wish list dropped); LICENSE fork line; CREDITS thanks @Orfin2) Rewrite `README.md`, `info.md`, `CHANGELOG.md`; untested-models warning at the top, "Help add your heater" section.
- [x] **Step 6:** (2026-12-16; py-check + 311 tests; leftover `.icons/` with the MOA logo note removed, `brand/` replaces it; AGENTS intro updated; CI left to the owner) Full verification, LESSONS + STATUS update.

## 8. Retro

- **Obstacles:** a domain rename breaks existing installs; HA cannot match discovery by MAC prefix;
  V2 / second-class heaters cannot be tested here; the discovery card showed the raw domain and no
  icon; the upstream docs were MOA-only and partly wrong (bluetoothctl pairing, LE temperatures).
- **Root cause & solution:** rename done once (`terma_blue`, chosen to cover other Terma Blue
  heaters); discovery by name, manual pick by MAC prefix / service; model check from the name,
  GATT services and b8 device class → Repairs warning, read-only for V2 / second class;
  `flow_title` + local `brand/` icons; README / info / CHANGELOG rewritten from the code, the old
  guides and panel removed. Verified on the owner's HA (2026-12-16).
- **Entries added to `docs/LESSONS.md`:** discovery card domain / icon (`flow_title`, `brand/`);
  entity IDs carry the area prefix; upstream changelog is incomplete (read git log for credits).
