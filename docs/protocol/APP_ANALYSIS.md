# Terma BlueLine app — protocol notes

Source: the owner's own copy of the official app (`com.ready4s.termagroup` 2.3.8, versionCode 213),
pulled from their phone with adb on 2026-12-09 and decompiled locally with jadx 1.5.1 for
interoperability. The decompiled code stays outside git (`terma_src/` is in `.gitignore`). This file
only describes behaviour in our own words.

Evidence level: a rule this file fully defines counts as `verified (app)` in `KTX4_BLE.md` (owner
decision 2026-12-10). Captures still win when they disagree with the app, and rules the app does
not define (e.g. the b4 layout) still need captures.

## Services and characteristics

Parameters service `d97352b0-d19e-11e2-9e96-0800200c9a66`:

| UUID | App name | Our status |
| :--- | :--- | :--- |
| `d97352b1-…` | ROOM_TEMPERATURE | decoded, verified |
| `d97352b2-…` | HEATER_TEMPERATURE | decoded, verified (target), current hypothesis |
| `d97352b3-…` | OPERATING_MODE | decoded, verified for 0/5/6/7 |
| `d97352b4-…` | POWER_CONSUMPTION | new, not read yet (app only shows the raw bytes) |
| `d97352b5-…` | DATE | new (clock sync) |
| `d97352b6-…` | TIMER | new: byte 0 = minutes to end; write `[0x00, minutes]` |
| `d97352b7-…` | EARLIER_START | new (schedule early start) |
| `d97352b8-…` | DIAGNOSTIC | new: raw bytes, app prints them as hex in rows of 8 |

Data transfer service `d973f2e0-b19e-11e2-9e96-0800200c9a66` (schedule upload/download):
`d973f2e1-…` RECEIVE_DATA, `d973f2e2-…` SEND_DATA. Frames carry a CRC-16 (poly `0x1021`,
init `0xFFFF`, appended big-endian). Schedule temperature bytes: bit 7 set = heater target, clear =
room target; bits 0–6 = degrees.

## Schedule (weekly program)

