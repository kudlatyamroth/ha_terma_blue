# Plan: Terma MOA Blue → Terma KTX 4 Blue

Data: 2026-12-08 · Status: **Draft — do akceptacji**

Repo jest forkiem `johnfromul/terma_moa_blue`. Cel: integracja Home Assistant dla grzałki
**Terma KTX 4 Blue**, z poprawnie odkodowanymi wartościami i działającą instrukcją połączenia
przez ESP32 (ESPHome).

Pracujemy w trybie **Spec-Driven Development** (jak w dragon-whip): każdy etap poniżej to osobny
`docs/specs/NNN-<slug>.md`, akceptowany przed implementacją, wykonywany krok po kroku
z propozycją commita po każdym kroku. Szczegóły: `AGENTS.md`,
`.agents/skills/spec-driven-workflow/SKILL.md`.

---

## Etap 0 — Harness (zrobione w tym kroku)

- [x] `AGENTS.md` (router dla agentów) + `CLAUDE.md` (import `AGENTS.md`)
- [x] `docs/STATUS.md`, `docs/LESSONS.md`, `docs/specs/TEMPLATE.md`
- [x] `docs/protocol/KTX4_BLE.md`: specyfikacja protokołu BLE jako jedyne źródło prawdy
      o kodowaniu wartości (każde pole ma status: `unverified` / `hypothesis` / `verified`)
- [x] `docs/protocol/captures/`: dziennik pomiarów (surowe bajty + wartości referencyjne)
- [x] Skille: `spec-driven-workflow`, `ble-protocol-decoding` (`.agents/skills/`,
      podlinkowane do `.claude/skills/`)
- [ ] Narzędzia Pythona: `pyproject.toml` (ruff + ty + pytest), `justfile` z `just py-check`,
      `just test` → wchodzi w SPEC-001

---

## Etap 1 — SPEC-001: Rebranding MOA → KTX 4 + porządek w narzędziach ✅ (2026-12-16)

Cel: nic w repo nie mówi już „MOA”, integracja instaluje się jako osobna domena.
Na tym etapie logika BLE się nie zmienia.

1. **Tooling:** `pyproject.toml` (`requires-python` zgodny z wersją Pythona aktualnego HA,
   do potwierdzenia), `[tool.ruff]`, `[tool.ty]`, dev-deps: `homeassistant`,
   `pytest`, `pytest-homeassistant-custom-component`; `justfile`: `py-check`, `test`.
   Najpierw `just py-check` na istniejącym kodzie jako osobny commit (sam format, bez zmian logiki).
2. **Domena i katalog:** `custom_components/terma_moa_blue/` → `custom_components/terma_blue/`,
   `DOMAIN = "terma_blue"`, `loggers`, nazwy klas `TermaMoaBlue*` → `TermaBlue*`.
3. **`manifest.json`:** `name`, `domain`, `codeowners`, `documentation` / `issue_tracker` →
   `github.com/kudlatyamroth/ha_terma_blue`, `version` → `0.1.0`.
   Matcher `bluetooth`: zamiast `local_name: "MOA Blue*"` — prawdziwa nazwa rozgłoszeniowa
   KTX 4 (do odczytania z logów ESPHome) i/lub `service_uuid`.
4. **`device_info`:** `model: "KTX 4 Blue"` (w `climate.py` i `sensor.py` — wyciągnąć do jednej funkcji).
5. **Tłumaczenia:** tylko `en.json` + nowy `pl.json`, `cs.json` usunięty
   (kolejne języki jako kontrybucje).
6. **Dokumentacja:** `README.md`, `info.md`, `hacs.json`, `INSTALL.md`, `QUICKSTART.md`,
   `EXAMPLES.md`, `PAIRING_GUIDE.md`, `CHANGELOG.md` (nowa sekcja forka; historię MOA zostawić
   z adnotacją). Odznaki i linki na nowe repo, credits dla autora oryginału zostają.
7. **Usunięte:** `pair_terma.sh` i `HA_custom_thermostat_panel/` (wystarczą wbudowane karty HA).
8. **Czeskie komentarze w kodzie** → angielski.
9. Weryfikacja: `just py-check`, `just test`, hassfest + HACS (CI), `grep -ri moa` = tylko
   wzmianki o pochodzeniu forka.

## Etap 2 — SPEC-002: Instrukcja połączenia przez ESP32 (ESPHome) ✅ (2026-12-16)

Cel: działająca, powtarzalna instrukcja dla KTX 4. `bluetoothctl` u nas nie działał,
połączenie udało się dopiero przez ESP32.

