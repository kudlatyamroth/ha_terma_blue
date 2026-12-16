# SPEC-004: `runtime_data` and the v0.1.0 release

- **Status:** In Progress (steps 1–2 done 2026-12-17)
- **Date Created:** 2026-12-16
- **Area:** Integration code, Tooling, Docs
- **Related:** `PLAN.md` stage 4, `docs/STATUS.md`, PR #1 (`feature/rebrand-to-ktx` → `main`)

---

## 1. Summary & Motivation

SPEC-001 and SPEC-002 are closed and CI is green. Before the first release, one HA
modernization is left: the coordinator still lives in `hass.data[DOMAIN][entry_id]`, while
current HA stores per-entry objects in `entry.runtime_data` (typed, cleaned up by HA on unload).
Then the fork gets its first release, `v0.1.0`, so it can be installed through HACS instead of
`just deploy`.

PLAN stage 4 items and where they stand:

| Item | State |
| :--- | :--- |
| `ConfigFlowResult` instead of `FlowResult` | done (already in `config_flow.py`) |
| `entry.runtime_data` instead of `hass.data` | **this spec** |
| `client.pair()` handling after SPEC-002 | decided: keep `pair()` before every operation (LESSONS 2026-12-15); nothing to do |
| Config flow / coordinator tests | config flow tests exist (`tests/test_config_flow.py`); coordinator paths covered by `test_controls.py` / `test_writes.py`; nothing new here |
| Poll interval, notify instead of polling | **out of scope**: needs hardware research (does the KTX 4 send notifications?), own spec later |
| Release `v0.1.0` | **this spec** |

## 2. Non-Negotiables Checklist

- [x] No decoding changes.
- [x] No new BLE writes.
- [x] Owner measurement steps written out (section 5).
- [ ] Python passes `ruff` + `ty` (`just py-check`).

## 3. Affected Files

- `custom_components/terma_blue/coordinator.py`: `type TermaBlueConfigEntry = ConfigEntry[TermaBlueCoordinator]`
- `custom_components/terma_blue/__init__.py`: `entry.runtime_data = coordinator`; unload without `hass.data`
- `button.py`, `climate.py`, `number.py`, `select.py`, `sensor.py`, `text.py`:
  `coordinator = entry.runtime_data`, entry typed as `TermaBlueConfigEntry`
- `tests/`: adjust if a test reads `hass.data`
- `pyproject.toml`: `name = "terma-blue"`, `version = "0.1.0"` (today `terma-ktx4-blue` / `1.1.0`,
  out of sync with `manifest.json` `0.1.0`)
- `CHANGELOG.md`: `## [0.1.0] - <release date>`
- `docs/STATUS.md`, `docs/LESSONS.md`, `PLAN.md`

## 4. Technical Design

### Code
- `coordinator.py`: `type TermaBlueConfigEntry = ConfigEntry[TermaBlueCoordinator]` (PEP 695,
  Python 3.14).
- `async_setup_entry(hass, entry: TermaBlueConfigEntry)`: `entry.runtime_data = coordinator`
  instead of `hass.data.setdefault(...)`.
- `async_unload_entry`: on success `await entry.runtime_data.async_shutdown()`; no `pop`.
- Platforms: `coordinator = entry.runtime_data`.
- `DOMAIN` stays for identifiers, services and storage keys.
- Behaviour unchanged; existing tests must pass unchanged except where they touch `hass.data`.

### Versioning
- New domain and repo, so `0.1.0` does not clash with the upstream `1.0.x` releases
  (SPEC-001 decision). `manifest.json` already says `0.1.0`; `pyproject.toml` follows.
- Tag `v0.1.0` on `main` after PR #1 is merged. HACS shows releases, so the GitHub release
  is what users install.

### Release
- Release notes = the `0.1.0` section of `CHANGELOG.md` (I prepare the text; the owner creates the
  tag and release on GitHub: Releases → Draft a new release → tag `v0.1.0` on `main`).
- No release workflow / zip: HACS downloads the tagged source (YAGNI until needed).

## 5. Owner Measurements Needed

| # | Do | Record |
| :--- | :--- | :--- |
| 1 | After step 1: `just deploy`, then on the integration page **Reload** the heater entry once | Entities come back, no error in the log (paste any `terma_blue` error) |
| 2 | Merge PR #1 into `main` | — |
| 3 | Create the release `v0.1.0` (notes from step 3) | Link to the release |
| 4 | HACS → Terma Blue (custom repository already added, or add it) → Download `v0.1.0` → restart HA | Integration page shows version 0.1.0; heater still works; the existing entry and entities are kept |

## 6. Verification Plan

- [ ] `just py-check`
- [ ] `just test`
- [ ] hassfest + HACS (CI)
- [x] Owner: reload works after `runtime_data` (measurement 1, 2026-12-17)
- [ ] Owner: HACS install of `v0.1.0` works (measurement 4)

## 7. Step-by-Step Checklist

- [x] **Step 1:** (2026-12-17, 336 tests unchanged; `TermaBlueConfigEntry` in `coordinator.py`, no `hass.data` left; owner: reload works, entities come back) `runtime_data` migration (code + tests); stop for measurement 1.
- [x] **Step 2:** (2026-12-17; `terma-blue` 0.1.0, description no longer KTX-4-only, `uv.lock` updated offline) `pyproject.toml` name / version; CHANGELOG date placeholder stays until the
      release.
- [ ] **Step 3:** Release notes text + owner instructions (measurements 2–4); set the CHANGELOG
      date when the owner creates the release.
- [ ] **Step 4:** Full verification, LESSONS + STATUS + PLAN update.

## 8. Retro

- **Obstacles:**
- **Root cause & solution:**
- **Entries added to `docs/LESSONS.md`:**
