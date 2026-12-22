"""Scaling and coordinate grids for captures. Nothing here touches the project."""

import base64
import io

from PIL import Image, ImageDraw, ImageFont

MAX_SCALE = 32
DEFAULT_MAX_SIDE = 512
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
