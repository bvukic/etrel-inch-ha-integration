"""Buttons for one connector: release the current limit, pause and stop charging.

They exist only when control is switched on. Pause is disabled by default, because a
pause cannot be undone without replugging the car.
"""

from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .control import remove_control_entities, run_command
from .coordinator import EtrelConfigEntry, EtrelCoordinator
from .entity import EtrelEntity, connector_device, connector_of
from .etrel_modbus import ConnectorState, EtrelClient

PARALLEL_UPDATES = 1
"""Send one command at a time."""


@dataclass(frozen=True, kw_only=True)
class EtrelButtonDescription(ButtonEntityDescription):
    """Describes one connector command."""

    press_fn: Callable[[EtrelClient, int], Coroutine[Any, Any, None]]
    releases_current_limit: bool = False
    """Whether pressing it clears the remembered current limit."""


BUTTONS: tuple[EtrelButtonDescription, ...] = (
    EtrelButtonDescription(
        key="release_current_limit",
        translation_key="release_current_limit",
        press_fn=lambda client, connector: client.release_current_limit(connector),
        releases_current_limit=True,
    ),
    EtrelButtonDescription(
        key="pause_charging",
        translation_key="pause_charging",
        press_fn=lambda client, connector: client.pause_charging(connector),
        # On firmware 7.1.1 a pause cannot be undone over Modbus or the web interface:
        # only a stop and a replug start charging again. Lowering the current limit
        # to 6 A is the safe way to slow charging, so this button is off by default.
        entity_registry_enabled_default=False,
    ),
    EtrelButtonDescription(
        key="stop_charging",
        translation_key="stop_charging",
        press_fn=lambda client, connector: client.stop_charging(connector),
    ),
)


class EtrelButton(EtrelEntity[ConnectorState], ButtonEntity):
    """A command for one connector."""

    entity_description: EtrelButtonDescription

    def __init__(
        self, coordinator: EtrelCoordinator, description: EtrelButtonDescription, connector: int
    ) -> None:
        """Bind the button to a connector."""
        super().__init__(
            coordinator,
            description,
            connector_device(coordinator, connector),
            connector_of(connector),
        )
        self._connector = connector

    async def async_press(self) -> None:
        """Send the command."""
        await run_command(
            self.coordinator,
            self.entity_description.press_fn(self.coordinator.client, self._connector),
        )
        if self.entity_description.releases_current_limit:
            self.coordinator.current_limits[self._connector] = None
            self.coordinator.async_update_listeners()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EtrelConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the buttons when control is on, or remove them when it is off."""
    coordinator = entry.runtime_data
    if not coordinator.settings.allow_control:
        remove_control_entities(hass, entry, Platform.BUTTON)
        return
    async_add_entities(
        EtrelButton(coordinator, description, number)
        for number in coordinator.connectors
        for description in BUTTONS
    )
