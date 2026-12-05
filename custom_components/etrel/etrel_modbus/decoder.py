"""Turns raw register windows into typed models.

``SnapshotDecoder`` is pure: no network, no clock, no state. That makes it easy to test
with recorded registers. In Java terms it is a stateless mapper class.
"""

from datetime import UTC, datetime, timedelta

from .codec import RegisterWindow
from .models import (
    ChargerIdentity,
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
)
from .registers import (
    STRING_WORDS,
    ChargerRegister,
    ClusterSettingRegister,
    ConnectorRegister,
    ConnectorSettingRegister,
    LoadGuardRegister,
    PowerClusterRegister,
    connector_offset,
)

MILLIWATT_HOURS_PER_KWH = 1_000_000


class SnapshotDecoder:
    """Static methods that decode one register window each."""

    @staticmethod
    def identity(window: RegisterWindow) -> ChargerIdentity:
        """Decode the charger identity block, addresses 990 to 1021."""

        def text(register: ChargerRegister) -> str:
            return window.string(register, STRING_WORDS[register])

        return ChargerIdentity(
            serial_number=text(ChargerRegister.SERIAL_NUMBER),
            model=text(ChargerRegister.MODEL),
            hardware_version=text(ChargerRegister.HARDWARE_VERSION),
            software_version=text(ChargerRegister.SOFTWARE_VERSION),
            connector_count=window.uint16(ChargerRegister.CONNECTOR_COUNT),
        )

    @staticmethod
    def connector_settings(connector: int, window: RegisterWindow) -> ConnectorSettings:
        """Decode a connector's installer settings, addresses 1022 to 1029 plus offset."""
        base = connector_offset(connector)

        def register(item: ConnectorSettingRegister) -> int:
            return item + base

        wired = [
            window.uint16(register(item))
            for item in (
                ConnectorSettingRegister.L1_CONNECTED_TO,
                ConnectorSettingRegister.L2_CONNECTED_TO,
                ConnectorSettingRegister.L3_CONNECTED_TO,
            )
        ]
        return ConnectorSettings(
            connector=connector,
            connector_type=ConnectorType.from_raw(
                window.uint16(register(ConnectorSettingRegister.CONNECTOR_TYPE))
            ),
            phase_count=window.uint16(register(ConnectorSettingRegister.PHASE_COUNT)),
            wiring=SnapshotDecoder._wiring(wired),
            max_current=window.float32(register(ConnectorSettingRegister.CUSTOM_MAX_CURRENT)),
        )

    @staticmethod
    def connector_state(connector: int, window: RegisterWindow) -> ConnectorState:
        """Decode a connector's live values.

        The window may be the full block, addresses 0 to 53, or the legacy block 0 to 47.
        Values outside the window, the lifetime meter and the charging mode, become None.
        """
        base = connector_offset(connector)

        def at(item: ConnectorRegister) -> int:
            return item + base

        def phases(first: ConnectorRegister) -> PhaseValues:
            return PhaseValues(
                window.float32(at(first)),
                window.float32(at(first) + 2),
                window.float32(at(first) + 4),
            )

        lifetime: float | None = None
        if window.contains(at(ConnectorRegister.LIFETIME_ENERGY), 4):
            raw = window.int64(at(ConnectorRegister.LIFETIME_ENERGY))
            lifetime = raw / MILLIWATT_HOURS_PER_KWH
        mode: ChargingMode | None = None
        if window.contains(at(ConnectorRegister.CHARGING_MODE)):
            mode = ChargingMode.from_raw(window.uint16(at(ConnectorRegister.CHARGING_MODE)))

        return ConnectorState(
            connector=connector,
            status=ConnectorStatus.from_raw(window.uint16(at(ConnectorRegister.STATUS))),
            measured_phases=MeasuredPhases.from_raw(
                window.uint16(at(ConnectorRegister.MEASURED_PHASES))
            ),
            ev_max_current=window.float32(at(ConnectorRegister.EV_MAX_CURRENT)),
            target_current=window.float32(at(ConnectorRegister.TARGET_CURRENT)),
            frequency=window.float32(at(ConnectorRegister.FREQUENCY)),
            voltage=phases(ConnectorRegister.VOLTAGE_L1),
            current=phases(ConnectorRegister.CURRENT_L1),
            power_kw=phases(ConnectorRegister.POWER_L1),
            total_power_kw=window.float32(at(ConnectorRegister.TOTAL_POWER)),
            power_factor=window.float32(at(ConnectorRegister.POWER_FACTOR)),
            session_energy_kwh=window.float32(at(ConnectorRegister.SESSION_ENERGY)),
            session_duration=timedelta(
                seconds=max(window.int64(at(ConnectorRegister.SESSION_DURATION)), 0)
            ),
            departure_time=SnapshotDecoder._unix_time(
                window.int64(at(ConnectorRegister.DEPARTURE_TIME))
            ),
            session_id=window.int64(at(ConnectorRegister.SESSION_ID)),
            ev_max_power_kw=window.float32(at(ConnectorRegister.EV_MAX_POWER)),
            ev_planned_energy_kwh=window.float32(at(ConnectorRegister.EV_PLANNED_ENERGY)),
            lifetime_energy_kwh=lifetime,
            charging_mode=mode,
        )

    @staticmethod
    def load_guard_installed(window: RegisterWindow) -> bool:
        """Decode register 3000: whether a building meter is configured."""
        return window.uint16(ClusterSettingRegister.LOAD_GUARD_INSTALLED) == 1

    @staticmethod
    def load_guard(window: RegisterWindow) -> LoadGuardReading:
        """Decode the building meter block, addresses 2000 to 2025."""

        def phases(first: LoadGuardRegister) -> PhaseValues:
            return PhaseValues(
                window.float32(first), window.float32(first + 2), window.float32(first + 4)
            )

        return LoadGuardReading(
            connected=window.uint16(LoadGuardRegister.CONNECTED) == 1,
            frequency=window.float32(LoadGuardRegister.FREQUENCY),
            voltage=phases(LoadGuardRegister.VOLTAGE_L1),
            current=phases(LoadGuardRegister.CURRENT_L1),
            power_kw=phases(LoadGuardRegister.POWER_L1),
            total_power_kw=window.float32(LoadGuardRegister.TOTAL_POWER),
            power_factor=window.float32(LoadGuardRegister.POWER_FACTOR),
        )

    @staticmethod
    def power_cluster(window: RegisterWindow) -> PowerClusterReading:
        """Decode the power cluster block, addresses 2100 to 2113."""

        def phases(first: PowerClusterRegister) -> PhaseValues:
            return PhaseValues(
                window.float32(first), window.float32(first + 2), window.float32(first + 4)
            )

        return PowerClusterReading(
            current=phases(PowerClusterRegister.CURRENT_L1),
            power_kw=phases(PowerClusterRegister.POWER_L1),
            total_power_kw=window.float32(PowerClusterRegister.TOTAL_POWER),
        )

    @staticmethod
    def _wiring(values: list[int]) -> PhaseMapping | None:
        """Turn the three 'connected to phase' registers into a mapping, if they are valid."""
        if sorted(values) != [1, 2, 3]:
            return None
        return PhaseMapping(Phase(values[0]), Phase(values[1]), Phase(values[2]))

    @staticmethod
    def _unix_time(seconds: int) -> datetime | None:
        """Turn a Unix time into an aware datetime; 0 or an impossible value means unset."""
        if seconds <= 0:
            return None
        try:
            return datetime.fromtimestamp(seconds, UTC)
        except OverflowError, OSError, ValueError:
            return None
