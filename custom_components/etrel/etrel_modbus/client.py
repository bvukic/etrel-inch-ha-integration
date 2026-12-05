"""``EtrelClient``: the service class that reads a charger and returns typed models.

It depends only on the ``ModbusTransport`` interface, which it receives through its
constructor. That is dependency injection without a framework: production code passes a
``ModbusTcpTransport``, and tests pass a fake.

The client is read-only in milestone 2. Commands are added in milestone 4.
"""

from collections.abc import Sequence
from types import TracebackType
from typing import Self

from .codec import RegisterWindow
from .decoder import SnapshotDecoder
from .errors import EtrelConnectionError, EtrelExceptionResponse
from .models import (
    ChargerDescription,
    ChargerIdentity,
    ChargerSnapshot,
    ConnectorSettings,
    ConnectorState,
    PowerManagementState,
)
from .registers import (
    CHARGER_IDENTITY,
    CLUSTER_SETTINGS,
    LOAD_GUARD,
    POWER_CLUSTER,
    RegisterBlock,
    connector_realtime_block,
    connector_settings_block,
)
from .transport import DEFAULT_TIMEOUT, DEFAULT_UNIT_ID, ModbusTcpTransport, ModbusTransport


class EtrelClient:
    """Reads one Etrel INCH or INCH Duo charger."""

    def __init__(self, transport: ModbusTransport) -> None:
        """Use the given transport for every request."""
        self._transport = transport
        self._legacy_layout = False

    @classmethod
    def tcp(
        cls, host: str, unit_id: int = DEFAULT_UNIT_ID, timeout: float = DEFAULT_TIMEOUT
    ) -> Self:
        """Create a client that talks Modbus TCP to the charger at ``host``."""
        return cls(ModbusTcpTransport(host, unit_id, timeout))

    async def __aenter__(self) -> Self:
        """Allow ``async with EtrelClient.tcp(host) as client:``."""
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Close the connections when the ``async with`` block ends."""
        await self.close()

    async def close(self) -> None:
        """Close the connections to the charger."""
        await self._transport.close()

    @property
    def uses_legacy_layout(self) -> bool:
        """Return whether the charger lacks registers 48 to 53, as older firmware may."""
        return self._legacy_layout

    async def describe(self) -> ChargerDescription:
        """Find out what the charger is, for setting it up.

        Reads the identity and every connector's settings on port 502, then checks whether
        port 503 answers and whether this charger has a building meter.
        """
        identity = await self.read_identity()
        connectors = tuple(
            [
                await self.read_connector_settings(number)
                for number in range(1, identity.variant.connector_count + 1)
            ]
        )
        try:
            installed = SnapshotDecoder.load_guard_installed(await self._read(CLUSTER_SETTINGS))
        except EtrelConnectionError, EtrelExceptionResponse:
            return ChargerDescription(identity, connectors, False, False)
        return ChargerDescription(identity, connectors, True, installed)

    async def read_identity(self) -> ChargerIdentity:
        """Read serial number, model, versions and the number of connectors."""
        return SnapshotDecoder.identity(await self._read(CHARGER_IDENTITY))

    async def read_connector_settings(self, connector: int) -> ConnectorSettings:
        """Read the installer's settings of one connector, numbered from 1."""
        window = await self._read(connector_settings_block(connector))
        return SnapshotDecoder.connector_settings(connector, window)

    async def read_connector_state(self, connector: int) -> ConnectorState:
        """Read the live values of one connector, numbered from 1.

        If the charger rejects the full block, the shorter block from Etrel's 2023 list is
        used from then on, and the lifetime meter and charging mode become None.
        """
        if not self._legacy_layout:
            try:
                window = await self._read(connector_realtime_block(connector))
            except EtrelExceptionResponse as err:
                if not err.is_illegal_address:
                    raise
                self._legacy_layout = True
            else:
                return SnapshotDecoder.connector_state(connector, window)
        window = await self._read(connector_realtime_block(connector, legacy=True))
        return SnapshotDecoder.connector_state(connector, window)

    async def read_power_management(self, load_guard: bool | None = None) -> PowerManagementState:
        """Read port 503: whether a building meter is installed, its reading and the cluster.

        ``load_guard`` chooses whether to read the building meter: None follows the
        charger's own setting in register 3000, True always reads it, False never does.
        """
        installed = SnapshotDecoder.load_guard_installed(await self._read(CLUSTER_SETTINGS))
        read_meter = installed if load_guard is None else load_guard
        reading = SnapshotDecoder.load_guard(await self._read(LOAD_GUARD)) if read_meter else None
        cluster = SnapshotDecoder.power_cluster(await self._read(POWER_CLUSTER))
        return PowerManagementState(installed, reading, cluster)

    async def read_snapshot(
        self,
        identity: ChargerIdentity,
        connectors: Sequence[int],
        include_power_management: bool,
        load_guard: bool | None = None,
    ) -> ChargerSnapshot:
        """Read everything that changes, for one poll.

        ``connectors`` lists the connectors to read, so a user can override the detected
        variant. ``include_power_management`` is true when port 503 should be read.
        ``load_guard`` is passed on to ``read_power_management``.
        """
        states = tuple([await self.read_connector_state(number) for number in connectors])
        power = await self.read_power_management(load_guard) if include_power_management else None
        return ChargerSnapshot(identity, states, power)

    async def read_registers(self, block: RegisterBlock) -> tuple[int, ...]:
        """Read one block of raw registers, for diagnostics."""
        return (await self._read(block)).registers

    async def _read(self, block: RegisterBlock) -> RegisterWindow:
        registers = await self._transport.read_input_registers(block.port, block.start, block.count)
        return RegisterWindow(block, tuple(registers))
