"""Frames, speed and animated exports."""

import pytest
from PIL import Image, ImageSequence

from pixelorama_mcp.bridge import BridgeError
from pixelorama_mcp.catalog import call

COLORS = ["#ff0000", "#00ff00", "#0000ff"]


def order(app):
    """The color of the first pixel of each frame."""
    count = call("control", "status")["project"]["frame_count"]
    return [app.hook("cel_pixels", frame=f, layer=0)[0][0][:7] for f in range(count)]


@pytest.fixture(autouse=True)
def project(app):
    call("project", "new", name="frames", width=4, height=3)
    for index, color in enumerate(COLORS):
        if index:
            call("animation", "frame_add")
        call("draw", "pixels_set", pixels=[[0, 0, color]])


def test_duplicate_is_an_independent_copy(app):
    result = call("animation", "frame_duplicate", frame=0)
    assert (result["frame"], result["frame_count"], result["undo_steps"]) == (1, 4, 1)
    call("draw", "pixels_set", pixels=[[0, 0, "#ffffff"]])
    assert order(app) == [COLORS[0], "#ffffff", *COLORS[1:]]
    call("control", "undo", steps=2)
    assert order(app) == COLORS


def test_remove(app):
    assert call("animation", "frame_remove", frame=1)["undo_steps"] == 1
    assert order(app) == [COLORS[0], COLORS[2]]
    app.hook("ctrl_z")
    assert order(app) == COLORS
    call("animation", "frame_remove", frame=2)
    call("animation", "frame_remove", frame=0)
    with pytest.raises(BridgeError) as error:
        call("animation", "frame_remove", frame=0)
    assert error.value.code == "INVALID_PARAMS"


def test_select(app):
    version = app.hook("state")["undo_version"]
    assert call("animation", "frame_select", frame=1) == {"frame": 1, "layer": 0}
    assert call("view", "pixels")["legend"] == {"a": COLORS[1]}
    assert app.hook("state")["undo_version"] == version


def test_clear(app):
    assert call("animation", "cel_clear", frame=1)["painted"] == 1
    assert order(app)[1] == "#000000"
    assert call("animation", "cel_clear", frame=1)["painted"] == 0
    app.hook("ctrl_z")
    assert order(app) == COLORS


def test_fps():
    assert call("animation", "set_fps", fps=12.5)["fps"] == 12.5
    info = call("project", "info")
    assert info["fps"] == 12.5 and info["frame_durations"] == [1, 1, 1]
    call("project", "new", name="other", width=2, height=2)
    assert call("project", "info")["fps"] != 12.5


def test_contact_sheet_range():
    caption, picture = call("view", "contact_sheet", first=1)
    assert caption.startswith("Frames 1 to 2") and picture.data.startswith(b"\x89PNG")
    with pytest.raises(BridgeError):
        call("view", "contact_sheet", first=1, last=3)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("PIXELORAMA_MCP_EXPORT_DIR", str(tmp_path))
    return tmp_path


@pytest.mark.parametrize("name", ["x.gif", "x.apng"])
def test_export_animation(folder, name):
    call("animation", "set_fps", fps=10)
    result = call("io", "export_animation", filename=name, scale=2)
    assert (result["frames"], result["milliseconds"]) == (3, 300) and "notes" not in result
    frames = [
        (frame.convert("RGBA").getpixel((1, 1)), frame.info["duration"])
        for frame in ImageSequence.Iterator(Image.open(folder / name))
    ]
    assert frames == [((*bytes.fromhex(color[1:]), 255), 100) for color in COLORS]
    with pytest.raises(BridgeError) as error:
        call("io", "export_animation", filename=name)
    assert error.value.code == "FILE_EXISTS"


def test_export_a_tag(app, folder):
    app.hook("add_tag", name="walk", **{"from": 2, "to": 3})
    assert call("project", "info")["tags"] == [{"name": "walk", "first": 1, "last": 2}]
    result = call("io", "export_spritesheet", filename="x.png", tag="walk", columns=1)
    assert (result["frames"], result["width"], result["height"]) == (2, 4, 6)
    assert Image.open(folder / "x.png").getpixel((0, 0)) == (0, 255, 0, 255)
    with pytest.raises(BridgeError) as error:
        call("io", "export_spritesheet", filename="y.png", tag="run")
    assert "walk" in error.value.message
