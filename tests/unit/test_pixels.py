import pytest

from pixelorama_mcp.bridge import BridgeError
from pixelorama_mcp.pixels import parse_color, parse_palette, resolve_pixels

A, B, CLEAR = "#1a1c2cff", "#f4f4f4ff", "#00000000"


def test_grid_skips_dots_and_applies_the_origin():
    legend = {"a": "#1A1C2C", "b": "#f4f4f4", "t": "transparent"}
    assert resolve_pixels(None, [".a", "bt"], legend, 4, 2) == [
        (5, 2, A), (4, 3, B), (5, 3, CLEAR),
    ]


def test_pixel_list():
    assert resolve_pixels([[5, 3, "#1a1c2c80"], [6, 3, "transparent"]], None, None, 0, 0) == [
        (5, 3, "#1a1c2c80"), (6, 3, CLEAR),
    ]


@pytest.mark.parametrize("color", ["#fff", "red", "1a1c2c", "#1a1c2c\n", "#gggggg", None, 5])
def test_invalid_colors(color):
    with pytest.raises(BridgeError):
        parse_color(color)


@pytest.mark.parametrize(
    "args",
    [
        (None, None, None, 0, 0),
        ([[0, 0, "#000000"]], ["a"], {"a": "#000000"}, 0, 0),
        (None, ["a"], None, 0, 0),
        (None, ["aa", "a"], {"a": "#000000"}, 0, 0),
        (None, ["ab"], {"a": "#000000"}, 0, 0),
        (None, ["."], {}, 0, 0),
        (None, [""], {}, 0, 0),
        (None, [".a"], {".": "#000000", "a": "#000000"}, 0, 0),
        (None, ["a"], {"aa": "#000000", "a": "#000000"}, 0, 0),
        ([], None, None, 0, 0),
        ([[0, 0]], None, None, 0, 0),
        ([[0.5, 0, "#000000"]], None, None, 0, 0),
        ([[True, 0, "#000000"]], None, None, 0, 0),
        ([[0, 0, "#000000"]], None, None, 3, 0),
    ],
)
def test_invalid_input(args):
    with pytest.raises(BridgeError) as error:
        resolve_pixels(*args)
    assert error.value.code == "INVALID_PARAMS"


def test_palette():
    assert parse_palette(["#1A1C2C", "#f4f4f4"]) == [A, B]


@pytest.mark.parametrize(
    "colors", [[], ["#000000", "#000000FF"], [f"#0000{i:02x}" for i in range(65)]]
)
def test_invalid_palettes(colors):
    with pytest.raises(BridgeError):
        parse_palette(colors)
