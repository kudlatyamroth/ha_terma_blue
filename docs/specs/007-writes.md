# SPEC-007: Writes — on/off, mode, setpoint, timer, counter reset, clock sync

- **Status:** ✅ Complete (2026-12-14)
- **Date Created:** 2026-12-10
- **Area:** Protocol, Integration code
- **Related:** `docs/protocol/APP_ANALYSIS.md`, `docs/protocol/KTX4_BLE.md`, SPEC-003/006 (reads),
  SPEC-005 phase C (schedule upload, after this spec)

---

## 1. Summary & Motivation

Since SPEC-003 the integration only reads; every control in HA raises "Control is disabled". All
matching reads are now verified (b1–b3 by captures, b4–b6 by captures / app), so HA can control the
heater like the BlueLine app: on/off, manual or schedule mode, setpoint, timer, heating-counter reset
and clock sync.

This is the first spec that changes the heater's state. Every write follows the app's exact byte
sequence, is read back and compared, and is logged in hex.

## 2. Non-Negotiables Checklist

- [ ] Payloads and order of writes = the app (`verified (app)`, section 4); no invented sequences.
- [ ] Every write: log payload hex → read back → log read-back hex → compare; a mismatch raises a
      `HomeAssistantError` with both hex values and triggers a refresh.
- [ ] Setpoints clamped and validated: room 15–30 °C, heater 30–60 °C, **whole degrees** (the app
      writes whole degrees only); timer 1–240 min.
- [ ] No writes while the heater reports an error mode (16–19), except "off".
- [ ] Writes share the BLE lock and connection logic with reads (one connection at a time).
- [ ] Encoders are pure (`protocol.py`) with tests; `just py-check` clean.
- [ ] Owner checks each write type once on the device (section 5) before the spec closes.

## 3. Affected Files

- `protocol.py`: `encode_mode`, `encode_temperature`, `encode_timer`, `encode_clock`,
  `COUNTER_RESET`, `MANUAL_MODES`, `SCHEDULE_MODES`, `timer_mode(target, at_end)`.
- `api.py`: remove `WRITES_DISABLED`; `_write_verified(client, char, payload, check)`;
  `set_mode`, `set_mode_with_temperature`, `set_temperature`, `start_timer`, `reset_counter`;
  clock sync inside the poll.
- `climate.py`: HVAC off/heat and target temperature write; step 1 °C.
- `select.py` (new): "Mode" — off / manual room / manual heater / schedule room / schedule heater.
- `button.py`: "Stop Timer", "Reset Heating Counter".
- `coordinator.py`: Store for "mode before timer" (and, for variant C, "return to schedule at").
- `services.yaml`, `__init__.py`: action `terma_moa_blue.start_timer`.
- `strings.json`, `translations/en.json`; tests; `docs/protocol/KTX4_BLE.md` (Writes table).

## 4. Technical Design

### Payloads (all `verified (app)`, `APP_ANALYSIS.md` + app classes named below)

| Write | Char | Payload |
| :--- | :--- | :--- |
| Mode | b3 | 1 byte, mode number (`encodeOperatingMode`) |
| Setpoint | b1 (room) / b2 (heater) | `°C × 10` as 4-byte big-endian: 30 °C → `00 00 01 2c` (`encodeTemperature`) |
| Timer | b6 | `00 mm` (`encodeTimerTime`), 1–240 min |
| Heating counter reset | b4 | `00 00 00 00` (`ResetPower`) |
| Clock | b5 | `[weekday 1=Mon..7=Sun, hour, minute]` (`ReadBasicParams.writeDate`) |

### Sequences (order as in the app)

