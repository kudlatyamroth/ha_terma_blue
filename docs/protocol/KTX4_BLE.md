# Terma KTX 4 Blue — BLE Protocol Spec

Single source of truth for how the device encodes data. Code in `protocol.py` (SPEC-003) must
match this file. Every field has a status:

- `unverified` — inherited from MOA Blue or seen once, not checked on KTX 4.
- `hypothesis` — a concrete decoding rule proposed from captures, not yet confirmed.
- `verified` — confirmed by at least two captures with different values, **or** `verified (app)`:
  fully defined by the official BlueLine app source (`APP_ANALYSIS.md`; owner decision
  2026-12-10). Captures win over the app when they disagree.

## Device

| Property | Value | Status | Evidence |
| :--- | :--- | :--- | :--- |
| Advertised name | `KTX4 Blue TERMA` (match `KTX4` / `KTX 4`) | verified | owner, 2026-12-08 |
| MAC prefix | `CC:22:37` (Terma OUI; app filters on it) | verified (app) | `APP_ANALYSIS.md` |
| Pairing | passkey `123456`, MITM encryption, triggered by reading `d97352b1`; pairing mode = hold power 3–5 s (BT LED blinks slowly) | verified | owner, 2026-12-08, `docs/esphome/ktx4-pairing.yaml` |
| Connections | only **one** BLE connection at a time | verified | owner, 2026-12-08 |
| Firmware | ? | unverified | |

## GATT Services & Characteristics

Fill from a full GATT dump (SPEC-003, step 3a). The MOA values below are the starting point.

| UUID | Props | Len | Meaning | Status |
| :--- | :--- | :--- | :--- | :--- |
| `d97352b0-d19e-11e2-9e96-0800200c9a66` | service | — | Terma service (MOA) | unverified |
| `d97352b1-…` | read (write unverified) | 4 | Room temp `[cur_hi, cur_lo, tgt_hi, tgt_lo]` | verified (length + layout, 001–005) |
| `d97352b2-…` | read (write unverified) | 4 | Element temp `[cur_hi, cur_lo, tgt_hi, tgt_lo]` | verified (length + layout, 001–005) |
| `d97352b3-…` | read (write unverified) | **1** | Mode `[mode]` (MOA code assumed 4 bytes) | verified length (005, first direct read) |
| `d97352b4-…` | read, write | **8** (read, 010); app resets with 4 × `00` | Heating-time counter (app: POWER_CONSUMPTION) | verified bytes 0–3 (010, 011) |
| `d97352b5-…` | read, write | 3 (app) | Clock `[weekday, hour, minute]` | verified (app) |
| `d97352b6-…` | read, write | 2 (010) | Timer; write `[0x00, minutes]` | verified (app) |
| `d97352b7-…` | read, write | 1 (app) | Schedule early start in minutes | verified (app) |
| `d97352b8-…` | read | 44 (010) | Diagnostic; byte 0 = device class; layout in Field Decoding | verified (015, 021) |
| `d973f2e0-b19e-11e2-9e96-0800200c9a66` | service | — | Data transfer (schedule) | verified (app) |
| `d973f2e1-…` | write, notify | 5 / 15 | RECEIVE_DATA: read requests `BB n 22 crc`; upload notifications `AA <next n> 22 crc`, end `AA 00 00 crc` | **verified** (app + 020) |
| `d973f2e2-…` | read, write | 15 | SEND_DATA: read frames `DD n 22 <10 slots> crc` (012); upload frames `55 n 22 …` | read: verified (012, 013); upload: **verified** (020) |

## Field Decoding

