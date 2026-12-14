# Capture 019: heating counter reset from HA (SPEC-007 W6), clock sync (W7)

- **Date / time:** 2026-12-14 22:14–22:15 (+01:00), Monday
- **How read:** HA debug log, SPEC-007 step 4 build

## Raw Bytes

| Time | What | b4 (counter A / B) | b8 bytes 42–43 |
| :--- | :--- | :--- | :--- |
| 21:59 | poll before | `00 00 6f 54` (28500 s) / `00 00 d8 00` (55296) | `00 5f` (95) |
| 22:14:46 | W6 write b4 ← `00 00 00 00` | read back `00 00 00 00` / **`00 00 6f 54`** | — |
| 22:15:00 | poll | `00 00 00 00` / `00 00 6f 54` | `00 00` |

W7: owner reports the clock sync works (clock `01 16 0f` = Mon 22:15 at 22:15:00).

## Interpretation

- W6 passed: the reset zeroes counter A (bytes 0–3); HA shows heating 0 s.
- **Counter B = counter A at the last reset**: B became 28500 (A's value before this reset).
  Same in 014: A ≈ 55296 before the earlier reset (52132 in 011 plus later heating) and B became
  55296. So the reset between 011 and 014 was a counter reset (most likely the new app), not a
  glitch.
- **b8 bytes 42–43 = counter A / 300** (uint16 BE, 5-min units): `00 5f` = 95 = 28500 / 300; in
  the 2026-12-13 polls `00 06` … `00 0d` with A = 1800 … 3900 s; `00 00` after the reset.
