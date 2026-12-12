"""Tests for decoding MEATER data."""

import pytest

from aiomeater_ble import (
    MeaterTemperatures,
    MeaterUnsupportedDeviceError,
    parse_battery,
    parse_temperatures,
)

from .fake_probe import CLASSIC_TEMPERATURE, PRO_TEMPERATURE


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        pytest.param(
            CLASSIC_TEMPERATURE,
            MeaterTemperatures(tip=22.0, ambient=25.125),
            id="classic",
        ),
        pytest.param(
            bytes.fromhex("580138003000"),
            MeaterTemperatures(tip=22.0, ambient=25.125),
            id="classic_6_bytes",
        ),
        pytest.param(
            bytes.fromhex("580110003000"),
            MeaterTemperatures(tip=22.0, ambient=22.0),
            id="classic_ambient_below_offset",
        ),
        pytest.param(
            PRO_TEMPERATURE,
            MeaterTemperatures(
                tip=20.84375,
                ambient=22.0625,
                internal=(19.1875, 20.875, 20.875, 20.875),
            ),
            id="pro",
        ),
        pytest.param(
            bytes.fromhex("7d027e027e027f027f029e02"),
            MeaterTemperatures(
                tip=19.90625,
                ambient=20.9375,
                internal=(19.9375, 19.9375, 19.96875, 19.96875),
            ),
            id="pro_room_temperature",
        ),
        pytest.param(
            bytes.fromhex("e8ff000000000000000000001700"),
            None,
            id="unknown_length",
        ),
    ],
)
def test_parse_temperatures(data: bytes, expected: MeaterTemperatures | None) -> None:
    """Test decoding the temperature characteristic."""
    if expected is None:
        with pytest.raises(MeaterUnsupportedDeviceError):
            parse_temperatures(data)
    else:
        assert parse_temperatures(data) == expected


def test_parse_pro_negative_temperatures() -> None:
    """Test the MEATER Pro sends signed values."""
    data = bytes.fromhex("e8ffe0ff0000000000000a00")
    assert parse_temperatures(data) == MeaterTemperatures(
        tip=-0.75, ambient=0.3125, internal=(-1.0, 0.0, 0.0, 0.0)
    )


def test_parse_temperatures_too_short() -> None:
    """Test short temperature data is refused."""
    with pytest.raises(MeaterUnsupportedDeviceError):
        parse_temperatures(b"\x01\x02")


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        pytest.param(bytes.fromhex("0800"), 80, id="classic"),
        pytest.param(bytes.fromhex("0b00"), 100, id="classic_capped"),
        pytest.param(bytes.fromhex("5a00000000"), 90, id="pro"),
        pytest.param(bytes.fromhex("6500000000"), 100, id="pro_capped"),
    ],
)
def test_parse_battery(data: bytes, expected: int) -> None:
    """Test decoding the battery characteristic."""
    assert parse_battery(data) == expected


def test_parse_battery_too_short() -> None:
    """Test short battery data is refused."""
    with pytest.raises(MeaterUnsupportedDeviceError):
        parse_battery(b"\x01")
