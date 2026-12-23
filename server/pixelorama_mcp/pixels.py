"""Input validation and conversion for colors and pixels."""

import re

from .bridge import BridgeError

MAX_SIDE = 256
MAX_PALETTE = 64
MAX_PIXELS = 512 * 512
KEEP = "."
_HEX = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})")

Pixel = tuple[int, int, str]


def invalid(message: str) -> BridgeError:
    return BridgeError("INVALID_PARAMS", message)


def parse_color(value: object) -> str:
    """Normalize a color to lowercase #rrggbbaa."""
    if value == "transparent":
        return "#00000000"
    if not isinstance(value, str) or not _HEX.fullmatch(value):
        raise invalid(f"invalid color {value!r}: use #RRGGBB, #RRGGBBAA or 'transparent'")
    return value.lower() if len(value) == 9 else value.lower() + "ff"


def parse_palette(values: list[str]) -> list[str]:
    if not 1 <= len(values) <= MAX_PALETTE:
        raise invalid(f"a palette needs from 1 to {MAX_PALETTE} colors")
    colors = [parse_color(value) for value in values]
    for index, color in enumerate(colors):
        if color in colors[:index]:
            raise invalid(f"color {values[index]} is repeated")
    return colors


def grid_to_pixels(x: int, y: int, rows: list[str], legend: dict[str, str]) -> list[Pixel]:
    if not rows or not rows[0]:
        raise invalid("rows is empty")
    for key in legend:
        if len(key) != 1 or key == KEEP:
            raise invalid(f"legend key {key!r} must be a single character other than '{KEEP}'")
    colors = {key: parse_color(color) for key, color in legend.items()}
    pixels = []
    for row_index, row in enumerate(rows):
        if len(row) != len(rows[0]):
            raise invalid(
                f"row {row_index} has {len(row)} characters, but row 0 has {len(rows[0])}"
            )
        for column, char in enumerate(row):
            if char == KEEP:
                continue
            if char not in colors:
                raise invalid(f"row {row_index} uses {char!r}, which is not in the legend")
            pixels.append((x + column, y + row_index, colors[char]))
    return pixels


def list_to_pixels(items: list) -> list[Pixel]:
    pixels = []
    for index, item in enumerate(items):
        if not isinstance(item, (list, tuple)) or len(item) != 3:
            raise invalid(f"pixels[{index}] must be [x, y, color]")
        x, y, color = item
        if type(x) is not int or type(y) is not int:
            raise invalid(f"pixels[{index}] needs integer coordinates")
        pixels.append((x, y, parse_color(color)))
    return pixels


def resolve_pixels(
    pixels: list | None, rows: list[str] | None, legend: dict[str, str] | None, x: int, y: int
) -> list[Pixel]:
    if (pixels is None) == (rows is None):
        raise invalid("pass either pixels, or rows with legend")
    if rows is not None:
        if legend is None:
            raise invalid("rows needs a legend")
        result = grid_to_pixels(x, y, rows, legend)
    else:
        if legend is not None or x or y:
            raise invalid("x, y and legend only apply to rows")
        result = list_to_pixels(pixels)
    if not result:
        raise invalid("there are no pixels to paint")
    return check_amount(result)


def check_amount(pixels: list[Pixel]) -> list[Pixel]:
    if len(pixels) > MAX_PIXELS:
        raise invalid(f"too many pixels: {len(pixels)}, the limit is {MAX_PIXELS}")
    return pixels
