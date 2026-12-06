"""Tests for the devices in ``entity.py``."""

from typing import Any, cast

from homeassistant.helpers.device_registry import DeviceInfo

from custom_components.etrel.const import DOMAIN
from custom_components.etrel.entity import CHARGER_KEY, DeviceRef


class ClassDeviceInfo:
    """Stands in for the device info class of Home Assistant 2026.12 and newer."""

    def __init__(self, **fields: object) -> None:
        """Keep the fields that were set."""
        self._fields = fields

    def as_dict(self) -> dict[str, Any]:
        """Return the fields that were set, as the real class does."""
        return dict(self._fields)

    def keys(self) -> list[str]:
        """Fail, because unpacking the real class is deprecated."""
        raise AssertionError("the device info must not be unpacked")


def test_registry_fields_of_a_dictionary_device_info() -> None:
    """Before Home Assistant 2026.12, a device info is a plain dictionary."""
    info = DeviceInfo(identifiers={(DOMAIN, "1")}, name="Charger")

    fields = DeviceRef(CHARGER_KEY, info).registry_fields()

    assert fields == {"identifiers": {(DOMAIN, "1")}, "name": "Charger"}


def test_registry_fields_use_as_dict_when_there_is_one() -> None:
    """Since Home Assistant 2026.12, a device info is a class with ``as_dict()``."""
    info = cast(DeviceInfo, ClassDeviceInfo(identifiers={(DOMAIN, "1")}, name="Charger"))

    fields = DeviceRef(CHARGER_KEY, info).registry_fields()

    assert fields == {"identifiers": {(DOMAIN, "1")}, "name": "Charger"}
