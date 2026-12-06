"""Draw the integration's brand icons.

The icon is our own flat drawing of an INCH charger: a tall dark box with rounded
corners, a slanted pill-shaped front panel, and a lightning bolt for charging. It copies
no Etrel picture or logo.

Home Assistant and HACS read the icons from ``custom_components/etrel/brand``:
``icon.png`` is 256 by 256 pixels, ``icon@2x.png`` is 512 by 512, and the ``dark_``
versions are used on a dark background.

Usage, in the Dev Container:
    python -m tools.brand_icons

In Java terms: ``Palette`` is an immutable value object and ``IconPainter`` is the
service class that draws one icon with it.
"""

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

BRAND_DIR = Path("custom_components/etrel/brand")
SUPERSAMPLING = 4

# Shape of the charger, as fractions of the icon size.
BODY_HEIGHT = 0.96
BODY_WIDTH = BODY_HEIGHT * 0.6
BODY_RADIUS = 0.14
RIM_WIDTH = 0.022
PANEL_WIDTH = 0.34
PANEL_LENGTH = 0.62
PANEL_CENTRE = (0.48, 0.41)
PANEL_TILT_DEGREES = 26.0
PANEL_RIM = 0.018
BOLT_HEIGHT = 0.34

# A lightning bolt drawn upright, in a unit box of width 0.6 and height 1.
BOLT = (
    (0.36, 0.0),
    (0.0, 0.56),
    (0.27, 0.56),
    (0.18, 1.0),
    (0.6, 0.38),
    (0.32, 0.38),
    (0.44, 0.0),
)

type Rgba = tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class Palette:
    """The colours of one icon variant."""

    body: Rgba
    rim: Rgba
    panel: Rgba
    panel_rim: Rgba
    bolt: Rgba


LIGHT = Palette(
    body=(48, 53, 58, 255),
    rim=(112, 120, 128, 255),
    panel=(24, 27, 30, 255),
    panel_rim=(140, 148, 156, 255),
    bolt=(61, 220, 132, 255),
)
DARK = Palette(
    body=(196, 202, 208, 255),
    rim=(236, 239, 242, 255),
    panel=(40, 44, 48, 255),
    panel_rim=(120, 128, 136, 255),
    bolt=(61, 220, 132, 255),
)


class IconPainter:
    """Draws the charger icon at one size, with one palette."""

    def __init__(self, size: int, palette: Palette) -> None:
        """Remember the final size and the colours."""
        self._size = size
        self._palette = palette
        self._canvas = size * SUPERSAMPLING

    def paint(self) -> Image.Image:
        """Return the finished icon, with a transparent background."""
        image = Image.new("RGBA", (self._canvas, self._canvas), (0, 0, 0, 0))
        body_mask = self._body_mask()
        self._draw_body(image)
        panel = self._panel_layer()
        image.paste(panel, (0, 0), _intersect(panel, body_mask))
        self._draw_bolt(image)
        return image.resize((self._size, self._size), Image.Resampling.LANCZOS)

    def _px(self, fraction: float) -> int:
        return round(fraction * self._canvas)

    def _body_box(self, inset: float = 0.0) -> tuple[int, int, int, int]:
        left = (1 - BODY_WIDTH) / 2 + inset
        top = (1 - BODY_HEIGHT) / 2 + inset
        return (
            self._px(left),
            self._px(top),
            self._px(1 - left),
            self._px(1 - top),
        )

    def _body_mask(self) -> Image.Image:
        mask = Image.new("L", (self._canvas, self._canvas), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            self._body_box(RIM_WIDTH), radius=self._px(BODY_RADIUS - RIM_WIDTH), fill=255
        )
        return mask

    def _draw_body(self, image: Image.Image) -> None:
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle(
            self._body_box(), radius=self._px(BODY_RADIUS), fill=self._palette.rim
        )
        draw.rounded_rectangle(
            self._body_box(RIM_WIDTH),
            radius=self._px(BODY_RADIUS - RIM_WIDTH),
            fill=self._palette.body,
        )

    def _panel_layer(self) -> Image.Image:
        """Draw the pill-shaped panel upright, then tilt it about its centre."""
        layer = Image.new("RGBA", (self._canvas, self._canvas), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        centre_x, centre_y = (self._px(value) for value in PANEL_CENTRE)
        half_width = self._px(PANEL_WIDTH / 2)
        half_length = self._px(PANEL_LENGTH / 2)
        rim = self._px(PANEL_RIM)
        draw.rounded_rectangle(
            (
                centre_x - half_width,
                centre_y - half_length,
                centre_x + half_width,
                centre_y + half_length,
            ),
            radius=half_width,
            fill=self._palette.panel_rim,
        )
        draw.rounded_rectangle(
            (
                centre_x - half_width + rim,
                centre_y - half_length + rim,
                centre_x + half_width - rim,
                centre_y + half_length - rim,
            ),
            radius=half_width - rim,
            fill=self._palette.panel,
        )
        return layer.rotate(
            PANEL_TILT_DEGREES, resample=Image.Resampling.BICUBIC, center=(centre_x, centre_y)
        )

    def _draw_bolt(self, image: Image.Image) -> None:
        height = self._px(BOLT_HEIGHT)
        centre_x, centre_y = (self._px(value) for value in PANEL_CENTRE)
        left = centre_x - round(0.3 * height)
        top = centre_y - height // 2
        points = [(left + x * height, top + y * height) for x, y in BOLT]
        ImageDraw.Draw(image).polygon(points, fill=self._palette.bolt)


def _intersect(layer: Image.Image, mask: Image.Image) -> Image.Image:
    """Return the layer's own transparency, cut to the mask."""
    alpha = layer.getchannel("A")
    return Image.composite(alpha, Image.new("L", alpha.size, 0), mask)


def main() -> None:
    """Write the four icon files."""
    BRAND_DIR.mkdir(parents=True, exist_ok=True)
    for prefix, palette in (("", LIGHT), ("dark_", DARK)):
        for size, suffix in ((256, ""), (512, "@2x")):
            path = BRAND_DIR / f"{prefix}icon{suffix}.png"
            IconPainter(size, palette).paint().save(path, optimize=True)
            print(f"Wrote {path}")


if __name__ == "__main__":
    main()
