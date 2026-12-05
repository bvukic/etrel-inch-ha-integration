"""Typed models for everything the library reads from a charger.

The enums are like Java enums. The frozen dataclasses are immutable value objects, like
Java records: they get a constructor, equality and a readable ``repr`` for free.

Units follow Etrel: currents in A, voltages in V, power in kW, energy in kWh. Field
names carry the unit where it is not obvious, for example ``total_power_kw``.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum, IntEnum
from typing import Self


class ConnectorStatus(IntEnum):
    """Register 0: what the connector is doing."""

    UNKNOWN = 0
    AVAILABLE = 1
    WAITING_FOR_VEHICLE = 2
    WAITING_FOR_VEHICLE_TO_START = 3
    CHARGING = 4
    PAUSED_BY_VEHICLE = 5
    PAUSED_BY_CHARGER = 6
    CHARGING_ENDED = 7
    FAULT = 8
    RESUMING = 9
    UNAVAILABLE = 10

    @classmethod
    def from_raw(cls, value: int) -> ConnectorStatus:
        """Map a register value, treating anything undocumented as unknown."""
        try:
            return cls(value)
        except ValueError:
            return cls.UNKNOWN

    @property
    def is_charging(self) -> bool:
        """Return whether energy is flowing to the car."""
        return self is ConnectorStatus.CHARGING

    @property
    def vehicle_connected(self) -> bool:
        """Return whether a car is plugged in."""
        return self not in (
            ConnectorStatus.UNKNOWN,
            ConnectorStatus.AVAILABLE,
            ConnectorStatus.UNAVAILABLE,
        )


class MeasuredPhases(IntEnum):
    """Register 1: how many phases the car is using right now."""

    THREE_PHASES = 0
    SINGLE_PHASE_L1 = 1
    SINGLE_PHASE_L2 = 2
    SINGLE_PHASE_L3 = 3
    UNKNOWN = 4
    TWO_PHASES = 5

    @classmethod
    def from_raw(cls, value: int) -> MeasuredPhases:
        """Map a register value, treating anything undocumented as unknown."""
        try:
            return cls(value)
        except ValueError:
            return cls.UNKNOWN


class ConnectorType(IntEnum):
    """Register 1022: the physical connector."""

    UNKNOWN = 0
    SOCKET_TYPE_2 = 1
    CABLE_TYPE_2 = 2

    @classmethod
    def from_raw(cls, value: int) -> ConnectorType:
        """Map a register value, treating anything undocumented as unknown."""
        try:
            return cls(value)
        except ValueError:
            return cls.UNKNOWN


class ChargingMode(IntEnum):
    """Register 53: the mode chosen on the charger's screen."""

    UNKNOWN = 0
    FAST = 1
    SMART = 2

    @classmethod
    def from_raw(cls, value: int) -> ChargingMode:
        """Map a register value, treating anything undocumented as unknown."""
        try:
            return cls(value)
        except ValueError:
            return cls.UNKNOWN


class Phase(IntEnum):
    """One of the three installation phases."""

    L1 = 1
    L2 = 2
    L3 = 3


class ChargerVariant(Enum):
    """The charger family, detected from the number of connectors or chosen by the user."""

    INCH = "inch"
    INCH_DUO = "inch_duo"

    @property
    def connector_count(self) -> int:
        """Return how many connectors this variant has."""
        return 2 if self is ChargerVariant.INCH_DUO else 1

    @classmethod
    def from_connector_count(cls, count: int) -> ChargerVariant:
        """Detect the variant. Anything other than two connectors counts as a single INCH."""
        return cls.INCH_DUO if count == 2 else cls.INCH


@dataclass(frozen=True, slots=True)
class PhaseValues:
    """One value per phase, for example three currents."""

    l1: float
    l2: float
    l3: float

    def __getitem__(self, phase: Phase) -> float:
        """Return the value of one phase."""
        return (self.l1, self.l2, self.l3)[phase - 1]

    def as_tuple(self) -> tuple[float, float, float]:
        """Return the values in phase order."""
        return (self.l1, self.l2, self.l3)

    def map(self, function: Callable[[float], float]) -> PhaseValues:
        """Return new values with ``function`` applied to each phase."""
        return PhaseValues(function(self.l1), function(self.l2), function(self.l3))

    @property
    def maximum(self) -> float:
        """Return the largest of the three values."""
        return max(self.as_tuple())


