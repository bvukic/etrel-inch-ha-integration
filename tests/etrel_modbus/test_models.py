from dataclasses import replace
from datetime import timedelta

import pytest

from custom_components.etrel.etrel_modbus.models import (
    ChargerVariant,
    ChargingMode,
    ConnectorState,
    ConnectorStatus,
    ConnectorType,
    LoadGuardReading,
    MeasuredPhases,
    Phase,
    PhaseMapping,
    PhaseValues,
)


@pytest.mark.parametrize(
    ("enum_type", "unknown"),
    [
        (ConnectorStatus, ConnectorStatus.UNKNOWN),
        (MeasuredPhases, MeasuredPhases.UNKNOWN),
        (ConnectorType, ConnectorType.UNKNOWN),
        (ChargingMode, ChargingMode.UNKNOWN),
    ],
)
def test_undocumented_values_become_unknown(
    enum_type: type[ConnectorStatus | MeasuredPhases | ConnectorType | ChargingMode],
    unknown: object,
) -> None:
    assert enum_type.from_raw(99) is unknown


def test_status_helpers() -> None:
    assert ConnectorStatus.CHARGING.is_charging
    assert ConnectorStatus.PAUSED_BY_VEHICLE.vehicle_connected
    assert not ConnectorStatus.AVAILABLE.vehicle_connected


@pytest.mark.parametrize(
    ("count", "variant"),
    [(1, ChargerVariant.INCH), (2, ChargerVariant.INCH_DUO), (0, ChargerVariant.INCH)],
)
def test_variant_from_connector_count(count: int, variant: ChargerVariant) -> None:
    assert ChargerVariant.from_connector_count(count) is variant
    assert variant.connector_count in (1, 2)


def test_phase_values_index_and_maximum() -> None:
    values = PhaseValues(1.0, 5.0, 3.0)

    assert values[Phase.L2] == 5.0
    assert values.maximum == 5.0
    assert values.map(lambda value: value * 2) == PhaseValues(2.0, 10.0, 6.0)


# Our house: the Etrel meter's L1, L2 and L3 are SolarEdge's C, B and A.
REVERSED = PhaseMapping(l1=Phase.L3, l2=Phase.L2, l3=Phase.L1)


def test_phase_mapping_reorders_into_installation_order() -> None:
    meter = PhaseValues(2.4, 3.5, 15.5)

    assert REVERSED.apply(meter) == PhaseValues(15.5, 3.5, 2.4)


def test_phase_mapping_inverse_undoes_apply() -> None:
    mapping = PhaseMapping(l1=Phase.L2, l2=Phase.L3, l3=Phase.L1)
    values = PhaseValues(1.0, 2.0, 3.0)

    assert mapping.inverse().apply(mapping.apply(values)) == values


def test_identity_mapping() -> None:
    assert PhaseMapping.identity().is_identity
    assert not REVERSED.is_identity


def test_phase_mapping_rejects_a_phase_used_twice() -> None:
    with pytest.raises(ValueError, match="once"):
        PhaseMapping(l1=Phase.L1, l2=Phase.L1, l3=Phase.L3)


def load_guard(power: PhaseValues, total: float) -> LoadGuardReading:
    return LoadGuardReading(
        connected=True,
        frequency=50.0,
        voltage=PhaseValues(230.0, 230.0, 230.0),
        current=PhaseValues(2.0, 4.0, 6.0),
        power_kw=power,
        total_power_kw=total,
        power_factor=1.0,
    )


def test_load_guard_splits_import_and_export() -> None:
    importing = load_guard(PhaseValues(0.5, 0.9, 1.4), 2.8)
    exporting = load_guard(PhaseValues(-0.5, -0.9, -1.4), -2.8)

    assert (importing.import_power_kw, importing.export_power_kw) == (2.8, 0.0)
    assert (exporting.import_power_kw, exporting.export_power_kw) == (0.0, 2.8)


def test_load_guard_current_takes_the_sign_of_its_phase_power() -> None:
    reading = load_guard(PhaseValues(0.26, 0.52, -0.05), 0.73)

    assert reading.signed_current == PhaseValues(2.0, 4.0, -6.0)


def connector(status: ConnectorStatus, current: PhaseValues) -> ConnectorState:
    return ConnectorState(
        connector=1,
        status=status,
        measured_phases=MeasuredPhases.UNKNOWN,
        ev_max_current=0.0,
        target_current=0.0,
        frequency=50.0,
        voltage=PhaseValues(230.0, 230.0, 230.0),
        current=current,
        power_kw=PhaseValues(0.0, 0.0, 0.0),
        total_power_kw=0.0,
        power_factor=1.0,
        session_energy_kwh=0.0,
        session_duration=timedelta(),
        departure_time=None,
        session_id=0,
        ev_max_power_kw=0.0,
        ev_planned_energy_kwh=0.0,
        lifetime_energy_kwh=None,
        charging_mode=None,
    )


def test_current_without_vehicle_flags_a_phantom_load() -> None:
    idle = connector(ConnectorStatus.AVAILABLE, PhaseValues(0.0, 0.0, 0.0))
    phantom = replace(idle, current=PhaseValues(0.0, 0.0, 11.4))
    charging = connector(ConnectorStatus.CHARGING, PhaseValues(16.0, 16.0, 16.0))

    assert not idle.current_without_vehicle
    assert phantom.current_without_vehicle
    assert not charging.current_without_vehicle
