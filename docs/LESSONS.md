# Lessons Learned & Pitfalls

Curated knowledge base. Add an entry whenever something non-obvious cost time.

Format: **Title** — *Symptom* → *Root Cause* → *Rule / Fix* (with date and spec).

---

## 1. BLE Connection & Pairing

- **`bluetoothctl` pairing does not work for KTX 4 (2026-12-08)**
  - *Symptom:* pairing from the Linux host with `bluetoothctl` (the method in the inherited MOA docs) failed.
  - *Root Cause:* not yet known.
  - *Rule / Fix:* use the ESP32 / ESPHome path (`docs/esphome/ktx4-pairing.yaml`, SPEC-002); do not send users to `bluetoothctl` first.

- **KTX 4 only asks for the passkey when a protected characteristic is read (2026-12-08, SPEC-002)**
  - *Symptom:* an ESPHome `ble_client` connected, but no pairing / passkey request happened.
  - *Root Cause:* pairing is triggered by the device on access to an encrypted characteristic, not on connect.
  - *Rule / Fix:* during pairing keep a `ble_client` sensor reading `d97352b1`, use `io_capability: keyboard_only`, reply passkey `123456`, force `ESP_BLE_SEC_ENCRYPT_MITM` in `on_connect`. Success shows as `'Terma KTX4 Pairing Trigger' >> 0` in DEBUG logs. Remove the `ble_client` blocks afterwards before enabling the HA integration.

- **KTX 4 accepts only one BLE connection at a time (2026-12-08, SPEC-002)**
  - *Symptom:* with the pairing `ble_client` still in the ESP32 config, the HA integration could not connect.
  - *Root Cause:* the heater allows a single connection; ESPHome `ble_client` holds it permanently.
  - *Rule / Fix:* after pairing remove `ble_client` from the ESP32 and leave only the Bluetooth proxy. The integration must connect, do its work and disconnect (no persistent connection), and anything else talking to the heater (BlueLine app, a second proxy) will block it.

- **The bond lives only on the pairing ESP32 (2026-12-16, SPEC-002)**
  - *Symptom:* a second Bluetooth adapter on the HA host never connected to the heater; the ESP32 that paired always did, also after a reflash.
  - *Root Cause:* the bond keys are stored on the adapter that paired (ESP32 NVS, kept across "Install"); other adapters have none, so encryption fails.
  - *Rule / Fix:* the pairing ESP32 must stay the proxy HA uses for the heater; tell users so, and keep it in range rather than adding adapters.

- **`pair()` on every connection is required through the ESPHome proxy (2026-12-15)**
  - *Symptom:* after removing `client.pair()` from each connection (to match the apps, which pair only once) every HA read failed; reverted.
  - *Root Cause:* a phone encrypts the link with its stored bond by itself; through the ESPHome Bluetooth proxy the ESP32 encrypts only when asked, and `pair()` is that request (with an existing bond it just encrypts).
  - *Rule / Fix:* keep `pair()` before every operation; the comment in `api.py` says so. Do not copy connection behaviour from the phone apps to the proxy path.

## 2. Protocol Decoding

- **Inherited MOA decoder gives wrong KTX 4 values (2026-12-08)**
  - *Symptom:* HA shows wrong temperatures / modes for KTX 4.
  - *Root Cause:* the decoder assumes the MOA layout (`<H` / 10, modes `0x20/0x21`); KTX 4 differs in a way not yet measured.
  - *Rule / Fix:* trust only fields marked `verified` in `docs/protocol/KTX4_BLE.md`; follow the capture loop in the `ble-protocol-decoding` skill.

- **KTX 4 temperatures are big-endian; MOA code read them little-endian (2026-12-09, capture 001)**
  - *Symptom:* HA showed 6067.2 °C / 6144.0 °C for a room set to 24 °C.
  - *Root Cause:* bytes `00 ED 00 F0` decoded as `uint16 LE`; big-endian gives 23.7 / 24.0 °C.
  - *Rule / Fix:* decode `uint16 BE / 10`. Old LE debug logs are lossless — rebuild raw bytes as `value*10` → 2 bytes LE.

