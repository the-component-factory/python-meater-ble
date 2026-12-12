"""Tests for the connection to a MEATER probe."""

from __future__ import annotations

from contextlib import contextmanager
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock, patch

from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
import pytest

from aiomeater_ble import (
    MeaterConnectionError,
    MeaterProbe,
    MeaterTemperatures,
    MeaterUnsupportedDeviceError,
)
from aiomeater_ble.const import BATTERY_CHAR_UUID, TEMPERATURE_CHAR_UUID

from .fake_probe import PRO_BATTERY, PRO_TEMPERATURE, FakeBleakClient

if TYPE_CHECKING:
    from collections.abc import Iterator

ADDRESS = "B8:1F:5E:4A:5E:EF"


@pytest.fixture(name="ble_device")
def ble_device_fixture() -> BLEDevice:
    """Return the BLEDevice of the probe."""
    return BLEDevice(ADDRESS, "MEATER", None)


@contextmanager
def _connect_to(client: FakeBleakClient | Exception) -> Iterator[AsyncMock]:
    async def _establish_connection(*_args: Any, **kwargs: Any) -> FakeBleakClient:
        if isinstance(client, Exception):
            raise client
        client.disconnected_callback = kwargs["disconnected_callback"]
        return client

    with patch(
        "aiomeater_ble.device.establish_connection",
        AsyncMock(side_effect=_establish_connection),
    ) as mock:
        yield mock


async def test_connect_classic(ble_device: BLEDevice) -> None:
    """Test connecting to a MEATER reads it and subscribes to updates."""
    client = FakeBleakClient()
    probe = MeaterProbe(ble_device)
    callback = MagicMock()
    probe.register_callback(callback)

    with _connect_to(client) as mock:
        await probe.connect()
        # A second call keeps the connection.
        await probe.connect()

    assert mock.call_count == 1
    assert probe.address == ADDRESS
    assert probe.connected
    assert probe.temperatures == MeaterTemperatures(tip=22.0, ambient=25.125)
    assert probe.battery == 80
    assert probe.serial_number == "12F1F82804D54FB6"
    assert probe.firmware_revision == "v1.0.5_4"
    assert probe.hardware_revision == "01|00"
    assert set(client.notify_callbacks) == {TEMPERATURE_CHAR_UUID, BATTERY_CHAR_UUID}
    callback.assert_called_once()


async def test_connect_pro(ble_device: BLEDevice) -> None:
    """Test connecting to a probe without device information."""
    client = FakeBleakClient(
        temperature=PRO_TEMPERATURE,
        battery=PRO_BATTERY,
        battery_notify=False,
        serial=None,
        firmware=None,
        hardware=None,
    )
    probe = MeaterProbe(ble_device)

    with _connect_to(client):
        await probe.connect()

    assert probe.temperatures == MeaterTemperatures(
        tip=20.84375,
        ambient=22.0625,
        internal=(19.1875, 20.875, 20.875, 20.875),
    )
    assert probe.battery == 90
    assert probe.serial_number is None
    assert probe.firmware_revision is None
    assert probe.hardware_revision is None
    assert set(client.notify_callbacks) == {TEMPERATURE_CHAR_UUID}


async def test_connect_without_battery(ble_device: BLEDevice) -> None:
    """Test a probe without a battery characteristic."""
    probe = MeaterProbe(ble_device)

    with _connect_to(FakeBleakClient(battery=None)):
        await probe.connect()

    assert probe.battery is None


