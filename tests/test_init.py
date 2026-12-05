from datetime import timedelta

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.etrel import async_remove_config_entry_device
from custom_components.etrel.const import DOMAIN
from custom_components.etrel.etrel_modbus.registers import ChargerRegister, Port
from tests.etrel_modbus.fakes import FakeTransport

from .conftest import SERIAL, state_value


async def test_setup_and_unload(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, charger: FakeTransport
) -> None:
    states = [loaded_entry.state]

    assert await hass.config_entries.async_unload(loaded_entry.entry_id)

    states.append(loaded_entry.state)
    assert states == [ConfigEntryState.LOADED, ConfigEntryState.NOT_LOADED]
    assert charger.closed


@pytest.mark.usefixtures("enable_custom_integrations", "patch_tcp")
async def test_unreachable_charger_is_retried_later(
    hass: HomeAssistant, charger: FakeTransport, config_entry: MockConfigEntry
) -> None:
    charger.unreachable_ports.add(Port.CHARGER)

    await hass.config_entries.async_setup(config_entry.entry_id)

    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    assert charger.closed


@pytest.mark.usefixtures("enable_custom_integrations", "patch_tcp")
async def test_different_charger_at_the_address_is_an_error(
    hass: HomeAssistant, charger: FakeTransport, config_entry: MockConfigEntry
) -> None:
    charger.set(Port.CHARGER, ChargerRegister.SERIAL_NUMBER, 0x3939)

    await hass.config_entries.async_setup(config_entry.entry_id)

    assert config_entry.state is ConfigEntryState.SETUP_ERROR


async def test_entities_become_unavailable_when_polling_fails(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, charger: FakeTransport
) -> None:
    assert state_value(hass, "sensor", "connector_1_status") == "available"

    charger.unreachable_ports.add(Port.CHARGER)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=11))
    await hass.async_block_till_done()
    assert state_value(hass, "sensor", "connector_1_status") == "unavailable"

    charger.unreachable_ports.clear()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=22))
    await hass.async_block_till_done()
    assert state_value(hass, "sensor", "connector_1_status") == "available"


async def test_only_stale_devices_can_be_removed(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    registry = dr.async_get(hass)
    charger_device = registry.async_get_device_by_identifier(
        (DOMAIN, SERIAL), loaded_entry.entry_id
    )
    assert charger_device is not None
    stale = registry.async_get_or_create(
        config_entry_id=loaded_entry.entry_id,
        identifiers={(DOMAIN, f"{SERIAL}_connector_2")},
    )

    assert not await async_remove_config_entry_device(hass, loaded_entry, charger_device)
    assert await async_remove_config_entry_device(hass, loaded_entry, stale)
