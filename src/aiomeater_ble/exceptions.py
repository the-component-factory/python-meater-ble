"""Asynchronous Python client for MEATER thermometers over Bluetooth."""


class MeaterError(Exception):
    """Generic MEATER exception."""


class MeaterConnectionError(MeaterError):
    """The probe could not be reached over Bluetooth."""


class MeaterUnsupportedDeviceError(MeaterError):
    """The device does not send data in a known MEATER format."""