| Field | Char | Bytes | Rule | Range | Status | Captures |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Room current | b1 | 0–1 | `uint16 BE / 10` | ? | **verified** (23.7 ↔ app 24 in 001; 21.3 ↔ app 21 in 006; 21.5 ↔ app 22 in 007; app rounds to whole degrees) | 001–009 |
| Room target | b1 | 2–3 | `uint16 BE / 10` (×256 confirmed: `01 2C` = 30.0, `01 F4` = 50.0) | **15–30** (app; owner 2026-12-10) | **verified** (24.0, 30.0 = app); when off keeps the last target; **in element modes mirrors the element target** (008) | 001–009 |
| Element current | b2 | 0–1 | `uint16 BE / 10` | ? | hypothesis (rises while heating, falls when off; 008: 42.9 vs app 45 while heating ~1.5 °C/min, read times not aligned) | 001–009 |
| Element target | b2 | 2–3 | `uint16 BE / 10`; real setpoint only in element modes; **in room modes mirrors the room target** (element 35.3 > 30.0 in 007) | **30–60** (app; owner 2026-12-10) | **verified** (50.0 = app in 008; mirroring 001–007) | 001–009 |
| Mode | b3 | 0, `& 0x7F` (as the app) | `0` off, `1`/`2` timer room/heater (turn off at the end), `3`/`4` timer room/heater returning to the previous mode (app: "dryer"), `5` manual room ("custom"), `6` manual heater, `7`/`8` schedule room/heater, `9` antifreeze, `16`–`19` errors (`APP_ANALYSIS.md`) | | **verified** for `0`, `5`, `6`, `7`, `8` (captures); the rest: **verified (app)** | 001–009 |
| Mode flag | b3 | 0, bit 7 | `raw >> 7`; meaning unknown; **not** "heating now" (0 while heating in 010) | | unverified (diagnostic only) | 010 |
| Heating counter A | b4 | 0–3 | `uint32 BE` **seconds of heating since the last reset, in 300 s steps** (52132 = 14 h 28 min) | | **verified** (only 0 / +300 steps; +300 per ~5 min of continuous heating in 010, every other poll while cycling in 011). **Open:** whether partial 5-min chunks carry over or are dropped — needs a wattmeter / smart-plug comparison over a day | 010, 011 |
| Heating counter B | b4 | 4–7 | `uint32 BE` seconds: **counter A's value at the last reset** (constant between resets); **0 after a power cycle** (021, one observation; A survives) | | **verified** (019: 28500 → B after an HA reset; 014: ≈55296 after the earlier reset) | 010, 011, 014, 019 |
| Clock | b5 | 0–2 | weekday `1`=Mon … `7`=Sun, hour, minute | 1–7, 0–23, 0–59 | verified (app); HA matches the heater (owner, 2026-12-10) | — |
| Timer remaining | b6 | 0 | minutes to the end; not cleared when the mode changes | 0–240 | verified (app, 018) | 018 |
| Timer length | b6 | 1 | minutes set by the last timer write | 1–240 | verified (018: `05`, `02` in 4 reads) | 018 |
| Device class | b8 | 0 | low nibble `0xF` → "second", else "first" | | verified (app) | — |
| Diagnostics | b8 | 0–43 | uint8/uint16 BE fields in the app's screen order: 0 hw version, 1 sw version, 2/3 overheat end/start temp, 4 antifreeze start temp, 5/6 max/min temp during NOWATER, 7 max temperature rise, 8–9/10–11/12–13/14–15 starts at the last OVHTOFF/OVHTON/AFT/NOWATER, 16–19 heater starts in history, 20–21 watchdog resets, 22–23 starts at the last watchdog reset, 25 max temp fall speed, 26 power regulator fill, 27 calculated heater power, 28–29 **room target ×10** (uint16; the app labels it "initial room temp 1/2" as two bytes), 30–31 **element temperature ×10** (the app labels it "starts at temperature read"), 33 first min temp during NOWATER, 34 PID value, 35 displayed-temp correction, 36–37 last heater temp, 38–39 last room temp, 40–41 operating state, **42–43 heating counter A / 300** (uint16, verified 019); 24, 32 unknown (flags?) | | **verified** layout (three app screens with raw frame and changing values: 015, 020-night, 021); 40–41 is signed in the app; the app codec (V1) reads 24 = permanent event flags, 32 = event flags, 33 uint8, 16–19 one 4-byte int, 42–43 not decoded (APP_ANALYSIS, blutter); 26 = 0/1, 27 = 0/46/100 (probably %), 28–29 = active target ×10 (room or heater, 021), 30–31 = element temperature ×10 (014–016, 021) | 015, 016, 021 |

