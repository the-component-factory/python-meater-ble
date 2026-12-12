"""A simulated BleakClient for a MEATER probe."""

from collections.abc import Callable
from typing import Any

from bleak.exc import BleakError

from aiomeater_ble.const import (
    BATTERY_CHAR_UUID,
    FIRMWARE_REVISION_CHAR_UUID,
    HARDWARE_REVISION_CHAR_UUID,
    SERIAL_NUMBER_CHAR_UUID,
    TEMPERATURE_CHAR_UUID,
)

# Tip 22.0 °C and ambient 25.125 °C.
CLASSIC_TEMPERATURE = bytes.fromhex("5801380030000000")
CLASSIC_BATTERY = bytes.fromhex("0800")
# Tip 20.84375 °C, four shaft sensors and ambient 22.0625 °C.
PRO_TEMPERATURE = bytes.fromhex("9b0266029c029c029c02c202")
PRO_BATTERY = bytes.fromhex("5a00000000")


class FakeCharacteristic:  # pylint: disable=too-few-public-methods
    """A GATT characteristic."""

    def __init__(self, uuid: str, properties: list[str]) -> None:
        """Initialize the characteristic."""
        self.uuid = uuid
        self.properties = properties


class FakeServices:  # pylint: disable=too-few-public-methods
    """The GATT services of the probe."""

    def __init__(self, characteristics: dict[str, FakeCharacteristic]) -> None:
        """Initialize the services."""
        self._characteristics = characteristics

    def get_characteristic(self, uuid: str) -> FakeCharacteristic | None:
        """Return a characteristic by UUID."""
        return self._characteristics.get(uuid)


class FakeBleakClient:
    """A BleakClient connected to a MEATER probe."""

    def __init__(
        self,
        *,
        temperature: bytes | None = CLASSIC_TEMPERATURE,
        battery: bytes | None = CLASSIC_BATTERY,
        battery_notify: bool = True,
        serial: bytes | None = b"12F1F82804D54FB6",
        firmware: bytes | None = b"v1.0.5_4\x00",
        hardware: bytes | None = b"01|00",
        read_error: bool = False,
    ) -> None:
        """Initialize the fake client."""
        self.values: dict[str, bytes] = {}
        characteristics: dict[str, FakeCharacteristic] = {}
        for uuid, value, properties in (
            (TEMPERATURE_CHAR_UUID, temperature, ["read", "notify"]),
            (
                BATTERY_CHAR_UUID,
                battery,
                ["read", "notify"] if battery_notify else ["read"],
            ),
            (SERIAL_NUMBER_CHAR_UUID, serial, ["read"]),
            (FIRMWARE_REVISION_CHAR_UUID, firmware, ["read"]),
            (HARDWARE_REVISION_CHAR_UUID, hardware, ["read"]),
        ):
            if value is not None:
                self.values[uuid] = value
                characteristics[uuid] = FakeCharacteristic(uuid, properties)
        self.services = FakeServices(characteristics)
        self.read_error = read_error
        self.is_connected = True
        self.notify_callbacks: dict[str, Callable[[Any, bytearray], None]] = {}
        self.disconnected_callback: Callable[[Any], None] | None = None
        self.disconnect_calls = 0

    async def read_gatt_char(self, characteristic: FakeCharacteristic) -> bytearray:
        """Read a characteristic."""
        if self.read_error:
            msg = "Read failed"
            raise BleakError(msg)
        return bytearray(self.values[characteristic.uuid])

    async def start_notify(
        self,
        characteristic: FakeCharacteristic,
        callback: Callable[[Any, bytearray], None],
    ) -> None:
        """Subscribe to a characteristic."""
        self.notify_callbacks[characteristic.uuid] = callback

    def notify(self, uuid: str, data: bytes) -> None:
        """Send a notification from the probe."""
        self.notify_callbacks[uuid](None, bytearray(data))

    async def disconnect(self) -> None:
        """Disconnect, like a real client calls the disconnected callback."""
        self.disconnect_calls += 1
        if not self.is_connected:
            msg = "Not connected"
            raise BleakError(msg)
        self.drop()

    def drop(self) -> None:
        """Lose the connection."""
        self.is_connected = False
        if self.disconnected_callback is not None:
            self.disconnected_callback(self)
