"""Read-only register dump for Etrel INCH chargers.

This tool reads every documented input register block from a charger and saves the raw
16-bit values as JSON. The JSON files become test fixtures, so the client library can be
tested against real charger data without a network.

It only ever sends Modbus function code 4, "read input registers". It never writes.

Usage:
    python -m tools.dump_registers 192.0.2.10 --note "INCH Pro, cluster master" \
        --output tests/fixtures/registers/inch_pro_master.json

In Java terms: ``RegisterReader`` is an interface, ``ModbusTcpReader`` is its
implementation, ``RegisterBlock`` and ``RegisterDump`` are immutable value objects, and
``RegisterDumper`` is the service class that ties them together.
"""

import argparse
import json
import socket
import struct
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, Self

CHARGER_PORT = 502
POWER_MANAGEMENT_PORT = 503
DEFAULT_UNIT_ID = 1
READ_INPUT_REGISTERS = 0x04
SERIAL_NUMBER_ADDRESS = 990
SERIAL_NUMBER_WORDS = 10
ANONYMOUS_SERIAL = "00000000"


class ModbusError(Exception):
    """A Modbus request failed."""


class ModbusExceptionResponse(ModbusError):
    """The charger answered with a Modbus exception code."""

    def __init__(self, code: int) -> None:
        """Store the exception code, for example 2 for an illegal data address."""
        super().__init__(f"Modbus exception code {code}")
        self.code = code


@dataclass(frozen=True, slots=True)
class RegisterBlock:
    """A contiguous range of input registers on one TCP port."""

    name: str
    port: int
    address: int
    count: int

    def contains(self, address: int) -> bool:
        """Return whether the register address lies inside this block."""
        return self.address <= address < self.address + self.count


DEFAULT_BLOCKS: tuple[RegisterBlock, ...] = (
    RegisterBlock("connector_1_realtime", CHARGER_PORT, 0, 54),
    RegisterBlock("connector_2_realtime", CHARGER_PORT, 100, 54),
    RegisterBlock("charger_settings", CHARGER_PORT, 990, 40),
    RegisterBlock("connector_2_settings", CHARGER_PORT, 1122, 8),
    RegisterBlock("load_guard", POWER_MANAGEMENT_PORT, 2000, 26),
    RegisterBlock("power_cluster", POWER_MANAGEMENT_PORT, 2100, 14),
    RegisterBlock("cluster_settings", POWER_MANAGEMENT_PORT, 3000, 1),
)


class RegisterReader(Protocol):
    """Anything that can read input registers, like a Java interface."""

    def read_input_registers(self, port: int, address: int, count: int) -> list[int]:
        """Return ``count`` 16-bit register values starting at ``address``."""
        ...


class ModbusTcpReader:
    """Minimal Modbus TCP client using only the standard library, read-only by design."""

    def __init__(self, host: str, unit_id: int = DEFAULT_UNIT_ID, timeout: float = 4.0) -> None:
        """Remember where to connect. A new connection is opened for every request."""
        self._host = host
        self._unit_id = unit_id
        self._timeout = timeout
        self._transaction_id = 0

    def read_input_registers(self, port: int, address: int, count: int) -> list[int]:
        """Send one function code 4 request and decode the answer."""
        self._transaction_id = (self._transaction_id + 1) % 0x10000
        pdu = struct.pack(">BHH", READ_INPUT_REGISTERS, address, count)
        header = struct.pack(">HHHB", self._transaction_id, 0, len(pdu) + 1, self._unit_id)
        with socket.create_connection((self._host, port), timeout=self._timeout) as sock:
            sock.sendall(header + pdu)
            response_header = self._receive_exactly(sock, 7)
            length = struct.unpack(">HHHB", response_header)[2]
            body = self._receive_exactly(sock, length - 1)
        function_code = body[0]
        if function_code & 0x80:
            raise ModbusExceptionResponse(body[1])
        byte_count = body[1]
        return list(struct.unpack(f">{byte_count // 2}H", body[2 : 2 + byte_count]))

    @staticmethod
    def _receive_exactly(sock: socket.socket, size: int) -> bytes:
        data = b""
        while len(data) < size:
            chunk = sock.recv(size - len(data))
            if not chunk:
                raise ModbusError("connection closed before the answer was complete")
            data += chunk
        return data


