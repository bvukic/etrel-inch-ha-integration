"""Devices and the base class shared by every Etrel entity.

Devices, as the user sees them:

- One device per charger. On a single-connector charger it also holds the connector's
  entities.
- On an INCH Duo, one child device per connector. A child device is Home Assistant's
  lightweight "part of another device", shown under the charger.
- One device for the building meter, such as an Etrel Load Guard, when it is read. It is a
  separate physical device, so it is a full device linked to the charger.

Both links use the charger's device registry ID, so the charger device is registered
first, in ``async_setup_entry``.

Entities take their values from a "source": a connector state, the building meter reading
or the cluster reading inside the coordinator's latest snapshot. ``source_fn`` picks the
source from the snapshot; it returns None when the source is missing, which makes the
entity unavailable.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.helpers.device_registry import ChildDeviceInfo, DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import EtrelCoordinator
from .etrel_modbus import (
    ChargerSnapshot,
    ChargerVariant,
    ConnectorState,
    LoadGuardReading,
    Phase,
    PowerClusterReading,
)

VARIANT_NAMES = {ChargerVariant.INCH: "INCH", ChargerVariant.INCH_DUO: "INCH Duo"}
CHARGER_KEY = "charger"
METER_KEY = "building_meter"


def connector_key(connector: int) -> str:
    """Return the key of a connector, used in unique IDs."""
    return f"connector_{connector}"


@dataclass(frozen=True, slots=True)
class DeviceRef:
    """Where an entity belongs: its unique ID scope and its device."""

    scope: str
    info: DeviceInfo | ChildDeviceInfo

    def registry_fields(self) -> dict[str, Any]:
        """Return the device's fields, to pass to the device registry by keyword.

        Since Home Assistant 2026.12 a device info is a class with ``as_dict()``, and
        unpacking it with ``**`` is deprecated. Before that it was a plain dictionary.
        """
        as_dict = getattr(self.info, "as_dict", None)
        if callable(as_dict):
            fields: dict[str, Any] = as_dict()
            return fields
        return dict(self.info)


def _device_id(coordinator: EtrelCoordinator, key: str) -> str:
    serial = coordinator.serial_number
    return serial if key == CHARGER_KEY else f"{serial}_{key}"


def charger_device(coordinator: EtrelCoordinator) -> DeviceRef:
    """Return the charger's own device."""
    identity = coordinator.identity
    variant = coordinator.settings.effective_variant(identity)
    return DeviceRef(
        CHARGER_KEY,
        DeviceInfo(
            identifiers={(DOMAIN, _device_id(coordinator, CHARGER_KEY))},
            manufacturer=MANUFACTURER,
            model=VARIANT_NAMES[variant],
            model_id=identity.model,
            name=coordinator.config_entry.title,
            serial_number=identity.serial_number,
            hw_version=identity.hardware_version,
            sw_version=identity.software_version,
        ),
    )


def _charger_device_id(coordinator: EtrelCoordinator) -> str:
    if coordinator.charger_device_id is None:
        raise RuntimeError("the charger device has not been registered yet")
    return coordinator.charger_device_id


def connector_device(coordinator: EtrelCoordinator, connector: int) -> DeviceRef:
    """Return the device for a connector's entities.

    A single-connector charger keeps them on the charger device. A Duo gets one child
    device per connector. The scope stays ``connector_N`` either way, so unique IDs do not
    change when the model setting changes.
    """
    scope = connector_key(connector)
    if len(coordinator.connectors) == 1:
        return DeviceRef(scope, charger_device(coordinator).info)
    return DeviceRef(
        scope,
        ChildDeviceInfo(
            identifiers={(DOMAIN, _device_id(coordinator, scope))},
            parent_device_id=_charger_device_id(coordinator),
            translation_key="connector",
            translation_placeholders={"number": str(connector)},
        ),
    )


def meter_device(coordinator: EtrelCoordinator) -> DeviceRef:
    """Return the building meter's device."""
    return DeviceRef(
        METER_KEY,
        DeviceInfo(
            identifiers={(DOMAIN, _device_id(coordinator, METER_KEY))},
            manufacturer=MANUFACTURER,
            model="Load Guard",
            name=f"{coordinator.config_entry.title} building meter",
            via_device_id=_charger_device_id(coordinator),
        ),
    )


def device_keys(coordinator: EtrelCoordinator) -> set[str]:
    """Return the identifiers of every device the charger currently has."""
    keys = {_device_id(coordinator, CHARGER_KEY)}
    if len(coordinator.connectors) > 1:
        keys |= {_device_id(coordinator, connector_key(n)) for n in coordinator.connectors}
    if load_guard_of(coordinator.data) is not None:
        keys.add(_device_id(coordinator, METER_KEY))
    return keys


def connector_of(connector: int) -> Callable[[ChargerSnapshot], ConnectorState | None]:
    """Return a source function for one connector."""

    def source(snapshot: ChargerSnapshot) -> ConnectorState | None:
        try:
            return snapshot.connector(connector)
        except KeyError:
            return None

    return source


def load_guard_of(snapshot: ChargerSnapshot | None) -> LoadGuardReading | None:
    """Return the building meter reading, if it was read."""
    if snapshot is None or snapshot.power_management is None:
        return None
    return snapshot.power_management.load_guard


def cluster_of(snapshot: ChargerSnapshot) -> PowerClusterReading | None:
    """Return the power cluster reading, if port 503 was read."""
    if snapshot.power_management is None:
        return None
    return snapshot.power_management.cluster


class EtrelEntity[SourceT](CoordinatorEntity[EtrelCoordinator]):
    """Base class: unique ID, device, phase name and the source of the values."""

    _attr_has_entity_name = True
    _attr_device_info: DeviceInfo | ChildDeviceInfo

    def __init__(
        self,
        coordinator: EtrelCoordinator,
        description: EntityDescription,
        device: DeviceRef,
        source_fn: Callable[[ChargerSnapshot], SourceT | None],
        phase: Phase | None = None,
    ) -> None:
        """Bind the entity to its device and source."""
        super().__init__(coordinator)
        self.entity_description = description
        self._source_fn = source_fn
        self._attr_unique_id = f"{coordinator.serial_number}_{device.scope}_{description.key}"
        self._attr_device_info = device.info
        if phase is not None:
            self._attr_translation_placeholders = {"phase": coordinator.settings.phase_name(phase)}

    @property
    def source(self) -> SourceT | None:
        """Return this entity's part of the latest snapshot."""
        return self._source_fn(self.coordinator.data)

    @property
    def available(self) -> bool:
        """Return whether the last poll worked and this entity's source was read."""
        return super().available and self.source is not None
