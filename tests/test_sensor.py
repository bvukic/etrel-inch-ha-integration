from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.etrel.const import DOMAIN
from custom_components.etrel.etrel_modbus import Phase, PhaseMapping
from custom_components.etrel.etrel_modbus.registers import (
    ChargerRegister,
    ConnectorRegister,
    Port,
)
from custom_components.etrel.settings import ChargerSettings, MeterChoice
from tests.etrel_modbus.fakes import MEMBER, FakeTransport

from .conftest import SERIAL, entity_id, state_value


@pytest.mark.usefixtures("loaded_entry")
async def test_master_connector_and_meter_sensors(hass: HomeAssistant) -> None:
    assert state_value(hass, "sensor", "connector_1_status") == "available"
    assert state_value(hass, "sensor", "connector_1_current_l1") == "0.0"
    assert state_value(hass, "sensor", "connector_1_voltage_l1") == "231.81"
    assert state_value(hass, "sensor", "connector_1_lifetime_energy") == "8199.137"
    assert state_value(hass, "sensor", "connector_1_departure_time") == "unknown"
    assert state_value(hass, "sensor", "connector_1_charging_mode") == "unknown"

    assert state_value(hass, "sensor", "building_meter_grid_power") == "2.508"
    assert state_value(hass, "sensor", "building_meter_grid_import_power") == "2.508"
    assert state_value(hass, "sensor", "building_meter_grid_export_power") == "0.0"
    assert state_value(hass, "sensor", "building_meter_current_l3") == "6.345"
    assert state_value(hass, "sensor", "charger_cluster_power") == "0.0"

    assert state_value(hass, "binary_sensor", "connector_1_vehicle_connected") == "off"
    assert state_value(hass, "binary_sensor", "building_meter_meter_connected") == "on"


@pytest.mark.usefixtures("loaded_entry")
async def test_entity_names_and_devices(hass: HomeAssistant) -> None:
    current = entity_id(hass, "sensor", "connector_1_current_l1")
    grid = entity_id(hass, "sensor", "building_meter_grid_power")

    assert current == f"sensor.etrel_{SERIAL}_current_l1"
    assert grid == f"sensor.etrel_{SERIAL}_building_meter_grid_power"

    devices = dr.async_get(hass)
    entry_id = hass.config_entries.async_entries(DOMAIN)[0].entry_id
    charger = devices.async_get_device_by_identifier((DOMAIN, SERIAL), entry_id)
    meter = devices.async_get_device_by_identifier((DOMAIN, f"{SERIAL}_building_meter"), entry_id)
    assert charger is not None
    assert charger.model == "INCH"
    assert charger.sw_version == "7.1.1"
    assert meter is not None
    assert meter.via_device_id == charger.id


@pytest.mark.usefixtures("loaded_entry")
async def test_rarely_needed_sensors_are_disabled_by_default(hass: HomeAssistant) -> None:
    registry = er.async_get(hass)
    frequency = entity_id(hass, "sensor", "connector_1_frequency")

    assert frequency is not None
    entry = registry.async_get(frequency)
    assert entry is not None
    assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION


class TestPhaseMapping:
    """Our house: the Etrel meter's L1, L2 and L3 are installation phases 3, 2 and 1."""

    @pytest.fixture
    def options(self) -> dict[str, Any]:
        return ChargerSettings(
            phase_mapping=PhaseMapping(Phase.L3, Phase.L2, Phase.L1),
            phase_names=("A", "B", "C"),
        ).to_options()

    @pytest.mark.usefixtures("loaded_entry")
    async def test_values_are_reordered_and_renamed(self, hass: HomeAssistant) -> None:
        # The meter's L3 reading, 6.345 A, belongs to installation phase 1, named A.
        assert state_value(hass, "sensor", "building_meter_current_l1") == "6.345"
        found = entity_id(hass, "sensor", "building_meter_current_l1")
        assert found == f"sensor.etrel_{SERIAL}_building_meter_grid_current_a"


@pytest.mark.usefixtures("enable_custom_integrations", "patch_tcp")
async def test_duo_gets_one_child_device_per_connector(
    hass: HomeAssistant, charger: FakeTransport, config_entry: MockConfigEntry
) -> None:
    charger.set(Port.CHARGER, ChargerRegister.CONNECTOR_COUNT, 2)
    charger.copy_block(Port.CHARGER, 0, 100, 54)
    charger.set(Port.CHARGER, 100 + ConnectorRegister.STATUS, 4)

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert state_value(hass, "sensor", "connector_1_status") == "available"
    assert state_value(hass, "sensor", "connector_2_status") == "charging"
    devices = dr.async_get(hass)
    charger_device = devices.async_get_device_by_identifier((DOMAIN, SERIAL), config_entry.entry_id)
    connector = devices.async_get_child_device_by_identifier(
        (DOMAIN, f"{SERIAL}_connector_2"), config_entry.entry_id
    )
    assert charger_device is not None
    assert connector is not None
    assert connector.parent_device_id == charger_device.id
    assert entity_id(hass, "sensor", "connector_2_status") == (
        f"sensor.etrel_{SERIAL}_connector_2_status"
    )


@pytest.mark.parametrize(
    ("meter", "has_meter"), [(MeterChoice.AUTO, False), (MeterChoice.ON, True)]
)
@pytest.mark.usefixtures("enable_custom_integrations", "patch_tcp")
async def test_member_meter_follows_the_choice(
    hass: HomeAssistant,
    charger: FakeTransport,
    config_entry: MockConfigEntry,
    meter: MeterChoice,
    has_meter: bool,
) -> None:
    charger.registers = FakeTransport.recorded(MEMBER).registers
    hass.config_entries.async_update_entry(
        config_entry, options=ChargerSettings(building_meter=meter).to_options()
    )

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert (entity_id(hass, "sensor", "building_meter_grid_power") is not None) is has_meter
    assert state_value(hass, "binary_sensor", "connector_1_current_without_vehicle") == "on"
    assert state_value(hass, "sensor", "connector_1_measured_phases") == "single_phase_3"


@pytest.mark.usefixtures("loaded_entry")
async def test_reserved_states_are_avoided(hass: HomeAssistant, charger: FakeTransport) -> None:
    coordinator = hass.config_entries.async_entries(DOMAIN)[0].runtime_data

    charger.set(Port.CHARGER, ConnectorRegister.STATUS, 10)
    await coordinator.async_refresh()
    assert state_value(hass, "sensor", "connector_1_status") == "out_of_service"

    charger.set(Port.CHARGER, ConnectorRegister.STATUS, 0)
    await coordinator.async_refresh()
    assert state_value(hass, "sensor", "connector_1_status") == "unknown"