- **The official app is a protocol source, but its read code has bugs (2026-12-10)**
  - *Context:* the BlueLine app reads temperatures as `hi*255 + lo` and rounds to whole degrees, while it writes standard big-endian `value*10`. The gist copied the read bug.
  - *Rule:* trust the app's **write** encoders and enums; check its **read** decoders against captures. Rules fully defined by the app are `verified (app)` in `KTX4_BLE.md` (owner decision 2026-12-10): implement them without waiting for captures, keep a raw diagnostic sensor, and capture only when HA disagrees with the device.

- **Key icons from the manual are lost in the PDF text (2026-12-10, SPEC-006)**
  - *Symptom:* the agent named "the timer key" for the heating counter from the extracted text, which only says "press and hold the key [icon]"; the same key also starts a timer (short press) and resets the counter (long hold).
  - *Rule / Fix:* check key icons by rendering the PDF page (Read with `pages`), not from extracted text; in owner instructions spell out short press / hold / long hold effects. Counter = TIMER key (pp. 16–18).

- **Do not fix a counter's step size from two samples (2026-12-10, captures 010/011)**
  - *Symptom:* two polls with +300 each were read as "+60 per minute"; a longer history showed only 0 / +300 steps (the device stores heating time in 300 s chunks).
  - *Rule / Fix:* for counters, collect a history with both busy and idle periods before choosing the resolution; also b4 is 8 bytes although the app writes 4 to reset it.

- **The app does not validate schedule read frames (2026-12-10, SPEC-005 A2)**
  - *Symptom:* the spec assumed read frames carry `55 n 22 … crc` like upload frames and planned to reject bad CRCs.
  - *Root Cause:* the app only slices bytes 3–12 of each read frame; the read-frame layout was never confirmed by the app.
  - *Rule / Fix:* read the app's *read* path, not only its encoder, before making a check strict; log mismatches and rely on value-range checks until a capture confirms the layout. It paid off: read frames start with `0xDD`, not the upload header `0x55` (capture 012); a strict check would have rejected the first real read.

## 3. Home Assistant Integration

- **Settings in the options flow are hard to find; mirror them as config entities (2026-12-10, SPEC-005)**
  - *Symptom:* the owner struggled to find Settings → Devices & services → integration → Configure.
  - *Rule / Fix:* expose user-tunable options also as `number` entities with `EntityCategory.CONFIG` (device page → Configuration) that write `entry.options` via `async_update_entry` and apply the value to the running coordinator; no reload needed. Keep min/max in both places and state the range in the field description.

- **Debug logging does not need a restart**
  - *Rule:* Settings → Devices & services → integration → ⋮ → Enable debug logging, or action `logger.set_level`.

- **While HA is connected, the BlueLine phone app cannot connect**
  - *Rule:* for captures that need the app, temporarily disable the integration entry (no restart), then re-enable it.

_(empty)_

- **HA 2026.12 entity API: `current_temperature` / `target_temperature` are `Final` (2026-12-09, SPEC-003)**
  - *Symptom:* ty: "Cannot override `ClimateEntity.current_temperature`", also `_attr_temperature_unit`; property overrides of `hvac_mode`, `native_value` flagged as invalid.
  - *Root Cause:* HA moved climate to `native_*` attributes (old names deprecated until 2027.11) and its base properties are `cached_property`.
  - *Rule / Fix:* never override entity properties; set `_attr_native_*`, `_attr_hvac_mode`, `_attr_native_value` in `_update_attrs()` called from `__init__` and `_handle_coordinator_update` (`entity.py` → `TermaEntity`).

- **HA config flows use `probatio`, not `voluptuous` (HA 2026.12)**
  - *Rule / Fix:* `probatio.Schema` / `Required` / `In`, return type `ConfigFlowResult`. Minimum HA in `hacs.json` is `2026.12.0`.

- **Entity description subclasses must be `@dataclass(frozen=True, kw_only=True)`**
  - *Rule / Fix:* HA's `EntityDescription` is frozen; required fields (e.g. `value_fn`) need `kw_only=True`.

- **ruff `RUF012` vs ty on `_attr_hvac_modes`**
  - *Symptom:* ruff wants `ClassVar` for a mutable class attribute, ty rejects `ClassVar` overriding HA's instance attribute.
  - *Rule / Fix:* assign mutable `_attr_*` lists in `__init__`.

