"""Shared fixtures for the Home Assistant tests.

The Home Assistant tests never touch the network. ``EtrelClient.tcp`` is patched to return
a client on a ``FakeTransport`` that answers from a recorded charger, like a Mockito stub.
"""

from collections.abc import Generator
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.etrel.const import DOMAIN
from custom_components.etrel.etrel_modbus import EtrelClient
from custom_components.etrel.settings import ChargerSettings
from tests.etrel_modbus.fakes import MASTER, FakeTransport

SERIAL = "00000000"
HOST = "192.0.2.10"


@pytest.fixture
def charger() -> FakeTransport:
    """Return the fake charger; tests may change its registers before setup."""
    return FakeTransport.recorded(MASTER)


@pytest.fixture
def patch_tcp(charger: FakeTransport) -> Generator[FakeTransport]:
    """Make every ``EtrelClient.tcp`` call talk to the fake charger."""

    def tcp(host: str, *args: Any, **kwargs: Any) -> EtrelClient:  # noqa: ANN401
        return EtrelClient(charger)

    with patch.object(EtrelClient, "tcp", side_effect=tcp):
        yield charger


@pytest.fixture
def options() -> dict[str, Any]:
    """Return the config entry options; tests may override this fixture."""
    return ChargerSettings().to_options()


@pytest.fixture
def config_entry(hass: HomeAssistant, options: dict[str, Any]) -> MockConfigEntry:
    """Return a config entry for the fake charger, added to Home Assistant."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=f"Etrel {SERIAL}",
        unique_id=SERIAL,
        data={CONF_HOST: HOST},
        options=options,
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def loaded_entry(
    hass: HomeAssistant,
    enable_custom_integrations: None,
    patch_tcp: FakeTransport,
    config_entry: MockConfigEntry,
) -> MockConfigEntry:
    """Set up the integration with the fake charger."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


def entity_id(hass: HomeAssistant, platform: str, key: str) -> str | None:
    """Return the entity ID for a unique ID without the serial number prefix."""
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{SERIAL}_{key}")


def state_value(hass: HomeAssistant, platform: str, key: str) -> str:
    """Return the state of an entity, found by its unique ID."""
    found = entity_id(hass, platform, key)
    assert found is not None, f"no {platform} with key {key}"
    state = hass.states.get(found)
    assert state is not None, f"{found} has no state"
    return state.state
