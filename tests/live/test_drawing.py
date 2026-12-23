"""Shapes, fills and reading. Each edit is checked, undone and checked again."""

import pytest

from pixelorama_mcp.bridge import BridgeError
from pixelorama_mcp.catalog import call

CLEAR, RED, GREEN = "#00000000", "#ff0000ff", "#00ff00ff"


def cel(app, frame=0, layer=0):
    return app.hook("cel_pixels", frame=frame, layer=layer)


def drawn(app, **target):
    """Rows with r, g and dots."""
    letters = {CLEAR: ".", RED: "r", GREEN: "g"}
    return ["".join(letters[color] for color in row) for row in cel(app, **target)]


@pytest.fixture(autouse=True)
def project(app):
    call("project", "new", name="drawing", width=6, height=5)


def paint(*rows, **target):
    call("draw", "pixels_set", rows=list(rows), legend={"r": RED, "g": GREEN}, **target)


SQUARE = ("rrr...", "rgr...", "rrr..r", "......", "......")


@pytest.mark.parametrize(
    ("action", "params", "expected"),
    [
        ("erase", {"rect": [0, 0, 2, 9]}, ["..r...", "..r...", "..r..r", "......", "......"]),
        ("line", {"start": [0, 4], "end": [5, 4]}, [*SQUARE[:4], "gggggg"]),
        ("rectangle", {"rect": [3, 2, 9, 9]},
         ["rrr...", "rgr...", "rrrggg", "...g..", "...g.."]),
        ("ellipse", {"rect": [0, 0, 5, 5], "filled": True},
         ["rggg..", "ggggg.", "gggggr", "ggggg.", ".ggg.."]),
        ("bucket_fill", {"position": [0, 0]}, ["ggg...", "ggg...", "ggg..r", "......", "......"]),
        ("bucket_fill", {"position": [0, 0], "contiguous": False},
         ["ggg...", "ggg...", "ggg..g", "......", "......"]),
        ("color_replace", {"old": RED, "new": GREEN},
         ["ggg...", "ggg...", "ggg..g", "......", "......"]),
    ],
)
def test_edits_are_one_undo_step(app, action, params, expected):
    paint(*SQUARE)
    if action not in ("erase", "color_replace"):
        params = params | {"color": GREEN}
    result = call("draw", action, **params)
    assert drawn(app) == expected
    assert result["undo_steps"] == 1
    app.hook("ctrl_z")
    assert drawn(app) == list(SQUARE)


def test_color_replace_in_every_cel_is_one_undo_step(app):
    paint(*SQUARE)
    call("layer", "add")
    paint("....rr")
    call("animation", "frame_add")
    paint("g", layer=0)
    before = [cel(app, frame=f, layer=l) for f in (0, 1) for l in (0, 1)]
    result = call("draw", "color_replace", old=RED, new=GREEN, all=True)
    assert (result["cels"], result["painted"], result["undo_steps"]) == (2, 11, 1)
    assert drawn(app, frame=0, layer=1)[0] == "....gg"
    assert "r" not in "".join(drawn(app))
    app.hook("ctrl_z")
    assert [cel(app, frame=f, layer=l) for f in (0, 1) for l in (0, 1)] == before


def test_color_replace_without_matches(app):
    version = app.hook("state")["undo_version"]
    assert call("draw", "color_replace", old=RED, new=GREEN) == {"painted": 0}
    assert app.hook("state")["undo_version"] == version


def test_a_locked_layer_stops_the_whole_replace(app):
    paint("r")
    call("layer", "add")
    paint("r")
    app.hook("set_layer", layer=1, property="locked", value=True)
    with pytest.raises(BridgeError) as error:
        call("draw", "color_replace", old=RED, new=GREEN, all=True)
    assert error.value.code == "LOCKED"
    assert drawn(app)[0] == "r....."


def test_shape_outside_the_canvas(app):
    with pytest.raises(BridgeError) as error:
        call("draw", "line", start=[6, 0], end=[9, 0], color=RED)
    assert error.value.code == "OUT_OF_RANGE"


def test_reading_a_cropped_cel_keeps_its_place(app):
    paint("rrrrrr", "rrrrrr", "rrrrrr", "rrrrrr", "rrrrrr")
    app.hook("stroke", tool="Eraser", **{"from": [0, 0], "to": [5, 0]})
    app.hook("stroke", tool="Eraser", **{"from": [0, 0], "to": [0, 4]})
    assert app.hook("cel_bounds", frame=0, layer=0)[:2] != [0, 0], "the cel should be cropped"
    grid = call("view", "pixels")
    assert grid["rows"] == ["......"] + [".aaaaa"] * 4
    assert grid["legend"] == {"a": "#ff0000"}
    assert call("view", "pixels", rect=[0, 1, 2, 1])["rows"] == [".a"]


def test_cel_view_shows_hidden_layers():
    paint("r")
    call("layer", "set_visible", layer=0, visible=False)
    caption, picture = call("view", "cel", scale=1)
    assert "layer 0" in caption and picture.data.startswith(b"\x89PNG")
    assert call("view", "pixels")["rows"][0] == "a....."


def test_colors():
    paint("rrg")
    call("animation", "frame_add")
    paint("g")
    assert call("view", "colors")["colors"] == [{"color": "#00ff00", "pixels": 1}]
    every = call("view", "colors", all=True)
    assert every["color_count"] == 2
    assert {c["color"]: c["pixels"] for c in every["colors"]} == {"#ff0000": 2, "#00ff00": 2}


def test_quality():
    paint("rr..rr", "......", "...g..")
    call("palette", "create", name="only red", colors=["#ff0000"])
    palette = call("quality", "palette", max_colors=1)
    assert not palette["ok"] and palette["color_count"] == 2
    assert palette["outside_palette"] == [{"color": "#00ff00", "pixels": 1}]
    assert call("quality", "orphan_pixels")["pixels"] == [(3, 2, "#00ff00")]
    assert call("quality", "symmetry", axis="x")["count"] == 1
    call("draw", "erase", rect=[3, 2, 1, 1])
    assert call("quality", "palette", max_colors=1)["ok"]
    assert call("quality", "orphan_pixels")["ok"] and call("quality", "symmetry", axis="x")["ok"]


def test_palettes():
    call("palette", "create", name="mine", colors=["#ff0000", "#00ff00"])
    listed = call("palette", "list")
    assert listed["current"] == "mine" and listed["project"] == ["mine"]
    assert listed["colors"] == ["#ff0000ff", "#00ff00ff"]
    other = listed["global"][0]
    call("palette", "select", name=other)
    assert call("palette", "list")["current"] == other
    call("palette", "select", name="mine")
    with pytest.raises(BridgeError):
        call("palette", "select", name="missing")
    with pytest.raises(BridgeError):
        call("quality", "palette", palette="missing")
    assert call("quality", "palette", palette="mine")["ok"]


def test_groups_have_no_pixels_to_read(app):
    app.hook("add_group", above=0, count=1, name="group")
    paint("r", layer=0)
    with pytest.raises(BridgeError) as error:
        call("view", "pixels", layer=1)
    assert error.value.code == "WRONG_CEL_TYPE"
    assert call("view", "colors", all=True)["color_count"] == 1
