"""Reads and checks cel images. Nothing here touches the project."""

from collections import Counter
from string import ascii_letters, digits

from PIL import Image

from .bridge import BridgeError
from .images import rgba_values
from .pixels import KEEP, invalid

Color = tuple[int, int, int, int]
Point = tuple[int, int]

_CLEAR: Color = (0, 0, 0, 0)
_SYMBOLS = ascii_letters + digits + "!#$%&()*+,-/:;<=>?@[]^_{|}~"
_NEIGHBORS = [(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1) if i or j]


def to_hex(color: Color) -> str:
    if color[3] == 0:
        return "transparent"
    return "#" + bytes(color if color[3] < 255 else color[:3]).hex()


def visible_colors(image: Image.Image) -> list[Color]:
    """Colors by row. Invisible pixels can keep a color, so they are made equal."""
    return [color if color[3] else _CLEAR for color in rgba_values(image)]


def read_grid(image: Image.Image, rect: tuple[int, int, int, int]) -> dict:
    x, y, width, height = rect
    if x < 0 or y < 0 or x + width > image.width or y + height > image.height:
        raise BridgeError(
            "OUT_OF_RANGE", f"rect {list(rect)} is not inside the {_size(image)} canvas"
        )
    colors = visible_colors(image.crop((x, y, x + width, y + height)))
    used = [color for color, _ in Counter(colors).most_common() if color[3]]
    if len(used) > len(_SYMBOLS):
        raise invalid(
            f"the area has {len(used)} colors and a grid fits {len(_SYMBOLS)}; read a smaller rect"
        )
    symbols = dict(zip(used, _SYMBOLS)) | {_CLEAR: KEEP}
    text = "".join(symbols[color] for color in colors)
    return {
        "x": x,
        "y": y,
        "rows": [text[i:i + width] for i in range(0, len(text), width)],
        "legend": {symbols[color]: to_hex(color) for color in used},
    }


def fill_area(
    image: Image.Image, position: Point, tolerance: int = 0, contiguous: bool = True
) -> set[Point]:
    width, height = image.size
    x, y = position
    if not (0 <= x < width and 0 <= y < height):
        raise BridgeError("OUT_OF_RANGE", f"({x}, {y}) is outside the {_size(image)} canvas")
    colors = visible_colors(image)
    target = colors[y * width + x]
    matches = [
        color == target or all(abs(a - b) <= tolerance for a, b in zip(color, target))
        for color in colors
    ]
    if not contiguous:
        return {(i % width, i // width) for i, match in enumerate(matches) if match}
    area, pending = {(x, y)}, [(x, y)]
    while pending:
        x, y = pending.pop()
        for near in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if (
                0 <= near[0] < width
                and 0 <= near[1] < height
                and near not in area
                and matches[near[1] * width + near[0]]
            ):
                area.add(near)
                pending.append(near)
    return area


def find_color(image: Image.Image, color: str) -> list[Point]:
    """Where a normalized #rrggbbaa color is."""
    target = tuple(bytes.fromhex(color[1:]))
    target = target if target[3] else _CLEAR
    return [
        (i % image.width, i // image.width)
        for i, found in enumerate(visible_colors(image))
        if found == target
    ]


def count_colors(images: list[Image.Image]) -> list[dict]:
    totals: Counter = Counter()
    for image in images:
        totals.update(color for color in visible_colors(image) if color[3])
    return [{"color": to_hex(color), "pixels": count} for color, count in totals.most_common()]


def orphans(image: Image.Image) -> list[tuple[int, int, str]]:
    width, height = image.size
    colors = visible_colors(image)
    result = []
    for i, color in enumerate(colors):
        x, y = i % width, i // width
        if color[3] and not any(
            0 <= x + dx < width
            and 0 <= y + dy < height
            and colors[(y + dy) * width + x + dx] == color
            for dx, dy in _NEIGHBORS
        ):
            result.append((x, y, to_hex(color)))
    return result


def asymmetries(image: Image.Image, axis: str) -> list[tuple[Point, str, Point, str]]:
    """Pairs that differ. Axis x compares left with right, and y compares top with bottom."""
    width, height = image.size
    colors = visible_colors(image)
    columns = width // 2 if axis == "x" else width
    rows = height if axis == "x" else height // 2
    result = []
    for y in range(rows):
        for x in range(columns):
            mirror = (width - 1 - x, y) if axis == "x" else (x, height - 1 - y)
            first, second = colors[y * width + x], colors[mirror[1] * width + mirror[0]]
            if first != second:
                result.append(((x, y), to_hex(first), mirror, to_hex(second)))
    return result


def _size(image: Image.Image) -> str:
    return f"{image.width}x{image.height}"
