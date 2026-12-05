import pytest

from custom_components.etrel.etrel_modbus.codec import RegisterCodec, RegisterWindow
from custom_components.etrel.etrel_modbus.errors import EtrelProtocolError
from custom_components.etrel.etrel_modbus.registers import Port, RegisterBlock


def test_float32_decodes_big_endian() -> None:
    # 20.0 A, as the charger sends its custom maximum current.
    assert RegisterCodec.float32([0x41A0, 0x0000]) == 20.0


def test_float32_round_trip() -> None:
    assert RegisterCodec.float32(RegisterCodec.encode_float32(6.5)) == 6.5


def test_int64_decodes_lifetime_meter() -> None:
    # Recorded from a real charger: 8199.137342 kWh in milliwatt-hours.
    assert RegisterCodec.int64([0, 1, 59572, 59454]) == 8_199_137_342


def test_int64_round_trip_negative() -> None:
    assert RegisterCodec.int64(RegisterCodec.encode_int64(-5)) == -5


def test_int16_is_signed_and_uint16_is_not() -> None:
    assert RegisterCodec.int16([0xFFFF]) == -1
    assert RegisterCodec.uint16([0xFFFF]) == 65535


def test_string_drops_padding_and_spaces() -> None:
    raw = [0x472D, 0x5043, 0x3156, 0x3542, 0x5934, 0x3020, 0x2020, 0, 0, 0]
    assert RegisterCodec.string(raw) == "G-PC1V5BY40"


def test_out_of_range_register_is_a_protocol_error() -> None:
    with pytest.raises(EtrelProtocolError):
        RegisterCodec.uint16([70000])


BLOCK = RegisterBlock(Port.CHARGER, 100, 4)


def test_window_reads_by_absolute_address() -> None:
    window = RegisterWindow(BLOCK, (1, 0x41A0, 0x0000, 7))

    assert window.uint16(100) == 1
    assert window.float32(101) == 20.0
    assert window.uint16(103) == 7


def test_window_rejects_addresses_outside_the_block() -> None:
    window = RegisterWindow(BLOCK, (0, 0, 0, 0))

    assert not window.contains(103, 2)
    with pytest.raises(IndexError):
        window.float32(103)
    with pytest.raises(IndexError):
        window.uint16(99)


def test_window_rejects_wrong_length() -> None:
    with pytest.raises(EtrelProtocolError):
        RegisterWindow(BLOCK, (0, 0))
