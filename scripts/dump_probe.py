"""Print every GATT characteristic of a MEATER probe and its live readings.

Close the MEATER app and disable the Home Assistant entry first, because the
probe accepts one connection at a time.

Run: uv run python scripts/dump_probe.py
"""

import asyncio

from bleak import BleakClient, BleakScanner
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.exc import BleakError

from aiomeater_ble import PROBE_SERVICE_UUIDS, parse_battery, parse_temperatures
from aiomeater_ble.const import BATTERY_CHAR_UUID, TEMPERATURE_CHAR_UUID


def _on_notify(characteristic: BleakGATTCharacteristic, data: bytearray) -> None:
    decoded: object = None
    if characteristic.uuid == TEMPERATURE_CHAR_UUID:
        decoded = parse_temperatures(bytes(data))
    elif characteristic.uuid == BATTERY_CHAR_UUID:
        decoded = parse_battery(bytes(data))
    print(f"notify {characteristic.uuid}: {data.hex()} -> {decoded}")


async def main() -> None:
    """Find a probe, read all characteristics and print notifications."""
    device = await BleakScanner.find_device_by_filter(
        lambda _device, adv: not PROBE_SERVICE_UUIDS.isdisjoint(adv.service_uuids),
        timeout=30,
    )
    if device is None:
        print("No MEATER probe found")
        return
    print(f"Found {device.name} {device.address}")
    async with BleakClient(device) as client:
        for service in client.services:
            print(f"service {service.uuid} {service.description}")
            for char in service.characteristics:
                value = ""
                if "read" in char.properties:
                    try:
                        raw = bytes(await client.read_gatt_char(char))
                        value = f"{raw.hex()} {raw!r}"
                    except BleakError as err:
                        value = f"read failed: {err}"
                print(f"  char {char.uuid} {char.properties} {value}")
        for uuid in (TEMPERATURE_CHAR_UUID, BATTERY_CHAR_UUID):
            if client.services.get_characteristic(uuid):
                await client.start_notify(uuid, _on_notify)
        await asyncio.sleep(30)


asyncio.run(main())
