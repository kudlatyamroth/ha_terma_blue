# Credits & Thanks

This integration stands on the work of others. Thank you!

## Terma MOA Blue integration — [@johnfromul](https://github.com/johnfromul)

This project is a fork of [johnfromul/terma_moa_blue](https://github.com/johnfromul/terma_moa_blue),
the Home Assistant integration for the Terma MOA Blue heating element. The BLE transport, retry
logic, config flow and entity structure come from there, as does the original reverse engineering
of the Terma BlueLine protocol (GATT service `d97352b0-…`, characteristics `b1`/`b2`/`b3`).
Big thanks for publishing it under the MIT license — without it this KTX 4 port would have started
from zero.
Thanks also to [@Orfin2](https://github.com/Orfin2) for the upstream Frida work, the global
Bluetooth lock and polling jitter.

## "Terma KTX 4 to MQTT" gist — [@mantasindrasius](https://github.com/mantasindrasius)

[gist.github.com/mantasindrasius/338a272f217fad2f3064de68cf5b17a9](https://gist.github.com/mantasindrasius/338a272f217fad2f3064de68cf5b17a9)
— an ESP-IDF bridge written specifically for the KTX 4. It pointed us to the KTX 4 mode values
(`0` off, `5`/`6` manual, `7`/`8` schedule), the high-byte-first temperature layout and the pairing
flow (MITM encryption, passkey `123456`). Our captures confirmed these
(`docs/protocol/KTX4_BLE.md`). We used it as protocol reference only; no code was copied.
Thank you for sharing it!

## Home Assistant community

The thread
[Terma Blue Line Bluetooth radiators and heating elements](https://community.home-assistant.io/t/terma-blue-line-bluetooth-radiators-and-heating-elements/81325)
collected years of experiments with these devices: byte order discussions, ESPHome attempts and
the hint that a persistent connection works better than connect-per-poll. Thanks to everyone who
posted there.

## Others

- [Terma](https://www.terma.com/) — manufacturer of the KTX 4 Blue. This is an unofficial
  integration, not affiliated with or endorsed by Terma.
- [Home Assistant](https://www.home-assistant.io/), [ESPHome](https://esphome.io/),
  [Bleak](https://github.com/hbldh/bleak) and
  [bleak-retry-connector](https://github.com/Bluetooth-Devices/bleak-retry-connector).
