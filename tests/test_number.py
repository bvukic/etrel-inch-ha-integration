from typing import Any

import pytest
from homeassistant.const import ATTR_ENTITY_ID, STATE_UNKNOWN
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    mock_restore_cache_with_extra_data,
)

from custom_components.etrel.etrel_modbus import EtrelExceptionResponse, Phase, PhaseMapping
from custom_components.etrel.etrel_modbus.codec import RegisterCodec
from custom_components.etrel.etrel_modbus.registers import Port
from custom_components.etrel.settings import ChargerSettings
from tests.etrel_modbus.fakes import FakeTransport

from .conftest import SERIAL, entity_id, state_value

CURRENT_LIMIT = f"number.etrel_{SERIAL}_current_limit"


@pytest.fixture
def options() -> dict[str, Any]:
    return ChargerSettings(
        allow_control=True,
        household_limit_max=25,
        phase_mapping=PhaseMapping(Phase.L3, Phase.L2, Phase.L1),
    ).to_options()


async def set_value(hass: HomeAssistant, entity: str, value: float) -> None:
    await hass.services.async_call(
        "number", "set_value", {ATTR_ENTITY_ID: entity, "value": value}, blocking=True
    )


@pytest.mark.usefixtures("loaded_entry")
async def test_current_limit_is_sent_and_remembered(
    hass: HomeAssistant, charger: FakeTransport
) -> None:
    assert entity_id(hass, "number", "connector_1_current_limit") == CURRENT_LIMIT
    assert state_value(hass, "number", "connector_1_current_limit") == STATE_UNKNOWN
    state = hass.states.get(CURRENT_LIMIT)
    assert state is not None
    assert state.attributes["max"] == 20.0
    assert state.attributes["min"] == 6.0

    await set_value(hass, CURRENT_LIMIT, 10)

    port, address, values = charger.writes[-1]
    assert (port, address, RegisterCodec.float32(values)) == (Port.CHARGER, 8, 10.0)
    assert state_value(hass, "number", "connector_1_current_limit") == "10.0"


@pytest.mark.usefixtures("loaded_entry")
async def test_current_limit_above_the_installer_maximum_is_refused(
    hass: HomeAssistant, charger: FakeTransport
) -> None:
    with pytest.raises(ServiceValidationError):
        await set_value(hass, CURRENT_LIMIT, 21)

    assert charger.writes == []


@pytest.mark.usefixtures("loaded_entry")
async def test_charger_refusal_is_reported(hass: HomeAssistant, charger: FakeTransport) -> None:
    charger.write_error = EtrelExceptionResponse.SETPOINT_TOO_HIGH

    with pytest.raises(HomeAssistantError) as caught:
        await set_value(hass, CURRENT_LIMIT, 16)

    assert caught.value.translation_key == "setpoint_too_high"
    assert state_value(hass, "number", "connector_1_current_limit") == STATE_UNKNOWN


@pytest.mark.usefixtures("loaded_entry")
async def test_unreachable_charger_is_reported(hass: HomeAssistant, charger: FakeTransport) -> None:
    charger.unreachable_ports.add(Port.CHARGER)

    with pytest.raises(HomeAssistantError) as caught:
        await set_value(hass, CURRENT_LIMIT, 16)

    assert caught.value.translation_key == "command_failed"


@pytest.mark.usefixtures("loaded_entry")
async def test_household_limit_goes_to_the_mapped_meter_phase(
    hass: HomeAssistant, charger: FakeTransport
) -> None:
    household_1 = entity_id(hass, "number", "charger_household_limit_l1")
    assert household_1 == f"number.etrel_{SERIAL}_household_limit_l1"
    state = hass.states.get(household_1)
    assert state is not None
    assert state.attributes["max"] == 25.0

    await set_value(hass, household_1, 14)

    # Installation phase 1 is the meter's L3, register 2004 on port 503.
    port, address, values = charger.writes[-1]
    assert (port, address, RegisterCodec.float32(values)) == (Port.POWER_MANAGEMENT, 2004, 14.0)
    assert state_value(hass, "number", "charger_household_limit_l1") == "14.0"


@pytest.mark.usefixtures("enable_custom_integrations", "patch_tcp")
async def test_last_value_is_restored_after_a_restart(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    mock_restore_cache_with_extra_data(
        hass,
        (
            (
                State(CURRENT_LIMIT, "12.0"),
                {
                    "native_max_value": 20.0,
                    "native_min_value": 6.0,
                    "native_step": 1.0,
                    "native_unit_of_measurement": "A",
                    "native_value": 12.0,
                },
            ),
        ),
    )

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert state_value(hass, "number", "connector_1_current_limit") == "12.0"
