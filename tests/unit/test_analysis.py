import pytest
from PIL import Image

from pixelorama_mcp import analysis
from pixelorama_mcp.bridge import BridgeError
from pixelorama_mcp.pixels import grid_to_pixels

COLORS = {"r": "#ff0000", "g": "#00ff00", "h": "#ff000080"}


def picture(*rows):
    image = Image.new("RGBA", (len(rows[0]), len(rows)))
    for x, y, color in grid_to_pixels(0, 0, list(rows), {
        k: v for k, v in COLORS.items() if any(k in row for row in rows)
    }):
        image.putpixel((x, y), tuple(bytes.fromhex(color[1:])))
    return image


def test_grid_can_be_painted_back():
    image = picture("r.g", "hrr")
    grid = analysis.read_grid(image, (0, 0, 3, 2))
    painted = Image.new("RGBA", image.size)
    for x, y, color in grid_to_pixels(grid["x"], grid["y"], grid["rows"], grid["legend"]):
        painted.putpixel((x, y), tuple(bytes.fromhex(color[1:])))
    assert painted.tobytes() == image.tobytes()
    assert "#ff000080" in grid["legend"].values() and "#ff0000" in grid["legend"].values()


def test_grid_region():
    grid = analysis.read_grid(picture("rrr", "rgr"), (1, 1, 1, 1))
    assert (grid["x"], grid["y"], list(grid["legend"].values())) == (1, 1, ["#00ff00"])
    with pytest.raises(BridgeError) as error:
        analysis.read_grid(picture("rrr"), (2, 0, 2, 1))
    assert error.value.code == "OUT_OF_RANGE"


def test_grid_with_too_many_colors():
    image = Image.new("RGBA", (20, 20))
    image.putdata([(i % 256, i // 256, 7, 255) for i in range(400)])
    with pytest.raises(BridgeError) as error:
        analysis.read_grid(image, (0, 0, 20, 20))
    assert "smaller" in error.value.message


def test_fill_area():
    image = picture("rrg", "grr", "rgg")
    assert analysis.fill_area(image, (0, 0)) == {(0, 0), (1, 0), (1, 1), (2, 1)}
    assert len(analysis.fill_area(image, (0, 0), contiguous=False)) == 5
    assert len(analysis.fill_area(image, (0, 0), tolerance=255)) == 9
    with pytest.raises(BridgeError):
        analysis.fill_area(image, (3, 0))


def test_invisible_pixels_are_all_the_same():
    image = Image.new("RGBA", (2, 1))
    image.putdata([(9, 9, 9, 0), (0, 0, 0, 0)])
    assert len(analysis.fill_area(image, (0, 0))) == 2
    assert analysis.count_colors([image]) == []


def test_count_colors():
    assert analysis.count_colors([picture("rrg"), picture("r.h")]) == [
        {"color": "#ff0000", "pixels": 3}, {"color": "#00ff00", "pixels": 1},
        {"color": "#ff000080", "pixels": 1},
    ]


def test_orphans_have_no_neighbor_of_their_color():
    # Diagonal neighbors count, so only the lone g is an orphan.
    assert analysis.orphans(picture("r...", ".r.g", "....")) == [(3, 1, "#00ff00")]


def test_asymmetries():
    assert analysis.asymmetries(picture("rgr", "r.r"), "x") == []
    assert analysis.asymmetries(picture("rgr", "r.r"), "y") == [
        ((1, 0), "#00ff00", (1, 1), "transparent")
    ]
