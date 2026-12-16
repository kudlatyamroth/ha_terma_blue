# SPEC-009: Full EN + PL Localization of Entities, States and Exceptions

- **Status:** ✅ Complete (2026-12-17)
- **Date Created:** 2026-12-16
- **Area:** Integration code, Translations
- **Related:** `docs/STATUS.md`, `docs/LESSONS.md`, `docs/specs/001-rebrand-ktx4-and-tooling.md`

---

## 1. Summary & Motivation

An audit of `custom_components/terma_blue/` found that **0 of 39 entity names** currently render
in Polish in Home Assistant:

- `climate.py` (`room_climate`, `element_climate`) and `select.py` (`after_timer`) set both
  `_attr_name` and `_attr_translation_key`; HA's `Entity._name_internal` returns `_attr_name`
  before checking translations, shadowing the Polish names in `translations/pl.json`.
- `sensor.py` sets hardcoded `name="..."` without `translation_key`, leaving all 5 existing
  sensor translations in `pl.json` unused and all 26 sensors English-only.
- The remaining 10 entities across `button.py`, `number.py`, `select.py` (`mode`), and `text.py`
  have no `translation_key` or translation entries.
- `select.mode`, `sensor.operating_mode`, and `sensor.device_class` expose raw snake_case / enum
  strings (`manual_heater`, `error_overheat`, `first`), and `device_clock`, `schedule_target_now`,
  `text.py` (`TOO_LONG`), and `status.py` (`antifreeze` / `error_*`) hardcode English strings.
- All 18 HA exceptions (`HomeAssistantError`, `ServiceValidationError`, `ConfigEntryNotReady`,
  `UpdateFailed`) are hardcoded in English, while `schedule_text.py` leaks Polish tokens (`pn`,
  `g`, `wył`) into English messages and uses a misspelled Polish prefix (`Harmonogram nie zmieniony`).
- Entities that read `self.hass.config.language` in `_update_attrs()` (`climate`, `text`,
  `sensor`) run `_update_attrs()` in `__init__` while `self.hass is None`, so they show English
  after HA startup until the first poll (~5 min later).

This spec brings complete, consistent **EN + PL** localization to all 39 entities, their states,
all user-facing exceptions, and dynamic Python texts, with automated tests guarding translation
parity and completeness. No BLE protocol or write logic changes.

### Owner Decisions (2026-12-16)

- **EN terminology:** `heater` = the whole radiator/device, `element` = the heating element
  (replaces inconsistent `Timer Heater Temperature`, `Heater 50 °C`, etc.).
- **EN casing:** Home Assistant standard **sentence case** (`Room temperature`, `Rated power`).
- **PL room label in `program_lines`:** recommended `pomieszczenie` for consistency with all
  entities and because Terma Blue heaters are commonly installed in bathrooms/toilets (can be
  switched to `pokój` in one place if preferred).

---

## 2. Non-Negotiables Checklist

- [x] Decoding changes: N/A (no protocol or BLE read/write changes).
- [x] Safe writes: N/A (no write changes; existing exception semantics preserved).
- [x] Owner UI check steps written out (section 5).
- [x] Python passes `ruff` + `ty` (`just py-check`) and `just test`.

---

## 3. Affected Files

