"""The Etrel INCH Modbus register map.

Sources: Etrel's "INCH (Duo) SmartHome Modbus TCP Registers" list, Etrel's own read and
write scripts, and recordings from real chargers on software 7.1.1.

All addresses are the actual values sent in Modbus requests. All values are big-endian,
both within a 16-bit register and across the registers of a multi-register value.

Readings are input registers, function code 4. Commands are holding registers, written
with function code 16.

Each enum below is a named list of addresses, comparable to a Java enum with an int field.
The comment after each member gives its data type and unit.
"""

from dataclasses import dataclass
from enum import IntEnum

MAX_CONNECTORS = 2
"""An INCH or INCH Pro has one connector, an INCH Duo has two."""

CONNECTOR_OFFSET = 100
"""Connector 2 uses the same layout as connector 1, shifted by this many addresses."""


class Port(IntEnum):
    """The two Modbus TCP services of an INCH charger."""

    CHARGER = 502
    """Connector readings and connector commands."""

    POWER_MANAGEMENT = 503
    """Building meter, power cluster readings and cluster commands."""


class ConnectorRegister(IntEnum):
    """Real-time connector values on port 502, for connector 1.

    Add ``CONNECTOR_OFFSET`` for connector 2.
    """

    STATUS = 0  # int16, ConnectorStatus
    MEASURED_PHASES = 1  # int16, MeasuredPhases
    EV_MAX_CURRENT = 2  # float32, A
    TARGET_CURRENT = 4  # float32, A, set by power management or Modbus
    FREQUENCY = 6  # float32, Hz
    VOLTAGE_L1 = 8  # float32, V
    VOLTAGE_L2 = 10  # float32, V
    VOLTAGE_L3 = 12  # float32, V
    CURRENT_L1 = 14  # float32, A
    CURRENT_L2 = 16  # float32, A
    CURRENT_L3 = 18  # float32, A
    POWER_L1 = 20  # float32, kW
    POWER_L2 = 22  # float32, kW
    POWER_L3 = 24  # float32, kW
    TOTAL_POWER = 26  # float32, kW
    POWER_FACTOR = 28  # float32
    SESSION_ENERGY = 30  # float32, kWh
    SESSION_DURATION = 32  # int64, s
    DEPARTURE_TIME = 36  # int64, Unix time in s, 0 when not set
    SESSION_ID = 40  # int64
    EV_MAX_POWER = 44  # float32, kW
    EV_PLANNED_ENERGY = 46  # float32, kWh
    LIFETIME_ENERGY = 48  # int64, mWh; not in the 2023 list, but present on 5.x and 7.x
    CHARGING_MODE = 53  # int16, ChargingMode; not in the 2023 list


class ConnectorCommand(IntEnum):
    """Holding registers for connector 1 commands on port 502.

    Add ``CONNECTOR_OFFSET`` for connector 2. For the triggers, the written value is
    ignored: the write itself is the command.
    """

    STOP_CHARGING = 1  # trigger
    PAUSE_CHARGING = 2  # trigger
    DEPARTURE_TIME = 4  # int64, Unix time in s
    CURRENT_SETPOINT = 8  # float32, A, 6 to 32; the charger rounds it to whole amperes
    CANCEL_CURRENT_SETPOINT = 10  # trigger
    POWER_SETPOINT = 11  # float32, kW, at most 22
    CANCEL_POWER_SETPOINT = 13  # trigger


class ClusterCommand(IntEnum):
    """Holding registers on port 503: the cluster current limit per phase.

    Etrel calls them "Cluster set limit". They match the web interface's "maximum cluster
    current": the most all chargers in the cluster may draw together, per phase. They are
    not the building limit, which only the web interface sets. The building limit still
    applies on top. Tested on firmware 7.1.1: a write takes effect without changing the
    value saved in the web interface.
    """

    LIMIT_L1 = 2000  # float32, A, at least 6
    LIMIT_L2 = 2002  # float32, A, at least 6
    LIMIT_L3 = 2004  # float32, A, at least 6


MIN_CURRENT = 6.0
"""The lowest charging current IEC 61851 allows, and the lowest limit Etrel accepts."""

MAX_CURRENT = 32.0
"""The highest current setpoint an INCH charger accepts."""

MAX_POWER_KW = 22.0
"""The highest power setpoint an INCH charger accepts."""

TRIGGER = 1
"""The value written to trigger registers. Etrel ignores it."""


class ChargerRegister(IntEnum):
    """Charger identity on port 502. Strings are ASCII, padded with zero bytes."""

    SERIAL_NUMBER = 990  # string, 10 registers
    MODEL = 1000  # string, 10 registers
    HARDWARE_VERSION = 1010  # string, 5 registers
    SOFTWARE_VERSION = 1015  # string, 5 registers
    CONNECTOR_COUNT = 1020  # listed as int32, but chargers send [count, 0]: read the first word