| Action | Sequence | App class |
| :--- | :--- | :--- |
| Mode only (off, schedule, manual keeping the stored setpoint) | b3 ← mode → wait 1 s → read b3, b1, b2 | `SetMode` |
| Mode + setpoint (turn on, change setpoint) | b3 ← mode → b1/b2 ← setpoint (of the mode's target) → read back | `WriteBasicParams` |
| Timer | b1/b2 ← setpoint → b3 ← mode `1`–`4` → b6 ← `00 mm` → read back | `SetTimer` |
| Counter reset | b4 ← `00 00 00 00` → read back b4 | `ResetPower` |
| Clock sync | read b5 → if it differs from HA local time → b5 ← now | `ReadBasicParams.syncDate` |

Read-back checks: b3 `& 0x7F` = the written mode; target bytes 2–3 of b1/b2 = the written setpoint
(only for the active target; the other one mirrors it, captures 002/008); b6 byte 0 = minutes (±1,
the countdown may tick); b4 bytes 0–3 = 0; b5 = written value (±1 min).

### Entities and behaviour

- **Climate "Room" / "Element"** (existing):
  - HVAC **Heat** → manual mode of that kind (`5` room / `6` heater) with the entity's last known
    setpoint (or the minimum if none), via mode + setpoint. The last setpoint of each kind survives
    an HA restart (state attribute `last_setpoint`, `RestoreEntity`; owner request 2026-12-13).
  - HVAC **Off** → mode `0`.
  - **Set temperature only on the active kind (Q1):** the entity whose kind (room / heater) is not
    active drops `TARGET_TEMPERATURE` from its supported features, so HA hides the setpoint
    control; a call through an action still raises "Element temperature can only be set in a
    heater mode" (and the same for room).
  - **Manual or timer mode active:** write the setpoint to its characteristic.
  - **Schedule mode active (Q3):** see "Setpoint during the schedule" below.
  - Step 1 °C (whole degrees, like the app).
  - **Presets `manual` / `schedule` (owner request 2026-12-13, step 2b):** the thermostat card's
    "Preset modes" feature switches the mode of this kind. Current preset: `manual` / `schedule`
    when that mode of this kind runs, none otherwise (off, timer, the other kind, errors).
    `manual` → mode + setpoint like Heat; `schedule` → mode only; the running preset writes nothing.
    Preset `timer` (always listed: the card stores the preset list when the feature is added)
    starts a timer of this kind with the timer settings; shown while a timer of this kind runs.
  - **Timer settings (owner request 2026-12-14, step 3b)** on the device page (Configuration):
    numbers "Timer Duration" (1–240 min, default 60), "Timer Room Temperature" (15–30, 22),
    "Timer Heater Temperature" (30–60, 45), select "After Timer" (return_to_previous default |
    turn_off). Kept with restore state (not in the options form). `start_timer` fields are
    optional and default to them.
  - **Attribute `status` (owner request 2026-12-14, step 3b)** for a tile card's `state_content`:
    `24 °C do 22:00`, `wył. do 07:00`, `22 °C, wyłączy o 20:31` / `…, powrót o 20:31`, `45 °C`,
    `Wyłączony`; no mode name, the preset shows it (shortened for phones, owner) (Polish if HA's language is Polish, else
    English). Schedule value and change time from the cached schedule; timer end = read time +
    b6 minutes (±1 min, earlier estimate kept). No mm:ss countdown (a state per second would fill
    the recorder; b6 has whole minutes).
  - **Extra read** 15 s after the timer end and 30 s after a schedule change, so the card follows
    without waiting for the next poll.
- **Select "Mode"**: `off`, `manual_room`, `manual_heater`, `schedule_room`, `schedule_heater`;
  shows timer / antifreeze / error modes as read-only current state (option list shows them only
  while active). Selecting writes the mode only (the heater keeps its stored setpoint).
- **Action `terma_moa_blue.start_timer`** (entity action on the climate entities, step 3): the
  targeted entity picks room or heater (instead of a `target` field); `minutes` 1–240,
  `temperature` (that entity's range, whole degrees), `at_end` turn_off (modes `1`/`2`) |
  return_to_previous (modes `3`/`4`).
- **Remember the mode before a timer (Q2):** `start_timer` first stores the current mode and its
  setpoint (Store, survives a restart). **Button "Stop Timer"** restores that mode + setpoint
  (mode + setpoint sequence). A timer not started from HA (app, local key) has no stored mode →
  Stop Timer turns the heater off and says so in the log. The stored mode is cleared when the
  timer ends by itself (mode no longer a timer mode at a poll).
- **Button "Reset Heating Counter"** (`EntityCategory.CONFIG`): b4 ← zeros. The Energy sensor is
  `TOTAL_INCREASING`, so HA treats it as a meter reset (no negative energy).
- **Clock sync (Q4: always on, like the app)**: on every poll, after reading b5; tolerance ±1 min
  (a poll can straddle a minute). Covers DST changes. Logged at info level when it writes.

### Setpoint during the schedule (Q3)
Unknown how the heater treats a setpoint written while a schedule mode runs → measurement W3b
first:
- **B (preferred, if the heater supports it):** write the setpoint only, keep the schedule mode;
  the heater holds it until the next block and returns to the program itself.
- **C (if B does not work):** HA switches to the manual mode with the new setpoint, stores "return
  to schedule at <next change>" (Store, survives a restart), and at that time writes the schedule
  mode back. HA shows a notification "The heater returns to the schedule at 22:00". Option
  "Return to schedule automatically" (default on); off = stays manual until changed by hand.
- **W3b result (capture 017):** B does not hold: the heater drops the setpoint after ≤ ~30 min
  inside the same block.
- **Chosen: A (owner 2026-12-13):** no setpoint write in a schedule mode. HA rejects it with
  "The temperature cannot be changed while the schedule is running; switch to a manual mode
  first" (`ServiceValidationError`). A temporary change is the timer's job (step 3).

### Errors
A failed or mismatched write raises `HomeAssistantError` ("Heater did not confirm …, wrote …, read
…"); the coordinator refreshes either way so the UI shows the real state.

## 5. Owner Checks

| # | Step | Do in HA | Check on the heater / in the app |
| :--- | :--- | :--- | :--- |
| W1 ✅ | 2 | Room climate → Off, then Heat | heater off / on in manual room, app shows it (2026-12-13, capture 014) |
| W2 ✅ | 2 | Room climate setpoint 22 → 23 °C | app shows 23 °C |
| W3 ✅ | 2 | Element climate → Heat, setpoint 45 °C | app: manual heater 45 °C |
| W3b ✅ | 2 | in a schedule mode during a block, write setpoint +1 °C **without** changing the mode (a test button/action in the debug build) | does b1/b2 target change? what does the app show? what happens at the next block boundary? → accepted, but back to the program by the next slot / full hour (21:39 → 22:01), capture 017 |
| W4 ✅ | 2 | Mode select → schedule room | app: schedule mode, program unchanged |
| W5 ✅ | 3 | from manual heater 45 °C: `start_timer` 5 min room 22 °C, turn off; Stop Timer | app shows the timer; after Stop: manual heater 45 °C again |
| W5b ✅ | 3 | `start_timer` 2 min, let it end by itself | heater off at the end (turn-off timer) |
| W5c ✅ | 3b | tile card with `state_content: status`; schedule mode, then `start_timer` 2 min turn off | card shows `24 °C do …`, then `22 °C, wyłączy o HH:MM`, and `Wyłączony` ~15 s after the end without waiting for a poll |
| W5d ✅ | 3b | device page: Timer Duration 2, Timer Room Temperature 22, After Timer = Turn off; room card preset Timer | timer room 22 °C 2 min starts, card shows Timer with its name; heater off at the end |
| W6 ✅ | 4 | Reset Heating Counter (only if you accept losing the current count) | Heating Time → 0 |
| W7 ✅ | 4 | nothing (clock sync runs by itself) | log line only if the clock was off; clock still matches |

Each check: if HA and the app disagree, send the debug log lines with `Write … / read back …`.

## 6. Verification Plan

- [x] `just py-check`, `just test` (271 tests; encoders, sequences on a fake client incl. mismatch and BLE
      error, entity → api mapping, clock tolerance)
- [x] W1–W7 on the device
- [x] `KTX4_BLE.md` Writes table: each write `verified` after its owner check (modes `2`–`4`, `8` stay verified (app); `1` used in W5)

## 7. Step-by-Step Checklist

- [x] **Step 1:** (2026-12-13; 228 tests, entities unchanged, nothing to deploy) encoders + sequences in `protocol.py`; `_write_verified` in `api.py`; tests with a
      fake client. No entity changes yet.
- [x] **Step 2:** (2026-12-13; W1–W4 captures 014, 016; W3b capture 017) climate on/off + setpoint (active kind only), mode select, schedule-mode setpoint
      rejected + W3b test hook; deploy; W1–W4, W3b.
- [x] **Step 2b:** (2026-12-13, 243 tests) variant A: W3b test button removed, schedule-mode setpoint
      stays rejected with a clearer message; the climate hides its slider in schedule modes; climate presets manual / schedule (owner).
- [x] **Step 3:** (2026-12-14, 256 tests; W5, W5b capture 018; read-only Timer preset) `start_timer` action (stores the previous mode) + Stop Timer button; deploy; W5, W5b.
- [x] **Step 3b:** (2026-12-14, 269 tests; W5c: read at 22:00:30, target `00 00`, status `wył. do 07:00`; W5d) `status` attribute + extra read at timer end / schedule change; Timer preset starts a timer from the timer settings; deploy; W5c, W5d.
- [x] **Step 4:** (2026-12-14, 271 tests; W6, W7 capture 019; sync only when b5 was read, a failed sync logs a warning and keeps the poll) Reset Heating Counter button + clock sync; deploy; W6, W7.
- [x] **Step 5:** (2026-12-14) LESSONS + STATUS, close; unblocks SPEC-005 phase C.

## 8. Owner Decisions (2026-12-10)

- **Q1 — setpoint on the inactive entity:** not allowed. The inactive entity hides its setpoint
  control; an action call raises an error ("heater temperature only in a heater mode").
- **Q2 — Stop Timer:** return to the mode (and setpoint) active before the timer; `start_timer`
  stores it persistently. Unknown previous mode (timer started elsewhere) → off.
- **Q3 — setpoint in a schedule mode:** test variant B (W3b); if the heater does not hold it until
  the next block by itself, variant C (HA returns to the schedule at the next change, stored,
  notification, option "Return to schedule automatically"). **Result:** B fails (017); owner chose
  A — reject the setpoint in schedule modes (2026-12-13).
- **Q4 — clock sync:** always on, like the app.

## 9. Retro

- **Obstacles:** variant B for a schedule-mode setpoint failed (W3b); a stale target right after a
  mode switch (W4); the Timer preset showed an empty name on the owner's card; poll tests started
  writing once the poll synced the clock.
- **Root cause & solution:** the heater re-applies the program at the next slot / hour → variant A
  (reject, hide the slider); out-of-range targets are not shown; the card stores the preset list
  when the feature is added → `timer` is always listed and starts a timer from settings; poll
  tests pin HA time to the fake heater clock.
- **Found on the way:** counter B = counter A at the last reset; b8 28–31 and 42–43 decoded; b6
  byte 1 = timer length.
- **Entries added to `docs/LESSONS.md`:** read-back after a mode switch (W4), schedule-mode
  setpoint is a short override (W3b), fixed `preset_modes` for the tile card, a sudden counter
  drop is a reset by another client.
