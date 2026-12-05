from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigFlowResult
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.etrel.const import DOMAIN
from custom_components.etrel.etrel_modbus import (
    EtrelConnectionError,
    EtrelProtocolError,
)
from custom_components.etrel.etrel_modbus.registers import ChargerRegister, Port
from tests.etrel_modbus.fakes import FakeTransport

from .conftest import HOST, SERIAL

pytestmark = pytest.mark.usefixtures("enable_custom_integrations", "patch_tcp")

DESCRIBE = "custom_components.etrel.config_flow.describe_charger"


async def start(hass: HomeAssistant) -> ConfigFlowResult:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    return result


async def test_add_charger(hass: HomeAssistant) -> None:
    result = await start(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: f" {HOST} "}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "settings"
    placeholders = result["description_placeholders"]
    assert placeholders is not None
    assert placeholders["model"] == "INCH"
    assert placeholders["meters"] == "1"

    with patch("custom_components.etrel.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {"name": " Garage charger ", "variant": "auto", "building_meter": "on"},
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Garage charger"
    assert result["data"] == {CONF_HOST: HOST}
    assert result["options"]["building_meter"] == "on"
    assert result["result"].unique_id == SERIAL


async def test_duo_is_detected(hass: HomeAssistant, charger: FakeTransport) -> None:
    charger.set(Port.CHARGER, ChargerRegister.CONNECTOR_COUNT, 2)
    result = await start(hass)

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})

    assert result["description_placeholders"] is not None
    assert result["description_placeholders"]["model"] == "INCH Duo"


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (EtrelConnectionError("refused"), "cannot_connect"),
        (EtrelProtocolError("garbage"), "invalid_response"),
        (RuntimeError("bug"), "unknown"),
    ],
)
async def test_errors_are_shown_and_the_user_can_retry(
    hass: HomeAssistant, error: Exception, reason: str
) -> None:
    result = await start(hass)

    with patch(DESCRIBE, side_effect=error):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: HOST}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": reason}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})
    assert result["step_id"] == "settings"


async def test_same_charger_cannot_be_added_twice(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    result = await start(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.0.2.99"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert config_entry.data[CONF_HOST] == "192.0.2.99"


async def test_reconfigure_changes_the_address(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    result = await config_entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"

    with patch("custom_components.etrel.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: "192.0.2.20"}
        )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_HOST] == "192.0.2.20"


async def test_reconfigure_refuses_a_different_charger(
    hass: HomeAssistant, charger: FakeTransport
) -> None:
    other = MockConfigEntry(domain=DOMAIN, unique_id="99999999", data={CONF_HOST: HOST})
    other.add_to_hass(hass)
    result = await other.start_reconfigure_flow(hass)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "192.0.2.20"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_charger"
    assert other.data[CONF_HOST] == HOST


async def test_reconfigure_shows_connection_errors(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    result = await config_entry.start_reconfigure_flow(hass)

    with patch(DESCRIBE, side_effect=EtrelConnectionError("refused")):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HOST: "192.0.2.20"}
        )

    assert result["errors"] == {"base": "cannot_connect"}


OPTIONS = {
    "scan_interval": 30,
    "variant": "auto",
    "building_meter": "auto",
    "phase_l1_to": "3",
    "phase_l2_to": "2",
    "phase_l3_to": "1",
    "phase_1_name": "A",
    "phase_2_name": "B",
    "phase_3_name": " C ",
}


async def test_options_set_phase_mapping_and_names(
    hass: HomeAssistant, loaded_entry: MockConfigEntry
) -> None:
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)
    assert result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(result["flow_id"], OPTIONS)
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert loaded_entry.options["phase_l1_to"] == "3"
    assert loaded_entry.options["phase_3_name"] == "C"
    assert loaded_entry.options["scan_interval"] == 30


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"phase_l2_to": "3"}, "phase_used_twice"),
        ({"phase_2_name": " "}, "phase_names_invalid"),
        ({"phase_2_name": "A"}, "phase_names_invalid"),
    ],
)
async def test_options_reject_invalid_phases(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, changes: dict[str, str], error: str
) -> None:
    result = await hass.config_entries.options.async_init(loaded_entry.entry_id)

    result = await hass.config_entries.options.async_configure(result["flow_id"], OPTIONS | changes)

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}


async def test_blank_name_falls_back_to_the_serial_number(hass: HomeAssistant) -> None:
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_HOST: HOST})

    with patch("custom_components.etrel.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"name": " ", "variant": "auto", "building_meter": "auto"}
        )

    assert result["title"] == f"Etrel {SERIAL}"