- `custom_components/terma_blue/strings.json`
- `custom_components/terma_blue/translations/en.json` (kept identical to `strings.json`)
- `custom_components/terma_blue/translations/pl.json`
- `custom_components/terma_blue/entity.py` — `async_added_to_hass()` calls `_update_attrs()`
- `custom_components/terma_blue/climate.py` — drop `_attr_name`, translate exceptions
- `custom_components/terma_blue/select.py` — `translation_key` on both selects, drop `_attr_name`, translate exception
- `custom_components/terma_blue/button.py` — `translation_key`, drop `_attr_name`
- `custom_components/terma_blue/number.py` — `translation_key`, drop `name`
- `custom_components/terma_blue/text.py` — `translation_key`, drop `_attr_name`, localize `TOO_LONG`, map `ScheduleTextError` to translated `ServiceValidationError`
- `custom_components/terma_blue/sensor.py` — `translation_key` on all 26 sensors, drop `name`, `SensorDeviceClass.ENUM` + options on `operating_mode` and `device_class`, localized weekdays in `device_clock` and `slot_label` in `schedule_target_now`
- `custom_components/terma_blue/schedule.py` — `slot_label(slot, language="en")`
- `custom_components/terma_blue/schedule_text.py` — language-aware `h`/`g` suffix in `format_schedule`, `day_index` in `twice` error, `śr` and `pomieszczenie` in `program_lines`
- `custom_components/terma_blue/status.py` — localized `antifreeze` and `error_*`, fix PL `wyłączy się o`
- `custom_components/terma_blue/__init__.py` — translated `ConfigEntryNotReady`
- `custom_components/terma_blue/coordinator.py` — translated `ServiceValidationError` and `UpdateFailed`
- `custom_components/terma_blue/api.py` — translated `HomeAssistantError`, `WriteNotConfirmedError`, `ServiceValidationError`
- `tests/test_translations.py` — new parity & completeness tests for JSON files, entities, options, exceptions
- `tests/test_entities.py`, `tests/test_controls.py`, `tests/test_writes.py`, `tests/test_schedule_entities.py`, `tests/test_schedule_text.py`, `tests/test_status.py` — updated assertions
- `docs/LESSONS.md`, `docs/STATUS.md`

---

## 4. Technical Design

### 4.1 Entity Names — All 39 Entities (`entity.<platform>.<key>.name`)

Every entity removes `_attr_name` / `name="..."` and sets `translation_key`. All `unique_id`
values stay unchanged so existing HA entity registry IDs do not break.

#### `climate` (2) — `climate.py`

| # | `translation_key` | EN | PL |
| :-: | :--- | :--- | :--- |
| 1 | `room_climate` | Room temperature | Temperatura pomieszczenia |
| 2 | `element_climate` | Element temperature | Temperatura grzałki |

`state_attributes.preset_mode.state` unchanged: `manual` (`Manual` / `Ręczny`), `schedule`
(`Schedule` / `Harmonogram`), `timer` (`Timer` / `Timer`).

#### `select` (2) — `select.py`

| # | `translation_key` | EN | PL |
| :-: | :--- | :--- | :--- |
| 3 | `mode` | Mode | Tryb |
| 4 | `after_timer` | After timer | Po timerze |

#### `button` (3) — `button.py`

| # | `translation_key` | EN | PL |
| :-: | :--- | :--- | :--- |
| 5 | `refresh_schedule` | Refresh schedule | Odśwież harmonogram |
| 6 | `stop_timer` | Stop timer | Zatrzymaj timer |
| 7 | `reset_heating_counter` | Reset heating counter | Zeruj licznik grzania |

#### `number` (5) — `number.py`

| # | `translation_key` | EN | PL |
| :-: | :--- | :--- | :--- |
| 8 | `rated_power` | Rated power | Moc znamionowa |
| 9 | `schedule_interval` | Schedule refresh interval | Odświeżanie harmonogramu |
| 10 | `timer_minutes` | Timer duration | Czas trwania timera |
| 11 | `timer_room_temp` | Timer room temperature | Temperatura timera (pomieszczenie) |
| 12 | `timer_element_temp` | Timer element temperature | Temperatura timera (grzałka) |

#### `text` (1) — `text.py`

| # | `translation_key` | EN | PL |
| :-: | :--- | :--- | :--- |
| 13 | `schedule_text` | Schedule | Harmonogram |

#### `sensor` (26) — `sensor.py`

