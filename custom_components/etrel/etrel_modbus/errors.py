"""Exceptions raised by the Etrel client library.

All of them derive from ``EtrelError``, so a caller can catch one base class, the way a
Java caller would catch a checked base exception.
"""


class EtrelError(Exception):
    """Base class for every error raised by this library."""


class EtrelConnectionError(EtrelError):
    """The charger could not be reached, or the connection broke or timed out."""


class EtrelProtocolError(EtrelError):
    """The charger answered, but the answer was not what Modbus allows."""


class EtrelExceptionResponse(EtrelProtocolError):
    """The charger answered with a Modbus exception code."""

    ILLEGAL_FUNCTION = 1
    ILLEGAL_DATA_ADDRESS = 2
    ILLEGAL_DATA_VALUE = 3
    SERVER_DEVICE_FAILURE = 4
    SETPOINT_TOO_HIGH = 12
    """Etrel's own code: the current setpoint is above what the charger allows."""

    def __init__(self, code: int) -> None:
        """Store the Modbus exception code."""
        super().__init__(f"charger answered with Modbus exception code {code}")
        self.code = code

    @property
    def is_illegal_address(self) -> bool:
        """Return whether the charger does not know the requested registers."""
        return self.code == self.ILLEGAL_DATA_ADDRESS

    @property
    def is_setpoint_too_high(self) -> bool:
        """Return whether the charger rejected a current setpoint as too high."""
        return self.code == self.SETPOINT_TOO_HIGH