## 4. Tooling

- **`just deploy`: `/config` belongs to root, the SSH add-on user does not (2026-12-10)**
  - *Symptom:* `rm: can't remove '/config/custom_components/terma_moa_blue/…': Permission denied`.
  - *Root Cause:* the SSH add-on logs in as `hassio` (uid 1000); the integration files were owned by `root`.
  - *Rule / Fix:* remote commands run through `sudo -n` (passwordless for `wheel`), BusyBox `tar -o` so files stay `root`-owned.
  - *Also:* `ha core restart` over a non-interactive SSH command fails with `unauthorized: missing or invalid API token`; `SUPERVISOR_TOKEN` comes from `/etc/profile.d/homeassistant.sh`, so run it as `bash -lc 'ha core restart'` (not via `sudo`).

- **Python version: one source in `pyproject.toml` (owner decision 2026-12-09, SPEC-003)**
  - *Context:* `uv sync` may build `.venv` on any installed Python satisfying `requires-python = ">=3.14.2"` (e.g. 3.15).
  - *Rule:* no `.python-version`. Compatibility with HA's minimum is kept by `[tool.ruff] target-version = "py314"` and `[tool.ty.environment] python-version = "3.14"`; bump all three together when HA raises its minimum.

- **Importing the integration package in tests pulls in Home Assistant's bluetooth stack (2026-12-09, SPEC-003)**
  - *Symptom:* `from custom_components.terma_moa_blue.protocol import …` failed with `ModuleNotFoundError: aiousbwatcher`.
  - *Root Cause:* importing a submodule runs the package `__init__.py`, which imports `homeassistant.components.bluetooth` → `usb` → optional deps not in the `homeassistant` wheel.
  - *First attempt (rejected):* importing `protocol` as a top-level module via pytest `pythonpath` + ty `extra-paths`. ty then treated every file in the integration as top-level, and relative imports (`from .const import …`) stopped resolving.
  - *Rule / Fix:* add the `requirements` of HA's `bluetooth`, `usb` and `hassio` components (`aiousbwatcher`, `serialx`, `habluetooth`, `bluetooth-*`, `dbus-fast`, `aiohasupervisor`) to the dev group. Tests import the real package. If a new HA release breaks the import, the missing module name tells which requirement to add.

- **New ruff defaults are broader than the classic `E`/`F` set (ruff 0.17)**
  - *Symptom:* a plain `[tool.ruff]` config reported `BLE001` (blind `except Exception`) and `RUF012`.
  - *Rule / Fix:* treat them as real findings; fix in the file's own spec step instead of disabling rules.

- **A read-back right after a mode write can show the old target (2026-12-13, SPEC-007 W4)**
  - *Symptom:* after b3 ← schedule room, HA showed "Room 45 °C" (the mirrored element target) until the next poll.
  - *Root Cause:* the heater updates b1/b2 to the schedule block target some time after the mode write; the read-back 1 s later still had the old value (capture 016).
  - *Rule / Fix:* confirm a mode by read-back, but do not trust the target right after a mode switch; values outside the kind's setpoint range are not shown as a setpoint.

- **A setpoint written in a schedule mode is only a short override (2026-12-13, SPEC-007 W3b)**
  - *Symptom:* the heater accepted 25 °C in schedule room mode (read-back and app diagnostics showed 25), then went back to 24 °C ~20 min later although the block ran to 23:00 and nothing else wrote.
  - *Root Cause:* the firmware re-applies the program at the next 30-min slot or full hour (not distinguished yet, capture 017).
  - *Rule / Fix:* a read-back proves a write was accepted, not that it lasts; for anything that may be overridden, check a few polls later. HA rejects setpoints in schedule modes; use the timer for a temporary change.

- **A tile card shows an empty preset when `preset_modes` changes later (2026-12-14, SPEC-007 step 3b)**
  - *Symptom:* the "Timer" preset (listed only while a timer ran) showed an icon with no name on the owner's card.
  - *Root Cause:* the card's preset feature stores the list of presets when it is added; a preset added later is unknown to it.
  - *Rule / Fix:* keep `preset_modes` (and other option lists) constant; make every listed option do something instead of appearing only in some states.

