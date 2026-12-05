"""Shared helpers for the control entities: numbers and buttons.

Control entities exist only when the user has switched on "Allow control" in the charger's
options. Every command goes through ``run_command``, which turns library errors into
Home Assistant errors with a translated message, and then asks the coordinator for a fresh
reading, so the sensors show the effect quickly.
"""

from collections.abc import Awaitable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .coordinator import EtrelCoordinator
from .etrel_modbus import EtrelError, EtrelExceptionResponse


async def run_command(coordinator: EtrelCoordinator, command: Awaitable[None]) -> None:
    """Send one command to the charger, then refresh the readings."""
    try:
        await command
    except ValueError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="value_out_of_range",
            translation_placeholders={"error": str(err)},
        ) from err
    except EtrelExceptionResponse as err:
        key = "setpoint_too_high" if err.is_setpoint_too_high else "command_refused"
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key=key,
            translation_placeholders={"error": str(err)},
        ) from err
    except EtrelError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="command_failed",
            translation_placeholders={"error": str(err)},
        ) from err
    await coordinator.async_request_refresh()


def remove_control_entities(hass: HomeAssistant, entry: ConfigEntry, platform: str) -> None:
    """Remove a platform's entities when control has been switched off."""
    registry = er.async_get(hass)
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        if entity.domain == platform:
            registry.async_remove(entity.entity_id)
