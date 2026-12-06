"""The Etrel EV Charger integration.

Each config entry is one charger. The user adds every charger on its own, so a charger
with unreliable readings can simply be left out.
"""

from homeassistant.const import CONF_HOST, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .coordinator import EtrelConfigEntry, EtrelCoordinator
from .entity import charger_device, device_keys
from .etrel_modbus import EtrelClient

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.NUMBER,
    Platform.SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: EtrelConfigEntry) -> bool:
    """Connect to the charger, read it once and set up the entities."""
    client = EtrelClient.tcp(entry.data[CONF_HOST])
    coordinator = EtrelCoordinator(hass, entry, client)
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception:
        await client.close()
        raise
    entry.runtime_data = coordinator
    # Register the charger first: connector and meter devices link to its registry ID.
    charger = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, **charger_device(coordinator).registry_fields()
    )
    coordinator.charger_device_id = charger.id
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EtrelConfigEntry) -> bool:
    """Remove the entities and close the connections."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.client.close()
    return unloaded


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: EtrelConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Allow removing a device that is no longer read, such as a second connector."""
    current = {(DOMAIN, key) for key in device_keys(entry.runtime_data)}
    return not device.identifiers & current