- **A sudden drop of the heating counter is a reset by another client (2026-12-14, capture 019)**
  - *Symptom:* counter A fell from ~55296 to 600 and counter B changed between captures 011 and 014; it looked like a firmware glitch.
  - *Root Cause:* a reset copies A into B and zeroes A; the new app (or a key hold) had reset it.
  - *Rule / Fix:* before calling a value jump a glitch, check whether another field holds the old value; note which other clients (apps, keys) touched the device in between.

- **Read back the whole upload when the protocol is known only from the app (2026-12-15, SPEC-005 S4)**
  - *Symptom:* the schedule upload (notification-driven packets) had no capture; a wrong guess could leave a broken program in the heater unnoticed.
  - *Root Cause:* the app sends packets on request and never reads the schedule back, so its code proves the request flow but not the result.
  - *Rule / Fix:* after a multi-packet write, read the full data back and compare byte by byte; log the previous value first so it can be restored by hand. Capture 020 passed on the first try and verified the notification format at the same time.

- **The heater can hold a dead Bluetooth connection (2026-12-15, capture 021)**
  - *Symptom:* the heater showed an active Bluetooth connection, but neither HA nor the app could connect.
  - *Root Cause:* unknown (only one connection at a time; a client that went away without disconnecting is likely).
  - *Rule / Fix:* a short power cycle frees it; A survives, but counter B resets to 0 and b8 14–15 counts up, so note power cycles in captures before reading anything into those fields.

- **An app screen can show an old read (2026-12-15, SPEC-008 capture 021)**
  - *Symptom:* the app's diagnostics screen did not match the heater state (heating, but power 0 and target 0.0 °C).
  - *Root Cause:* the app shows its last b8 read; its raw frame equalled the HA read from the night before, when the app was last connected.
  - *Rule / Fix:* before using app values as reference, compare the raw frame on the screen with the HA log of the same minute; a stale screen is still a valid pair (frame ↔ values) for the time it was read.

- **blutter for Dart 3.13 apps needs a patch; read the PR diff (2026-12-15)**
  - *Symptom:* blutter failed on the new app (`_kDartVmSnapshotData` missing; Dart 3.13 has one `_kDartSnapshotData/Text` snapshot).
  - *Root Cause:* Dart 3.13 dropped the VM snapshot; upstream PR #229 adds the single-snapshot path but, made on an old file, also reverted the #217 fix.
  - *Rule / Fix:* apply #229 on current main and restore #217 (local branch `dart313` in `local/tools/blutter`); always read a third-party PR diff before building it. The Dart fetch is a sparse clone, the build takes minutes.


- **Discovery card shows the domain and no icon (2026-12-16)**
  - *Symptom:* the HA discovery card showed `terma_blue` and "icon not available".
  - *Root Cause:* the flow set no `title_placeholders` and strings had no `flow_title`; custom integrations are not in the brands CDN.
  - *Rule / Fix:* set `self.context["title_placeholders"]` in the discovery step + `"flow_title": "{name}"` in strings/translations; ship icons in `custom_components/terma_blue/brand/` (`icon.png`, `dark_icon.png`, `@2x`), served locally since HA 2026.x.

- **Entity IDs carry the area prefix (2026-12-16, SPEC-001)**
  - *Symptom:* README examples used `climate.ktx4_blue_terma_…`; the owner's entities are `climate.ubikacja_ktx4_blue_terma_…`.
  - *Root Cause:* current HA builds the entity ID from area + device name + entity name.
  - *Rule / Fix:* docs give example IDs "with no area" and tell users to copy theirs from the device page.

- **Upstream changelog is incomplete (2026-12-16, SPEC-001)**
  - *Symptom:* CHANGELOG stopped at 1.0.14, but the code had the global BT lock and polling jitter.
  - *Root Cause:* upstream 1.0.15–1.0.20 (@Orfin2) were committed without changelog entries.
  - *Rule / Fix:* before writing credits or "Changed" entries, check `git log -S` for who added the code, not only the changelog.

