# Capture 020: schedule upload from HA (SPEC-005 S4)

- **Date / time:** 2026-12-15 00:17 (+01:00), Tuesday
- **How read:** HA debug log, SPEC-005 C3 build; Schedule field `pn-pt 7-22 24; sb-nd 7-23 24` →
  `pn-pt 7-22 24; sb-nd 8-23 24`

## Raw Bytes

| Time | What | Bytes |
| :--- | :--- | :--- |
| 00:17:27.319 | packet 1 → `d973f2e2` | `55 01 22 00 00 00 00 00 00 00 00 00 00 2d 1a` |
| 00:17:27.346 | notification `d973f2e1` | `aa 02 22 d4 83` |
| … | packets 2–34, each answered by `aa <n+1> 22 crc` | e.g. packet 26 `55 1a 22 00 00 00 00 00 00 18 18 18 18 69 38` (Sat from 8:00) |
| 00:17:28.525 | last notification | `aa 00 00 b6 c1` |
| 00:17:28.527 | b7 ← | `00` (early start unchanged) |
| 00:17:31.752 | read-back | 34 frames `dd n 22 …` equal to the uploaded slots; early start `00` |
| 00:17:32.407 | next poll | mode `07` (schedule room), no error |

## Interpretation

- **Notification = `AA <next packet> 22 crc_hi crc_lo`** (5 bytes); CRC-16/CCITT-FALSE over bytes
  0–2 (checked for `aa 02 22`, `aa 03 22`, `aa 22 22`, `aa 00 00`). End = `AA 00 00 crc`. Matches
  the app rule (send `note[1]`, done when bytes 1 and 2 are `00`).
- The heater asked for the packets in order 2 … 34, no re-requests.
- Timing: 34 packets in 1.2 s (~33 ms each), read-back 3.2 s, whole write ~5 s with the poll.
- Read-back equal to the upload: the heater stored the program (Sat–Sun from 8:00 = slot 16).
