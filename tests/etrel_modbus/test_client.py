from datetime import UTC, datetime

import pytest

from custom_components.etrel.etrel_modbus import (
    ChargerVariant,
    ConnectorStatus,
    EtrelClient,
    EtrelConnectionError,
    EtrelExceptionResponse,
)
from custom_components.etrel.etrel_modbus.codec import RegisterCodec
from custom_components.etrel.etrel_modbus.models import Phase
from custom_components.etrel.etrel_modbus.registers import (
    CHARGER_IDENTITY,
    ChargerRegister,
    ConnectorRegister,
    Port,
)

from .fakes import MASTER, MEMBER, FakeTransport


async def test_describe_master() -> None:
    client = EtrelClient(FakeTransport.recorded(MASTER))

    description = await client.describe()

    assert description.identity.variant is ChargerVariant.INCH
    assert [settings.connector for settings in description.connectors] == [1]
    assert description.power_management_available
    assert description.load_guard_installed


async def test_describe_member() -> None:
    description = await EtrelClient(FakeTransport.recorded(MEMBER)).describe()

    assert description.power_management_available
    assert not description.load_guard_installed


async def test_describe_without_power_management_port() -> None:
    fake = FakeTransport.recorded(MEMBER)
    fake.unreachable_ports.add(Port.POWER_MANAGEMENT)

    description = await EtrelClient(fake).describe()

    assert not description.power_management_available
    assert not description.load_guard_installed


async def test_describe_when_power_management_rejects_the_request() -> None:
    fake = FakeTransport.recorded(MEMBER)
    fake.forget(Port.POWER_MANAGEMENT, [3000])

    description = await EtrelClient(fake).describe()

    assert not description.power_management_available


async def test_describe_duo_reads_both_connectors() -> None:
    fake = FakeTransport.recorded(MASTER)
    fake.set(Port.CHARGER, ChargerRegister.CONNECTOR_COUNT, 2)

    description = await EtrelClient(fake).describe()

    assert description.identity.variant is ChargerVariant.INCH_DUO
    assert [settings.connector for settings in description.connectors] == [1, 2]


async def test_describe_fails_when_the_charger_is_unreachable() -> None:
    fake = FakeTransport.recorded(MASTER)
    fake.unreachable_ports.add(Port.CHARGER)

    with pytest.raises(EtrelConnectionError):
        await EtrelClient(fake).describe()


async def test_snapshot_of_master_includes_the_building_meter() -> None:
    client = EtrelClient(FakeTransport.recorded(MASTER))
    identity = await client.read_identity()

    snapshot = await client.read_snapshot(identity, [1], include_power_management=True)

    assert snapshot.connector(1).status is ConnectorStatus.AVAILABLE
    assert snapshot.power_management is not None
    assert snapshot.power_management.load_guard is not None
    assert snapshot.power_management.load_guard.import_power_kw > 0
    with pytest.raises(KeyError):
        snapshot.connector(2)


async def test_snapshot_of_member_has_no_building_meter() -> None:
    fake = FakeTransport.recorded(MEMBER)
    fake.forget(Port.POWER_MANAGEMENT, range(2000, 2026))
    client = EtrelClient(fake)
    identity = await client.read_identity()

    snapshot = await client.read_snapshot(identity, [1], include_power_management=True)

    assert snapshot.power_management is not None
    assert snapshot.power_management.load_guard is None
    assert (Port.POWER_MANAGEMENT, 2000, 26) not in fake.requests


async def test_snapshot_can_skip_power_management() -> None:
    fake = FakeTransport.recorded(MASTER)
    client = EtrelClient(fake)
    identity = await client.read_identity()

    snapshot = await client.read_snapshot(identity, [1], include_power_management=False)

    assert snapshot.power_management is None
    assert all(port is Port.CHARGER for port, _, _ in fake.requests)


async def test_old_firmware_falls_back_to_the_legacy_block_once() -> None:
    fake = FakeTransport.recorded(MEMBER)
    fake.forget(Port.CHARGER, range(ConnectorRegister.LIFETIME_ENERGY, 54))
    client = EtrelClient(fake)

    first = await client.read_connector_state(1)
    second = await client.read_connector_state(1)

    assert client.uses_legacy_layout
    assert first.lifetime_energy_kwh is None
    assert second.current.l3 == first.current.l3
    full_block_requests = [request for request in fake.requests if request == (Port.CHARGER, 0, 54)]
    assert len(full_block_requests) == 1


async def test_other_exceptions_are_not_mistaken_for_old_firmware() -> None:
    class FailingTransport(FakeTransport):
        async def read_input_registers(self, port: Port, address: int, count: int) -> list[int]:
            raise EtrelExceptionResponse(EtrelExceptionResponse.SERVER_DEVICE_FAILURE)

    client = EtrelClient(FailingTransport({port: {} for port in Port}))

    with pytest.raises(EtrelExceptionResponse):
        await client.read_connector_state(1)
    assert not client.uses_legacy_layout


