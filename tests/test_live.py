"""Optional end-to-end test against a real charger. It only reads, never writes.

Skipped unless the environment variable ETREL_LIVE_HOST holds a charger's address:

    ETREL_LIVE_HOST=192.0.2.10 pytest tests/test_live.py -s

It adds the charger through the real config flow, sets it up, checks the main sensors
and the diagnostics, and removes it again.
"""

import json
import os

import pytest
import pytest_socket
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.etrel.const import DOMAIN
from custom_components.etrel.diagnostics import async_get_config_entry_diagnostics
from custom_components.etrel.sensor import STATUS_OPTIONS

LIVE_HOST = os.environ.get("ETREL_LIVE_HOST", "")

pytestmark = [
    pytest.mark.skipif(not LIVE_HOST, reason="set ETREL_LIVE_HOST to test a real charger"),
    pytest.mark.usefixtures("enable_custom_integrations", "socket_enabled"),
]


async def test_real_charger(hass: HomeAssistant) -> None:
    pytest_socket.socket_allow_hosts([LIVE_HOST, "127.0.0.1"])

    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: LIVE_HOST}
    )
    assert result["step_id"] == "settings", result.get("errors")
    print("\nFound:", result["description_placeholders"])
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "Live charger", "variant": "auto", "building_meter": "auto"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, entry.entry_id)
    print(f"{len(entities)} entities, {sum(e.disabled_by is None for e in entities)} enabled")
    for entity in sorted(entities, key=lambda e: e.entity_id):
        state = hass.states.get(entity.entity_id)
        if state is not None:
            unit = state.attributes.get("unit_of_measurement", "")
            print(f"  {entity.entity_id} = {state.state} {unit}")

    status_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.unique_id}_connector_1_status"
    )
    assert status_id is not None
    status = hass.states.get(status_id)
    assert status is not None
    assert status.state in STATUS_OPTIONS

    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    text = json.dumps(diagnostics)
    assert LIVE_HOST not in text
    assert str(entry.unique_id) not in text

    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
