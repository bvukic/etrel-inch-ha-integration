"""The user's choices for one charger, read from the config entry options.

``ChargerSettings`` turns the loosely typed options dictionary into one typed, immutable
object, the way a Java application would bind a properties file to a configuration class.
Everything else in the integration reads settings only through this class.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from typing import Any, Self

from .const import (
    CONF_ALLOW_CONTROL,
    CONF_BUILDING_METER,
    CONF_CLUSTER_LIMIT_MAX,
    CONF_PHASE_NAMES,
    CONF_PHASE_TARGETS,
    CONF_SCAN_INTERVAL,
    CONF_VARIANT,
    DEFAULT_CLUSTER_LIMIT_MAX,
    DEFAULT_PHASE_NAMES,
    DEFAULT_SCAN_INTERVAL,
    LEGACY_HOUSEHOLD_LIMIT_MAX,
)
from .etrel_modbus import ChargerIdentity, ChargerVariant, Phase, PhaseMapping

IDENTITY_MAPPING = PhaseMapping.identity()


class VariantChoice(StrEnum):
    """The charger model: detected automatically, or chosen by the user."""

    AUTO = "auto"
    INCH = "inch"
    INCH_DUO = "inch_duo"


class MeterChoice(StrEnum):
    """Whether to read the building meter on port 503."""

    AUTO = "auto"
    """Read it when the charger says a meter is installed."""
    ON = "on"
    """Always read it."""
    OFF = "off"
    """Never read it."""


@dataclass(frozen=True, slots=True)
class ChargerSettings:
    """Typed view of a charger's options."""

    variant: VariantChoice = VariantChoice.AUTO
    building_meter: MeterChoice = MeterChoice.AUTO
    scan_interval: timedelta = DEFAULT_SCAN_INTERVAL
    phase_mapping: PhaseMapping = IDENTITY_MAPPING
    phase_names: tuple[str, str, str] = DEFAULT_PHASE_NAMES
    allow_control: bool = False
    """Whether Home Assistant may send commands to the charger. Off by default."""
    cluster_limit_max: float = DEFAULT_CLUSTER_LIMIT_MAX
    """The highest cluster current limit Home Assistant may set, per phase, in A."""

    @classmethod
    def from_options(cls, options: Mapping[str, Any]) -> Self:
        """Read settings from config entry options, using defaults for missing keys."""
        default = cls()
        targets = [
            Phase(int(options.get(key, phase)))
            for key, phase in zip(CONF_PHASE_TARGETS, Phase, strict=True)
        ]
        names = [
            str(options.get(key, name)).strip() or name
            for key, name in zip(CONF_PHASE_NAMES, DEFAULT_PHASE_NAMES, strict=True)
        ]
        return cls(
            variant=VariantChoice(options.get(CONF_VARIANT, default.variant)),
            building_meter=MeterChoice(options.get(CONF_BUILDING_METER, default.building_meter)),
            scan_interval=timedelta(
                seconds=float(
                    options.get(CONF_SCAN_INTERVAL, default.scan_interval.total_seconds())
                )
            ),
            phase_mapping=PhaseMapping(*targets),
            phase_names=(names[0], names[1], names[2]),
            allow_control=bool(options.get(CONF_ALLOW_CONTROL, default.allow_control)),
            cluster_limit_max=float(
                options.get(
                    CONF_CLUSTER_LIMIT_MAX,
                    options.get(LEGACY_HOUSEHOLD_LIMIT_MAX, default.cluster_limit_max),
                )
            ),
        )

    def to_options(self) -> dict[str, Any]:
        """Return the settings as config entry options."""
        options: dict[str, Any] = {
            CONF_VARIANT: self.variant.value,
            CONF_BUILDING_METER: self.building_meter.value,
            CONF_SCAN_INTERVAL: int(self.scan_interval.total_seconds()),
            CONF_ALLOW_CONTROL: self.allow_control,
            CONF_CLUSTER_LIMIT_MAX: self.cluster_limit_max,
        }
        for key, source in zip(CONF_PHASE_TARGETS, Phase, strict=True):
            options[key] = str(int(self.phase_mapping.target(source)))
        options.update(zip(CONF_PHASE_NAMES, self.phase_names, strict=True))
        return options

    def effective_variant(self, identity: ChargerIdentity) -> ChargerVariant:
        """Return the user's model choice, or the detected one."""
        if self.variant is VariantChoice.AUTO:
            return identity.variant
        return ChargerVariant(self.variant.value)

    def connectors(self, identity: ChargerIdentity) -> tuple[int, ...]:
        """Return the connector numbers to read."""
        return tuple(range(1, self.effective_variant(identity).connector_count + 1))

    @property
    def load_guard(self) -> bool | None:
        """Return the building meter choice in the form the client library expects."""
        return {MeterChoice.AUTO: None, MeterChoice.ON: True, MeterChoice.OFF: False}[
            self.building_meter
        ]

    def phase_name(self, phase: Phase) -> str:
        """Return the display name of an installation phase."""
        return self.phase_names[phase - 1]
