"""Checks that the recorded register fixtures are complete and safe to publish."""

import json
from pathlib import Path

import pytest

from tools.dump_registers import DEFAULT_BLOCKS, RegisterDump, SerialAnonymizer

FIXTURE_DIR = Path(__file__).parent / "fixtures" / "registers"
FIXTURES = sorted(FIXTURE_DIR.glob("*.json"))


def load(path: Path) -> RegisterDump:
    return RegisterDump.from_json(json.loads(path.read_text(encoding="utf-8")))


def test_fixtures_exist() -> None:
    assert FIXTURES, f"no fixtures in {FIXTURE_DIR}"


@pytest.mark.parametrize("path", FIXTURES, ids=lambda path: path.stem)
def test_fixture_has_every_default_block_without_errors(path: Path) -> None:
    dump = load(path)

    assert [result.block for result in dump.results] == list(DEFAULT_BLOCKS)
    assert all(result.error is None for result in dump.results)
    assert all(
        result.registers is not None and len(result.registers) == result.block.count
        for result in dump.results
    )


@pytest.mark.parametrize("path", FIXTURES, ids=lambda path: path.stem)
def test_fixture_serial_number_is_anonymized(path: Path) -> None:
    dump = load(path)

    assert dump.anonymized
    assert SerialAnonymizer().anonymize(dump) == dump
