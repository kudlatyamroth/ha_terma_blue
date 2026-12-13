# Capture 016: setpoint and mode writes from HA (SPEC-007 W2–W4)

- **Date / time:** 2026-12-13 20:52–21:00 (+01:00), Sunday (schedule block 07–23 room 24 °C)
- **How read:** HA debug log, SPEC-007 step 2 build; owner compared with the new app 2.0.1

## Raw Bytes

| Time | Check | Wrote | Read back (1 s later) | App |
| :--- | :--- | :--- | :--- | :--- |
| 20:52:16 | W2 room setpoint, manual room | b1 ← `00 00 00 e6` (23) | b1 `00 f2 00 e6`, b2 target mirrors 23.0 | room 23 °C |
| 20:54:54 | W3 Element Heat (no element setpoint known → minimum) | b3 ← `06`, b2 ← `00 00 01 2c` (30) | b3 `06`, b2 `01 cf 01 2c`, b1 target mirrors 30.0 | — |
| 20:55:01 | W3 element setpoint | b2 ← `00 00 01 c2` (45) | b2 `01 cf 01 c2`, b1 target 45.0 | heater 45 °C |
| 20:57:45 | W4 mode select → schedule room | b3 ← `07` | b3 `07`, **b1 target still 45.0**, b2 45.0 | schedule room 24 °C |
| 21:00:04 | next poll | — | b1 `00 f0 00 f0` (24.0), b2 target 24.0, b3 `07` | — |

## Interpretation

- Setpoint writes (room and element) and mode `6`, `7` work like the app; W2, W3, W4 passed.
- After a switch to a schedule mode the heater keeps the old target in b1/b2 for a while (still
  45.0 one second later, the block target 24.0 two minutes later). HA showed "Room 45 °C" until
  the next poll. Fix: a target outside the kind's setpoint range is not shown as a setpoint
  (`room_setpoint` / `element_setpoint`); in-range stale values would still show until the next poll.
- Clock still 10 min behind HA (b5 `07 14 32` = 20:50 at 21:00); clock sync is step 4.