## Weekly Schedule (SPEC-005, `schedule.py`)

Rules **verified (app)** (`APP_ANALYSIS.md`); first read from the owner's heater (012, 013) matches the program in the app (owner, S1): slot byte, 30-min slots, Monday first.

| Item | Rule |
| :--- | :--- |
| Payload | 340 bytes = 7 days (Monday first) × 48 slots of 30 min (336) + 4 padding bytes |
| Slot byte | `& 0x7F` = whole °C, `0` = off (bit 7 ignored then); bit 7 = target: `1` heater, `0` room |
| Valid range | room 15–30 °C, heater 30–60 °C; anything else → whole week invalid (our rule, the app does not check) |
| Read | for n = 1..34: write `BB n 22 crc_hi crc_lo` to `d973f2e1`, read 15-byte frame from `d973f2e2`; slots = frame bytes 3–12; then read b7 |
| Upload | notifications on `d973f2e1`; write packet 1 to `d973f2e2`; on each notification `AA n 22 crc` (CRC over bytes 0–2) send packet n; done at `AA 00 00 crc`; then write b7 — **verified** (020: 34 packets in order in 1.2 s, read-back equal) |
| Frame | upload: `55 n 22 <10 slot bytes> crc_hi crc_lo` (**verified**, 020). **Read: `DD n 22 <10 slot bytes> crc_hi crc_lo`**, CRC over bytes 0–12 — **verified** (012, 013: 34/34 CRC valid twice). The app takes bytes 3–12 without checks; HA logs a mismatch but uses the bytes the same way |
| CRC | CRC-16/CCITT-FALSE: poly `0x1021`, init `0xFFFF`, no reflection, no xor-out (`"123456789"` → `0x29B1`) |
| Target per day | the app shows one target per day (from slot 0); we decode bit 7 per slot |

## Writes

Encoders in `protocol.py`, sequences in `api.py` (SPEC-007). All rules **verified (app)**
(`APP_ANALYSIS.md`); each becomes **verified** after its owner check on the device (W1–W7).
Writes use write-with-response; after a sequence HA waits 1 s (the app does this after a mode
write), reads back b1–b3 plus every written characteristic and compares.

| Action | Char | Payload | Read-back check | Status |
| :--- | :--- | :--- | :--- | :--- |
| Mode | b3 | 1 byte, mode number (`0`, `5`–`8` directly; `1`–`4` only in the timer sequence) | `& 0x7F` = mode | **verified** for `0`, `5`, `6`, `7` (W1, W3, W4: 014, 016); rest verified (app) |
| Room setpoint | b1 | whole °C × 10, `uint32 BE`: 24 → `00 00 00 f0`; 15–30 | bytes 2–3 = written | **verified** (W2, 016) |
| Element setpoint | b2 | same, 30–60: 45 → `00 00 01 c2` | bytes 2–3 = written | **verified** (W3, 016) |
| Timer | b6 | `00 mm`, 1–240 min (a read has the minutes in byte 0) | byte 0 = minutes ±1 | **verified** (W5, W5b, 018) |
| Heating counter reset | b4 | `00 00 00 00` | bytes 0–3 = 0 | **verified** (W6, 019) |
| Clock | b5 | `[weekday 1–7, hour, minute]`, written when off by more than ±1 min | within ±1 min | **verified** (W7, 019) |

| Sequence | Writes in order (app class) |
| :--- | :--- |
| Mode only | b3 (`SetMode`) |
| Mode + setpoint | b3 → b1 or b2 of the mode's target (`WriteBasicParams`) |
| Timer | b1/b2 setpoint → b3 mode `1`–`4` → b6 (`SetTimer`) |
| Counter reset | b4 (`ResetPower`) |
| Clock sync | read b5 → write b5 if it differs (`ReadBasicParams.syncDate`) |