1. Zebrać działający YAML ESPHome (**potrzebny od właściciela** — patrz pytania otwarte)
   do `docs/esphome/ktx4-ble.yaml` (z sekretami w `!secret`).
2. Opisać krok po kroku: tryb parowania na grzałce, PIN/passkey, flashowanie ESP32,
   co ma się pojawić w logach, jak sprawdzić, że para jest trwała (bonding).
3. Przepisać sekcję „Setup” w `README.md` i `PAIRING_GUIDE.md`: ESP32 jako ścieżka główna,
   `bluetoothctl` jako „może zadziałać, u nas nie zadziałało” albo usunąć.
4. Sekcja Troubleshooting z realnymi błędami z naszych prób.
5. **Decyzja architektoniczna** (zapadła: integracja przez `bluetooth_proxy`, ESP32 trzyma klucz; SPEC-002): czy integracja HA ma łączyć się z grzałką
   przez `bluetooth_proxy` na ESP32 (obecna architektura, wymaga parowania przez proxy),
   czy ESP32 sam trzyma połączenie (`ble_client`) i wystawia encje do HA przez ESPHome.
   Od tego zależy, czy custom integration w ogóle zostaje, czy repo staje się „ESPHome config +
   dokumentacja”.

## Etap 3 — SPEC-003: Odkodowanie i poprawa wartości (iteracyjnie)

Problem: HA pokazuje złe wartości z KTX 4. Kod zakłada format MOA:
`[cur_lo, cur_hi, tgt_lo, tgt_hi]`, little-endian `uint16 / 10`, tryby `0x20/0x21`.
KTX 4 może różnić się układem, skalą, znakiem, zestawem charakterystyk albo semantyką trybów.

### 3a. Rozpoznanie (bez zmian w kodzie integracji)
1. **Pełny zrzut GATT** KTX 4: wszystkie serwisy i charakterystyki (nie tylko `d97352b1..b3`),
   właściwości (read/write/notify), długości. Przez ESP32 (lambda w ESPHome logująca hex)
   lub skrypt `tools/ktx4_probe.py` (bleak), jeśli da się połączyć z PC przez proxy.
2. Zapis w `docs/protocol/KTX4_BLE.md` (tabela charakterystyk, status `unverified`).

### 3b. Pętla pomiarowa (powtarzana do skutku)
Każda iteracja = jeden plik `docs/protocol/captures/NNN-<opis>.md`:
1. Ustawić znany stan (np. z aplikacji Terma BlueLine / przycisku: tryb, temperatura zadana).
2. Odczytać **surowe bajty** wszystkich charakterystyk (hex) + zapisać wartości referencyjne:
   wyświetlacz/diody grzałki, aplikacja, termometr, watomierz (czy grzeje).
3. Zmienić **jedną** rzecz (np. zadana 45 → 50 °C) i powtórzyć odczyt. Różnica bajtów
   pokazuje, które bajty kodują tę wartość.
4. Postawić hipotezę (offset, endianness, skala `/10`, `/2`, `-40`, signed, bitfield trybu)
   i zapisać ją w `KTX4_BLE.md` ze statusem `hypothesis` + odnośnikiem do captures.
5. Potwierdzić hipotezę na **co najmniej dwóch** innych stanach → status `verified`.

Proponowana sekwencja pomiarów: (1) stan spoczynkowy OFF, (2) ON bez zmian,
(3) kilka temperatur zadanych elementu (min, środek, max), (4) temperatura pokojowa
vs termometr, (5) tryby z przycisku vs z aplikacji, (6) grzanie vs osiągnięta temperatura,
(7) ewentualne timery / tryb „boost” / harmonogram, jeśli KTX 4 je ma.

### 3c. Implementacja dekodera (schema → testy → kod)
1. Wydzielić czysty moduł `protocol.py` (bez importów HA): `decode_*(bytes) -> dataclass`,
   `encode_*(...) -> bytes`. `api.py` tylko transportuje bajty.
2. **Fixtures z captures** (`tests/fixtures/captures/*.json`: hex + oczekiwane wartości)
   → testy złotych wartości (`pytest`). Najpierw test czerwony, potem poprawka dekodera.
3. Limity (`MIN/MAX_*_TEMP`) i tryby (`OperatingMode`) zgodne z `KTX4_BLE.md`.
4. Wdrożenie na HA → porównanie z rzeczywistością → nowy capture, jeśli coś się nie zgadza.
5. **Zapisy (write)** dopiero po zweryfikowaniu odczytów; każdy zapis z read-back i logiem hex.

