"""A small asyncio Modbus TCP transport for Etrel chargers.

Why not pymodbus? The integration needs only two Modbus functions: read input registers
and write multiple registers. Implementing them directly takes about a hundred and fifty
lines, needs no extra package, and protects the integration from the API changes that
pymodbus has made between versions.

A request on a kept-open connection that turns out to be dead is sent once more on a fresh
connection. That is safe for writes too, because every Etrel command can be repeated
without harm: a setpoint is set to the same value, a pause or stop is simply confirmed.

``ModbusTransport`` is the interface the client depends on. ``ModbusTcpTransport`` is the
real implementation. Tests use fakes that implement the same interface.
"""

import asyncio
import contextlib
import struct
from collections.abc import Mapping
from typing import Protocol

from .errors import EtrelConnectionError, EtrelExceptionResponse, EtrelProtocolError
from .registers import Port

READ_INPUT_REGISTERS = 0x04
WRITE_MULTIPLE_REGISTERS = 0x10
EXCEPTION_FLAG = 0x80
MAX_READ_COUNT = 125
MAX_WRITE_COUNT = 123
DEFAULT_UNIT_ID = 1
DEFAULT_TIMEOUT = 5.0

_MBAP_HEADER = struct.Struct(">HHHB")
"""Transaction ID, protocol ID (always 0), length of what follows, unit ID."""


class ModbusTransport(Protocol):
    """What the client needs from a Modbus connection, like a Java interface."""

    async def read_input_registers(self, port: Port, address: int, count: int) -> list[int]:
        """Return ``count`` input registers starting at ``address`` on ``port``."""
        ...

    async def write_registers(self, port: Port, address: int, values: list[int]) -> None:
        """Write holding registers starting at ``address`` on ``port``."""
        ...

    async def close(self) -> None:
        """Close every open connection."""
        ...


class _PortConnection:
    """One TCP connection to one port, used for one request at a time."""

    def __init__(self, host: str, port: int, timeout: float) -> None:
        self._host = host
        self._port = port
        self._timeout = timeout
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._lock = asyncio.Lock()
        self._transaction_id = 0

    async def request(self, unit_id: int, pdu: bytes) -> bytes:
        """Send one request and return the answer's PDU.

        If a kept-open connection turns out to be dead, for example because the charger
        restarted, the request is retried once on a fresh connection.
        """
        async with self._lock:
            reused = self._writer is not None
            try:
                return await self._exchange(unit_id, pdu)
            except EtrelConnectionError:
                if not reused:
                    raise
            return await self._exchange(unit_id, pdu)

    async def close(self) -> None:
        """Close the connection if it is open."""
        writer, self._reader, self._writer = self._writer, None, None
        if writer is not None:
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()

    async def _exchange(self, unit_id: int, pdu: bytes) -> bytes:
        try:
            async with asyncio.timeout(self._timeout):
                reader, writer = await self._connected()
                self._transaction_id = self._transaction_id % 0xFFFF + 1
                transaction_id = self._transaction_id
                writer.write(_MBAP_HEADER.pack(transaction_id, 0, len(pdu) + 1, unit_id) + pdu)
                await writer.drain()
                header = await reader.readexactly(_MBAP_HEADER.size)
                answer_id, protocol_id, length, _unit = _MBAP_HEADER.unpack(header)
                if protocol_id != 0 or not 2 <= length <= 254:
                    raise EtrelProtocolError(f"invalid Modbus header {header.hex()}")
                body = await reader.readexactly(length - 1)
                if answer_id != transaction_id:
                    raise EtrelProtocolError(
                        f"answer to transaction {answer_id} while waiting for {transaction_id}"
                    )
                return body
        except TimeoutError as err:
            await self.close()
            raise EtrelConnectionError(
                f"no answer from {self._host}:{self._port} within {self._timeout} s"
            ) from err
        except (OSError, asyncio.IncompleteReadError) as err:
            await self.close()
            raise EtrelConnectionError(
                f"connection to {self._host}:{self._port} failed: {err}"
            ) from err
        except EtrelProtocolError:
            await self.close()
            raise

    async def _connected(self) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        if self._reader is None or self._writer is None or self._writer.is_closing():
            self._reader, self._writer = await asyncio.open_connection(self._host, self._port)
        return self._reader, self._writer


