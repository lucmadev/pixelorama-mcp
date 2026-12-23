"""Layers, frames, palettes and undo."""

import pytest

from pixelorama_mcp.bridge import Bridge, BridgeError
from pixelorama_mcp.catalog import call
from pixelorama_mcp.images import decode

RED, GREEN, BLUE = "#ff0000ff", "#00ff00ff", "#0000ffff"


def capture(frame=None):
    with Bridge() as bridge:
        return decode(bridge.call("canvas_screenshot", {"frame": frame})["png"])


def rgba(color):
    return tuple(bytes.fromhex(color[1:]))


def status():
    return call("control", "status")["project"]


@pytest.fixture(autouse=True)
def project(app):
    call("project", "new", name="structure", width=8, height=8)


def user_stroke(app):
    app.hook("stroke", tool="Pencil", color=BLUE, **{"from": [6, 6], "to": [7, 6]})


def test_layers_blend_in_order():
    call("draw", "pixels_set", pixels=[[0, 0, RED], [1, 0, RED]])
    added = call("layer", "add", name="top")
    assert added["layer"] == 1 and added["undo_steps"] == 1
    call("draw", "pixels_set", pixels=[[0, 0, GREEN]])
    middle = call("layer", "add", name="middle", above=0)
    assert middle["layer"] == 1
    call("draw", "pixels_set", pixels=[[0, 0, BLUE], [1, 0, BLUE]])
    assert [layer["name"] for layer in status()["layers"]][1:] == ["middle", "top"]
    assert status()["current_layer"] == 1
    image = capture()
    assert image.getpixel((0, 0)) == rgba(GREEN)
    assert image.getpixel((1, 0)) == rgba(BLUE)


def test_each_frame_shows_its_own_drawing():
    call("draw", "pixels_set", pixels=[[0, 0, RED]])
    assert call("animation", "frame_add")["frame"] == 1
    call("draw", "pixels_set", pixels=[[1, 1, GREEN]])
    assert status()["current_frame"] == 1
    first, second = capture(0), capture(1)
    assert first.getpixel((0, 0)) == rgba(RED) and first.getpixel((1, 1))[3] == 0
    assert second.getpixel((1, 1)) == rgba(GREEN) and second.getpixel((0, 0))[3] == 0
    assert call("animation", "frame_add", after=0)["frame"] == 1
    assert capture(2).getpixel((1, 1)) == rgba(GREEN)


def test_paint_on_a_cel_that_is_not_current(app):
    call("layer", "add")
    call("animation", "frame_add")
    call("draw", "pixels_set", pixels=[[0, 0, RED]], frame=0, layer=0)
    assert app.hook("cel_pixels", frame=0, layer=0)[0][0] == RED
    app.hook("ctrl_z")
    assert app.hook("cel_pixels", frame=0, layer=0)[0][0] == "#00000000"


@pytest.mark.parametrize(
    "command", [("layer", "add", "above"), ("animation", "frame_add", "after")]
)
def test_missing_index(command):
    tool, action, parameter = command
    with pytest.raises(BridgeError) as error:
        call(tool, action, **{parameter: 5})
    assert error.value.code == "OUT_OF_RANGE"


def test_palette_stays_in_the_project(app):
    before = app.hook("state")["global_palettes"]
    assert call("palette", "create", name="Iron", colors=["#1a1c2c", "#f4f4f4"]) == {"name": "Iron"}
    assert call("palette", "create", name="Iron", colors=["#1a1c2c"])["name"] != "Iron"
    state = app.hook("state")
    assert "Iron" in state["project_palettes"]
    assert state["global_palettes"] == before
    assert not list(app.profile.rglob("Iron*"))
    app.stop()
    app.start()
    assert app.hook("state")["global_palettes"] == before


def test_undo_reverts_every_kind_of_step():
    call("draw", "pixels_set", pixels=[[0, 0, RED]])
    call("layer", "add")
    call("animation", "frame_add")
    assert call("control", "undo", steps=3) == {"undone": 3}
    assert (len(status()["layers"]), status()["frame_count"]) == (1, 1)
    assert capture().getextrema()[3] == (0, 0)
    assert call("control", "undo") == {"undone": 0}


def test_undo_does_not_discard_a_user_stroke(app):
    call("draw", "pixels_set", pixels=[[0, 0, RED]])
    user_stroke(app)
    with pytest.raises(BridgeError) as error:
        call("control", "undo")
    assert error.value.code == "USER_CHANGED"
    assert capture().getpixel((6, 6)) == rgba(BLUE)
    assert call("control", "undo", force=True) == {"undone": 1}
    assert capture().getpixel((6, 6))[3] == 0


def test_undo_notices_a_user_undo_followed_by_a_stroke(app):
    """The history version ends up the same as after our change."""
    call("draw", "pixels_set", pixels=[[0, 0, RED]])
    version = app.hook("state")["undo_version"]
    app.hook("ctrl_z")
    user_stroke(app)
    assert app.hook("state")["undo_version"] == version
    with pytest.raises(BridgeError) as error:
        call("control", "undo")
    assert error.value.code == "USER_CHANGED"


def test_undo_stops_where_our_steps_end(app):
    user_stroke(app)
    call("draw", "pixels_set", pixels=[[0, 0, RED]])
    call("draw", "pixels_set", pixels=[[1, 0, RED]])
    assert call("control", "undo", steps=10) == {"undone": 2}
    assert capture().getpixel((6, 6)) == rgba(BLUE)
    with pytest.raises(BridgeError):
        call("control", "undo")
