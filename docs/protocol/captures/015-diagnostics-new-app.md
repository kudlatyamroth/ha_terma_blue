# Capture 015: b8 diagnostics with field values from the new app

- **Date / time:** 2026-12-13 21:06–21:07 (+01:00), Sunday
- **How read:** new Terma app 2.0.1, screen "Diagnostyka" (screenshots in `local/bluelineble-2.0.1/screenshots/`,
  outside git); the screen shows the decoded fields **and** the raw frame ("Surowa ramka")
- **Device:** hardware version 2, software version 15; mode at that time: schedule room (app dashboard)

## Raw Bytes (b8, 44 bytes, from the app screen)

`02 0f 00 00 0a 00 00 0e 00 00 00 00 00 00 00 21 00 00 00 00 00 30 02 3f 01 1b 01 2e 00 f0 02 05 01 07 15 00 00 81 04 ce 1f 01 00 04`

## Reference Values (app, Polish UI → field)

| App label | Value | Bytes (our mapping) |
| :--- | :--- | :--- |
| Wersja hardware'u | 2 | 0 |
| Wersja oprogramowania | 15 | 1 |
| Temperatura zakończenia działania funkcji Overheat | 0 | 2 |
| Temperatura uruchomienia funkcji Overheat | 0 | 3 |
| Temperatura uruchomienia funkcji AntiFreeze | 10 | 4 |
| Najwyższa zarejestrowana temperatura podczas NOWATER | 0 | 5 |
| Najniższa zarejestrowana temperatura podczas NOWATER | 0 | 6 |
| Najwyższy przyrost temperatury | 14 | 7 |
| Liczba uruchomień przy ostatnim zdarzeniu OVHTOFF | 0 | 8–9 |
| … OVHTON | 0 | 10–11 |
| … AFT | 0 | 12–13 |
| … NOWATER | 33 | 14–15 |
| Liczba włączeń grzejnika w historii | 0 | 16–19 (width unsure, all zero) |
| Ilość resetów od watchdoga | 48 | 20–21 |
| Ilość włączeń przy ostatnim resecie od watchdoga | 575 | 22–23 |
| — (not shown) | `01` | 24 |
| Maksymalna szybkość spadku temperatury | 27 | 25 |
| Wypełnienie regulatora mocy | 1 | 26 |
| Obliczona moc grzejnika | 46 | 27 |
| Początkowa temperatura pokoju 1 | 0 | 28 |
| Początkowa temperatura pokoju 2 | 240 | 29 (or 28–29 as one uint16) |
| Liczba uruchomień grzejnika przy odczycie temperatury | 517 | 30–31 |
| — (not shown) | `01` | 32 |
| Pierwsza minimalna temperatura podczas NOWATER | 7 | 33 |
| Bieżąca wartość PID | 21 | 34 |
| Korekcja wyświetlanej temperatury w aplikacji | 0 | 35 |
| Ostatnia temperatura grzejnika | 129 | 36–37 |
| Ostatnia temperatura pokoju | 1230 | 38–39 |
| Aktualny tryb pracy grzejnika | 7937 (`1f 01`) | 40–41 |
| Flagi permanentne (warnings: Sensor 1 open, IWDG RST; rest clear) | — | 42–43 `00 04`? (one bit for two warnings → not this, or not only) |

Also shown: "Nastawy zapisane w grzejniku" room 24.0 °C, heater 24.0 °C (= b1/b2 targets, heater
mirrors room), "Nazwa zapisana w grzejniku" `KTX4 Blue TERMA` (probably b9).

## Interpretation

- Every displayed value matches the bytes with big-endian `uint8`/`uint16` fields in the order of
  the app screen. Consistent with the HA raw reads 010, 011, 014: bytes 30–31 (starts at
  temperature read) grow 0x01d9 → 0x0205 between 014 and 015, bytes 38–39 (last room temp) 0x04ca → 0x04ce between 011 and
  015. Units of most fields unknown (last room temp 1230 at 24.2 °C on the dashboard).
- Open: bytes 24 and 32 (always `01` so far), the flags (two warnings vs `00 04`), widths of the
  all-zero fields. One capture → **hypothesis**; a second app screen with changed values verifies it.
- **Later (same evening):** bytes 28–29 follow the room target ×10 (`00 e6` 23 °C, `00 f0` 24 °C,
  `00 fa` 25 °C) and bytes 30–31 the element temperature ×10 (matches b2 current within 0.1 °C in
  four HA polls). The app's labels for these two fields are wrong (it splits 28–29 into two bytes).
