"""Tests for the read-only register dump tool, using a fake reader instead of a charger."""

import struct
from datetime import UTC, datetime

import pytest

from tools.dump_registers import (
    DEFAULT_BLOCKS,
    ModbusExceptionResponse,
    RegisterBlock,
    RegisterDump,
    RegisterDumper,
    SerialAnonymizer,
)

SETTINGS_BLOCK = RegisterBlock("charger_settings", 502, 990, 40)
REALTIME_BLOCK = RegisterBlock("connector_1_realtime", 502, 0, 54)
FIXED_TIME = datetime(2026, 12, 5, 14, 0, tzinfo=UTC)


def ascii_words(text: str, words: int) -> list[int]:
    raw = text.encode("ascii").ljust(words * 2, b"\0")
    return list(struct.unpack(f">{words}H", raw))


class FakeReader:
    """Answers from a dictionary keyed by (port, address); records every request."""

    def __init__(self, answers: dict[tuple[int, int], list[int] | Exception]) -> None:
        self.answers = answers
        self.requests: list[tuple[int, int, int]] = []

    def read_input_registers(self, port: int, address: int, count: int) -> list[int]:
        self.requests.append((port, address, count))
        answer = self.answers[(port, address)]
        if isinstance(answer, Exception):
            raise answer
        return answer


def settings_registers(serial: str) -> list[int]:
    return ascii_words(serial, 10) + ascii_words("G-PC1V5BY40", 10) + [0] * 20


def test_dump_reads_every_block_in_order() -> None:
    reader = FakeReader({(502, 0): [1] * 54, (502, 990): settings_registers("12345678")})
    dumper = RegisterDumper(reader, [REALTIME_BLOCK, SETTINGS_BLOCK])

    dump = dumper.dump(unit_id=1, note="test", now=FIXED_TIME)

    assert reader.requests == [(502, 0, 54), (502, 990, 40)]
    assert [result.error for result in dump.results] == [None, None]
    assert dump.recorded_at == "2026-12-05T14:00:00+00:00"


def test_failing_block_is_recorded_not_raised() -> None:
    reader = FakeReader({(502, 0): ModbusExceptionResponse(2), (502, 990): [0] * 40})
    dumper = RegisterDumper(reader, [REALTIME_BLOCK, SETTINGS_BLOCK])

    dump = dumper.dump(unit_id=1, note="", now=FIXED_TIME)

    assert dump.results[0].registers is None
    assert dump.results[0].error == "Modbus exception code 2"
    assert dump.results[1].registers == tuple([0] * 40)


def test_short_answer_is_an_error() -> None:
    reader = FakeReader({(502, 0): [0] * 10})
    dump = RegisterDumper(reader, [REALTIME_BLOCK]).dump(unit_id=1, note="", now=FIXED_TIME)

    assert dump.results[0].error == "expected 54 registers, got 10"


def test_anonymizer_replaces_only_the_serial_number() -> None:
    reader = FakeReader({(502, 990): settings_registers("12345678")})
    dump = RegisterDumper(reader, [SETTINGS_BLOCK]).dump(unit_id=1, note="", now=FIXED_TIME)

    anonymized = SerialAnonymizer().anonymize(dump)

    registers = anonymized.results[0].registers
    assert registers is not None
    assert registers[:10] == tuple(ascii_words("00000000", 10))
    assert registers[10:20] == tuple(ascii_words("G-PC1V5BY40", 10))
    assert anonymized.anonymized is True
    assert dump.anonymized is False


def test_json_round_trip_keeps_everything() -> None:
    reader = FakeReader({(502, 0): ModbusExceptionResponse(2), (502, 990): [7] * 40})
    dump = RegisterDumper(reader, [REALTIME_BLOCK, SETTINGS_BLOCK]).dump(
        unit_id=1, note="round trip", now=FIXED_TIME
    )

    assert RegisterDump.from_json(dump.to_json()) == dump


def test_json_never_contains_the_host() -> None:
    reader = FakeReader({(502, 0): [0] * 54})
    dump = RegisterDumper(reader, [REALTIME_BLOCK]).dump(unit_id=1, note="", now=FIXED_TIME)

    assert "host" not in dump.to_json()


@pytest.mark.parametrize("block", DEFAULT_BLOCKS, ids=lambda block: block.name)
def test_default_blocks_fit_in_one_modbus_request(block: RegisterBlock) -> None:
    assert 1 <= block.count <= 125
