"""Asynchronous Python client for MEATER thermometers over Bluetooth."""

from __future__ import annotations

import asyncio
from contextlib import suppress
import logging
from typing import TYPE_CHECKING

from bleak import BleakClient
from bleak.exc import BleakError
from bleak_retry_connector import establish_connection

from .const import (
    BATTERY_CHAR_UUID,
    FIRMWARE_REVISION_CHAR_UUID,
    HARDWARE_REVISION_CHAR_UUID,
    SERIAL_NUMBER_CHAR_UUID,
    TEMPERATURE_CHAR_UUID,
)
from .exceptions import MeaterConnectionError, MeaterError, MeaterUnsupportedDeviceError
from .parser import MeaterTemperatures, parse_battery, parse_temperatures

if TYPE_CHECKING:
    from collections.abc import Callable

    from bleak.backends.characteristic import BleakGATTCharacteristic
    from bleak.backends.device import BLEDevice

_LOGGER = logging.getLogger(__package__)


async def _read_string(client: BleakClient, uuid: str) -> str | None:
    """Read a string characteristic, if the probe has it."""
    if not (characteristic := client.services.get_characteristic(uuid)):
        return None
    value = bytes(await client.read_gatt_char(characteristic))
    return value.decode(errors="replace").strip("\x00 ")


class MeaterProbe:
    """A MEATER probe that stays connected and pushes its readings.

    A probe accepts one connection at a time. While the MEATER app or a
    MEATER Block is connected, the probe does not advertise and refuses
    other connections.
    """

    def __init__(self, ble_device: BLEDevice) -> None:
        """Initialize the probe."""
        self._ble_device = ble_device
        self._client: BleakClient | None = None
        self._connect_lock = asyncio.Lock()
        self._callbacks: list[Callable[[], None]] = []
        self.temperatures: MeaterTemperatures | None = None
        self.battery: int | None = None
        self.serial_number: str | None = None
        self.firmware_revision: str | None = None
        self.hardware_revision: str | None = None

    @property
    def address(self) -> str:
        """Return the Bluetooth address of the probe."""
        return self._ble_device.address

    @property
    def connected(self) -> bool:
        """Return if the probe is connected."""
        return self._client is not None and self._client.is_connected

    def set_ble_device(self, ble_device: BLEDevice) -> None:
        """Use a newer BLEDevice, for example from another Bluetooth adapter."""
        self._ble_device = ble_device

    def register_callback(self, callback: Callable[[], None]) -> Callable[[], None]:
        """Call the callback when a reading or the connection state changes.

        Return a function that removes the callback.
        """
        self._callbacks.append(callback)

        def _unregister() -> None:
            self._callbacks.remove(callback)

        return _unregister

    def _fire_callbacks(self) -> None:
        for callback in list(self._callbacks):
            callback()

    async def connect(self) -> None:
        """Connect to the probe, read it and subscribe to its readings."""
        async with self._connect_lock:
            if self.connected:
                return
            try:
                client = await establish_connection(
                    BleakClient,
                    self._ble_device,
                    self._ble_device.name or self._ble_device.address,
                    disconnected_callback=self._on_disconnect,
                )
            except (BleakError, TimeoutError) as err:
                msg = f"Could not connect to the probe: {err}"
                raise MeaterConnectionError(msg) from err

            self._client = client
            try:
                await self._subscribe(client)
            except MeaterError:
                await self._drop(client)
                raise
            except BleakError as err:
                await self._drop(client)
                msg = f"Could not read the probe: {err}"
                raise MeaterConnectionError(msg) from err
        self._fire_callbacks()

    async def _drop(self, client: BleakClient) -> None:
        self._client = None
        with suppress(BleakError):
            await client.disconnect()

    async def _subscribe(self, client: BleakClient) -> None:
        services = client.services
        temperature = services.get_characteristic(TEMPERATURE_CHAR_UUID)
        if temperature is None:
            msg = "The device has no MEATER temperature characteristic"
            raise MeaterUnsupportedDeviceError(msg)
        self.temperatures = parse_temperatures(
            bytes(await client.read_gatt_char(temperature))
        )
        await client.start_notify(temperature, self._on_temperature)

        if battery := services.get_characteristic(BATTERY_CHAR_UUID):
            self.battery = parse_battery(bytes(await client.read_gatt_char(battery)))
            if "notify" in battery.properties:
                await client.start_notify(battery, self._on_battery)

        self.serial_number = await _read_string(client, SERIAL_NUMBER_CHAR_UUID)
        self.firmware_revision = await _read_string(client, FIRMWARE_REVISION_CHAR_UUID)
        self.hardware_revision = await _read_string(client, HARDWARE_REVISION_CHAR_UUID)

    async def disconnect(self) -> None:
        """Disconnect from the probe."""
        client, self._client = self._client, None
        if client is not None:
            with suppress(BleakError):
                await client.disconnect()
            self._fire_callbacks()

    def _on_disconnect(self, client: BleakClient) -> None:
        if client is not self._client:
            return
        _LOGGER.debug("%s disconnected", self.address)
        self._client = None
        self._fire_callbacks()

    def _on_temperature(
        self, _characteristic: BleakGATTCharacteristic, data: bytearray
    ) -> None:
        try:
            self.temperatures = parse_temperatures(bytes(data))
        except MeaterUnsupportedDeviceError:
            _LOGGER.debug("Ignoring temperature data %s", data.hex())
            return
        self._fire_callbacks()

    def _on_battery(
        self, _characteristic: BleakGATTCharacteristic, data: bytearray
    ) -> None:
        try:
            self.battery = parse_battery(bytes(data))
        except MeaterUnsupportedDeviceError:
            _LOGGER.debug("Ignoring battery data %s", data.hex())
            return
        self._fire_callbacks()
