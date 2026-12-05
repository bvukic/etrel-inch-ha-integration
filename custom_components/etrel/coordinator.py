"""The data update coordinator: polls one charger and shares the result with all entities.

In Java terms this is a scheduled service that owns the ``EtrelClient``, reads one
``ChargerSnapshot`` per interval and notifies its listeners, the entities.
"""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, LOGGER
from .etrel_modbus import (
    ChargerDescription,
    ChargerIdentity,
    ChargerSnapshot,
    ConnectorSettings,
    EtrelClient,
    EtrelError,
    Phase,
)
from .settings import ChargerSettings


class EtrelCoordinator(DataUpdateCoordinator[ChargerSnapshot]):
    """Polls one charger."""

    config_entry: EtrelConfigEntry

    def __init__(self, hass: HomeAssistant, entry: EtrelConfigEntry, client: EtrelClient) -> None:
        """Prepare polling; nothing is read until the first refresh."""
        self.settings = ChargerSettings.from_options(entry.options)
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {entry.title}",
            update_interval=self.settings.scan_interval,
        )
        self.client = client
        self._description: ChargerDescription | None = None
        self.charger_device_id: str | None = None
        """The charger's device registry ID, set once the device is registered."""
        self.current_limits: dict[int, float | None] = {}
        """The last current limit Home Assistant sent per connector; None once released.

        The charger does not report its setpoint, so this is what the number entities show.
        """
        self.household_limits: dict[Phase, float | None] = {}
        """The last household limit Home Assistant sent, per installation phase."""

    @property
    def description(self) -> ChargerDescription:
        """Return what the charger reported when it was set up."""
        if self._description is None:
            raise RuntimeError("the coordinator has not been set up yet")
        return self._description

    @property
    def identity(self) -> ChargerIdentity:
        """Return the charger's identity."""
        return self.description.identity

    @property
    def serial_number(self) -> str:
        """Return the serial number, which identifies the charger in Home Assistant."""
        return self.config_entry.unique_id or self.identity.serial_number

    @property
    def connectors(self) -> tuple[int, ...]:
        """Return the connector numbers that are read, after the user's model choice."""
        return self.settings.connectors(self.identity)

    def connector_settings(self, connector: int) -> ConnectorSettings | None:
        """Return the installer settings of a connector, if they were read."""
        for settings in self.description.connectors:
            if settings.connector == connector:
                return settings
        return None

    async def _async_setup(self) -> None:
        """Find out what the charger is, once, before the first poll."""
        try:
            description = await self.client.describe()
        except EtrelError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        expected = self.config_entry.unique_id
        if expected is not None and description.identity.serial_number != expected:
            raise ConfigEntryError(
                translation_domain=DOMAIN,
                translation_key="wrong_charger",
                translation_placeholders={"host": str(self.config_entry.data.get("host"))},
            )
        self._description = description

    async def _async_update_data(self) -> ChargerSnapshot:
        """Read one snapshot."""
        try:
            return await self.client.read_snapshot(
                self.identity,
                self.connectors,
                include_power_management=self.description.power_management_available,
                load_guard=self.settings.load_guard,
            )
        except EtrelError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err


type EtrelConfigEntry = ConfigEntry[EtrelCoordinator]
"""A config entry whose ``runtime_data`` is the charger's coordinator."""