@dataclass(frozen=True, slots=True)
class PhaseMapping:
    """Which installation phase each source phase is connected to.

    Meters in one house often disagree about phase names. For example, ``PhaseMapping(
    l1=Phase.L3, l2=Phase.L2, l3=Phase.L1)`` says that the meter's L1 is the installation's
    L3. ``apply`` then returns the values in installation order.
    """

    l1: Phase = Phase.L1
    l2: Phase = Phase.L2
    l3: Phase = Phase.L3

    def __post_init__(self) -> None:
        """Reject a mapping that uses an installation phase twice."""
        if {self.l1, self.l2, self.l3} != set(Phase):
            raise ValueError(f"each installation phase must be used once: {self}")

    @classmethod
    def identity(cls) -> Self:
        """Return the straight-through mapping, L1 to L1 and so on."""
        return cls()

    @property
    def is_identity(self) -> bool:
        """Return whether every phase maps to itself."""
        return (self.l1, self.l2, self.l3) == (Phase.L1, Phase.L2, Phase.L3)

    def target(self, source: Phase) -> Phase:
        """Return the installation phase that a source phase is connected to."""
        return (self.l1, self.l2, self.l3)[source - 1]

    def apply(self, values: PhaseValues) -> PhaseValues:
        """Reorder source values into installation phase order."""
        ordered = {self.target(source): values[source] for source in Phase}
        return PhaseValues(ordered[Phase.L1], ordered[Phase.L2], ordered[Phase.L3])

    def inverse(self) -> PhaseMapping:
        """Return the mapping from installation phases back to source phases."""
        back = {self.target(source): source for source in Phase}
        return PhaseMapping(back[Phase.L1], back[Phase.L2], back[Phase.L3])


@dataclass(frozen=True, slots=True)
class ChargerIdentity:
    """Who the charger is. Read once, when the charger is set up."""

    serial_number: str
    model: str
    hardware_version: str
    software_version: str
    connector_count: int

    @property
    def variant(self) -> ChargerVariant:
        """Return the detected charger family."""
        return ChargerVariant.from_connector_count(self.connector_count)


@dataclass(frozen=True, slots=True)
class ConnectorSettings:
    """The installer's settings for one connector."""

    connector: int
    connector_type: ConnectorType
    phase_count: int
    wiring: PhaseMapping | None
    """Which installation phase each connector phase is wired to; None if not configured."""
    max_current: float
    """The installer's maximum charging current in A, the upper limit for any setpoint."""


@dataclass(frozen=True, slots=True)
class ConnectorState:
    """Live values of one connector."""

    connector: int
    status: ConnectorStatus
    measured_phases: MeasuredPhases
    ev_max_current: float
    target_current: float
    frequency: float
    voltage: PhaseValues
    current: PhaseValues
    power_kw: PhaseValues
    total_power_kw: float
    power_factor: float
    session_energy_kwh: float
    session_duration: timedelta
    departure_time: datetime | None
    session_id: int
    ev_max_power_kw: float
    ev_planned_energy_kwh: float
    lifetime_energy_kwh: float | None
    """The connector's energy meter reading; None on firmware without register 48."""
    charging_mode: ChargingMode | None
    """None on firmware without register 53."""

    @property
    def is_charging(self) -> bool:
        """Return whether energy is flowing to the car."""
        return self.status.is_charging

    @property
    def current_without_vehicle(self) -> bool:
        """Return whether current flows although no car is connected.

        This should never happen. It points to a faulty connector meter, as seen on a real
        charger that reported 11.4 A on L3 with nothing plugged in.
        """
        return not self.status.vehicle_connected and self.current.maximum >= 1.0


@dataclass(frozen=True, slots=True)
class LoadGuardReading:
    """The building meter at the grid connection, such as an Etrel Load Guard."""

    connected: bool
    frequency: float
    voltage: PhaseValues
    current: PhaseValues
    """Current magnitudes in A, without a sign."""
    power_kw: PhaseValues
    """Signed power: positive is import, negative is export."""
    total_power_kw: float
    power_factor: float

    @property
    def import_power_kw(self) -> float:
        """Return the power drawn from the grid, or 0 while exporting."""
        return max(self.total_power_kw, 0.0)

    @property
    def export_power_kw(self) -> float:
        """Return the power sent to the grid, or 0 while importing."""
        return max(-self.total_power_kw, 0.0)

    @property
    def signed_current(self) -> PhaseValues:
        """Return per-phase currents with the sign of that phase's power."""
        return PhaseValues(
            *(
                -amps if watts < 0 else amps
                for amps, watts in zip(
                    self.current.as_tuple(), self.power_kw.as_tuple(), strict=True
                )
            )
        )


@dataclass(frozen=True, slots=True)
class PowerClusterReading:
    """What all chargers in the power cluster draw together."""

    current: PhaseValues
    power_kw: PhaseValues
    total_power_kw: float


@dataclass(frozen=True, slots=True)
class PowerManagementState:
    """Port 503 data. Only the cluster master reports a building meter."""

    load_guard_installed: bool
    load_guard: LoadGuardReading | None
    """None when no building meter is installed on this charger."""
    cluster: PowerClusterReading


@dataclass(frozen=True, slots=True)
class ChargerSnapshot:
    """Everything read in one poll."""

    identity: ChargerIdentity
    connectors: tuple[ConnectorState, ...]
    power_management: PowerManagementState | None
    """None when port 503 was not read."""

    def connector(self, number: int) -> ConnectorState:
        """Return the state of a connector, numbered from 1."""
        for state in self.connectors:
            if state.connector == number:
                return state
        raise KeyError(f"connector {number} was not read")


@dataclass(frozen=True, slots=True)
class ChargerDescription:
    """What discovery found out about a charger, used when it is set up."""

    identity: ChargerIdentity
    connectors: tuple[ConnectorSettings, ...]
    power_management_available: bool
    """Whether port 503 answers."""
    load_guard_installed: bool
    """Whether this charger has a building meter, which makes it the cluster master."""