async def test_async_with_closes_the_transport() -> None:
    fake = FakeTransport.recorded(MASTER)

    async with EtrelClient(fake) as client:
        await client.read_identity()

    assert fake.closed
    assert fake.requests[0] == (
        CHARGER_IDENTITY.port,
        CHARGER_IDENTITY.start,
        CHARGER_IDENTITY.count,
    )


def test_tcp_factory_builds_a_tcp_client() -> None:
    client = EtrelClient.tcp("192.0.2.1")

    assert not client.uses_legacy_layout


async def test_building_meter_can_be_forced_on_or_off() -> None:
    member = EtrelClient(FakeTransport.recorded(MEMBER))
    master = EtrelClient(FakeTransport.recorded(MASTER))

    forced_on = await member.read_power_management(load_guard=True)
    forced_off = await master.read_power_management(load_guard=False)

    assert not forced_on.load_guard_installed
    assert forced_on.load_guard is not None
    assert forced_off.load_guard_installed
    assert forced_off.load_guard is None


async def test_read_registers_returns_raw_values() -> None:
    client = EtrelClient(FakeTransport.recorded(MASTER))

    registers = await client.read_registers(CHARGER_IDENTITY)

    assert len(registers) == CHARGER_IDENTITY.count
    assert registers[ChargerRegister.CONNECTOR_COUNT - CHARGER_IDENTITY.start] == 1


def float_at(fake: FakeTransport, index: int = -1) -> float:
    return RegisterCodec.float32(fake.writes[index][2])


async def test_current_limit_is_written_as_float_for_the_right_connector() -> None:
    fake = FakeTransport.recorded(MASTER)
    client = EtrelClient(fake)

    await client.set_current_limit(1, 10, maximum=20)
    await client.set_current_limit(2, 16, maximum=20)

    assert [(port, address) for port, address, _ in fake.writes] == [
        (Port.CHARGER, 8),
        (Port.CHARGER, 108),
    ]
    assert float_at(fake, 0) == 10.0
    assert float_at(fake, 1) == 16.0


@pytest.mark.parametrize("amps", [5.9, 20.5, 33.0, float("nan")])
async def test_current_limit_outside_the_range_is_never_sent(amps: float) -> None:
    fake = FakeTransport.recorded(MASTER)

    with pytest.raises(ValueError, match="current limit must be 6 to 20 A"):
        await EtrelClient(fake).set_current_limit(1, amps, maximum=20)

    assert fake.writes == []


async def test_installer_maximum_above_32_is_capped() -> None:
    with pytest.raises(ValueError, match="6 to 32 A"):
        await EtrelClient(FakeTransport.recorded(MASTER)).set_current_limit(1, 40, maximum=63)


async def test_triggers_write_to_their_registers() -> None:
    fake = FakeTransport.recorded(MASTER)
    client = EtrelClient(fake)

    await client.stop_charging(1)
    await client.pause_charging(1)
    await client.release_current_limit(1)
    await client.release_power_limit(2)

    assert fake.writes == [
        (Port.CHARGER, 1, [1]),
        (Port.CHARGER, 2, [1]),
        (Port.CHARGER, 10, [1]),
        (Port.CHARGER, 113, [1]),
    ]


async def test_power_limit() -> None:
    fake = FakeTransport.recorded(MASTER)
    client = EtrelClient(fake)

    await client.set_power_limit(1, 7.4)

    assert fake.writes[0][1] == 11
    assert float_at(fake) == pytest.approx(7.4)
    with pytest.raises(ValueError, match="22"):
        await client.set_power_limit(1, 0)


async def test_departure_time_needs_a_time_zone() -> None:
    fake = FakeTransport.recorded(MASTER)
    client = EtrelClient(fake)
    departure = datetime(2026, 12, 6, 4, 30, tzinfo=UTC)

    await client.set_departure_time(1, departure)

    assert fake.writes[0][1] == 4
    assert RegisterCodec.int64(fake.writes[0][2]) == int(departure.timestamp())
    with pytest.raises(ValueError, match="time zone"):
        await client.set_departure_time(1, datetime(2026, 12, 6, 4, 30))


async def test_household_limit_goes_to_port_503_per_phase() -> None:
    fake = FakeTransport.recorded(MASTER)
    client = EtrelClient(fake)

    await client.set_household_limit(Phase.L1, 15, maximum=25)
    await client.set_household_limit(Phase.L3, 14, maximum=25)

    assert [(port, address) for port, address, _ in fake.writes] == [
        (Port.POWER_MANAGEMENT, 2000),
        (Port.POWER_MANAGEMENT, 2004),
    ]
    assert float_at(fake) == 14.0
    with pytest.raises(ValueError, match="household limit must be 6 to 25 A"):
        await client.set_household_limit(Phase.L2, 26, maximum=25)


async def test_charger_refusal_is_raised() -> None:
    fake = FakeTransport.recorded(MASTER)
    fake.write_error = EtrelExceptionResponse.SETPOINT_TOO_HIGH

    with pytest.raises(EtrelExceptionResponse) as caught:
        await EtrelClient(fake).set_current_limit(1, 16, maximum=20)

    assert caught.value.is_setpoint_too_high