| # | `translation_key` | Category | EN | PL |
| :-: | :--- | :--- | :--- | :--- |
| 14 | `current_room_temperature` | primary | Current room temperature | Aktualna temperatura pomieszczenia |
| 15 | `target_room_temperature` | primary | Target room temperature | Zadana temperatura pomieszczenia |
| 16 | `current_element_temperature` | primary | Current element temperature | Aktualna temperatura grzałki |
| 17 | `target_element_temperature` | primary | Target element temperature | Zadana temperatura grzałki |
| 18 | `operating_mode` | primary (`enum`) | Operating mode | Tryb pracy |
| 19 | `timer_remaining` | primary | Timer remaining | Pozostały czas timera |
| 20 | `heating_time` | primary | Heating time | Czas grzania |
| 21 | `heating_energy` | primary | Energy | Energia |
| 22 | `schedule_target_now` | primary | Schedule target now | Aktualny cel harmonogramu |
| 23 | `schedule_next_change` | primary | Schedule next change | Następna zmiana harmonogramu |
| 24 | `schedule_early_start` | diagnostic | Schedule early start | Wcześniejszy start harmonogramu |
| 25 | `schedule_last_read` | diagnostic | Schedule last read | Ostatni odczyt harmonogramu |
| 26 | `device_clock` | diagnostic | Heater clock | Zegar grzejnika |
| 27 | `device_class` | diagnostic (`enum`) | Device class | Klasa urządzenia |
| 28 | `mode_flag` | diagnostic | Mode bit 7 | Bit 7 trybu |
| 29 | `regulator_fill` | diagnostic | Power regulator fill | Wypełnienie regulatora mocy |
| 30 | `calculated_power` | diagnostic | Calculated power | Obliczona moc |
| 31 | `pid_value` | diagnostic (disabled) | PID value | Wartość PID |
| 32 | `watchdog_resets` | diagnostic (disabled) | Watchdog resets | Resety watchdoga |
| 33 | `raw_room` | diagnostic | Raw room payload | Surowe dane pomieszczenia |
| 34 | `raw_element` | diagnostic | Raw element payload | Surowe dane grzałki |
| 35 | `raw_mode` | diagnostic | Raw mode payload | Surowe dane trybu |
| 36 | `raw_counter` | diagnostic | Raw heating counter payload | Surowe dane licznika grzania |
| 37 | `raw_clock` | diagnostic | Raw clock payload | Surowe dane zegara |
| 38 | `raw_timer` | diagnostic | Raw timer payload | Surowe dane timera |
| 39 | `raw_diagnostic` | diagnostic | Raw diagnostic payload | Surowe dane diagnostyczne |

### 4.2 Enum & Select States

Existing option/state keys stay unchanged for backward compatibility with automations
(`select.mode` keeps `*_heater`, `sensor.operating_mode` keeps `*_element`).

- `operating_mode` sets `device_class=SensorDeviceClass.ENUM` and `options=[m.name.lower() for m in KtxMode]`.
  If an unknown mode byte `unknown_XX` is read, `TermaBlueSensor._update_attrs()` appends it to
  `self._attr_options` (same pattern as `TermaModeSelect`) so HA's enum validation does not raise
  and raw unknown bytes stay visible for captures.
- `device_class` sets `device_class=SensorDeviceClass.ENUM` and `options=["first", "second"]`.

#### `select.mode.state` & `sensor.operating_mode.state`

| Key (`select` / `sensor`) | EN | PL |
| :--- | :--- | :--- |
| `off` | Off | Wyłączony |
| `manual_room` | Manual (room) | Ręczny (pomieszczenie) |
| `manual_heater` / `manual_element` | Manual (element) | Ręczny (grzałka) |
| `schedule_room` | Schedule (room) | Harmonogram (pomieszczenie) |
| `schedule_heater` / `schedule_element` | Schedule (element) | Harmonogram (grzałka) |
| `timer_room` | Timer – turn off (room) | Timer – wyłącz (pomieszczenie) |
| `timer_heater` / `timer_element` | Timer – turn off (element) | Timer – wyłącz (grzałka) |
| `timer_return_room` | Timer – return (room) | Timer – powrót (pomieszczenie) |
| `timer_return_heater` / `timer_return_element` | Timer – return (element) | Timer – powrót (grzałka) |
| `antifreeze` | Antifreeze | Przeciwzamrożeniowy |
| `error_overheat` | Error: overheat | Błąd: przegrzanie |
| `error_thermistor` | Error: temperature sensor | Błąd: czujnik temperatury |
| `error_work_on_dry` | Error: dry run | Błąd: praca na sucho |
| `error_open_co` | Error: open heating circuit | Błąd: otwarty obieg CO |

