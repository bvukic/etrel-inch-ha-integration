import pytest

from custom_components.etrel.etrel_modbus.registers import (
    CHARGER_IDENTITY,
    LOAD_GUARD,
    ChargerRegister,
    ConnectorRegister,
    LoadGuardRegister,
    Port,
    RegisterBlock,
    connector_offset,
    connector_realtime_block,
    connector_settings_block,
)


def test_connector_two_is_offset_by_one_hundred() -> None:
    assert connector_offset(1) == 0
    assert connector_offset(2) == 100
    assert connector_realtime_block(2) == RegisterBlock(Port.CHARGER, 100, 54)
    assert connector_settings_block(2) == RegisterBlock(Port.CHARGER, 1122, 8)


@pytest.mark.parametrize("connector", [0, 3])
def test_invalid_connector_is_rejected(connector: int) -> None:
    with pytest.raises(ValueError, match="connector must be"):
        connector_offset(connector)


def test_legacy_block_stops_before_the_lifetime_meter() -> None:
    legacy = connector_realtime_block(1, legacy=True)

    assert legacy.contains(ConnectorRegister.EV_PLANNED_ENERGY, 2)
    assert not legacy.contains(ConnectorRegister.LIFETIME_ENERGY, 4)


def test_full_block_covers_every_connector_register() -> None:
    block = connector_realtime_block(1)

    assert block.contains(ConnectorRegister.LIFETIME_ENERGY, 4)
    assert block.contains(ConnectorRegister.CHARGING_MODE)


def test_identity_block_covers_strings_and_connector_count() -> None:
    assert CHARGER_IDENTITY.contains(ChargerRegister.SERIAL_NUMBER, 10)
    assert CHARGER_IDENTITY.contains(ChargerRegister.CONNECTOR_COUNT)


def test_load_guard_block_is_on_the_power_management_port() -> None:
    assert LOAD_GUARD.port is Port.POWER_MANAGEMENT
    assert LOAD_GUARD.contains(LoadGuardRegister.POWER_FACTOR, 2)
