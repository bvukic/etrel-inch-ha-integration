"""Tests against a small fake Modbus TCP server on 127.0.0.1.

Home Assistant's test plugin blocks sockets; ``socket_enabled`` allows them for this file.
"""

import asyncio
import struct
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import pytest

from custom_components.etrel.etrel_modbus.errors import (
    EtrelConnectionError,
    EtrelExceptionResponse,
    EtrelProtocolError,
)
from custom_components.etrel.etrel_modbus.registers import Port
from custom_components.etrel.etrel_modbus.transport import ModbusTcpTransport

pytestmark = pytest.mark.usefixtures("socket_enabled")

HEADER = struct.Struct(">HHHB")

Responder = Callable[[int, int, int, int], bytes | None]
"""Receives transaction ID, unit ID, address and count; returns the raw answer, or None."""


def registers_answer(values: list[int]) -> bytes:
    return struct.pack(f">BB{len(values)}H", 4, 2 * len(values), *values)


def frame(transaction_id: int, unit_id: int, pdu: bytes) -> bytes:
    return HEADER.pack(transaction_id, 0, len(pdu) + 1, unit_id) + pdu


def counting(address: int, count: int) -> list[int]:
    return [(address + offset) & 0xFFFF for offset in range(count)]


def well_behaved(transaction_id: int, unit_id: int, address: int, count: int) -> bytes:
    return frame(transaction_id, unit_id, registers_answer(counting(address, count)))


WRITE = 0x10


def write_echo(transaction_id: int, unit_id: int, address: int, count: int) -> bytes:
    return frame(transaction_id, unit_id, struct.pack(">BHH", WRITE, address, count))


class FakeModbusServer:
    """Answers function code 4 requests using a replaceable responder."""

    def __init__(self) -> None:
        self.responder: Responder = well_behaved
        self.write_responder: Responder = write_echo
        self.writes: list[tuple[int, list[int]]] = []
        self.connections = 0
        self.requests: list[tuple[int, int, int]] = []
        self.drop_after_answer = False
        self._writers: list[asyncio.StreamWriter] = []

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self.connections += 1
        self._writers.append(writer)
        try:
            while True:
                header = await reader.readexactly(HEADER.size)
                transaction_id, _, length, unit_id = HEADER.unpack(header)
                pdu = await reader.readexactly(length - 1)
                function, address, count = struct.unpack(">BHH", pdu[:5])
                self.requests.append((unit_id, address, count))
                if function == WRITE:
                    values = list(struct.unpack(f">{count}H", pdu[6:]))
                    self.writes.append((address, values))
                    answer = self.write_responder(transaction_id, unit_id, address, count)
                else:
                    answer = self.responder(transaction_id, unit_id, address, count)
                if answer is not None:
                    writer.write(answer)
                    await writer.drain()
                if self.drop_after_answer:
                    break
        except asyncio.IncompleteReadError:
            pass
        finally:
            writer.close()

    def drop_connections(self) -> None:
        for writer in self._writers:
            writer.close()
        self._writers.clear()


