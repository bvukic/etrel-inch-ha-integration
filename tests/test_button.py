from typing import Any

import pytest
from homeassistant.const import ATTR_ENTITY_ID, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.etrel.etrel_modbus.registers import Port
from custom_components.etrel.settings import ChargerSettings
from tests.etrel_modbus.fakes import FakeTransport

from .conftest import SERIAL, entity_id, state_value


@pytest.fixture
def options() -> dict[str, Any]:
    return ChargerSettings(allow_control=True).to_options()


async def press(hass: HomeAssistant, key: str) -> None:
    found = entity_id(hass, "button", f"connector_1_{key}")
    assert found is not None
    await hass.services.async_call("button", "press", {ATTR_ENTITY_ID: found}, blocking=True)


@pytest.mark.parametrize(
    ("key", "register"),
    [("stop_charging", 1), ("release_current_limit", 10)],
)
@pytest.mark.usefixtures("loaded_entry")
async def test_buttons_write_their_trigger(
    hass: HomeAssistant, charger: FakeTransport, key: str, register: int
) -> None:
    await press(hass, key)

    assert charger.writes[-1] == (Port.CHARGER, register, [1])


@pytest.mark.usefixtures("loaded_entry")
async def test_pause_is_disabled_by_default(hass: HomeAssistant) -> None:
    registry = er.async_get(hass)
    found = entity_id(hass, "button", "connector_1_pause_charging")
    assert found is not None
    entry = registry.async_get(found)
    assert entry is not None
    assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert hass.states.get(found) is None


async def test_pause_writes_its_trigger_once_enabled(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, charger: FakeTransport
) -> None:
    registry = er.async_get(hass)
    found = entity_id(hass, "button", "connector_1_pause_charging")
    assert found is not None
    registry.async_update_entity(found, disabled_by=None)
    await hass.config_entries.async_reload(loaded_entry.entry_id)
    await hass.async_block_till_done()

    await press(hass, "pause_charging")

    assert charger.writes[-1] == (Port.CHARGER, 2, [1])


@pytest.mark.usefixtures("loaded_entry")
async def test_release_clears_the_remembered_limit(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        "number",
        "set_value",
        {ATTR_ENTITY_ID: f"number.etrel_{SERIAL}_current_limit", "value": 10},
        blocking=True,
    )
    assert state_value(hass, "number", "connector_1_current_limit") == "10.0"

    await press(hass, "release_current_limit")

    assert state_value(hass, "number", "connector_1_current_limit") == STATE_UNKNOWN


@pytest.mark.usefixtures("loaded_entry")
async def test_switching_control_off_removes_the_control_entities(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    assert entity_id(hass, "button", "connector_1_stop_charging") is not None

    hass.config_entries.async_update_entry(
        config_entry, options=ChargerSettings(allow_control=False).to_options()
    )
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    assert entity_id(hass, "button", "connector_1_stop_charging") is None
    assert entity_id(hass, "number", "connector_1_current_limit") is None
    assert entity_id(hass, "sensor", "connector_1_status") is not None


@pytest.mark.usefixtures("enable_custom_integrations", "patch_tcp")
async def test_control_is_off_by_default(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    hass.config_entries.async_update_entry(config_entry, options=ChargerSettings().to_options())

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert entity_id(hass, "button", "connector_1_stop_charging") is None
    assert entity_id(hass, "number", "connector_1_current_limit") is None
