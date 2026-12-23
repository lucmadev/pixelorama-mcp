"""Builds spritesheets and animated files from rendered frames."""

import io

from PIL import Image

from .images import check_size, rgba_values, upscale

_OPAQUE = 128
# Browsers slow down anything faster than this.
_MIN_GIF_MS = 20


def spritesheet(frames: list[Image.Image], columns: int | None, scale: int) -> Image.Image:
    columns = min(columns or len(frames), len(frames))
    rows = -(-len(frames) // columns)
    width, height = frames[0].size
    check_size(columns * width * scale, rows * height * scale)
    sheet = Image.new("RGBA", (columns * width, rows * height))
    for index, frame in enumerate(frames):
        sheet.paste(frame, (index % columns * width, index // columns * height))
    return upscale(sheet, scale)


def encode_animation(
    frames: list[Image.Image], durations: list[float], kind: str, scale: int
) -> tuple[bytes, list[str]]:
    """Return the file, and notes about anything the format could not keep."""
    check_size(frames[0].width * scale, frames[0].height * scale, len(frames))
    buffer = io.BytesIO()
    if kind == "apng":
        images = [upscale(frame, scale) for frame in frames]
        images[0].save(
            buffer, "PNG", save_all=True, append_images=images[1:], loop=0, disposal=0, blend=0,
            duration=[round(duration) for duration in durations],
        )
        return buffer.getvalue(), []
    images, notes = _to_gif_frames(frames)
    times = [max(_MIN_GIF_MS, round(duration / 10) * 10) for duration in durations]
    if any(abs(time - duration) >= 1 for time, duration in zip(times, durations)):
        notes.append("GIF times are multiples of 10 ms, from 20 up, so some were rounded")
    images = [upscale(image, scale) for image in images]
    images[0].save(
        buffer, "GIF", save_all=True, append_images=images[1:], loop=0, disposal=2,
        duration=times, transparency=0, optimize=False,
    )
    return buffer.getvalue(), notes


def _to_gif_frames(frames: list[Image.Image]) -> tuple[list[Image.Image], list[str]]:
    """Index 0 is transparent, which leaves 255 colors."""
    notes = []
    if any(0 < alpha < 255 for frame in frames for _, alpha in frame.getchannel("A").getcolors()):
        notes.append("GIF has no partial transparency, so those pixels became solid or invisible")
    pixels = [
        [color[:3] if color[3] >= _OPAQUE else None for color in rgba_values(frame)]
        for frame in frames
    ]
    used = sorted({color for frame in pixels for color in frame if color})
    if len(used) <= 255:
        indices = {color: index for index, color in enumerate(used, 1)} | {None: 0}
        palette = [0, 0, 0] + [channel for color in used for channel in color]
        return [
            _paletted(frame.size, palette, [indices[color] for color in data])
            for frame, data in zip(frames, pixels)
        ], notes
    notes.append(f"GIF holds 255 colors per frame and there were {len(used)}, so some changed")
    result = []
    for frame, data in zip(frames, pixels):
        reduced = frame.convert("RGB").quantize(255, dither=Image.Dither.NONE)
        shifted = [
            index + 1 if color else 0 for index, color in zip(reduced.tobytes(), data)
        ]
        palette = [0, 0, 0] + reduced.getpalette()[:255 * 3]
        result.append(_paletted(frame.size, palette, shifted))
    return result, notes


def _paletted(size: tuple[int, int], palette: list[int], indices: list[int]) -> Image.Image:
    image = Image.new("P", size)
    image.putpalette(palette)
    image.putdata(indices)
    return image

