"""Binary sensors: car connected, charging, the building meter link and meter faults."""

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.components.binary_sensor.const import BinarySensorDeviceClass
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import EtrelConfigEntry
from .entity import EtrelEntity, connector_device, connector_of, load_guard_of, meter_device
from .etrel_modbus import ConnectorState, LoadGuardReading

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class EtrelBinarySensorDescription[SourceT](BinarySensorEntityDescription):
    """Describes one binary sensor and how to read it from its source."""

    is_on_fn: Callable[[SourceT], bool]


CONNECTOR_BINARY_SENSORS: tuple[EtrelBinarySensorDescription[ConnectorState], ...] = (
    EtrelBinarySensorDescription[ConnectorState](
        key="vehicle_connected",
        translation_key="vehicle_connected",
        device_class=BinarySensorDeviceClass.PLUG,
        is_on_fn=lambda state: state.status.vehicle_connected,
    ),
    EtrelBinarySensorDescription[ConnectorState](
        key="charging",
        translation_key="charging",
        device_class=BinarySensorDeviceClass.BATTERY_CHARGING,
        is_on_fn=lambda state: state.is_charging,
    ),
    EtrelBinarySensorDescription[ConnectorState](
        key="current_without_vehicle",
        translation_key="current_without_vehicle",
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda state: state.current_without_vehicle,
    ),
)

METER_BINARY_SENSORS: tuple[EtrelBinarySensorDescription[LoadGuardReading], ...] = (
    EtrelBinarySensorDescription[LoadGuardReading](
        key="meter_connected",
        translation_key="meter_connected",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        is_on_fn=lambda meter: meter.connected,
    ),
)


class EtrelBinarySensor[SourceT](EtrelEntity[SourceT], BinarySensorEntity):
    """A binary sensor whose state comes from one source in the snapshot."""

    entity_description: EtrelBinarySensorDescription[SourceT]

    @property
    def is_on(self) -> bool | None:
        """Return the state, or None when the source is missing."""
        source = self.source
        return None if source is None else self.entity_description.is_on_fn(source)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EtrelConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the binary sensors for what the first poll found."""
    coordinator = entry.runtime_data
    entities: list[BinarySensorEntity] = []
    for number in coordinator.connectors:
        device = connector_device(coordinator, number)
        entities.extend(
            EtrelBinarySensor(coordinator, description, device, connector_of(number))
            for description in CONNECTOR_BINARY_SENSORS
        )
    if load_guard_of(coordinator.data) is not None:
        device = meter_device(coordinator)
        entities.extend(
            EtrelBinarySensor(coordinator, description, device, load_guard_of)
            for description in METER_BINARY_SENSORS
        )
    async_add_entities(entities)
