"""Asynchronous Python client for MEATER thermometers over Bluetooth."""

from typing import Final

# Service that the MEATER and MEATER+ probes advertise.
MEATER_SERVICE_UUID: Final = "a75cc7fc-c956-488f-ac2a-2dbc08b63a04"
# Service that the MEATER Pro and MEATER 2 Plus probes advertise.
MEATER_PRO_SERVICE_UUID: Final = "c9e2746c-59f1-4e54-a0dd-e1e54555cf8b"
PROBE_SERVICE_UUIDS: Final = frozenset({MEATER_SERVICE_UUID, MEATER_PRO_SERVICE_UUID})

# Both probe generations use these characteristics.
TEMPERATURE_CHAR_UUID: Final = "7edda774-045e-4bbf-909b-45d1991a2876"
BATTERY_CHAR_UUID: Final = "2adb4877-68d8-4884-bd3c-d83853bf27b8"
SERIAL_NUMBER_CHAR_UUID: Final = "00002a25-0000-1000-8000-00805f9b34fb"
FIRMWARE_REVISION_CHAR_UUID: Final = "00002a26-0000-1000-8000-00805f9b34fb"
HARDWARE_REVISION_CHAR_UUID: Final = "00002a27-0000-1000-8000-00805f9b34fb"