Our rules on top of the app: no writes in error modes `16`–`19` except off; a setpoint only for the
active target; no setpoint write in schedule modes (the heater keeps it only until ~the next
30-min slot or full hour, capture 017).

## External Sources & Competing Hypotheses

None of these is verified on our device. Captures decide.

| Source | Says | Notes |
| :--- | :--- | :--- |
| **Official BlueLine app 2.3.8** (decompiled locally, `APP_ANALYSIS.md`) | 8 characteristics b1–b8 + data-transfer service; modes 0–9 and errors 16–19; writes temps as `00 00 hi lo` (×256) but reads `hi*255+lo` rounded; mode write = 1 byte; pairing = Android bond with PIN 123456 | the gist's ×255 comes from the app's read code; writes prove ×256 |
| Inherited MOA code (this repo) | temps `uint16 LE / 10`, `[cur, tgt]`; mode `0x00` / `0x20` off, `0x21` on; mode payload 4 bytes | what HA runs today; room + target values are wrong on KTX 4 |
| [Gist "Terma KTX 4 to MQTT"](https://gist.github.com/mantasindrasius/338a272f217fad2f3064de68cf5b17a9) (ESP-IDF C, explicitly **KTX4**) | temps `[cur_hi, cur_lo, tgt_hi, tgt_lo]`, `(hi*255 + lo) / 10` (multiplier 255, not 256); write `00 00 v/255 v%255`; mode **1 byte**: `0` off, `5` manual room (app: "custom"), `6` manual element, `7` schedule room, `8` schedule element; on = write target, wait 1 s, write mode; clamps room 15.0–29.9, element 29.9–59.8 | pairing matches ours: MITM, passkey `123456`; auth fail reason `0x50` = wrong PIN |
| [HA forum thread, post 41](https://community.home-assistant.io/t/terma-blue-line-bluetooth-radiators-and-heating-elements/81325/41) | the `*255` big-endian lambda gave nonsense (3315.1, 1173.1); little-endian `*256` gave plausible 38.6 / 30.2 | AI-suggested fix, user reported "more correct"; author of that ESPHome repo (Andrew-a-g/terma-moa-blue-esphome) says the repo is outdated |
| Same thread, posts 29/36/38 | persistent connection works much better than connect-per-poll | relevant for SPEC-004 |

Open questions the first captures must answer: byte order (LE vs `hi*255`), which pair is current vs target,
and whether modes are `0/5/6/7/8` (gist, KTX4) or `0x20/0x21` (MOA code).

## Change Log

- 2026-12-08: Skeleton created from the MOA implementation.
- 2026-12-09: Capture 001 → temps big-endian (room target matches owner's 24 °C), mode 7; MOA LE decoding rejected.
- 2026-12-09: Capture 002 → room target 30.0 = app; ×256 over gist ×255; room target verified; element target mirrors room target in room mode.
- 2026-12-09: Capture 003 → mode `5` = app "custom" (manual room); mode decoding verified for 5 and 7.
- 2026-12-09: Capture 004 → mode `0` = off verified; element cools; when off the device keeps reporting the last room target (24.0, owner confirmed).
- 2026-12-09: Capture 005 (first direct raw read, v1.1.0) → mode characteristic is 1 byte; off-state behavior repeated.
- 2026-12-09: Capture 006 → off → manual room 30: mode `05` read directly, target 30.0 again, element starts heating; room current 21.3 ↔ app 21 → room current verified.
- 2026-12-09: Capture 007 → room 21.5 ↔ app 22 (rounding); element 35.3 above mirrored target 30.0.
- 2026-12-09: Capture 008 → mode `6` = manual element verified; element target 50.0 = app (×256 again); room target mirrors it in element mode; element current 42.9 vs app 45 unresolved.
- 2026-12-09: Owner: the app limits the setpoint to max 30 °C in room modes and max 60 °C in element modes (min not reported yet).
- 2026-12-10: Owner: app minimums room 15 °C, heater 30 °C; app timer dialog offers "return to previous program" / "turn off" (= modes 3/4 vs 1/2); app power output setting range 120–1000 W.
- 2026-12-10: Capture 009 → mode `8` verified; in schedule mode both targets read `00 00` during an off slot (owner confirmed the slot is off; seen once).
- 2026-12-09: Official app decompiled (`APP_ANALYSIS.md`): full mode table, write sequences, extra characteristics b4–b8, app read uses ×255 + rounding (display bug).
- 2026-12-10: Owner decision: the BlueLine app source counts as evidence → status `verified (app)` for rules it fully defines; captures still win on conflict. Mode values 1–4, 9, 16–19 and the MAC prefix moved from "app source" to `verified (app)`.
- 2026-12-10: SPEC-006 step 1 → full mode table with `& 0x7F`, mode flag (bit 7, hypothesis); b4/b5/b6/b8 added: clock, timer, device class `verified (app)`, b4 layout unverified.
- 2026-12-10: Capture 010 → b4 is 8 bytes: counter A (bytes 0–3) grows +300 per ~5.3 min of heating (seconds, minute steps; hypothesis), counter B constant; mode bit 7 = 0 while heating; b6 2 bytes; b8 44 bytes.
- 2026-12-10: Capture 011 → counter A moves only in 300 s steps (0/+300 per poll while cycling at 55 °C) → seconds in 5-min steps, verified with 010; counter B constant in element mode too.
- 2026-12-10: Weekly schedule section added from the app source (SPEC-005 A1): data-transfer service, frames, CRC, slot byte, b7.
- 2026-12-10: Capture 012 → first schedule read: read frames use header `0xDD` (not `0x55`), CRC valid in 34/34; program Mon–Fri 07–22, Sat–Sun 07–23 room 24 °C; early start 0.
- 2026-12-10: Capture 013 → second schedule read (button), identical frames, no layout warning → read frame `DD n 22 … crc` verified.
- 2026-12-13: SPEC-007 step 1 → Writes table rewritten from the app source (encoders + sequences, `verified (app)`); MOA LE payloads and the gist notes dropped.
- 2026-12-13: Capture 014 → first HA writes (W1): mode `0`/`5` and mode + room setpoint confirmed by read-back and the app. Between 010/011 and 014 the counter was reset (A 52132 → 600, B 46256 → 55296) and the clock fell 10 min behind; cause unknown (new app 2.0.1 installed that day).
- 2026-12-13: Capture 015 → new app 2.0.1 shows b8 decoded next to the raw frame; all 25 displayed fields match uint8/uint16 BE positions (hypothesis until a second screen with other values). Device: hardware 2, software 15.
- 2026-12-13: Capture 016 → W2–W4: room/element setpoint and modes `6`/`7` verified. After a switch to a schedule mode b1/b2 keep the old target for a while (45.0 one second after, 24.0 at the next poll) → HA ignores out-of-range targets.
- 2026-12-13: b8 bytes 28–29 = room target ×10 and 30–31 = element temperature ×10 (5 reads); the new app's labels for them are wrong. Byte 40 changes (`1f` → `27` …) — a counter, see 017.
- 2026-12-13: Capture 017 → W3b: a room setpoint written in schedule mode is accepted but reverts to the program value within ~20 min (21:39 → by 22:01, block runs to 23:00); b8 byte 40 counts up ~every 5 min (not an override flag).
- 2026-12-14: Capture 018 → W5/W5b: timer start and Stop Timer verified; b6 byte 1 = timer length; b6 is not cleared by a mode change; a turn-off timer ends in mode `0`.
- 2026-12-14: Capture 019 → W6 counter reset verified; counter B = A at the last reset (explains 014); b8 42–43 = counter A / 300. W7 clock sync works.
- 2026-12-15: Capture 021 → b8 layout verified on three app screens; after a power cycle counter B = 0 while A survives, b8 14–15 +1 (one observation each).
