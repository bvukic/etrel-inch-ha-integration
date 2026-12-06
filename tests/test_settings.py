from datetime import timedelta

from custom_components.etrel.etrel_modbus import (
    ChargerIdentity,
    ChargerVariant,
    Phase,
    PhaseMapping,
)
from custom_components.etrel.settings import ChargerSettings, MeterChoice, VariantChoice

SINGLE = ChargerIdentity("0", "G-PC1V5BY40", "1.4", "7.1.1", 1)


def test_defaults_from_empty_options() -> None:
    settings = ChargerSettings.from_options({})

    assert settings == ChargerSettings()
    assert settings.scan_interval == timedelta(seconds=10)
    assert settings.phase_mapping.is_identity
    assert settings.phase_names == ("L1", "L2", "L3")


def test_options_round_trip() -> None:
    settings = ChargerSettings(
        variant=VariantChoice.INCH_DUO,
        building_meter=MeterChoice.OFF,
        scan_interval=timedelta(seconds=30),
        phase_mapping=PhaseMapping(Phase.L3, Phase.L2, Phase.L1),
        phase_names=("A", "B", "C"),
    )

    assert ChargerSettings.from_options(settings.to_options()) == settings


def test_blank_phase_name_falls_back_to_default() -> None:
    settings = ChargerSettings.from_options({"phase_2_name": "  "})

    assert settings.phase_name(Phase.L2) == "L2"


def test_variant_override() -> None:
    assert ChargerSettings().connectors(SINGLE) == (1,)
    duo = ChargerSettings(variant=VariantChoice.INCH_DUO)
    assert duo.effective_variant(SINGLE) is ChargerVariant.INCH_DUO
    assert duo.connectors(SINGLE) == (1, 2)


def test_meter_choice_maps_to_client_argument() -> None:
    assert ChargerSettings(building_meter=MeterChoice.AUTO).load_guard is None
    assert ChargerSettings(building_meter=MeterChoice.ON).load_guard is True
    assert ChargerSettings(building_meter=MeterChoice.OFF).load_guard is False


def test_cluster_limit_max_defaults_to_32_amperes() -> None:
    assert ChargerSettings.from_options({}).cluster_limit_max == 32


def test_cluster_limit_max_reads_the_key_of_version_0_2_0() -> None:
    settings = ChargerSettings.from_options({"household_limit_max": 15})

    assert settings.cluster_limit_max == 15
    assert settings.to_options()["cluster_limit_max"] == 15
    assert "household_limit_max" not in settings.to_options()
