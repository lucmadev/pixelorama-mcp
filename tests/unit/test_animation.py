import io

import pytest
from PIL import Image, ImageSequence

from pixelorama_mcp.animation import encode_animation, spritesheet
from pixelorama_mcp.bridge import BridgeError
from pixelorama_mcp.images import contact_sheet


def frame(color, size=(4, 3)):
    """One colored pixel on a transparent frame."""
    image = Image.new("RGBA", size)
    image.putpixel((1, 1), color)
    return image


def read(data):
    image = Image.open(io.BytesIO(data))
    frames = [(f.convert("RGBA"), f.info["duration"]) for f in ImageSequence.Iterator(image)]
    return image, frames


RED, GREEN = (255, 0, 0, 255), (0, 255, 0, 255)


@pytest.mark.parametrize("kind", ["gif", "apng"])
def test_animation_round_trip(kind):
    data, notes = encode_animation([frame(RED), frame(GREEN)], [100, 250], kind, 2)
    image, frames = read(data)
    assert notes == [] and image.info["loop"] == 0
    assert [duration for _, duration in frames] == [100, 250]
    for (shown, _), color in zip(frames, (RED, GREEN)):
        assert shown.size == (8, 6)
        assert shown.getpixel((2, 2)) == shown.getpixel((3, 3)) == color
        assert shown.getpixel((0, 0))[3] == 0


def test_gif_does_not_leave_trails():
    moved = Image.new("RGBA", (4, 3))
    moved.putpixel((3, 0), RED)
    _, frames = read(encode_animation([frame(RED), moved], [100, 100], "gif", 1)[0])
    assert frames[1][0].getpixel((1, 1))[3] == 0


def test_identical_frames_keep_the_total_time():
    data, _ = encode_animation([frame(RED)] * 2 + [frame(GREEN)], [100] * 3, "gif", 1)
    assert sum(duration for _, duration in read(data)[1]) == 300


def test_gif_reports_what_it_loses():
    many = Image.new("RGBA", (20, 20))
    many.putdata([(i % 256, i // 256 * 90, 7, 255) for i in range(400)])
    soft = frame((255, 0, 0, 100), (20, 20))
    data, notes = encode_animation([many, soft], [5, 104], "gif", 1)
    assert len(notes) == 3  # colors, partial transparency and timing
    _, frames = read(data)
    assert frames[0][0].size == (20, 20)
    assert [duration for _, duration in frames] == [20, 100]


def test_black_is_not_taken_for_transparent():
    black = Image.new("RGBA", (2, 2), (0, 0, 0, 255))
    image = Image.open(io.BytesIO(encode_animation([black], [100], "gif", 1)[0])).convert("RGBA")
    assert image.getpixel((0, 0)) == (0, 0, 0, 255)


def test_spritesheet_layout():
    sheet = spritesheet([frame(RED), frame(GREEN), frame(RED)], 2, 1)
    assert sheet.size == (8, 6)
    assert sheet.getpixel((5, 1)) == GREEN and sheet.getpixel((1, 4)) == RED
    assert sheet.getpixel((5, 4))[3] == 0
    assert spritesheet([frame(RED)] * 3, None, 2).size == (24, 6)


def test_outputs_that_are_too_big():
    with pytest.raises(BridgeError) as error:
        spritesheet([frame(RED, (256, 256))] * 10, None, 32)
    assert error.value.code == "INVALID_PARAMS"
    with pytest.raises(BridgeError):
        encode_animation([frame(RED, (256, 256))] * 100, [100] * 100, "gif", 32)


def test_contact_sheet_fits_every_frame():
    sheet, scale = contact_sheet([frame(RED)] * 5, first=3)
    assert scale > 1 and sheet.width >= 4 * scale * 3 and sheet.height >= 3 * scale * 2
