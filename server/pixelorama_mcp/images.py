"""Scaling and coordinate grids for captures. Nothing here touches the project."""

import base64
import io
import math

from PIL import Image, ImageDraw, ImageFont

from .pixels import invalid

MAX_SCALE = 32
DEFAULT_MAX_SIDE = 512
MAX_OUTPUT_SIDE = 16384
MAX_OUTPUT_PIXELS = 128 * 1024 * 1024
_SHEET_MAX_SIDE = 1024
_SHEET_GAP = 4
_LABEL_HEIGHT = 14
_CHECKER_MIN_SCALE = 4
_CHECKER = ((150, 150, 150, 255), (180, 180, 180, 255))
_LINE = (0, 0, 0, 90)
_MARGIN_COLOR = (32, 32, 32, 255)
_LABEL_COLOR = (255, 255, 255, 255)


def decode(png_base64: str) -> Image.Image:
    return Image.open(io.BytesIO(base64.b64decode(png_base64))).convert("RGBA")


def encode(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def rgba_values(image: Image.Image) -> list[tuple[int, int, int, int]]:
    """The pixels of an RGBA image, by row."""
    channels = iter(image.tobytes())
    return list(zip(channels, channels, channels, channels))


def check_size(width: int, height: int, count: int = 1) -> None:
    if max(width, height) > MAX_OUTPUT_SIDE or width * height * count > MAX_OUTPUT_PIXELS:
        raise invalid(f"the result would be too big ({width}x{height}); use a smaller scale")


def default_scale(image: Image.Image) -> int:
    return max(1, min(MAX_SCALE, DEFAULT_MAX_SIDE // max(image.size)))


def upscale(image: Image.Image, scale: int) -> Image.Image:
    size = (image.width * scale, image.height * scale)
    return image.resize(size, Image.Resampling.NEAREST)


def screenshot(image: Image.Image, scale: int, grid: bool) -> Image.Image:
    result = upscale(image, scale)
    if scale >= _CHECKER_MIN_SCALE:
        result = Image.alpha_composite(_checkerboard(image.size, scale), result)
    return _add_grid(result, image.size, scale) if grid else result


def contact_sheet(
    frames: list[Image.Image], first: int, scale: int | None = None
) -> tuple[Image.Image, int]:
    """All the frames, numbered from first, and the scale used."""
    columns = math.ceil(math.sqrt(len(frames)))
    rows = math.ceil(len(frames) / columns)
    width, height = frames[0].size
    scale = scale or max(1, min(MAX_SCALE, _SHEET_MAX_SIDE // max(columns * width, rows * height)))
    cell = (max(width * scale, 24) + _SHEET_GAP, height * scale + _LABEL_HEIGHT + _SHEET_GAP)
    check_size(columns * cell[0], rows * cell[1])
    sheet = Image.new("RGBA", (columns * cell[0], rows * cell[1]), _MARGIN_COLOR)
    labels = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()
    for index, frame in enumerate(frames):
        left, top = index % columns * cell[0], index // columns * cell[1]
        labels.text((left + 2, top + 1), str(first + index), fill=_LABEL_COLOR, font=font)
        sheet.paste(screenshot(frame, scale, grid=False), (left, top + _LABEL_HEIGHT))
    return sheet, scale


def _checkerboard(size: tuple[int, int], scale: int) -> Image.Image:
    """Squares of half a pixel, so they can't be mistaken for painted pixels."""
    tile = Image.new("RGBA", (2, 2), _CHECKER[0])
    tile.putpixel((1, 0), _CHECKER[1])
    tile.putpixel((0, 1), _CHECKER[1])
    tile = tile.resize((scale, scale), Image.Resampling.NEAREST)
    board = Image.new("RGBA", (size[0] * scale, size[1] * scale))
    for y in range(size[1]):
        for x in range(size[0]):
            board.paste(tile, (x * scale, y * scale))
    return board


def _add_grid(image: Image.Image, size: tuple[int, int], scale: int) -> Image.Image:
    font = ImageFont.load_default()
    label_width = max(font.getlength(str(max(size) - 1)), 6)
    margin = int(label_width) + 8
    result = Image.new("RGBA", (image.width + margin, image.height + margin), _MARGIN_COLOR)
    result.paste(image, (margin, margin))
    # Label every pixel if there is room, otherwise every 2, 5, 10...
    step = next(s for s in (1, 2, 5, 10, 20, 50, 100) if s * scale >= label_width + 4)
    # Lines closer than 4 px would hide the drawing.
    line_step = 1 if scale >= 4 else step
    overlay = Image.new("RGBA", result.size)
    lines = ImageDraw.Draw(overlay)
    for x in range(0, size[0] + 1, line_step):
        lines.line([(margin + x * scale, margin), (margin + x * scale, result.height)], fill=_LINE)
    for y in range(0, size[1] + 1, line_step):
        lines.line([(margin, margin + y * scale), (result.width, margin + y * scale)], fill=_LINE)
    result = Image.alpha_composite(result, overlay)
    labels = ImageDraw.Draw(result)
    for x in range(0, size[0], step):
        center = (margin + x * scale + scale / 2, margin / 2)
        labels.text(center, str(x), fill=_LABEL_COLOR, font=font, anchor="mm")
    for y in range(0, size[1], step):
        center = (margin / 2, margin + y * scale + scale / 2)
        labels.text(center, str(y), fill=_LABEL_COLOR, font=font, anchor="mm")
    return result
