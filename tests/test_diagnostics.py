import json

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.etrel.diagnostics import async_get_config_entry_diagnostics
from custom_components.etrel.etrel_modbus.registers import Port
from tests.etrel_modbus.fakes import FakeTransport

from .conftest import HOST


async def test_diagnostics_hide_address_and_serial(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, charger: FakeTransport
) -> None:
    charger.set(Port.CHARGER, 990, 0x4142)

    diagnostics = await async_get_config_entry_diagnostics(hass, loaded_entry)

    text = json.dumps(diagnostics)
    assert HOST not in text
    assert diagnostics["entry"]["data"]["host"] == "**REDACTED**"
    assert diagnostics["description"]["identity"]["serial_number"] == "**REDACTED**"
    assert diagnostics["registers"]["charger_identity"]["registers"][:10] == [0] * 10
    assert diagnostics["snapshot"]["connectors"][0]["status"] == "AVAILABLE"
    assert diagnostics["registers"]["load_guard"]["port"] == 503


async def test_diagnostics_report_unreadable_blocks(
    hass: HomeAssistant, loaded_entry: MockConfigEntry, charger: FakeTransport
) -> None:
    charger.unreachable_ports.add(Port.POWER_MANAGEMENT)

    diagnostics = await async_get_config_entry_diagnostics(hass, loaded_entry)

    assert "error" in diagnostics["registers"]["load_guard"]
    assert "registers" in diagnostics["registers"]["connector_1_realtime"]
