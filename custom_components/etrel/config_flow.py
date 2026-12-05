"""Setting up a charger, changing its address, and its options.

Adding a charger takes two steps:

1. ``user``: the user enters the charger's address. The flow reads the charger, read-only,
   and uses its serial number as the unique ID, so the same charger cannot be added twice.
2. ``settings``: the flow shows what it found. The user can override the model and choose
   whether to read the building meter.

Each charger is added on its own. Adding the cluster master never adds other chargers.
"""

from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .const import (
    CONF_ALLOW_CONTROL,
    CONF_BUILDING_METER,
    CONF_HOUSEHOLD_LIMIT_MAX,
    CONF_PHASE_NAMES,
    CONF_PHASE_TARGETS,
    CONF_SCAN_INTERVAL,
    CONF_VARIANT,
    DEFAULT_HOUSEHOLD_LIMIT_MAX,
    DOMAIN,
    LOGGER,
    MAX_HOUSEHOLD_LIMIT_MAX,
    MAX_SCAN_INTERVAL_SECONDS,
    MIN_SCAN_INTERVAL_SECONDS,
)
from .coordinator import EtrelConfigEntry
from .entity import VARIANT_NAMES
from .etrel_modbus import (
    ChargerDescription,
    EtrelClient,
    EtrelConnectionError,
    EtrelError,
    Phase,
)
from .settings import ChargerSettings, MeterChoice, VariantChoice


def _select(options: list[str], translation_key: str) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=options,
            translation_key=translation_key,
            mode=SelectSelectorMode.DROPDOWN,
        )
    )


VARIANT_SELECTOR = _select([choice.value for choice in VariantChoice], "variant")
METER_SELECTOR = _select([choice.value for choice in MeterChoice], "building_meter")
PHASE_SELECTOR = _select([str(int(phase)) for phase in Phase], "installation_phase")

HOST_SCHEMA = probatio.Schema({probatio.Required(CONF_HOST): TextSelector()})

SETTINGS_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_NAME): TextSelector(),
        probatio.Required(CONF_VARIANT, default=VariantChoice.AUTO.value): VARIANT_SELECTOR,
        probatio.Required(CONF_BUILDING_METER, default=MeterChoice.AUTO.value): METER_SELECTOR,
    }
)

OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_SCAN_INTERVAL): NumberSelector(
            NumberSelectorConfig(
                min=MIN_SCAN_INTERVAL_SECONDS,
                max=MAX_SCAN_INTERVAL_SECONDS,
                step=1,
                unit_of_measurement="s",
                mode=NumberSelectorMode.BOX,
            )
        ),
        probatio.Required(CONF_VARIANT): VARIANT_SELECTOR,
        probatio.Required(CONF_BUILDING_METER): METER_SELECTOR,
        **{probatio.Required(key): PHASE_SELECTOR for key in CONF_PHASE_TARGETS},
        **{probatio.Required(key): TextSelector() for key in CONF_PHASE_NAMES},
        probatio.Optional(CONF_ALLOW_CONTROL, default=False): BooleanSelector(),
        probatio.Optional(
            CONF_HOUSEHOLD_LIMIT_MAX, default=DEFAULT_HOUSEHOLD_LIMIT_MAX
        ): NumberSelector(
            NumberSelectorConfig(
                min=6,
                max=MAX_HOUSEHOLD_LIMIT_MAX,
                step=1,
                unit_of_measurement="A",
                mode=NumberSelectorMode.BOX,
            )
        ),
    }
)


async def describe_charger(host: str) -> ChargerDescription:
    """Read a charger once, read-only, and close the connection again."""
    async with EtrelClient.tcp(host) as client:
        return await client.describe()


async def _try_describe(host: str, errors: dict[str, str]) -> ChargerDescription | None:
    """Describe the charger, or fill ``errors`` for the form and return None."""
    try:
        return await describe_charger(host)
    except EtrelConnectionError:
        errors["base"] = "cannot_connect"
    except EtrelError:
        errors["base"] = "invalid_response"
    except Exception:
        LOGGER.exception("Unexpected error while reading the charger at %s", host)
        errors["base"] = "unknown"
    return None


class EtrelConfigFlow(ConfigFlow, domain=DOMAIN):
    """Adds one charger."""

    VERSION = 1
    MINOR_VERSION = 1

    def __init__(self) -> None:
        """Start with nothing found yet."""
        self._host = ""
        self._description: ChargerDescription | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: EtrelConfigEntry) -> EtrelOptionsFlow:
        """Return the options flow."""
        return EtrelOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the charger's address and read the charger."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            description = await _try_describe(host, errors)
            if description is not None:
                await self.async_set_unique_id(description.identity.serial_number)
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})
                self._host = host
                self._description = description
                return await self.async_step_settings()
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(HOST_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show what was found and let the user override the model and the meter."""
        description = self._description
        if description is None:
            return self.async_abort(reason="unknown")
        identity = description.identity
        default_name = f"Etrel {identity.serial_number}"
        if user_input is not None:
            settings = ChargerSettings(
                variant=VariantChoice(user_input[CONF_VARIANT]),
                building_meter=MeterChoice(user_input[CONF_BUILDING_METER]),
            )
            return self.async_create_entry(
                title=str(user_input[CONF_NAME]).strip() or default_name,
                data={CONF_HOST: self._host},
                options=settings.to_options(),
            )
        return self.async_show_form(
            step_id="settings",
            data_schema=self.add_suggested_values_to_schema(
                SETTINGS_SCHEMA, {CONF_NAME: default_name}
            ),
            description_placeholders={
                "model": VARIANT_NAMES[identity.variant],
                "model_id": identity.model,
                "serial_number": identity.serial_number,
                "software_version": identity.software_version,
                "connectors": str(identity.connector_count),
                "meters": str(int(description.load_guard_installed)),
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address of a charger that was already added."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            description = await _try_describe(host, errors)
            if description is not None:
                await self.async_set_unique_id(description.identity.serial_number)
                self._abort_if_unique_id_mismatch(reason="wrong_charger")
                return self.async_update_reload_and_abort(entry, data_updates={CONF_HOST: host})
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                HOST_SCHEMA, user_input or {CONF_HOST: entry.data[CONF_HOST]}
            ),
            errors=errors,
        )


class EtrelOptionsFlow(OptionsFlowWithReload):
    """Changes a charger's options. The charger is reloaded afterwards."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show and check the options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            targets = [user_input[key] for key in CONF_PHASE_TARGETS]
            names = [str(user_input[key]).strip() for key in CONF_PHASE_NAMES]
            if len(set(targets)) != len(targets):
                errors["base"] = "phase_used_twice"
            elif not all(names) or len(set(names)) != len(names):
                errors["base"] = "phase_names_invalid"
            else:
                settings = ChargerSettings.from_options(
                    {**user_input, **dict(zip(CONF_PHASE_NAMES, names, strict=True))}
                )
                return self.async_create_entry(data=settings.to_options())
        current = user_input or ChargerSettings.from_options(self.config_entry.options).to_options()
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(OPTIONS_SCHEMA, current),
            errors=errors,
        )