- **HACS validation needs GitHub topics; Actions do not run on a fresh fork (2026-12-16, SPEC-001)**
  - *Symptom:* no workflow ran on the pushed branch; once they ran, HACS failed with "The repository has no valid topics" and warned about missing manifest `categories`.
  - *Root Cause:* workflows of a fork register only on a push after Actions are enabled; HACS checks the GitHub repo topics (repo setting, not a file) and HA manifests now carry `categories`.
  - *Rule / Fix:* push again after enabling Actions; set repo topics (e.g. `home-assistant`, `hacs`, `hacs-integration`); manifest `"categories": ["climate.thermostats_heating"]`.

- **`_attr_name` / description `name` hide the translated entity name (2026-12-17, SPEC-009)**
  - *Symptom:* `pl.json` had Polish names, yet every entity showed English in a Polish HA.
  - *Root Cause:* HA returns `_attr_name` before it looks at `translation_key`; sensors had `name=` and no `translation_key` at all.
  - *Rule / Fix:* `TermaEntity` sets `translation_key = key`; never set `_attr_name` or `name=`; `tests/test_translations.py` builds all entities and fails on a hardcoded name or an untranslated option.

- **Texts built in Python start in English (2026-12-17, SPEC-009)**
  - *Symptom:* status, schedule text and clock showed English after a restart until the first poll (~5 min).
  - *Root Cause:* `_update_attrs()` runs in `__init__`, when `self.hass` is still `None`, so the language falls back to `en`.
  - *Rule / Fix:* `TermaEntity.async_added_to_hass()` calls `_update_attrs()` again; read the language only through `TermaEntity._language()`.

- **Translated HA errors need an English message too (2026-12-17, SPEC-009)**
  - *Symptom:* an error with only `translation_key` fails on `str(err)` outside the HA event loop (`async_get_hass called from the wrong thread`), e.g. in unit tests and some log paths.
  - *Rule / Fix:* build every error with `errors.translated(cls, key, **placeholders)`: it passes the EN text from `translations/en.json` as the message plus `translation_domain` / `translation_key` / `translation_placeholders`.

- **ENUM sensors reject values outside `options` (2026-12-17, SPEC-009)**
  - *Symptom:* risk: an unknown mode byte (`unknown_15`) would make the `operating_mode` ENUM sensor raise.
  - *Rule / Fix:* `TermaBlueSensor._update_attrs()` appends an unknown value to `_attr_options`, so raw bytes stay visible for captures.

- **Commitizen incremental changelog ignores Keep-a-Changelog headings (2026-12-17, SPEC-004)**
  - *Symptom:* a dry-run `cz bump --changelog` rebuilt the whole 0.1.0 section from git history above the hand-written one.
  - *Root Cause:* the incremental parser does not read `## [0.1.0] - 2026-12-17` as a version, so it finds no latest release.
  - *Rule / Fix:* release headings use the commitizen form `## v0.1.0 (2026-12-17)`; test bumps in a scratch clone (`git clone . <scratch>`), never in the repo.

- **No pip in CI: `commitizen-action` is replaced by plain `uv run` (2026-12-17, SPEC-004)**
  - *Symptom:* the official `commitizen-tools/commitizen-action` runs `pip install commitizen` in its Docker image; the owner allows only uv / uvx.
  - *Rule / Fix:* `astral-sh/setup-uv` (pinned full version: v10 has no moving major tag) + `uv run --locked --only-group release cz …`; commitizen lives in its own `release` group so CI does not install Home Assistant; `version_provider = "uv"` bumps `uv.lock` too.

- **Pushes made with `GITHUB_TOKEN` start no workflow (2026-12-17, SPEC-004)**
  - *Symptom:* the bot's `bump:` commit and tag have no HACS / hassfest run of their own.
  - *Rule / Fix:* this is what stops the release loop; for "successful action" links (e.g. the hacs/default PR) use the runs of the merge commit just before the bump.

- **A release version cannot be forced by hand after the bot bump (2026-12-17, SPEC-004)**
  - *Symptom:* `cz bump 1.0.0` on a `main` that ends on the tagged bump commit exits 3 ("No commits found"), so a `workflow_dispatch` "release 1.0.0" button cannot work.
  - *Rule / Fix:* choose the version in the PR with a `Release-As: X.Y.Z` footer; `release.yml` reads it from the commits since the last tag and passes it to `cz bump`.