#### `select.after_timer.state` & `selector.at_end.options`

| Key | EN | PL |
| :--- | :--- | :--- |
| `return_to_previous` | Return to previous mode | Wróć do poprzedniego trybu |
| `turn_off` | Turn off | Wyłącz |

#### `sensor.device_class.state`

| Key | EN | PL |
| :--- | :--- | :--- |
| `first` | Class 1 | Klasa 1 |
| `second` | Class 2 | Klasa 2 |

### 4.3 Exceptions (`exceptions.<key>.message`)

Every HA exception passes **both** a fallback English message (positional arg) **and**
`translation_domain=DOMAIN, translation_key=..., translation_placeholders=...` (all placeholder
values `str`). Rationale: HA's websocket/UI translates using `translation_domain` +
`translation_key` into the browser's language, while `str(err)` still works safely in logs and in
unit tests without a running HA event loop (calling `str(err)` with no positional message outside
HA's event loop raises `async_get_hass called from the wrong thread`).

#### Integration Exceptions (19 keys)

| Key | Location / Class | EN | PL |
| :--- | :--- | :--- | :--- |
| `device_not_found` | `__init__.py` `ConfigEntryNotReady` | Could not find Terma Blue device with address {address}. | Nie znaleziono urządzenia Terma Blue o adresie {address}. |
| `unable_to_connect` | `__init__.py` `ConfigEntryNotReady` | Unable to connect to the heater: {error} | Nie można połączyć się z grzejnikiem: {error} |
| `communication_error` | `coordinator.py` `UpdateFailed` | Error communicating with the heater: {error} | Błąd komunikacji z grzejnikiem: {error} |
| `read_only_heater` | `coordinator.py` `ServiceValidationError` | Writes are not supported for this heater yet (V2 firmware or class-2 device). See the README, section "Help add your heater". | Zapis do tego grzejnika nie jest jeszcze obsługiwany (oprogramowanie V2 lub urządzenie klasy 2). Zobacz README, sekcja „Help add your heater”. |
| `no_timer_running` | `coordinator.py` `ServiceValidationError` | No timer is running. | Żaden timer nie jest uruchomiony. |
| `whole_degrees_only` | `climate.py` `ServiceValidationError` | Use whole degrees only, got {temperature} °C. | Podaj pełne stopnie, otrzymano {temperature} °C. |
| `unknown_preset` | `climate.py` `ServiceValidationError` | Unknown preset: {preset}. | Nieznany tryb predefiniowany: {preset}. |
| `temperature_out_of_range` | `climate.py` `ServiceValidationError` | Temperature must be between {min} and {max} °C. | Temperatura musi mieścić się w zakresie {min}–{max} °C. |
| `mode_not_selectable` | `select.py` `ServiceValidationError` | Mode {mode} cannot be selected directly. | Trybu {mode} nie można wybrać ręcznie. |
| `heater_error_mode` | `api.py` `HomeAssistantError` | Heater reports {mode}; only turning it off is allowed. | Grzejnik zgłasza błąd ({mode}); dozwolone jest tylko wyłączenie. |
| `write_not_confirmed` | `api.py` `WriteNotConfirmedError` | Heater did not confirm the write: {details}. | Grzejnik nie potwierdził zapisu: {details}. |
| `write_failed` | `api.py` `HomeAssistantError` | Write to the heater failed: {error} | Zapis do grzejnika nie powiódł się: {error} |
| `room_temp_wrong_mode` | `api.py` `HomeAssistantError` | Room temperature can only be set in a room mode. | Temperaturę pomieszczenia można ustawić tylko w trybie pomieszczenia. |
| `element_temp_wrong_mode` | `api.py` `HomeAssistantError` | Element temperature can only be set in an element mode. | Temperaturę grzałki można ustawić tylko w trybie grzałki. |
| `schedule_mode_temp_blocked` | `api.py` `ServiceValidationError` | Temperature cannot be changed while a schedule mode is running; switch to manual mode or start a timer instead. | Nie można zmienić temperatury w trybie harmonogramu; przełącz na tryb ręczny albo uruchom timer. |
| `schedule_not_read` | `api.py` `HomeAssistantError` | Read the schedule from the heater before changing it. | Najpierw odczytaj harmonogram z grzejnika, zanim go zmienisz. |
| `schedule_readback_failed` | `api.py` `WriteNotConfirmedError` | Heater did not confirm the schedule: read-back failed. | Grzejnik nie potwierdził harmonogramu: nieudany odczyt kontrolny. |
| `schedule_not_confirmed` | `api.py` `WriteNotConfirmedError` | Heater did not confirm the schedule (wrote {wrote}, read {read}). | Grzejnik nie potwierdził harmonogramu (zapisano {wrote}, odczytano {read}). |
| `schedule_upload_failed` | `api.py` `HomeAssistantError` | Schedule upload failed: {error} | Wysyłanie harmonogramu nie powiodło się: {error} |

#### Schedule Text Validation Exceptions (11 keys)

`schedule_text.py` stays pure (no HA imports). `ScheduleTextError` keeps `key`, `where`, `value`,
and optional `day_index: int | None` for `twice` so day names format in the active language.
`text.py` converts `ScheduleTextError` into `ServiceValidationError` with
`translation_key=f"schedule_{err.key}"` and English fallback `f"Schedule not changed: {err.message('en')}"`.

| Key | EN | PL |
| :--- | :--- | :--- |
| `schedule_time` | Schedule not changed: {where} {value}: only full or half hours, 0–24. | Nie zmieniono harmonogramu: {where} {value}: tylko pełne godziny lub połówki, 0–24. |
| `schedule_day` | Schedule not changed: {where}: unknown day (use mo tu we th fr sa su). | Nie zmieniono harmonogramu: {where}: nieznany dzień (użyj pn wt sr cz pt sb nd). |
| `schedule_day_order` | Schedule not changed: {where}: a day range must go forward (Monday first). | Nie zmieniono harmonogramu: {where}: zakres dni musi iść do przodu (od poniedziałku). |
| `schedule_heater` | Schedule not changed: {where} {value}: element temperature must be 30–60 °C. | Nie zmieniono harmonogramu: {where} {value}: temperatura grzałki musi wynosić 30–60 °C. |
| `schedule_room` | Schedule not changed: {where} {value}: room temperature must be 15–30 °C (for element, add h, e.g. 45h). | Nie zmieniono harmonogramu: {where} {value}: temperatura pomieszczenia musi wynosić 15–30 °C (dla grzałki dodaj g, np. 45g). |
| `schedule_empty` | Schedule not changed: empty schedule; enter "off" for no heating at all. | Nie zmieniono harmonogramu: pusty harmonogram; wpisz „wył”, aby wyłączyć grzanie na cały tydzień. |
| `schedule_twice` | Schedule not changed: {where}: day {value} is listed twice. | Nie zmieniono harmonogramu: {where}: dzień {value} wpisany dwa razy. |
| `schedule_no_blocks` | Schedule not changed: {where}: no time blocks (e.g. {where} 7-22 24). | Nie zmieniono harmonogramu: {where}: brak godzin i temperatury (np. {where} 7-22 24). |
| `schedule_block` | Schedule not changed: {where} {value}: expected FROM-TO TEMP, e.g. 7-22 24. | Nie zmieniono harmonogramu: {where} {value}: oczekiwano OD-DO TEMP, np. 7-22 24. |
| `schedule_backwards` | Schedule not changed: {where} {value}: start must be before end (split at midnight). | Nie zmieniono harmonogramu: {where} {value}: początek musi być przed końcem (podziel o północy). |
| `schedule_overlap` | Schedule not changed: {where} {value}: blocks overlap. | Nie zmieniono harmonogramu: {where} {value}: bloki nachodzą na siebie. |

### 4.4 Dynamic Python Texts & Startup Language Fix

1. **`entity.py`:** add `TermaEntity._language(self) -> str` (`self.hass.config.language if self.hass is not None else "en"`) and override `async_added_to_hass(self)` to call `await super().async_added_to_hass()` followed by `self._update_attrs()`. This guarantees Polish dynamic values (`status`, `Schedule`, `device_clock`, `schedule_target_now`) render in Polish immediately on startup.
2. **`sensor.py`:**
   - `WEEKDAYS = {"en": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"), "pl": ("pn", "wt", "śr", "cz", "pt", "sb", "nd")}` used by `device_clock`.
   - `schedule_target_now` passes entity language to `slot_label(slot, language)`.
3. **`schedule.py`:** `slot_label(slot: Slot, language: str = "en") -> str`:
   - EN: `Off`, `Room {t} °C`, `Element {t} °C`
   - PL: `Wyłączony`, `Pomieszczenie {t} °C`, `Grzałka {t} °C`
4. **`schedule_text.py`:**
   - `format_schedule(days, language)` appends `g` for PL and `h` for EN (parser still accepts both `g` and `h`).
   - `program_lines(days, language)` uses `("pn", "wt", "śr", "cz", "pt", "sb", "nd")` and `pomieszczenie` for PL (`format_schedule` keeps ASCII `sr` for easier typing, while `DAY_ALIASES` still accepts `śr` and `so`).
   - `ScheduleTextError("twice", days_text, day_index=min(repeated))` resolves day name in the requested language (`mo..su` for EN, `pn..nd` for PL).
   - `ERRORS` updated to match section 4.3 (no Polish leaks in EN messages).
5. **`text.py`:** localize `TOO_LONG` (`"Too long, see the program attribute"` / `"Za długi, zobacz atrybut program"`).
6. **`status.py`:**
   - PL `timer_off`: `", wyłączy się o {at}"`.
   - Map `antifreeze` and `error_*` in `TEXTS` (same labels as section 4.2) instead of returning `mode.name.lower()`.

### 4.5 Copy Fixes in Existing Sections (`strings.json` / `en.json` / `pl.json`)

- `config.step.bluetooth_confirm.description`: EN `setup` → `set up`.
- `options.step.init.data_description`:
  - `rated_power`: add unit `(default 200 W)` / `(domyślnie 200 W)`.
  - `schedule_interval`: add unit `(default 72 h)` / `(domyślnie 72 h)`; PL `Refresh Schedule` → `Odśwież harmonogram`; PL `Odczyt trwa około 2 sekund (w tym czasie grzejnik jest zajęty).`.
- `services.start_timer`:
  - EN `description`: `Heat for a set number of minutes. ...`
  - PL `description`: `Grzanie przez podaną liczbę minut. Termostat pomieszczenia uruchamia timer pomieszczenia (15–30 °C), a termostat grzałki — timer grzałki (30–60 °C).`
  - PL `minutes.description`: `Czas trwania timera, 1–240 minut.`
  - PL `at_end.description`: `Co grzejnik ma zrobić po zakończeniu timera.`
- `issues`:
  - `support_untested` PL: `Integracja jest testowana tylko z grzejnikiem Terma KTX 4 Blue. ...`
  - `support_read_only` EN: `class-2 device` (was `second-class device`), PL: `urządzenie klasy 2` (was `urządzenie drugiej klasy`).

---

## 5. Owner Verification Steps (after Step 3)

No BLE hardware measurements needed; UI check on the live HA instance after deploy:

| # | Check in Home Assistant | Expected |
| :-: | :--- | :--- |
| 1 | Device page in **Polish** (after HA restart, before waiting 5 min) | All 39 entities (controls, sensors, configuration, diagnostics) have Polish names; `Tryb`, `Tryb pracy`, `Po timerze`, `Klasa urządzenia` show Polish state labels; `Harmonogram` and climate `status` start in Polish right away. |
| 2 | Trigger a validation error (e.g., press `Zatrzymaj timer` with no timer running, or enter invalid schedule text like `xx 7-22 24`) | Error banner appears in Polish. |
| 3 | Switch user profile language to **English** and reload device page | All 39 entities and states appear in English sentence case, using `element` for heating element and `heater` for the device. |

---

## 6. Verification Plan

- [x] `just py-check` (ruff + ty clean)
- [x] `just test` (336 tests, including new `tests/test_translations.py`: `strings.json == en.json`, full EN/PL key & placeholder parity, every entity `translation_key` and enum/select option covered, every exception `translation_key` covered)
- [x] hassfest + HACS (CI) (owner, 2026-12-17)
- [x] Deployed to HA (`just deploy`), owner checks table in section 5 (2026-12-17: 1 OK, 2 errors in Polish, 3 UI in English; Python-built texts follow the HA system language, not the profile, as expected)

---

## 7. Step-by-Step Checklist

- [x] **Step 1:** (2026-12-17, 321 tests; JSON built from the section 4 tables; also EN "Refresh Schedule button" → "Refresh schedule button" in the options text for sentence case; entities still use their hardcoded names until step 2) Update `strings.json`, `translations/en.json`, `translations/pl.json` with all 39 entity translations, enum/select states, 30 exception messages, and copy fixes; add `tests/test_translations.py` for JSON parity and structure.
- [x] **Step 2:** (2026-12-17, 325 tests; `TermaEntity` sets `translation_key = key` for all 39 (every key already equals its translation key), so the per-class keys in climate / select were dropped; `_language()` moved from `text.py` to `entity.py`, climate uses it; tests build all 39 live entities, check no hardcoded name, every option translated, and an unknown mode byte stays a valid enum option) Wire `translation_key` across all 6 entity platforms (`climate.py`, `select.py`, `button.py`, `number.py`, `text.py`, `sensor.py`), remove shadowing `_attr_name`/`name`, add `SensorDeviceClass.ENUM` + options on `operating_mode` and `device_class`, add `async_added_to_hass()` refresh and `_language()` in `entity.py`, extend `tests/test_translations.py` to cover all live entities and enum/select options.
- [x] **Step 3:** (2026-12-17, 336 tests; one helper `errors.translated(cls, key, **placeholders)` builds every error, the English fallback is read from `translations/en.json`, so the code holds no second copy; `sensor.TermaSensorDescription.text_fn` for the two language-dependent sensors; EN program lines say `element` (owner terminology), EN text field writes `45h`; tests: every exception key raised in code, `schedule_text.ERRORS` == translations, status labels == mode states; owner: icons still shown after step 2) Wire translated exceptions (`translation_domain`, `translation_key`, `translation_placeholders` + English fallback) across `__init__.py`, `coordinator.py`, `climate.py`, `select.py`, `api.py`, `text.py`; update dynamic Python texts (`status.py`, `sensor.py`, `schedule.py`, `schedule_text.py`, `text.py`); update unit tests and verify all exception keys in `tests/test_translations.py`.
- [x] **Step 4:** (2026-12-17) Full verification (`just py-check`, `just test`), deploy to HA for owner UI check (section 5), update `docs/LESSONS.md`, `docs/STATUS.md`, and complete Retro.

---

## 8. Retro

- **Obstacles:** translated names were shadowed by `_attr_name` / `name=`; Python-built texts
  started in English; errors with only a translation key break `str(err)` outside HA; ENUM sensors
  reject unknown values; 30 error texts and the schedule validation texts had to stay in sync.
- **Root cause & solution:** `TermaEntity` sets `translation_key = key` (all keys already matched);
  `async_added_to_hass()` recomputes with the real language; `errors.translated()` takes the EN
  fallback from `en.json`, so there is one copy; unknown ENUM values are appended to the options;
  `tests/test_translations.py` (live entities, options, raised keys, schedule texts, status labels)
  guards the sync. Owner check passed.
- **Known limit:** Python-built texts (status, schedule text, clock, program) use the HA system
  language, not the user's profile language.
- **Entries added to `docs/LESSONS.md`:** translation shadowing, startup language, translated
  errors need an English message, ENUM options.