class ModbusTcpTransport:
    """Modbus TCP client for one charger, with one kept-open connection per port."""

    def __init__(
        self,
        host: str,
        unit_id: int = DEFAULT_UNIT_ID,
        timeout: float = DEFAULT_TIMEOUT,
        ports: Mapping[Port, int] | None = None,
    ) -> None:
        """Prepare connections; nothing is opened until the first request.

        ``ports`` overrides the TCP port numbers, for example behind port forwarding or in
        tests. By default port 502 and 503 are used.
        """
        self._host = host
        self._unit_id = unit_id
        self._timeout = timeout
        self._ports = {port: int(port) for port in Port} | dict(ports or {})
        self._connections: dict[Port, _PortConnection] = {}

    @property
    def host(self) -> str:
        """Return the charger's address."""
        return self._host

    async def read_input_registers(self, port: Port, address: int, count: int) -> list[int]:
        """Read input registers with function code 4."""
        if not 1 <= count <= MAX_READ_COUNT:
            raise ValueError(f"count must be 1 to {MAX_READ_COUNT}, not {count}")
        if not 0 <= address <= 0xFFFF - count + 1:
            raise ValueError(f"address {address} is out of range")
        pdu = struct.pack(">BHH", READ_INPUT_REGISTERS, address, count)
        body = await self._connection(port).request(self._unit_id, pdu)
        return self._parse_read_answer(body, count)

    async def write_registers(self, port: Port, address: int, values: list[int]) -> None:
        """Write holding registers with function code 16."""
        count = len(values)
        if not 1 <= count <= MAX_WRITE_COUNT:
            raise ValueError(f"count must be 1 to {MAX_WRITE_COUNT}, not {count}")
        if not 0 <= address <= 0xFFFF - count + 1:
            raise ValueError(f"address {address} is out of range")
        if any(not 0 <= value <= 0xFFFF for value in values):
            raise ValueError(f"register values must be 0 to 65535: {values}")
        pdu = struct.pack(
            f">BHHB{count}H", WRITE_MULTIPLE_REGISTERS, address, count, 2 * count, *values
        )
        body = await self._connection(port).request(self._unit_id, pdu)
        self._check_write_answer(body, address, count)

    async def close(self) -> None:
        """Close every open connection."""
        for connection in self._connections.values():
            await connection.close()
        self._connections.clear()

    def _connection(self, port: Port) -> _PortConnection:
        if port not in self._connections:
            self._connections[port] = _PortConnection(self._host, self._ports[port], self._timeout)
        return self._connections[port]

    @staticmethod
    def _check_write_answer(body: bytes, address: int, count: int) -> None:
        if body[:1] == bytes([WRITE_MULTIPLE_REGISTERS | EXCEPTION_FLAG]) and len(body) >= 2:
            raise EtrelExceptionResponse(body[1])
        if body != struct.pack(">BHH", WRITE_MULTIPLE_REGISTERS, address, count):
            raise EtrelProtocolError(f"unexpected answer to a write: {body.hex()}")

    @staticmethod
    def _parse_read_answer(body: bytes, count: int) -> list[int]:
        function_code = body[0]
        if function_code == READ_INPUT_REGISTERS | EXCEPTION_FLAG and len(body) >= 2:
            raise EtrelExceptionResponse(body[1])
        if function_code != READ_INPUT_REGISTERS or len(body) < 2:
            raise EtrelProtocolError(f"unexpected answer {body.hex()}")
        byte_count = body[1]
        if byte_count != 2 * count or len(body) != 2 + byte_count:
            raise EtrelProtocolError(f"expected {count} registers, got {body.hex()}")
        return list(struct.unpack(f">{count}H", body[2:]))
