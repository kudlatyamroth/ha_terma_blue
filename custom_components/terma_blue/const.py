"""Constants for the Terma KTX 4 Blue integration (domain still terma_blue until SPEC-001)."""

DOMAIN = "terma_blue"

MANUFACTURER = "Terma"

# BLE service and characteristic UUIDs (docs/protocol/KTX4_BLE.md)
SERVICE_UUID = "d97352b0-d19e-11e2-9e96-0800200c9a66"
# Present only on V2 firmware (new app: HeaterProtocol.forSession picks codec V2), APP_ANALYSIS.md
SERVICE_V2_UUID = "d97302c1-d19e-11e2-9e96-0800200c9a66"
TERMA_MAC_PREFIX = "CC:22:37:1"  # the new app's scan filter; does not tell the model
CHAR_ROOM_TEMP = "d97352b1-d19e-11e2-9e96-0800200c9a66"
CHAR_ELEMENT_TEMP = "d97352b2-d19e-11e2-9e96-0800200c9a66"
CHAR_MODE = "d97352b3-d19e-11e2-9e96-0800200c9a66"
CHAR_HEATING_COUNTER = "d97352b4-d19e-11e2-9e96-0800200c9a66"  # app: POWER_CONSUMPTION
CHAR_CLOCK = "d97352b5-d19e-11e2-9e96-0800200c9a66"  # app: DATE
CHAR_TIMER = "d97352b6-d19e-11e2-9e96-0800200c9a66"
CHAR_EARLY_START = "d97352b7-d19e-11e2-9e96-0800200c9a66"  # app: EARLIER_START
CHAR_DIAGNOSTIC = "d97352b8-d19e-11e2-9e96-0800200c9a66"

# Data transfer service (weekly schedule)
SERVICE_DATA_UUID = "d973f2e0-b19e-11e2-9e96-0800200c9a66"
CHAR_RECEIVE_DATA = "d973f2e1-b19e-11e2-9e96-0800200c9a66"  # read requests go here
CHAR_SEND_DATA = "d973f2e2-b19e-11e2-9e96-0800200c9a66"  # schedule frames are read here

# Pairing passkey (verified, docs/esphome/ktx4-pairing.yaml)
DEFAULT_PAIRING_CODE = "123456"

# Poll interval in seconds; the heater accepts one connection at a time, so keep polls sparse.
UPDATE_INTERVAL = 300

# Rated power of the heating element, for the energy sensor (options flow). The default is the
# owner's 200 W element; the app accepts 120-1000 W.
CONF_RATED_POWER = "rated_power"
DEFAULT_RATED_POWER = 200
MIN_RATED_POWER = 120
MAX_RATED_POWER = 1000

# Weekly schedule refresh (SPEC-005): hours between reads, 0 = only with the button.
CONF_SCHEDULE_INTERVAL = "schedule_interval"
DEFAULT_SCHEDULE_INTERVAL = 72
MIN_SCHEDULE_INTERVAL = 0
MAX_SCHEDULE_INTERVAL = 336
SCHEDULE_RETRY_DELAY = 3600  # seconds after a failed schedule read

# Timer settings on the device page, used by the Timer preset and as start_timer defaults.
DEFAULT_TIMER_MINUTES = 60
DEFAULT_TIMER_ROOM_TEMP = 22
DEFAULT_TIMER_ELEMENT_TEMP = 45
MAX_TIMER_MINUTES = 240

# Setpoint ranges, same as the BlueLine app (owner 2026-12-10, APP_ANALYSIS.md).
MIN_ROOM_TEMP = 15
MAX_ROOM_TEMP = 30
MIN_ELEMENT_TEMP = 30
MAX_ELEMENT_TEMP = 60
