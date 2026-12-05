"""Client library for Etrel INCH and INCH Duo chargers over Modbus TCP.

This package has no Home Assistant imports, so it could become its own PyPI package.

Layers, from the bottom up:

- ``transport``: sends Modbus TCP requests. ``ModbusTransport`` is the interface.
- ``registers``: the register map.
- ``codec``: converts raw registers to numbers and text.
- ``models``: typed, immutable results.
- ``decoder``: turns register windows into models.
- ``client``: ``EtrelClient``, the service class callers use.
"""

from .client import EtrelClient
from .errors import (
    EtrelConnectionError,
    EtrelError,
    EtrelExceptionResponse,
    EtrelProtocolError,
)
from .models import (
    ChargerDescription,
    ChargerIdentity,
    ChargerSnapshot,
    ChargerVariant,
    ChargingMode,
    ConnectorSettings,
    ConnectorState,
    ConnectorStatus,
    ConnectorType,
    LoadGuardReading,
    MeasuredPhases,
    Phase,
    PhaseMapping,
    PhaseValues,
    PowerClusterReading,
    PowerManagementState,
)
from .transport import ModbusTcpTransport, ModbusTransport

__all__ = [
    "ChargerDescription",
    "ChargerIdentity",
    "ChargerSnapshot",
    "ChargerVariant",
    "ChargingMode",
    "ConnectorSettings",
    "ConnectorState",
    "ConnectorStatus",
    "ConnectorType",
    "EtrelClient",
    "EtrelConnectionError",
    "EtrelError",
    "EtrelExceptionResponse",
    "EtrelProtocolError",
    "LoadGuardReading",
    "MeasuredPhases",
    "ModbusTcpTransport",
    "ModbusTransport",
    "Phase",
    "PhaseMapping",
    "PhaseValues",
    "PowerClusterReading",
    "PowerManagementState",
]