Layout (decoded from the app's encoder/decoder):
- 7 days, **Monday first**, 48 slots per day = **30-minute** resolution → 336 bytes, padded with
  4 zero bytes to 340.
- One byte per slot: bit 7 = target (`1` heater, `0` room), bits 0–6 = temperature in whole °C,
  `0x00` = off. The app reads the day's target from the day's first slot (one target per day in
  the app UI); the format itself allows per-slot targets.
- App decoder: requires exactly 340 bytes, masks temperatures with `0x7F`, merges equal
  consecutive slots and drops ranges with value `0` (off). No range check on temperatures.
- Transferred as **34 packets** of 10 slot bytes.

Packet frame (15 bytes): `55 | n (1..34) | 22 | 10 slot bytes | crc_hi crc_lo`, CRC over bytes 0–12.
CRC = CRC-16/CCITT-FALSE (poly `0x1021`, init `0xFFFF`, no reflection, no xor-out).

**Read** (per packet n = 1..34): write `BB n 22 crc_hi crc_lo` (CRC over the first 3 bytes) to
`d973f2e1` (RECEIVE_DATA), then read `d973f2e2` (SEND_DATA); slot bytes are frame bytes 3–12.
Capture 012: the heater answers with header `0xDD` (upload frames use `0x55`), CRC valid.
The app does **not** check header, packet number or CRC of read frames; it slices bytes 3–12
(`ReadSchedule`, `getAllSchedulesAsByteArrayAndCompare`). Requests are sent one at a time (34 × write → read).
Then read b7 (EARLIER_START).

**Write:** enable notifications on `d973f2e1`, write packet 1 to `d973f2e2`. The device notifies
which packet it wants next (notification byte 1 = packet number); send that packet (max 5 retries
per packet). Done when notification bytes 1 and 2 are both `00`. Then write b7 = early start in
minutes (1 byte). The heater shows a horizontal dash and runs the program (manual, p. 19).

## Clock (b5 DATE)

3 bytes: `[weekday 1=Mon..7=Sun, hour, minute]`. On every basic read the app compares the device
clock with the phone and writes it when they differ. The schedule depends on this clock.

## Timer (b6)

"Dryer" is only an internal name. The app's timer dialog (confirmed by the owner: "Return to previous program" / "Turn off") has one choice for what happens when the
timer ends: **turn off** → modes `1`/`2`, **return to the previous mode** → modes `3`/`4`. Room vs
heater comes from the device's current target. The English manual calls the local 1–4 h key timer
"Dryer mode"; the Polish one calls it "Funkcja TIMER".


Start timer (app): write `00 00 hi lo` temperature to b1 (room) or b2 (heater) → write mode `1`
(timer room) or `2` (timer heater) to b3 → write `[0x00, minutes]` to b6. A read's byte 0 =
minutes to the end. Manual: 1–240 min via app, any
temperature, room or heater measurement (timer modes `1`/`2`).

## Heating-time counter (b4)

4 bytes. The app reads it on every basic poll, keeps a per-device **rated power** setting
(user-entered "power output", range 120–1000 W per the owner) to turn it into energy, and **resets** it by writing `00 00 00 00`.
The byte layout of the counter is not decoded here yet (captures in SPEC-006).

## Device class (b8)

The app maps b8 byte 0: low nibble `0xF` → "second" device class, otherwise "first" (changes
which UI the app shows). Our unit: to capture.

## Supported devices (checked 2026-12-13)

- **No model names in the code.** The Java sources contain no product name (no "MOA", "KTX",
  "Blue", "Wireless" as a device name). A device counts as a Terma device only by its MAC prefix
  `CC:22:37` (`bluetooth/ConstantsKt.isTermaDevice`); the name and model are never checked.
  Resource strings (`res/values/strings.xml`) were not decompiled into `local/sources/`, so a
  supported-models list could only be there.
- One protocol (b1–b8, schedule service) serves at least three variants:
  - **Device class FIRST** (`DeviceClass.FIRST`): heater target shown in °C. Our KTX 4.
  - **Device class SECOND**: the same heater target (30–60) shown as **percent power**,
    `(t − 30) × 100 / span` (`utils/ExtensionsKt.heaterTemperatureAsPercent`, home screen and
    device list). Same bytes, other presentation; fits a controller with power regulation instead
    of an element thermostat. Which product this is: unknown (MOA Blue is a guess, not evidence).
    No 5-level setting in the app: SECOND uses the normal 30–60 °C whole-degree setpoint (16 steps
    with +/−, step = 1/15 of the span; 31 with the slider), so it does not match MOA Blue's
    5 manual levels unless the device quantises itself. The original MOA code of this fork wrote a
    different protocol (little-endian temperatures, 4-byte modes `20/21 00 00 00`); if that code
    worked, MOA Blue is not a BlueLine device at all.
  - **Fil pilote** (French pilot-wire radiators, `bluetooth/FilpiloteMode`): the mode byte
    (`& 0x7F`) carries an offset in the tens: COMFORT none, ECO `40`, STOP `50`, ECO1 `60`, ECO2
    `70`; the rest is the normal mode (e.g. `45` = ECO + manual room). `EncodingKt
    .extractFilpiloteMode` / `decodeMode`. The device list shows "ECO" / "STOP" / … for them. KTX 4
    shows no offset (modes 0–9, 16–19 only); our `decode_mode` returns unknown for 40–79.
- `Mode.OUT_OF_RANGE` (number `-1`) exists only as an app-side state ("out of range" in the device
  list); no byte decodes to it. An unknown mode byte makes the app's lookup throw.
- Relevance: SPEC-001 could support class SECOND (percent display) and fil pilote modes cheaply,
  but only as `verified (app)` until someone with such a device sends captures.

## Owner's manual (KTX 4 Blue, Polish edition, Terma 2024-02-08)

PDF: https://termaheat.pl/sites/default/files/download/mgke-670_20240208_cibto_1.pdf

- Local mode: 5 temperature levels; heater 30–60 °C, room 15–30 °C. Factory default = heater
  sensor; the built-in room sensor is enabled from the app; an external Bluetooth room sensor is
  supported.
- Local timer ("dryer"): 1–4 h in full hours, display shows "H".
- Heating-time counter (p. 18): press and hold the TIMER key (clock icon; a short press starts a 1H timer) → `E hh-mm` = real heating time since the last reset; keep holding until `E 00-00` → reset. Energy = hours × rated power.
  Likely what b4 POWER_CONSUMPTION exposes (to verify).
- Anti-freeze: when off but powered and the sensor drops below 6 °C, it heats; display alternates A/F.
- BLE name "Terma Wireless" in the manual (our unit advertises `KTX4 Blue TERMA`), authorisation
  code 123456; pairing = hold the power key ~5 s, icon pulses, 30 s window.
- Errors: E1 = temperature sensor error, E2 = overheating (protective fuse above 82 °C).

## Temperatures (b1, b2)

- **Write:** the setpoint in **whole degrees** × 10 as a 4-byte big-endian int → `00 00 hi lo`
  (30 °C → `00 00 01 2c`). Only the characteristic of the mode's target (room or heater) is written.
- **Read:** the app computes `hi * 255 + lo` (not 256), divides by 10 and **rounds to whole
  degrees**. The gist copied this. Because the app writes with ×256 (`01 2c` = 300 = 30.0), the
  device stores standard big-endian values; the app's ×255 read is a display bug hidden by rounding.
  Our ×256 decoder is correct (captures 002, 008).
- App ranges: room 15–30 °C, heater 30–60 °C (matches the owner's report).

## Operating mode (b3)

1 byte. The app masks bit 7 (`& 0x7F`) before decoding — meaning of bit 7 unknown (candidate:
"relay on / heating now"; to check in captures). Fil pilote devices add an offset in the tens
(see "Supported devices"); KTX 4 values seen so far have none.

| Value | App name | Target | Seen on KTX 4 |
| :--- | :--- | :--- | :--- |
| 0 | TURNED_OFF | — | yes (004, 005) |
| 1 | TIMER_ROOM — UI: timer, *turn off* when it ends | room | no |
| 2 | TIMER_HEATER — UI: timer, *turn off* | heater | no |
| 3 | DRYER_ROOM — UI: timer, *return to previous mode* when it ends | room | no |
| 4 | DRYER_HEATER — UI: timer, *return to previous mode* | heater | no |
| 5 | MANUAL_ROOM ("custom") | room | yes |
| 6 | MANUAL_HEATER | heater | yes (008) |
| 7 | SCHEDULE_ROOM | room | yes |
| 8 | SCHEDULE_HEATER | heater | yes (009) |
| 9 | ANTIFREEZE | — | no |
| 16 | OVERHEAT (error) | — | no |
| 17 | THERMISTOR_ERROR | — | no |
| 18 | WORK_ON_DRY (error) | — | no |
| 19 | OPEN_CO (error) | — | no |

## Write sequences

- **Set mode + temperature:** write mode byte to b3 → write `00 00 hi lo` to b1 (room-target
  modes) or b2 (heater-target modes) → read back basic parameters.
- **Set mode only:** write mode byte → wait 1 s → read back mode, room and heater characteristics.

## Pairing

- The app filters devices by MAC prefix `CC:22:37` (Terma OUI).
- Pairing is plain Android bonding with PIN `123456` (legacy PIN variant). There is no extra
  application-level authentication: once the phone holds a valid bond, the app reads and writes.
- So "not authorized" on the phone means the **Android bond no longer matches the heater's stored
  key** (e.g. the heater re-paired with another central such as the ESP32 proxy and dropped or
  replaced the phone's key). How many bonds the KTX 4 keeps is unknown.

## New app: Terma "Blue" 2.0.1 (`org.terma.bluelineble`, checked 2026-12-13)

Source: the owner's own copy, pulled with adb (`local/bluelineble-2.0.1/`, outside git). A Flutter
app (Dart 3.13.7, project "blueline3"); the logic is AOT-compiled in `libapp.so`. blutter
(commit 2026-08-18) cannot read Dart 3.13 snapshots yet (symbols `_kDartSnapshotData/Text`
instead of `_kDartVmSnapshotData`), so **only strings were read**: names of files, functions,
fields and UI texts, no byte offsets. Everything here is **unverified** until a capture (HCI snoop
log of the new app) shows the bytes.

**Update 2026-12-15:** blutter with the Dart 3.13 single-snapshot patch (upstream PR #229, plus
the #217 `ldur` fix that the PR dropped; local branch in `local/tools/blutter`) decompiles the app:
snapshot `0451907c…`, Dart 3.13.7, output `local/bluelineble-2.0.1/blutter-out/` (asm per Dart
file, `pp.txt` object pool). Packages: `blueline3` (app), `blueline_protocol` (codecs, BLE command
runner, UUIDs), `flutter_blue_ultra` (BLE plugin). First finding:
- **Bonding only when adding a heater:** `PlatformBonding.bond` is called only from
  `PairingService` (pair / rebond flow, followed by `_confirmWithDummyWrite`);
  `FlutterBlueUltraClient.connect` is a plain `BluetoothDevice.connect(timeout)`. Like the old
  app, the new one does not pair per connection (Android encrypts with the stored bond; through
  the ESPHome proxy HA must call `pair()`, see LESSONS).
- **Two protocol versions:** `HeaterProtocol.forSession` picks `HeaterCodecV2` when the heater has
  the service `D97302C1-D19E-11E2-9E96-0800200C9A66`, otherwise `HeaterCodecV1`. The V2 service
  adds `D97302C2…C4` (window-opening sensor, temperature sensor data / assignment, settings).
  The owner's KTX 4 is **V1** (the app's diagnostics text starts with "V1"; no `D97302C1`).
- **b8 diagnostics, V1 layout** (`HeaterCodecV1.decodeDiagnostics`, 44 bytes): bytes 0–7 uint8;
  8–9, 10–11, 12–13, 14–15 int; **16–19 one 4-byte int**; 20–21, 22–23 int; **24 = permanent event
  flags** (`decodePermanentFlags`); 25–29 uint8; 30–31 int; **32 = event flags**
  (`decodeEventFlags`); 33–35 uint8; 36–37, 38–39, 40–41 int; **42–43 not decoded** (only in the
  raw hex). Field names from the `DiagnosticField` enum: 26 `fillingPowerRegulator`, 27
  `calculatePowerOfHeater`, 34 `currentPid`, 40–41 `currentOperatingModeOfHeater`. **No unit for
  any field**: the screen prints the raw number and the labels in all 11 languages carry none, so
  "Calculated Power" 0–100 stays a hypothesis for % (capture 021).
- **V2 layout (60 bytes, not our heater):** flags at 20 / 21, plus current temperature and
  maximum per sensor 1 / 2, triac activation, auto / manual room correction, total device and
  element working time, total energy, maximum and measured current (4-byte ints at 36–51),
  software versions of the window and room-temperature sensors.
- **Models:** the app knows `HardwareType` MOA = 2, SOA = 3, KTX4 = 4, SKT4 = 5 (code compared
  with b8 byte 0), used only by the firmware update check (`FirmwareService.check`, firmware
  `manifest.json` per type); a V1 heater gets no update offer before that lookup (as read, one
  branch not fully traced). The owner's b8 byte 0 is 2, which in that table would be "MOA" —
  only a guess that KTX 4 Blue shares the MOA board. Scanning filters MAC prefix `CC:22:37:1`.
  No other per-model branch found in the protocol code: modes, codecs and temperature rules
  depend on V1 / V2 and on the target (room 15–30, heater 30–60, plus a 0–100 range for a
  third target kind, see below).
- **0–100 range = second device class:** `TemperatureRules.scheduleRange(isSecondClass, …)` (called
  by the schedule editor with `isSecondClass()`, i.e. b8 byte 0 low nibble `0xF`) and
  `carryOver` give room 15–30, heater 30–60, and **0–100 for the heater target of a second-class
  device** (probably a power level; no unit in the app). The owner's heater is first class.
- **Schedule upload in the new app** (`HeaterProtocol.writeSchedule`): slots → 34 packets; write
  packet n (`55 n 22 …`) to `d973f2e2`, then **read** a receipt from `d973f2e1`
  (`decodeReceipt`, not a notification) whose field gives the next packet; loop while it is
  1…34; at most 102 writes in total, else "urządzenie nie przesunęło się poza pakiet n po m
  próbach". It **does not write b7** and **does not read the schedule back** (old app: wrote b7;
  HA: keeps b7, reads all 34 frames back — capture 020 shows the notification path works). A
  second branch for another BLE client class writes all packets without receipts (not used by
  the Android client as far as traced).

- **Protocol library** `blueline_protocol`: `heater_codec.dart`, `heater_codec_v1.dart`,
  `heater_codec_v2.dart` (two codec versions, likely per firmware), `heater_protocol.dart`
  (`HeaterProtocol.forSession`), `schedule_codec.dart`, `ota_protocol.dart`, `crc16.dart`.
  Characteristic models: `device_clock`, `diagnostics`, `heater_timer`, `operating_mode`,
  `power_consumption`, `receipt_of_confirmation`, `sensor_payload`, `service_settings`,
  `telemetry`, `temperatures`.
- **UUIDs:** the same b0–b8 and d973f2e0–e2, plus a **new `d97352b9-…`** (meaning unknown;
  candidates from the code names: the name stored in the heater — `decodeName`/`encodeName`,
  "Name stored in the heater" — or `receipt_of_confirmation`).
- **Hardware types:** only `ktx4` and `unknownHardware` ("Unknown heater type (hardware …)"); the
  app describes itself as for "TERMA heaters of the BLUE series". No MOA, no fil pilote strings,
  no device class FIRST/SECOND names found.
- **Codec function names:** `decodeRoomTemperature`, `decodeHeaterTemperature`,
  `encodeRoomTemperature`, `encodeHeaterTemperature`, `encodeHeaterSetpoint`,
  `decodeOperatingMode`/`encodeOperatingMode`, `decodeTimer`/`encodeTimer`,
  `decodeClock`/`encodeClock`, `decodePowerConsumption`/`encodePowerConsumption`,
  `decodeDiagnostics`, `decodeEventFlags`, `decodePermanentFlags`, `decodeSensorPayload`,
  `decodeSettings`, `decodeAheadOfSchedule` (= early start), `decodeDeviceSchedule`,
  `encodeActiveDays`, `decodeReceipt`/`encodeReceipt`, `decodeName`/`encodeName`,
  `calculatePowerOfHeater`. Mode names include `manualRoom`, `manualHeater`, `timerRoom`,
  `timerHeater`, `dryer`, `dryerRoom` (= our 1–4), `antifreezeRegistered`.
- **Diagnostics fields** (most likely the 44 bytes of b8; order and size unknown):
  `counterHeaterOn` ("Number of heater starts in history"), `counterHeaterOnWhenTempRead`,
  `counterAntiFreezeOn`, `counterNoWater`, `counterOverheatOn`, `counterOverheatOff`,
  `counterResetsSinceWatchDog`, `counterOnWithResetSinceWatchDog`, `maxTempInSensor1`,
  `maxTempInSensor2`, `firstMinTempNoWater`, `minTempNoWater`, `maxTempNoWater`,
  `maxTempFallSpeed`, `maxElectricCurrentIntensity`; UI also shows "Measured current",
  "Calculated heater power", "Total working time of the heating element", "Total device working
  time", "Total Energy Used", "Current operating mode", "Last room temperature", "Last heater
  temperature", hardware/software version, software version of the room-temperature and
  window-opening sensors. Error/event flags: `sensor1Open`, `sensor1Short`, `sensor2Open`,
  `sensor2Short`, NOWATER, NOWATER2, OVHTON, OVHTOFF, AFT (antifreeze), watchdog.
- **Service settings:** AntiFreeze start temperature, Triac activation, power regulator fill
  ("Filling the power regulator"), manual and automatic room-temperature correction
  (`manualCorrectionRoomTemp`), correction of the displayed temperature, "Setpoints stored in the
  heater".
- **New features:** heater pairs (two heaters, one schedule, "Break the pair"), external BLE
  sensors (room temperature, window opening; `sensor_payload`), firmware update over BLE (the app
  removes the bond before the update; the heater must be paired again after it).
- **Fit with our decoding:** b4 likely carries two counters ("Total working time of the heating
  element" vs "Total device working time" or "Total Energy Used") — matches our counter A / B
  split (`KTX4_BLE.md`), still unverified.

### New app: GATT sequence from logcat (2026-12-13 21:05–21:09)

The app's BLE plugin (flutter_blue_plus) logs every read/write with the characteristic, but **not
the value** (from the owner's bugreport; the Samsung phone did not include the HCI snoop file).
Owner actions: open the heater, change the setpoint 24 → 23 → 24 °C, download the schedule.

- **Poll:** connect → read GAP device name (`2a00`) → b1, b2, b3, b4, b5, b6, b7, b8, **b9** in
  order (~60 ms each) → stay connected ~10 s → disconnect. So b9 is read like the others.
- **Clock:** b5 is **written after every read of b5** (21:08:36, :39, :45, 21:09:15), even twice
  in the same minute → the new app syncs the clock unconditionally, not only when it differs.
- **Mode write** (21:08:35, 21:09:14): b3 ← manual room, later ← schedule room (owner: switched to
  "Własny" to set 23 °C, then back to "Harmonogram") → read back b3, b1, b2, b5 (~0.1 s after, no
  1 s wait) → write b5.
- **Setpoint in a schedule mode:** the new app does not offer it either; the owner had to switch to
  manual first (same as our rule until W3b).
- **Setpoint change** (21:08:38, 21:08:44, = 23 and 24 °C): **only b1** is written (manual room),
  no mode write, then a full read b1–b9 and the b5 write.
- **Schedule download** (21:08:59–21:09:03): 34 × (write `d973f2e1`, read `d973f2e2`), like the
  old app; b7 is not read separately (it is part of every poll).