@dataclass(frozen=True, slots=True)
class BlockResult:
    """The outcome of reading one block: either registers or an error message."""

    block: RegisterBlock
    registers: tuple[int, ...] | None = None
    error: str | None = None

    def to_json(self) -> dict[str, Any]:
        """Return a JSON-friendly dictionary."""
        return {
            "name": self.block.name,
            "port": self.block.port,
            "function_code": READ_INPUT_REGISTERS,
            "address": self.block.address,
            "count": self.block.count,
            "registers": list(self.registers) if self.registers is not None else None,
            "error": self.error,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Self:
        """Rebuild a result from its JSON form."""
        block = RegisterBlock(data["name"], data["port"], data["address"], data["count"])
        registers = tuple(data["registers"]) if data["registers"] is not None else None
        return cls(block, registers, data["error"])


@dataclass(frozen=True, slots=True)
class RegisterDump:
    """All block results from one charger, plus a description of where they came from."""

    unit_id: int
    recorded_at: str
    note: str
    results: tuple[BlockResult, ...]
    anonymized: bool = False
    format_version: int = field(default=1)

    def to_json(self) -> dict[str, Any]:
        """Return a JSON-friendly dictionary. The host address is deliberately left out."""
        return {
            "format_version": self.format_version,
            "unit_id": self.unit_id,
            "recorded_at": self.recorded_at,
            "note": self.note,
            "anonymized": self.anonymized,
            "blocks": [result.to_json() for result in self.results],
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> Self:
        """Rebuild a dump from its JSON form."""
        return cls(
            unit_id=data["unit_id"],
            recorded_at=data["recorded_at"],
            note=data["note"],
            results=tuple(BlockResult.from_json(block) for block in data["blocks"]),
            anonymized=data["anonymized"],
            format_version=data["format_version"],
        )


class SerialAnonymizer:
    """Replaces the charger serial number in a dump with a neutral placeholder."""

    def __init__(self, placeholder: str = ANONYMOUS_SERIAL) -> None:
        """Encode the placeholder once, as the registers the charger would send."""
        raw = placeholder.encode("ascii").ljust(SERIAL_NUMBER_WORDS * 2, b"\0")
        self._serial_words = struct.unpack(f">{SERIAL_NUMBER_WORDS}H", raw)

    def anonymize(self, dump: RegisterDump) -> RegisterDump:
        """Return a copy of the dump with the serial number registers replaced."""
        results = tuple(self._anonymize_block(result) for result in dump.results)
        return RegisterDump(
            unit_id=dump.unit_id,
            recorded_at=dump.recorded_at,
            note=dump.note,
            results=results,
            anonymized=True,
            format_version=dump.format_version,
        )

    def _anonymize_block(self, result: BlockResult) -> BlockResult:
        if result.registers is None or not result.block.contains(SERIAL_NUMBER_ADDRESS):
            return result
        registers = list(result.registers)
        start = SERIAL_NUMBER_ADDRESS - result.block.address
        for offset, word in enumerate(self._serial_words):
            if start + offset < len(registers):
                registers[start + offset] = word
        return BlockResult(result.block, tuple(registers), result.error)


class RegisterDumper:
    """Reads a list of register blocks through a reader and collects the results."""

    def __init__(
        self, reader: RegisterReader, blocks: Sequence[RegisterBlock] = DEFAULT_BLOCKS
    ) -> None:
        """Use the given reader, real or fake, for every block."""
        self._reader = reader
        self._blocks = tuple(blocks)

    def dump(self, unit_id: int, note: str, now: datetime | None = None) -> RegisterDump:
        """Read every block. A failing block is recorded as an error, not raised."""
        results = tuple(self._read_block(block) for block in self._blocks)
        recorded_at = (now or datetime.now(UTC)).isoformat(timespec="seconds")
        return RegisterDump(unit_id=unit_id, recorded_at=recorded_at, note=note, results=results)

    def _read_block(self, block: RegisterBlock) -> BlockResult:
        try:
            registers = self._reader.read_input_registers(block.port, block.address, block.count)
        except (OSError, ModbusError) as err:
            return BlockResult(block, error=str(err) or type(err).__name__)
        if len(registers) != block.count:
            return BlockResult(
                block, error=f"expected {block.count} registers, got {len(registers)}"
            )
        return BlockResult(block, registers=tuple(registers))


def build_argument_parser() -> argparse.ArgumentParser:
    """Describe the command-line options."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("host", help="charger IP address or host name")
    parser.add_argument("--unit", type=int, default=DEFAULT_UNIT_ID, help="Modbus unit ID")
    parser.add_argument("--note", default="", help="free text describing the charger")
    parser.add_argument("--output", type=Path, help="JSON file to write; prints if omitted")
    parser.add_argument(
        "--keep-serial",
        action="store_true",
        help="keep the real serial number (by default it is replaced with zeros)",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the dump from the command line and return the process exit code."""
    args = build_argument_parser().parse_args(argv)
    dumper = RegisterDumper(ModbusTcpReader(args.host, args.unit))
    dump = dumper.dump(args.unit, args.note)
    if not args.keep_serial:
        dump = SerialAnonymizer().anonymize(dump)
    text = json.dumps(dump.to_json(), indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    failed = [result.block.name for result in dump.results if result.error]
    if failed:
        sys.stderr.write(f"blocks that failed: {', '.join(failed)}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