STRING_WORDS: dict[ChargerRegister, int] = {
    ChargerRegister.SERIAL_NUMBER: 10,
    ChargerRegister.MODEL: 10,
    ChargerRegister.HARDWARE_VERSION: 5,
    ChargerRegister.SOFTWARE_VERSION: 5,
}


class ConnectorSettingRegister(IntEnum):
    """Installer settings of connector 1 on port 502. Add ``CONNECTOR_OFFSET`` for connector 2."""

    CONNECTOR_TYPE = 1022  # int16, ConnectorType
    PHASE_COUNT = 1023  # int16, 1 to 3
    L1_CONNECTED_TO = 1024  # int16, installation phase 1 to 3
    L2_CONNECTED_TO = 1025  # int16, installation phase 1 to 3
    L3_CONNECTED_TO = 1026  # int16, installation phase 1 to 3
    CUSTOM_MAX_CURRENT = 1028  # float32, A


class LoadGuardRegister(IntEnum):
    """The building meter, such as an Etrel Load Guard, on port 503 of the cluster master.

    Power is signed: positive is import from the grid, negative is export.
    Currents are magnitudes without a sign.
    """

    CONNECTED = 2000  # int16, 1 when connected
    FREQUENCY = 2002  # float32, Hz
    VOLTAGE_L1 = 2004  # float32, V
    VOLTAGE_L2 = 2006  # float32, V
    VOLTAGE_L3 = 2008  # float32, V
    CURRENT_L1 = 2010  # float32, A
    CURRENT_L2 = 2012  # float32, A
    CURRENT_L3 = 2014  # float32, A
    POWER_L1 = 2016  # float32, kW
    POWER_L2 = 2018  # float32, kW
    POWER_L3 = 2020  # float32, kW
    TOTAL_POWER = 2022  # float32, kW
    POWER_FACTOR = 2024  # float32


class PowerClusterRegister(IntEnum):
    """What all chargers in the power cluster draw together, on port 503."""

    CURRENT_L1 = 2100  # float32, A
    CURRENT_L2 = 2102  # float32, A
    CURRENT_L3 = 2104  # float32, A
    POWER_L1 = 2106  # float32, kW
    POWER_L2 = 2108  # float32, kW
    POWER_L3 = 2110  # float32, kW
    TOTAL_POWER = 2112  # float32, kW


class ClusterSettingRegister(IntEnum):
    """Power management settings on port 503."""

    LOAD_GUARD_INSTALLED = 3000  # int16, 1 when a building meter is configured


@dataclass(frozen=True, slots=True)
class RegisterBlock:
    """A contiguous range of input registers, read with one Modbus request."""

    port: Port
    start: int
    count: int

    @property
    def end(self) -> int:
        """Return the first address after the block."""
        return self.start + self.count

    def contains(self, address: int, words: int = 1) -> bool:
        """Return whether ``words`` registers starting at ``address`` lie in the block."""
        return self.start <= address and address + words <= self.end


CONNECTOR_REALTIME_WORDS = 54
"""Addresses 0 to 53: everything up to the charging mode."""

CONNECTOR_REALTIME_LEGACY_WORDS = 48
"""Addresses 0 to 47: the range in Etrel's 2023 list, for firmware without 48 to 53."""

CHARGER_IDENTITY = RegisterBlock(Port.CHARGER, ChargerRegister.SERIAL_NUMBER, 32)
LOAD_GUARD = RegisterBlock(Port.POWER_MANAGEMENT, LoadGuardRegister.CONNECTED, 26)
POWER_CLUSTER = RegisterBlock(Port.POWER_MANAGEMENT, PowerClusterRegister.CURRENT_L1, 14)
CLUSTER_SETTINGS = RegisterBlock(
    Port.POWER_MANAGEMENT, ClusterSettingRegister.LOAD_GUARD_INSTALLED, 1
)


def connector_offset(connector: int) -> int:
    """Return the address offset of a connector, numbered from 1."""
    if not 1 <= connector <= MAX_CONNECTORS:
        raise ValueError(f"connector must be 1 to {MAX_CONNECTORS}, not {connector}")
    return (connector - 1) * CONNECTOR_OFFSET


def connector_realtime_block(connector: int, legacy: bool = False) -> RegisterBlock:
    """Return the real-time block of a connector."""
    count = CONNECTOR_REALTIME_LEGACY_WORDS if legacy else CONNECTOR_REALTIME_WORDS
    return RegisterBlock(Port.CHARGER, connector_offset(connector), count)


def connector_settings_block(connector: int) -> RegisterBlock:
    """Return the installer settings block of a connector, addresses 1022 to 1029."""
    start = ConnectorSettingRegister.CONNECTOR_TYPE + connector_offset(connector)
    return RegisterBlock(Port.CHARGER, start, 8)
