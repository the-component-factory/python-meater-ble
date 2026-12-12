"""Decode the data that MEATER probes send.

The formats come from reverse engineering by the community, for example
https://github.com/nathanfaber/meaterble (MEATER, MEATER+) and
https://github.com/yyrliu/meater-pro-display (MEATER Pro, MEATER 2 Plus).
"""

from __future__ import annotations

from dataclasses import dataclass
import struct

from .exceptions import MeaterUnsupportedDeviceError

# MEATER Pro: six signed int16 values in 1/32 °C, from the tip to the handle.
_PRO_TEMPERATURE_LENGTH = 12
_PRO_BATTERY_LENGTH = 5
# MEATER and MEATER+: 6 or 8 bytes, starting with three uint16 values.
_CLASSIC_TEMPERATURE_LENGTHS = range(6, 9)
_CLASSIC_BATTERY_MIN_LENGTH = 2


@dataclass(frozen=True, slots=True, kw_only=True)
class MeaterTemperatures:
    """Temperatures that a probe reports, in °C."""

    tip: float
    ambient: float
    # The MEATER Pro and MEATER 2 Plus have four more sensors between the tip
    # and the handle, ordered from the tip. The MEATER and MEATER+ have none.
    internal: tuple[float, ...] = ()


def _classic_to_celsius(raw: int) -> float:
    return (raw + 8) / 16


def parse_temperatures(data: bytes) -> MeaterTemperatures:
    """Decode the value of the temperature characteristic."""
    if len(data) == _PRO_TEMPERATURE_LENGTH:
        values = struct.unpack("<6h", data)
        # The last sensor sits in the handle and measures the ambient air.
        return MeaterTemperatures(
            tip=values[0] / 32,
            ambient=values[5] / 32,
            internal=tuple(value / 32 for value in values[1:5]),
        )
    if len(data) in _CLASSIC_TEMPERATURE_LENGTHS:
        tip, raw_ambient, ambient_offset = struct.unpack_from("<3H", data)
        # The probe sends the raw handle reading. The MEATER app corrects it
        # with the tip temperature to get the ambient temperature.
        ambient = tip + max(
            0, (raw_ambient - min(48, ambient_offset)) * 16 * 589 // 1487
        )
        return MeaterTemperatures(
            tip=_classic_to_celsius(tip), ambient=_classic_to_celsius(ambient)
        )
    msg = f"Unknown temperature data: {data.hex()}"
    raise MeaterUnsupportedDeviceError(msg)


def parse_battery(data: bytes) -> int:
    """Decode the value of the battery characteristic to a percentage."""
    if len(data) == _PRO_BATTERY_LENGTH:
        # A full MEATER Pro can briefly report 101 %.
        return min(data[0], 100)
    if len(data) >= _CLASSIC_BATTERY_MIN_LENGTH:
        # The MEATER and MEATER+ report the level in steps of 10 %.
        return min(int.from_bytes(data[:2], "little") * 10, 100)
    msg = f"Unknown battery data: {data.hex()}"
    raise MeaterUnsupportedDeviceError(msg)
