"""The diagnostics download: settings, decoded readings and raw registers.

The raw registers make it possible to support chargers and firmware we do not own: a user
downloads the file and attaches it to an issue. The address and serial number are removed,
including the serial number's characters inside the raw identity registers.
"""

import dataclasses
from datetime import datetime, timedelta
from enum import Enum
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .coordinator import EtrelConfigEntry, EtrelCoordinator
from .etrel_modbus import EtrelError
from .etrel_modbus.registers import (
    CHARGER_IDENTITY,
    CLUSTER_SETTINGS,
    LOAD_GUARD,
    POWER_CLUSTER,
    STRING_WORDS,
    ChargerRegister,
    RegisterBlock,
    connector_realtime_block,
    connector_settings_block,
)

TO_REDACT = {CONF_HOST, "serial_number", "title", "unique_id"}
SERIAL_ADDRESSES = range(
    ChargerRegister.SERIAL_NUMBER,
    ChargerRegister.SERIAL_NUMBER + STRING_WORDS[ChargerRegister.SERIAL_NUMBER],
)


def jsonable(value: object) -> object:
    """Turn models into plain JSON values: enums by name, times as text or seconds."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: jsonable(getattr(value, field.name)) for field in dataclasses.fields(value)
        }
    if isinstance(value, tuple | list):
        return [jsonable(item) for item in value]
    if isinstance(value, Enum):
        return value.name
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    return value


def diagnostic_blocks(coordinator: EtrelCoordinator) -> dict[str, RegisterBlock]:
    """Return every register block the integration uses, by name."""
    legacy = coordinator.client.uses_legacy_layout
    blocks = {"charger_identity": CHARGER_IDENTITY}
    for number in coordinator.connectors:
        blocks[f"connector_{number}_realtime"] = connector_realtime_block(number, legacy)
        blocks[f"connector_{number}_settings"] = connector_settings_block(number)
    if coordinator.description.power_management_available:
        blocks |= {
            "cluster_settings": CLUSTER_SETTINGS,
            "load_guard": LOAD_GUARD,
            "power_cluster": POWER_CLUSTER,
        }
    return blocks


async def read_raw_registers(coordinator: EtrelCoordinator) -> dict[str, Any]:
    """Read every block once, with the serial number's registers set to zero."""
    result: dict[str, Any] = {}
    for name, block in diagnostic_blocks(coordinator).items():
        entry: dict[str, Any] = {"port": int(block.port), "start": block.start}
        try:
            registers = list(await coordinator.client.read_registers(block))
        except EtrelError as err:
            entry["error"] = str(err)
        else:
            for address in SERIAL_ADDRESSES:
                if block.contains(address):
                    registers[address - block.start] = 0
            entry["registers"] = registers
        result[name] = entry
    return result


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: EtrelConfigEntry
) -> dict[str, Any]:
    """Return the diagnostics for one charger."""
    coordinator = entry.runtime_data
    return async_redact_data(
        {
            "entry": {"title": entry.title, "data": dict(entry.data)},
            "options": dict(entry.options),
            "uses_legacy_layout": coordinator.client.uses_legacy_layout,
            "description": jsonable(coordinator.description),
            "snapshot": jsonable(coordinator.data),
            "registers": await read_raw_registers(coordinator),
        },
        TO_REDACT,
    )