@asynccontextmanager
async def serving() -> AsyncIterator[tuple[FakeModbusServer, ModbusTcpTransport]]:
    fake = FakeModbusServer()
    server = await asyncio.start_server(fake.handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    transport = ModbusTcpTransport(
        "127.0.0.1",
        unit_id=7,
        timeout=0.5,
        ports={Port.CHARGER: port, Port.POWER_MANAGEMENT: port},
    )
    try:
        yield fake, transport
    finally:
        await transport.close()
        fake.drop_connections()
        server.close()
        await server.wait_closed()


async def test_reads_registers_and_keeps_the_connection_open() -> None:
    async with serving() as (server, transport):
        first = await transport.read_input_registers(Port.CHARGER, 990, 3)
        second = await transport.read_input_registers(Port.CHARGER, 0, 2)

    assert first == [990, 991, 992]
    assert second == [0, 1]
    assert server.connections == 1
    assert server.requests == [(7, 990, 3), (7, 0, 2)]


async def test_each_port_gets_its_own_connection() -> None:
    async with serving() as (server, transport):
        await transport.read_input_registers(Port.CHARGER, 0, 1)
        await transport.read_input_registers(Port.POWER_MANAGEMENT, 2000, 1)

    assert server.connections == 2


async def test_exception_answer_raises_exception_response() -> None:
    async with serving() as (server, transport):
        server.responder = lambda tid, unit, _a, _c: frame(tid, unit, bytes([0x84, 0x02]))

        with pytest.raises(EtrelExceptionResponse) as caught:
            await transport.read_input_registers(Port.CHARGER, 60, 10)

    assert caught.value.is_illegal_address


async def test_wrong_register_count_is_a_protocol_error() -> None:
    async with serving() as (server, transport):
        server.responder = lambda tid, unit, a, _c: frame(tid, unit, registers_answer([a]))

        with pytest.raises(EtrelProtocolError, match="expected 2 registers"):
            await transport.read_input_registers(Port.CHARGER, 0, 2)


async def test_wrong_function_code_is_a_protocol_error() -> None:
    async with serving() as (server, transport):
        server.responder = lambda tid, unit, _a, _c: frame(tid, unit, bytes([0x03, 0x00]))

        with pytest.raises(EtrelProtocolError, match="unexpected answer"):
            await transport.read_input_registers(Port.CHARGER, 0, 1)


async def test_mismatched_transaction_id_is_a_protocol_error() -> None:
    async with serving() as (server, transport):
        server.responder = lambda tid, unit, a, c: well_behaved(tid + 1, unit, a, c)

        with pytest.raises(EtrelProtocolError, match="transaction"):
            await transport.read_input_registers(Port.CHARGER, 0, 1)


async def test_invalid_header_is_a_protocol_error() -> None:
    async with serving() as (server, transport):
        server.responder = lambda tid, unit, _a, _c: HEADER.pack(tid, 1, 3, unit) + b"\x04\x00"

        with pytest.raises(EtrelProtocolError, match="header"):
            await transport.read_input_registers(Port.CHARGER, 0, 1)


async def test_silent_charger_times_out() -> None:
    async with serving() as (server, transport):
        server.responder = lambda _t, _u, _a, _c: None

        with pytest.raises(EtrelConnectionError, match="no answer"):
            await transport.read_input_registers(Port.CHARGER, 0, 1)


async def test_reconnects_once_when_the_kept_connection_died() -> None:
    async with serving() as (server, transport):
        server.drop_after_answer = True
        await transport.read_input_registers(Port.CHARGER, 0, 1)
        server.drop_after_answer = False
        await asyncio.sleep(0.05)

        values = await transport.read_input_registers(Port.CHARGER, 5, 1)

    assert values == [5]
    assert server.connections == 2


async def test_refused_connection_is_a_connection_error() -> None:
    server = await asyncio.start_server(lambda _r, _w: None, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    server.close()
    await server.wait_closed()
    transport = ModbusTcpTransport("127.0.0.1", ports={Port.CHARGER: port}, timeout=0.5)

    with pytest.raises(EtrelConnectionError, match="failed"):
        await transport.read_input_registers(Port.CHARGER, 0, 1)
    await transport.close()


@pytest.mark.parametrize(("address", "count"), [(0, 0), (0, 126), (65535, 2), (-1, 1)])
async def test_invalid_requests_are_rejected_before_sending(address: int, count: int) -> None:
    transport = ModbusTcpTransport("127.0.0.1")

    with pytest.raises(ValueError, match=r"out of range|count must be"):
        await transport.read_input_registers(Port.CHARGER, address, count)


def test_host_property() -> None:
    assert ModbusTcpTransport("192.0.2.1").host == "192.0.2.1"


async def test_write_sends_function_16_and_checks_the_echo() -> None:
    async with serving() as (server, transport):
        await transport.write_registers(Port.CHARGER, 8, [0x4120, 0x0000])

    assert server.writes == [(8, [0x4120, 0x0000])]


async def test_write_exception_is_raised() -> None:
    async with serving() as (server, transport):
        server.write_responder = lambda tid, unit, _a, _c: frame(tid, unit, bytes([0x90, 12]))

        with pytest.raises(EtrelExceptionResponse) as caught:
            await transport.write_registers(Port.CHARGER, 8, [0x4200, 0])

    assert caught.value.is_setpoint_too_high


async def test_wrong_write_echo_is_a_protocol_error() -> None:
    async with serving() as (server, transport):
        server.write_responder = lambda tid, unit, a, c: write_echo(tid, unit, a + 1, c)

        with pytest.raises(EtrelProtocolError, match="write"):
            await transport.write_registers(Port.CHARGER, 8, [1, 2])


@pytest.mark.parametrize(
    ("address", "values"), [(0, []), (0, [0] * 124), (65535, [1, 2]), (0, [70000])]
)
async def test_invalid_writes_are_rejected_before_sending(address: int, values: list[int]) -> None:
    transport = ModbusTcpTransport("127.0.0.1")

    with pytest.raises(ValueError, match=r"out of range|count must be|values must be"):
        await transport.write_registers(Port.CHARGER, address, values)
