"""Number entities: a connector's current limit and the cluster limit per phase.

They exist only when control is switched on. The charger does not report its setpoints
back, so each number shows the last value Home Assistant sent, kept in the coordinator and
restored after a restart. The "Target current" sensor shows what the charger actually uses.
"""

from collections.abc import Callable

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntityDescription,
    NumberMode,
    RestoreNumber,
)
from homeassistant.const import Platform, UnitOfElectricCurrent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .control import remove_control_entities, run_command
from .coordinator import EtrelConfigEntry, EtrelCoordinator
from .entity import (
    DeviceRef,
    EtrelEntity,
    charger_device,
    cluster_of,
    connector_device,
    connector_of,
)
from .etrel_modbus import ChargerSnapshot, ConnectorState, Phase, PowerClusterReading
from .etrel_modbus.registers import MAX_CURRENT, MIN_CURRENT

PARALLEL_UPDATES = 1
"""Send one command at a time."""


class EtrelLimitNumber[SourceT](EtrelEntity[SourceT], RestoreNumber):
    """Base class: a current limit in whole amperes that remembers the last value sent."""

    _attr_device_class = NumberDeviceClass.CURRENT
    _attr_native_unit_of_measurement = UnitOfElectricCurrent.AMPERE
    _attr_native_min_value = MIN_CURRENT
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(
        self,
        coordinator: EtrelCoordinator,
        description: NumberEntityDescription,
        device: DeviceRef,
        source_fn: Callable[[ChargerSnapshot], SourceT | None],
        maximum: float,
        phase: Phase | None = None,
    ) -> None:
        """Set up the limit with its highest allowed value."""
        super().__init__(coordinator, description, device, source_fn, phase)
        self._attr_native_max_value = maximum

    def _remembered(self) -> float | None:
        raise NotImplementedError

    def _remember(self, value: float | None) -> None:
        raise NotImplementedError

    @property
    def native_value(self) -> float | None:
        """Return the last value Home Assistant sent."""
        return self._remembered()

    async def async_added_to_hass(self) -> None:
        """Restore the last value sent before Home Assistant restarted."""
        await super().async_added_to_hass()
        last = await self.async_get_last_number_data()
        if self._remembered() is None and last is not None:
            self._remember(last.native_value)


class CurrentLimitNumber(EtrelLimitNumber[ConnectorState]):
    """The charging current limit of one connector."""

    def __init__(self, coordinator: EtrelCoordinator, connector: int) -> None:
        """Bind the number to a connector, capped at the installer's maximum."""
        settings = coordinator.connector_settings(connector)
        maximum = MAX_CURRENT
        if settings is not None and MIN_CURRENT <= settings.max_current < MAX_CURRENT:
            maximum = settings.max_current
        super().__init__(
            coordinator,
            NumberEntityDescription(key="current_limit", translation_key="current_limit"),
            connector_device(coordinator, connector),
            connector_of(connector),
            maximum,
        )
        self._connector = connector

    def _remembered(self) -> float | None:
        return self.coordinator.current_limits.get(self._connector)

    def _remember(self, value: float | None) -> None:
        self.coordinator.current_limits[self._connector] = value

    async def async_set_native_value(self, value: float) -> None:
        """Send the new current limit to the charger."""
        await run_command(
            self.coordinator,
            self.coordinator.client.set_current_limit(
                self._connector, value, self.native_max_value
            ),
        )
        self._remember(value)
        self.async_write_ha_state()


class ClusterLimitNumber(EtrelLimitNumber[PowerClusterReading]):
    """The cluster current limit of one installation phase, on the cluster master.

    It caps what all chargers in the cluster may draw together on that phase. The
    building limit, set in the charger's web interface, still applies on top.
    """

    def __init__(self, coordinator: EtrelCoordinator, phase: Phase) -> None:
        """Bind the number to an installation phase."""
        super().__init__(
            coordinator,
            NumberEntityDescription(
                key=f"cluster_limit_l{int(phase)}", translation_key="cluster_limit"
            ),
            charger_device(coordinator),
            cluster_of,
            coordinator.settings.cluster_limit_max,
            phase,
        )
        self._phase = phase

    def _remembered(self) -> float | None:
        return self.coordinator.cluster_limits.get(self._phase)

    def _remember(self, value: float | None) -> None:
        self.coordinator.cluster_limits[self._phase] = value

    async def async_set_native_value(self, value: float) -> None:
        """Send the new limit for the meter phase that is this installation phase."""
        meter_phase = self.coordinator.settings.phase_mapping.inverse().target(self._phase)
        await run_command(
            self.coordinator,
            self.coordinator.client.set_cluster_limit(meter_phase, value, self.native_max_value),
        )
        self._remember(value)
        self.async_write_ha_state()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EtrelConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the limits when control is on, or remove them when it is off."""
    coordinator = entry.runtime_data
    if not coordinator.settings.allow_control:
        remove_control_entities(hass, entry, Platform.NUMBER)
        return
    entities: list[EtrelLimitNumber[ConnectorState] | EtrelLimitNumber[PowerClusterReading]] = [
        CurrentLimitNumber(coordinator, number) for number in coordinator.connectors
    ]
    if cluster_of(coordinator.data) is not None:
        entities.extend(ClusterLimitNumber(coordinator, phase) for phase in Phase)
    async_add_entities(entities)
