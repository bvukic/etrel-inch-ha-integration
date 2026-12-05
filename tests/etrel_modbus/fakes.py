"""Test doubles for the client library: a fake transport fed from recorded registers."""

import json
from collections.abc import Iterable
from pathlib import Path

from custom_components.etrel.etrel_modbus.errors import (
    EtrelConnectionError,
    EtrelExceptionResponse,
)
from custom_components.etrel.etrel_modbus.registers import Port
from tools.dump_registers import RegisterDump

FIXTURE_DIR = Path(__file__).parent.parent / "fixtures" / "registers"
MASTER = "inch_pro_master_load_guard"
MEMBER = "inch_pro_member_phantom_l3"


def load_dump(name: str) -> RegisterDump:
    """Load a recorded register dump by file name, without the .json suffix."""
    path = FIXTURE_DIR / f"{name}.json"
    return RegisterDump.from_json(json.loads(path.read_text(encoding="utf-8")))


class FakeTransport:
    """Answers reads from a register map, like a charger would.

    A read fails with "illegal data address" if any requested address is unknown, which
    is how a real charger answers a request that reaches past its register list.
    """

    def __init__(self, registers: dict[Port, dict[int, int]]) -> None:
        self.registers = registers
        self.unreachable_ports: set[Port] = set()
        self.requests: list[tuple[Port, int, int]] = []
        self.writes: list[tuple[Port, int, list[int]]] = []
        self.write_error: int | None = None
        """When set, every write is answered with this Modbus exception code."""
        self.closed = False

    @classmethod
    def from_dump(cls, dump: RegisterDump) -> FakeTransport:
        registers: dict[Port, dict[int, int]] = {port: {} for port in Port}
        for result in dump.results:
            if result.registers is None:
                continue
            port_map = registers[Port(result.block.port)]
            for offset, value in enumerate(result.registers):
                port_map[result.block.address + offset] = value
        return cls(registers)

    @classmethod
    def recorded(cls, name: str) -> FakeTransport:
        return cls.from_dump(load_dump(name))

    def forget(self, port: Port, addresses: Iterable[int]) -> None:
        """Make addresses unknown, to imitate firmware that lacks them."""
        for address in addresses:
            self.registers[port].pop(address, None)

    def copy_block(self, port: Port, source: int, target: int, count: int) -> None:
        """Copy registers to another address, for example to fake a second connector."""
        for offset in range(count):
            self.registers[port][target + offset] = self.registers[port][source + offset]

    def set(self, port: Port, address: int, *values: int) -> None:
        for offset, value in enumerate(values):
            self.registers[port][address + offset] = value

    async def read_input_registers(self, port: Port, address: int, count: int) -> list[int]:
        self.requests.append((port, address, count))
        if port in self.unreachable_ports:
            raise EtrelConnectionError(f"port {port} unreachable")
        port_map = self.registers[port]
        if any(address + offset not in port_map for offset in range(count)):
            raise EtrelExceptionResponse(EtrelExceptionResponse.ILLEGAL_DATA_ADDRESS)
        return [port_map[address + offset] for offset in range(count)]

    async def write_registers(self, port: Port, address: int, values: list[int]) -> None:
        if port in self.unreachable_ports:
            raise EtrelConnectionError(f"port {port} unreachable")
        if self.write_error is not None:
            raise EtrelExceptionResponse(self.write_error)
        self.writes.append((port, address, list(values)))

    async def close(self) -> None:
        self.closed = True
