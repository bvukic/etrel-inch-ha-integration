import pytest

from custom_components.etrel.etrel_modbus import (
    ChargerVariant,
    ConnectorStatus,
    EtrelClient,
    EtrelConnectionError,
    EtrelExceptionResponse,
)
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
