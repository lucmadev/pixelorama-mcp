import pytest
from PIL import Image

from pixelorama_mcp.images import default_scale, screenshot, upscale

RED = (255, 0, 0, 255)


@pytest.mark.parametrize(
    "size, scale", [((16, 16), 32), ((1, 1), 32), ((32, 8), 16), ((256, 100), 2), ((900, 5), 1)]
)
def test_default_scale(size, scale):
    assert default_scale(Image.new("RGBA", size)) == scale


def test_upscale_has_hard_edges():
    image = Image.new("RGBA", (2, 1), RED)
    image.putpixel((1, 0), (0, 0, 255, 255))
    assert len(upscale(image, 7).getcolors()) == 2


def test_checkerboard_only_shows_through_transparent_pixels():
    image = Image.new("RGBA", (2, 1))
    image.putpixel((0, 0), RED)
    result = screenshot(image, 8, grid=False)
    assert result.crop((0, 0, 8, 8)).getcolors() == [(64, RED)]
    assert len(result.crop((8, 0, 16, 8)).getcolors()) == 2


@pytest.mark.parametrize("size", [(1, 1), (16, 16), (256, 256), (1, 256)])
@pytest.mark.parametrize("scale", [1, 2, 3, 4, 32])
def test_grid_keeps_pixels_in_place(size, scale):
    image = Image.new("RGBA", size, RED)
    result = screenshot(image, scale, grid=True)
    margin = result.width - size[0] * scale
    assert result.height - size[1] * scale == margin
    if scale >= 4:
        assert result.getpixel((margin + scale // 2, margin + scale // 2)) == RED
