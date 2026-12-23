import pytest

from pixelorama_mcp.bridge import Bridge, BridgeError
from pixelorama_mcp.catalog import call
from pixelorama_mcp.images import decode

SW_MINIMIZE, SW_RESTORE = 6, 9


def capture(frame=None):
    with Bridge() as bridge:
        return decode(bridge.call("canvas_screenshot", {"frame": frame})["png"])


@pytest.mark.parametrize("minimized", [False, True])
def test_capture_matches_what_was_painted(app, minimized):
    call("project", "new", name="capture", width=3, height=2)
    if minimized:
        app.show_window(SW_MINIMIZE)
        app.hook("lose_focus")
    try:
        call("draw", "pixels_set", pixels=[[0, 0, "#ff0000"], [2, 1, "#00ff0080"]])
        image = capture()
    finally:
        app.show_window(SW_RESTORE)
    assert image.size == (3, 2)
    assert image.getpixel((0, 0)) == (255, 0, 0, 255)
    assert image.getpixel((2, 1)) == (0, 255, 0, 128)
    assert image.getpixel((1, 0))[3] == 0


@pytest.mark.parametrize("size", [(1, 1), (1, 5), (256, 256)])
def test_capture_sizes(app, size):
    call("project", "new", name="sizes", width=size[0], height=size[1], fill_color="#123456")
    assert capture().getcolors() == [(size[0] * size[1], (0x12, 0x34, 0x56, 255))]


def test_hidden_layers_are_left_out(app):
    call("project", "new", name="hidden", width=2, height=2, fill_color="#ff0000")
    app.hook("set_layer", layer=0, property="visible", value=False)
    assert capture().getextrema()[3] == (0, 0)


def test_screenshot_tool(app):
    call("project", "new", name="tool", width=16, height=16, fill_color="#ff0000")
    caption, image = call("view", "screenshot", grid=True)
    assert "16x16 pixels, shown at 32x" in caption
    assert image.data.startswith(b"\x89PNG")


def test_missing_frame(app):
    with pytest.raises(BridgeError) as error:
        call("view", "screenshot", frame=9)
    assert error.value.code == "OUT_OF_RANGE"