### 3d. Encje
Dopasować encje do tego, co KTX 4 faktycznie ma (np. jeśli nie ma czujnika pokojowego —
usunąć klimat „Room”, jeśli ma dodatkowe tryby — `preset_modes`).

## Etap 4 — SPEC-004: Stabilność i modernizacja (opcjonalnie)

✅ Zrobione 2026-12-17: `runtime_data`, wydania `v0.1.0` i `v0.1.1`, automatyczne wydania (commitizen),
PR do HACS default (hacs/default#16649). Notify zamiast pollingu i stałe połączenie → osobny spec później.

- `ConfigFlowResult` zamiast `FlowResult`, `entry.runtime_data` zamiast `hass.data`.
- Obsługa `client.pair()` zależnie od wyniku SPEC-002.
- Interwał odpytywania, ewentualnie notify zamiast pollingu (jeśli KTX 4 wspiera).
- Testy config flow i coordinatora (`pytest-homeassistant-custom-component`).
- Wydanie `v0.1.0` (tag, release HACS).

---

## Cel: wszystko, co potrafi aplikacja BlueLine (decyzja 2026-12-10)

Źródła: `docs/protocol/APP_ANALYSIS.md` (zdekompilowana aplikacja 2.3.8) + instrukcja KTX 4 Blue.

| Funkcja aplikacji | Protokół | W HA | Spec |
| :--- | :--- | :--- | :--- |
| Odczyt temperatur, trybu | b1–b3 | climate ×2, sensory | ✅ SPEC-003 |
| Pełna tabela trybów (timer z wyłączeniem albo powrotem do poprzedniego trybu, antifreeze, błędy E1/E2…) | b3 | tryb ✅; ostrzeżenia o błędach w HA — później | ✅ SPEC-006 |
| Timer: pozostały czas | b6 | sensor | ✅ SPEC-006 |
| Licznik czasu grzania → energia | b4 + moc znamionowa | czas grzania + energia (Energy dashboard) | ✅ SPEC-006 |
| Zegar grzałki, diagnostyka, klasa urządzenia | b5, b8 | sensory diagnostyczne | ✅ SPEC-006 |
| Włącz/wyłącz, tryb ręczny pokój/grzałka, temperatura | b3 + b1/b2 | climate (HVAC + target), `select` trybu | SPEC-007 (zapisy) |
| Start/stop timera (1–240 min, pokój/grzałka) | b1/b2 + b3 + b6 | akcja `start_timer`, przycisk stop | SPEC-007 |
| Reset licznika czasu grzania | b4 ← `00 00 00 00` | przycisk | SPEC-007 |
| Synchronizacja zegara | b5 | automatycznie przy odczycie | SPEC-007 |
| Harmonogram tygodniowy (odczyt, zapis), wcześniejszy start | `d973f2e0` + b7 | kalendarz + sensory ✅ (odczyt); akcja `set_schedule` — faza C | ✅ SPEC-005 faza A; faza C po SPEC-007 |
| Wybór czujnika (grzałka / pokój / zewnętrzny BLE) | ? (jeszcze nie znalezione w aplikacji) | — | do zbadania |

Kolejność (zaktualizowana 2026-12-10): ✅ SPEC-006 → ✅ SPEC-005 faza A (odczyt harmonogramu) → SPEC-007 (zapisy) → SPEC-005 faza C (zapis harmonogramu)
→ SPEC-001 (zmiana nazw) → SPEC-004 (stabilność, np. stałe połączenie).

## Kolejność (2026-12-09)

Po capture 001 robimy najpierw **SPEC-003 (odczyty, tylko do odczytu)**, potem SPEC-001 (rename).
Tooling z SPEC-001 przeszedł do SPEC-003 krok 1.

## Decyzje (2026-12-08)

- Domena `terma_blue` (2026-12-15; wcześniej `terma_ktx4_blue`).
- `HA_custom_thermostat_panel/` usuwamy; tłumaczenia tylko EN + PL.
- Architektura: ESP32 paruje się z grzałką jednorazowo (`docs/esphome/ktx4-pairing.yaml`), potem
  bloki `ble_client` są usuwane, a integracja HA łączy się przez ESP32 (zakładany `bluetooth_proxy`,
  do potwierdzenia w SPEC-002). Custom integration zostaje.
- Złe są na pewno: temperatura w pokoju i temperatura zadana. Konkretne wartości zbieramy w trakcie
  SPEC-003.

Szczegółowe specy: `docs/specs/001-rebrand-ktx4-and-tooling.md`,
`docs/specs/002-esp32-pairing-guide.md` (Draft).