async def test_notifications(ble_device: BLEDevice) -> None:
    """Test the probe pushes new readings."""
    client = FakeBleakClient()
    probe = MeaterProbe(ble_device)
    with _connect_to(client):
        await probe.connect()
    callback = MagicMock()
    unregister = probe.register_callback(callback)

    client.notify(TEMPERATURE_CHAR_UUID, bytes.fromhex("680138003000"))
    assert probe.temperatures == MeaterTemperatures(tip=23.0, ambient=26.125)
    client.notify(BATTERY_CHAR_UUID, bytes.fromhex("0700"))
    assert probe.battery == 70
    assert callback.call_count == 2

    # Data in an unknown format keeps the last reading.
    client.notify(TEMPERATURE_CHAR_UUID, b"\x01")
    client.notify(BATTERY_CHAR_UUID, b"\x01")
    assert probe.temperatures == MeaterTemperatures(tip=23.0, ambient=26.125)
    assert probe.battery == 70
    assert callback.call_count == 2

    unregister()
    client.notify(BATTERY_CHAR_UUID, bytes.fromhex("0600"))
    assert callback.call_count == 2


async def test_connection_lost(ble_device: BLEDevice) -> None:
    """Test the callbacks run when the probe disconnects."""
    client = FakeBleakClient()
    probe = MeaterProbe(ble_device)
    with _connect_to(client):
        await probe.connect()
    callback = MagicMock()
    probe.register_callback(callback)

    client.drop()

    assert not probe.connected
    callback.assert_called_once()
    # The last readings stay available.
    assert probe.temperatures is not None


async def test_disconnect(ble_device: BLEDevice) -> None:
    """Test disconnecting from the probe."""
    client = FakeBleakClient()
    probe = MeaterProbe(ble_device)
    with _connect_to(client):
        await probe.connect()
    callback = MagicMock()
    probe.register_callback(callback)

    await probe.disconnect()
    # Disconnecting again does nothing.
    await probe.disconnect()

    assert not probe.connected
    assert client.disconnect_calls == 1
    callback.assert_called_once()


async def test_disconnect_callback_from_old_client(ble_device: BLEDevice) -> None:
    """Test a disconnect of an old connection does not affect the new one."""
    old_client = FakeBleakClient()
    new_client = FakeBleakClient()
    probe = MeaterProbe(ble_device)
    with _connect_to(old_client):
        await probe.connect()
    old_client.is_connected = False
    with _connect_to(new_client):
        await probe.connect()

    old_client.drop()

    assert probe.connected


@pytest.mark.parametrize("error", [BleakError("No route"), TimeoutError()])
async def test_connect_error(ble_device: BLEDevice, error: Exception) -> None:
    """Test a failed connection raises MeaterConnectionError."""
    probe = MeaterProbe(ble_device)

    with _connect_to(error), pytest.raises(MeaterConnectionError):
        await probe.connect()

    assert not probe.connected


async def test_read_error(ble_device: BLEDevice) -> None:
    """Test a failed read disconnects and raises MeaterConnectionError."""
    client = FakeBleakClient(read_error=True)
    probe = MeaterProbe(ble_device)

    with _connect_to(client), pytest.raises(MeaterConnectionError):
        await probe.connect()

    assert not probe.connected
    assert client.disconnect_calls == 1


@pytest.mark.parametrize(
    "client",
    [
        pytest.param(FakeBleakClient(temperature=None), id="no_characteristic"),
        pytest.param(FakeBleakClient(temperature=b"\x01"), id="unknown_format"),
    ],
)
async def test_unsupported_device(
    ble_device: BLEDevice, client: FakeBleakClient
) -> None:
    """Test a device that is not a known MEATER probe."""
    probe = MeaterProbe(ble_device)

    with _connect_to(client), pytest.raises(MeaterUnsupportedDeviceError):
        await probe.connect()

    assert not probe.connected
    assert client.disconnect_calls == 1


async def test_set_ble_device(ble_device: BLEDevice) -> None:
    """Test the probe connects with the newest BLEDevice."""
    probe = MeaterProbe(ble_device)
    new_device = BLEDevice(ADDRESS, "MEATER", {"path": "/org/bluez/hci1"})
    probe.set_ble_device(new_device)

    with _connect_to(FakeBleakClient()) as mock:
        await probe.connect()

    assert mock.call_args.args[1] is new_device
