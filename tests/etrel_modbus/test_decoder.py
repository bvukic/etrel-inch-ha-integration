from datetime import UTC, datetime, timedelta

import pytest

from custom_components.etrel.etrel_modbus.codec import RegisterCodec, RegisterWindow
from custom_components.etrel.etrel_modbus.decoder import SnapshotDecoder
from custom_components.etrel.etrel_modbus.models import (
    ChargingMode,
    ConnectorStatus,
    ConnectorType,
    MeasuredPhases,
    Phase,
    PhaseMapping,
)
from custom_components.etrel.etrel_modbus.registers import (
    CHARGER_IDENTITY,
    CLUSTER_SETTINGS,
    LOAD_GUARD,
    POWER_CLUSTER,
    ConnectorRegister,
    ConnectorSettingRegister,
    Port,
    RegisterBlock,
    connector_realtime_block,
    connector_settings_block,
)

from .fakes import MASTER, MEMBER, FakeTransport


def window(fake: FakeTransport, block: RegisterBlock) -> RegisterWindow:
    registers = fake.registers[block.port]
    return RegisterWindow(block, tuple(registers[block.start + i] for i in range(block.count)))


@pytest.fixture
def master() -> FakeTransport:
    return FakeTransport.recorded(MASTER)


@pytest.fixture
def member() -> FakeTransport:
    return FakeTransport.recorded(MEMBER)


def test_identity(master: FakeTransport) -> None:
    identity = SnapshotDecoder.identity(window(master, CHARGER_IDENTITY))

    assert identity.serial_number == "00000000"
    assert identity.model == "G-PC1V5BY40"
    assert identity.hardware_version == "1.4"
    assert identity.software_version == "7.1.1"
    assert identity.connector_count == 1


def test_connector_settings(master: FakeTransport) -> None:
    settings = SnapshotDecoder.connector_settings(1, window(master, connector_settings_block(1)))

    assert settings.connector_type is ConnectorType.CABLE_TYPE_2
    assert settings.phase_count == 3
    assert settings.wiring == PhaseMapping.identity()
    assert settings.max_current == 20.0


def test_invalid_wiring_becomes_none(master: FakeTransport) -> None:
    master.set(Port.CHARGER, ConnectorSettingRegister.L1_CONNECTED_TO, 1, 1, 3)

    settings = SnapshotDecoder.connector_settings(1, window(master, connector_settings_block(1)))

    assert settings.wiring is None


def test_rotated_wiring_is_decoded(master: FakeTransport) -> None:
    master.set(Port.CHARGER, ConnectorSettingRegister.L1_CONNECTED_TO, 3, 1, 2)

    settings = SnapshotDecoder.connector_settings(1, window(master, connector_settings_block(1)))

    assert settings.wiring == PhaseMapping(Phase.L3, Phase.L1, Phase.L2)


def test_idle_connector(master: FakeTransport) -> None:
    state = SnapshotDecoder.connector_state(1, window(master, connector_realtime_block(1)))

    assert state.status is ConnectorStatus.AVAILABLE
    assert state.current.maximum == 0.0
    assert state.voltage.l1 == pytest.approx(231.81, abs=0.01)
    assert state.lifetime_energy_kwh == pytest.approx(8199.137, abs=0.001)
    assert state.departure_time is None
    assert not state.current_without_vehicle


def test_member_shows_the_phantom_l3_current(member: FakeTransport) -> None:
    state = SnapshotDecoder.connector_state(1, window(member, connector_realtime_block(1)))

    assert state.status is ConnectorStatus.AVAILABLE
    assert state.measured_phases is MeasuredPhases.SINGLE_PHASE_L3
    assert state.current.l3 == pytest.approx(11.41, abs=0.01)
    assert state.current_without_vehicle
    assert state.session_duration == timedelta(seconds=2528)
    assert state.departure_time == datetime(2026, 12, 2, 13, 0, tzinfo=UTC)
    assert state.session_id == 470
    assert state.lifetime_energy_kwh == pytest.approx(59421.478, abs=0.001)
    assert state.charging_mode is ChargingMode.FAST


def test_legacy_window_has_no_lifetime_meter_or_mode(member: FakeTransport) -> None:
    legacy = SnapshotDecoder.connector_state(
        1, window(member, connector_realtime_block(1, legacy=True))
    )

    assert legacy.lifetime_energy_kwh is None
    assert legacy.charging_mode is None
    assert legacy.current.l3 == pytest.approx(11.41, abs=0.01)


def test_second_connector_uses_offset_addresses(member: FakeTransport) -> None:
    member.copy_block(Port.CHARGER, 0, 100, 54)

    state = SnapshotDecoder.connector_state(2, window(member, connector_realtime_block(2)))

    assert state.connector == 2
    assert state.session_id == 470


def test_negative_duration_and_impossible_departure_are_ignored(member: FakeTransport) -> None:
    member.set(Port.CHARGER, ConnectorRegister.SESSION_DURATION, *RegisterCodec.encode_int64(-1))
    member.set(Port.CHARGER, ConnectorRegister.DEPARTURE_TIME, *RegisterCodec.encode_int64(2**62))

    state = SnapshotDecoder.connector_state(1, window(member, connector_realtime_block(1)))

    assert state.session_duration == timedelta()
    assert state.departure_time is None


def test_load_guard_reports_import(master: FakeTransport) -> None:
    reading = SnapshotDecoder.load_guard(window(master, LOAD_GUARD))

    assert reading.connected
    assert reading.total_power_kw == pytest.approx(2.508, abs=0.001)
    assert reading.import_power_kw == pytest.approx(2.508, abs=0.001)
    assert reading.export_power_kw == 0.0
    assert reading.current.l3 == pytest.approx(6.345, abs=0.001)


def test_load_guard_installed_flag(master: FakeTransport, member: FakeTransport) -> None:
    assert SnapshotDecoder.load_guard_installed(window(master, CLUSTER_SETTINGS))
    assert not SnapshotDecoder.load_guard_installed(window(member, CLUSTER_SETTINGS))


def test_power_cluster(master: FakeTransport) -> None:
    cluster = SnapshotDecoder.power_cluster(window(master, POWER_CLUSTER))

    assert cluster.total_power_kw == 0.0
    assert cluster.current.maximum == 0.0
