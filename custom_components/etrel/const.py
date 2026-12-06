"""Constants shared by the Home Assistant part of the integration."""

import logging
from datetime import timedelta
from typing import Final

DOMAIN: Final = "etrel"
LOGGER = logging.getLogger(__package__)
MANUFACTURER: Final = "Etrel"

CONF_VARIANT: Final = "variant"
CONF_BUILDING_METER: Final = "building_meter"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_PHASE_TARGETS: Final = ("phase_l1_to", "phase_l2_to", "phase_l3_to")
"""Option keys: which installation phase each of the charger's meter phases is on."""
CONF_PHASE_NAMES: Final = ("phase_1_name", "phase_2_name", "phase_3_name")
"""Option keys: the display name of installation phases 1, 2 and 3."""

CONF_ALLOW_CONTROL: Final = "allow_control"
CONF_CLUSTER_LIMIT_MAX: Final = "cluster_limit_max"
"""The highest cluster current limit Home Assistant may set, per phase."""
LEGACY_HOUSEHOLD_LIMIT_MAX: Final = "household_limit_max"
"""Version 0.2.0 stored the same option under this key."""

DEFAULT_CLUSTER_LIMIT_MAX: Final = 32
MAX_CLUSTER_LIMIT_MAX: Final = 100
DEFAULT_SCAN_INTERVAL: Final = timedelta(seconds=10)
MIN_SCAN_INTERVAL_SECONDS: Final = 5
MAX_SCAN_INTERVAL_SECONDS: Final = 300
DEFAULT_PHASE_NAMES: Final = ("L1", "L2", "L3")
