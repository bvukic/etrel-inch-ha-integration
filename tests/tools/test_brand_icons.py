"""Tests for the brand icon drawing tool."""

from pathlib import Path

import pytest

from tools import brand_icons
from tools.brand_icons import DARK, LIGHT, IconPainter


@pytest.mark.parametrize("palette", [LIGHT, DARK])
def test_icon_has_the_size_and_a_transparent_background(palette: brand_icons.Palette) -> None:
    """The icon is square, its corners are transparent and the charger fills the middle."""
    icon = IconPainter(64, palette).paint()

    assert icon.size == (64, 64)
    assert icon.mode == "RGBA"
    assert icon.getpixel((0, 0)) == (0, 0, 0, 0)
    middle = icon.getpixel((32, 56))
    assert isinstance(middle, tuple)
    assert middle[3] == 255


def test_bolt_is_drawn_in_the_panel() -> None:
    """The lightning bolt sits at the centre of the panel."""
    icon = IconPainter(256, LIGHT).paint()
    centre = brand_icons.PANEL_CENTRE

    pixel = icon.getpixel((round(centre[0] * 256), round(centre[1] * 256)))

    assert pixel == LIGHT.bolt


def test_main_writes_the_four_icon_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The tool writes the normal and dark icons, each at two sizes."""
    monkeypatch.setattr(brand_icons, "BRAND_DIR", tmp_path / "brand")

    brand_icons.main()

    assert sorted(path.name for path in (tmp_path / "brand").iterdir()) == [
        "dark_icon.png",
        "dark_icon@2x.png",
        "icon.png",
        "icon@2x.png",
    ]
