"""Conversion between raw 16-bit Modbus registers and Python values.

``RegisterCodec`` holds the static conversion functions, like a Java utility class.
``RegisterWindow`` wraps the answer to one block read and decodes values by their
absolute register address, so the decoder can say ``window.float32(2022)`` instead of
counting offsets by hand.
"""

import struct
from collections.abc import Sequence
from dataclasses import dataclass

from .errors import EtrelProtocolError
from .registers import RegisterBlock


class RegisterCodec:
    """Static big-endian conversions. Every register holds 16 bits."""

    @staticmethod
    def to_bytes(registers: Sequence[int]) -> bytes:
        """Join registers into bytes, most significant byte and register first."""
        if any(not 0 <= value <= 0xFFFF for value in registers):
            raise EtrelProtocolError(f"register value out of range in {list(registers)}")
        return struct.pack(f">{len(registers)}H", *registers)

    @classmethod
    def uint16(cls, registers: Sequence[int]) -> int:
        """Decode one unsigned 16-bit register."""
        return int(struct.unpack(">H", cls.to_bytes(registers[:1]))[0])

    @classmethod
    def int16(cls, registers: Sequence[int]) -> int:
        """Decode one signed 16-bit register."""
        return int(struct.unpack(">h", cls.to_bytes(registers[:1]))[0])

    @classmethod
    def int64(cls, registers: Sequence[int]) -> int:
        """Decode four registers as a signed 64-bit integer."""
        return int(struct.unpack(">q", cls.to_bytes(registers[:4]))[0])

    @classmethod
    def float32(cls, registers: Sequence[int]) -> float:
        """Decode two registers as an IEEE 754 single-precision float."""
        return float(struct.unpack(">f", cls.to_bytes(registers[:2]))[0])

    @classmethod
    def string(cls, registers: Sequence[int]) -> str:
        """Decode ASCII text, dropping zero padding and surrounding spaces."""
        raw = cls.to_bytes(registers).split(b"\0", 1)[0]
        return raw.decode("ascii", errors="replace").strip()

    @staticmethod
    def encode_float32(value: float) -> list[int]:
        """Encode a float as two registers, for writing commands."""
        return list(struct.unpack(">2H", struct.pack(">f", value)))

    @staticmethod
    def encode_int64(value: int) -> list[int]:
        """Encode a signed 64-bit integer as four registers, for writing commands."""
        return list(struct.unpack(">4H", struct.pack(">q", value)))


@dataclass(frozen=True, slots=True)
class RegisterWindow:
    """The registers returned for one block, addressed by absolute register address."""

    block: RegisterBlock
    registers: tuple[int, ...]

    def __post_init__(self) -> None:
        """Reject an answer whose length does not match the block."""
        if len(self.registers) != self.block.count:
            raise EtrelProtocolError(
                f"expected {self.block.count} registers from address {self.block.start}, "
                f"got {len(self.registers)}"
            )

    def contains(self, address: int, words: int = 1) -> bool:
        """Return whether the window holds ``words`` registers from ``address``."""
        return self.block.contains(address, words)

    def slice(self, address: int, words: int) -> tuple[int, ...]:
        """Return ``words`` raw registers starting at an absolute address."""
        if not self.block.contains(address, words):
            raise IndexError(
                f"addresses {address} to {address + words - 1} are outside the block "
                f"{self.block.start} to {self.block.end - 1}"
            )
        offset = address - self.block.start
        return self.registers[offset : offset + words]

    def uint16(self, address: int) -> int:
        """Decode an unsigned 16-bit value."""
        return RegisterCodec.uint16(self.slice(address, 1))

    def int16(self, address: int) -> int:
        """Decode a signed 16-bit value."""
        return RegisterCodec.int16(self.slice(address, 1))

    def int64(self, address: int) -> int:
        """Decode a signed 64-bit value."""
        return RegisterCodec.int64(self.slice(address, 4))

    def float32(self, address: int) -> float:
        """Decode a 32-bit float."""
        return RegisterCodec.float32(self.slice(address, 2))

    def string(self, address: int, words: int) -> str:
        """Decode ASCII text of ``words`` registers."""
        return RegisterCodec.string(self.slice(address, words))
