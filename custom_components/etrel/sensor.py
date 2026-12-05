"""Sensors for connectors, the building meter and the power cluster.

Each sensor is described by an ``EtrelSensorDescription``: a declarative record with the
key, unit and device class, plus ``value_fn``, which picks the value from its source.
Per-phase sensors are generated three at a time by ``per_phase``, and their values are
reordered into installation phases with the user's phase mapping.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfFrequency,
    UnitOfPower,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .coordinator import EtrelConfigEntry
from .entity import (
    EtrelEntity,
    charger_device,
    cluster_of,
    connector_device,
    connector_of,
    load_guard_of,
    meter_device,
)
from .etrel_modbus import (
    ChargingMode,
    ConnectorState,
    ConnectorStatus,
    LoadGuardReading,
    MeasuredPhases,
    Phase,
    PhaseMapping,
    PhaseValues,
    PowerClusterReading,
)

PARALLEL_UPDATES = 0
"""The coordinator does the polling, so entity updates need no limit."""

DECIMALS = 3
"""Float values are rounded to this many decimals, to keep the recorder tidy."""

type SensorValue = StateType | datetime


@dataclass(frozen=True, kw_only=True)
class EtrelSensorDescription[SourceT](SensorEntityDescription):
    """Describes one sensor and how to get its value from its source."""

    value_fn: Callable[[SourceT, PhaseMapping], SensorValue]
    phase: Phase | None = None
    """The installation phase, for per-phase sensors."""
    exists_fn: Callable[[SourceT], bool] = lambda _source: True
    """Whether to create the sensor, judged from the first snapshot."""


def per_phase[SourceT](
    key: str,
    translation_key: str,
    phases_fn: Callable[[SourceT], PhaseValues],
    **kwargs: Any,  # noqa: ANN401 - passed on to the description unchanged
) -> tuple[EtrelSensorDescription[SourceT], ...]:
    """Return three descriptions, one per installation phase."""

    def value_of(phase: Phase) -> Callable[[SourceT, PhaseMapping], SensorValue]:
        return lambda source, mapping: mapping.apply(phases_fn(source))[phase]

    return tuple(
        EtrelSensorDescription[SourceT](
            key=f"{key}_l{int(phase)}",
            translation_key=translation_key,
            phase=phase,
            value_fn=value_of(phase),
            **kwargs,
        )
        for phase in Phase
    )


def measured_phases(state: ConnectorState, mapping: PhaseMapping) -> str | None:
    """Return the phases the car uses, with a single phase named by installation phase."""
    single = {
        MeasuredPhases.SINGLE_PHASE_L1: Phase.L1,
        MeasuredPhases.SINGLE_PHASE_L2: Phase.L2,
        MeasuredPhases.SINGLE_PHASE_L3: Phase.L3,
    }
    if state.measured_phases in single:
        return f"single_phase_{int(mapping.target(single[state.measured_phases]))}"
    if state.measured_phases is MeasuredPhases.UNKNOWN:
        return None
    return state.measured_phases.name.lower()


def status_state(status: ConnectorStatus) -> str | None:
    """Return the sensor state of a connector status.

    Home Assistant reserves "unknown" and "unavailable", so an unknown status becomes the
    real unknown state, and Etrel's "unavailable" becomes "out_of_service".
    """
    if status is ConnectorStatus.UNKNOWN:
        return None
    if status is ConnectorStatus.UNAVAILABLE:
        return "out_of_service"
    return status.name.lower()


def charging_mode(state: ConnectorState) -> str | None:
    """Return the charging mode, or None when it is unknown or not reported."""
    mode = state.charging_mode
    if mode is None or mode is ChargingMode.UNKNOWN:
        return None
    return mode.name.lower()


STATUS_OPTIONS = [
    state for status in ConnectorStatus if (state := status_state(status)) is not None
]

CURRENT: dict[str, Any] = {
    "device_class": SensorDeviceClass.CURRENT,
    "native_unit_of_measurement": UnitOfElectricCurrent.AMPERE,
    "state_class": SensorStateClass.MEASUREMENT,
    "suggested_display_precision": 1,
}
VOLTAGE: dict[str, Any] = {
    "device_class": SensorDeviceClass.VOLTAGE,
    "native_unit_of_measurement": UnitOfElectricPotential.VOLT,
    "state_class": SensorStateClass.MEASUREMENT,
    "suggested_display_precision": 0,
}
POWER: dict[str, Any] = {
    "device_class": SensorDeviceClass.POWER,
    "native_unit_of_measurement": UnitOfPower.KILO_WATT,
    "state_class": SensorStateClass.MEASUREMENT,
    "suggested_display_precision": 2,
}
FREQUENCY: dict[str, Any] = {
    "device_class": SensorDeviceClass.FREQUENCY,
    "native_unit_of_measurement": UnitOfFrequency.HERTZ,
    "state_class": SensorStateClass.MEASUREMENT,
    "suggested_display_precision": 2,
    "entity_registry_enabled_default": False,
}
POWER_FACTOR: dict[str, Any] = {
    "device_class": SensorDeviceClass.POWER_FACTOR,
    "state_class": SensorStateClass.MEASUREMENT,
    "suggested_display_precision": 2,
    "entity_registry_enabled_default": False,
}

CONNECTOR_SENSORS: tuple[EtrelSensorDescription[ConnectorState], ...] = (
    EtrelSensorDescription[ConnectorState](
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=STATUS_OPTIONS,
        value_fn=lambda state, _m: status_state(state.status),
    ),
    EtrelSensorDescription[ConnectorState](
        key="measured_phases",
        translation_key="measured_phases",
        device_class=SensorDeviceClass.ENUM,
        options=[
            "three_phases",
            "two_phases",
            "single_phase_1",
            "single_phase_2",
            "single_phase_3",
        ],
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=measured_phases,
    ),
    EtrelSensorDescription[ConnectorState](
        key="charging_mode",
        translation_key="charging_mode",
        device_class=SensorDeviceClass.ENUM,
        options=["fast", "smart"],
        value_fn=lambda state, _m: charging_mode(state),
        exists_fn=lambda state: state.charging_mode is not None,
    ),
    EtrelSensorDescription[ConnectorState](
        key="target_current",
        translation_key="target_current",
        value_fn=lambda state, _m: state.target_current,
        **CURRENT,
    ),
    EtrelSensorDescription[ConnectorState](
        key="ev_max_current",
        translation_key="ev_max_current",
        value_fn=lambda state, _m: state.ev_max_current,
        **CURRENT,
    ),
    *per_phase("current", "current_phase", lambda state: state.current, **CURRENT),
    *per_phase("voltage", "voltage_phase", lambda state: state.voltage, **VOLTAGE),
    *per_phase(
        "power",
        "power_phase",
        lambda state: state.power_kw,
        **POWER | {"entity_registry_enabled_default": False},
    ),
    EtrelSensorDescription[ConnectorState](
        key="power",
        translation_key="power",
        value_fn=lambda state, _m: state.total_power_kw,
        **POWER,
    ),
    EtrelSensorDescription[ConnectorState](
        key="frequency",
        translation_key="frequency",
        value_fn=lambda state, _m: state.frequency,
        **FREQUENCY,
    ),
    EtrelSensorDescription[ConnectorState](
        key="power_factor",
        translation_key="power_factor",
        value_fn=lambda state, _m: state.power_factor,
        **POWER_FACTOR,
    ),
    EtrelSensorDescription[ConnectorState](
        key="session_energy",
        translation_key="session_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=2,
        value_fn=lambda state, _m: state.session_energy_kwh,
    ),
    EtrelSensorDescription[ConnectorState](
        key="session_duration",
        translation_key="session_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_display_precision=0,
        value_fn=lambda state, _m: int(state.session_duration.total_seconds()),
    ),
    EtrelSensorDescription[ConnectorState](
        key="departure_time",
        translation_key="departure_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda state, _m: state.departure_time,
    ),
    EtrelSensorDescription[ConnectorState](
        key="ev_max_power",
        translation_key="ev_max_power",
        value_fn=lambda state, _m: state.ev_max_power_kw,
        **POWER | {"entity_registry_enabled_default": False},
    ),
    EtrelSensorDescription[ConnectorState](
        key="ev_planned_energy",
        translation_key="ev_planned_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        entity_registry_enabled_default=False,
        value_fn=lambda state, _m: state.ev_planned_energy_kwh,
    ),
    EtrelSensorDescription[ConnectorState](
        key="lifetime_energy",
        translation_key="lifetime_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        value_fn=lambda state, _m: state.lifetime_energy_kwh,
        exists_fn=lambda state: state.lifetime_energy_kwh is not None,
    ),
)

METER_SENSORS: tuple[EtrelSensorDescription[LoadGuardReading], ...] = (
    EtrelSensorDescription[LoadGuardReading](
        key="grid_power",
        translation_key="grid_power",
        value_fn=lambda meter, _m: meter.total_power_kw,
        **POWER,
    ),
    EtrelSensorDescription[LoadGuardReading](
        key="grid_import_power",
        translation_key="grid_import_power",
        value_fn=lambda meter, _m: meter.import_power_kw,
        **POWER,
    ),
    EtrelSensorDescription[LoadGuardReading](
        key="grid_export_power",
        translation_key="grid_export_power",
        value_fn=lambda meter, _m: meter.export_power_kw,
        **POWER,
    ),
    *per_phase("current", "grid_current_phase", lambda meter: meter.signed_current, **CURRENT),
    *per_phase("voltage", "voltage_phase", lambda meter: meter.voltage, **VOLTAGE),
    *per_phase("power", "grid_power_phase", lambda meter: meter.power_kw, **POWER),
    EtrelSensorDescription[LoadGuardReading](
        key="frequency",
        translation_key="frequency",
        value_fn=lambda meter, _m: meter.frequency,
        **FREQUENCY,
    ),
    EtrelSensorDescription[LoadGuardReading](
        key="power_factor",
        translation_key="power_factor",
        value_fn=lambda meter, _m: meter.power_factor,
        **POWER_FACTOR,
    ),
)

CLUSTER_SENSORS: tuple[EtrelSensorDescription[PowerClusterReading], ...] = (
    *per_phase(
        "cluster_current", "cluster_current_phase", lambda cluster: cluster.current, **CURRENT
    ),
    EtrelSensorDescription[PowerClusterReading](
        key="cluster_power",
        translation_key="cluster_power",
        value_fn=lambda cluster, _m: cluster.total_power_kw,
        **POWER,
    ),
)


class EtrelSensor[SourceT](EtrelEntity[SourceT], SensorEntity):
    """A sensor whose value comes from one source in the snapshot."""

    entity_description: EtrelSensorDescription[SourceT]

    @property
    def native_value(self) -> SensorValue:
        """Return the value, reordered by phase mapping and rounded."""
        source = self.source
        if source is None:
            return None
        value = self.entity_description.value_fn(source, self.coordinator.settings.phase_mapping)
        return round(value, DECIMALS) if isinstance(value, float) else value


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EtrelConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the sensors for what the first poll found."""
    coordinator = entry.runtime_data
    snapshot = coordinator.data
    entities: list[SensorEntity] = []

    for number in coordinator.connectors:
        source_fn = connector_of(number)
        state = source_fn(snapshot)
        device = connector_device(coordinator, number)
        entities.extend(
            EtrelSensor(coordinator, description, device, source_fn, description.phase)
            for description in CONNECTOR_SENSORS
            if state is not None and description.exists_fn(state)
        )

    if load_guard_of(snapshot) is not None:
        device = meter_device(coordinator)
        entities.extend(
            EtrelSensor(coordinator, description, device, load_guard_of, description.phase)
            for description in METER_SENSORS
        )

    if cluster_of(snapshot) is not None:
        device = charger_device(coordinator)
        entities.extend(
            EtrelSensor(coordinator, description, device, cluster_of, description.phase)
            for description in CLUSTER_SENSORS
        )

    async_add_entities(entities)
